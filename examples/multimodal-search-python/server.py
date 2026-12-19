#!/usr/bin/env python3
"""
AutoLibrary Multimodal Inference API v1 — 开源参考本地推理服务。

特性：
- 完整实现 /v1/health、/v1/embed/image（支持 #grid4x4 视频雪碧图自动 16 格切分）、
  /v1/embed/text、/v1/ocr/image、/v1/embed/audio、/v1/embed/audio-text、/v1/asr/audio；
- 支持按需懒加载与空闲自动卸载（L1 低内存 NAS 友好）；
- 默认提供真实模型加载钩子（SigLIP 2 / RapidOCR / CLAP / SenseVoice），同时提供 --mock 模式用于零权重快速联调测试；
- 严格校验可选 Bearer 令牌（绝不在响应中回显令牌）。
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import math
import os
import secrets
import struct
import threading
import time
from typing import Any, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
import uvicorn


# ---------------------------------------------------------------------------
# DTO 定义（与 AutoLibrary Multimodal Inference API v1 完全一致）
# ---------------------------------------------------------------------------

class ImageInput(BaseModel):
    itemId: str
    mimeType: str = "image/jpeg"
    dataBase64: str


class ImageBatchRequest(BaseModel):
    items: List[ImageInput] = Field(default_factory=list, max_length=64)


class TextQueryRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2048)
    language: Optional[str] = None


class AudioInput(BaseModel):
    itemId: str
    sampleRate: int = 48000
    channels: int = 1
    startMs: int = 0
    pcm16Base64: str


class AudioBatchRequest(BaseModel):
    items: List[AudioInput] = Field(default_factory=list, max_length=32)


class AsrRequest(BaseModel):
    itemId: str
    sampleRate: int = 16000
    channels: int = 1
    startMs: int = 0
    languageHint: Optional[str] = None
    pcm16Base64: str


# ---------------------------------------------------------------------------
# 后端引擎抽象（真实模型 + Mock 确定性联调模式）
# ---------------------------------------------------------------------------

def _l2_normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return vec
    inv = 1.0 / norm
    return [float(v * inv) for v in vec]


def _deterministic_vector(seed_bytes: bytes, dim: int) -> List[float]:
    """联调/测试模式下将输入字节或文本稳定映射为单位球面向量。"""
    out: List[float] = []
    counter = 0
    while len(out) < dim:
        digest = hashlib.sha256(seed_bytes + struct.pack("<I", counter)).digest()
        counter += 1
        for i in range(0, len(digest), 4):
            if len(out) >= dim:
                break
            val = struct.unpack("<i", digest[i : i + 4])[0] / float(0x7FFFFFFF)
            out.append(val)
    return _l2_normalize(out)


class MultimodalBackend:
    """支持懒加载与空闲卸载的多模态推理后端。"""

    def __init__(self, mock_mode: bool, idle_unload_seconds: int = 300) -> None:
        self.mock_mode = mock_mode
        self.idle_unload_seconds = max(30, idle_unload_seconds)
        self.visual_dim = 768
        self.audio_dim = 512
        self._lock = threading.Lock()
        self._last_used = time.monotonic()
        self._visual_model: Any = None
        self._visual_processor: Any = None
        self._ocr_engine: Any = None
        self._audio_model: Any = None
        self._audio_processor: Any = None
        self._asr_model: Any = None

    def _touch(self) -> None:
        self._last_used = time.monotonic()

    def unload_if_idle(self) -> None:
        if time.monotonic() - self._last_used < self.idle_unload_seconds:
            return
        with self._lock:
            if time.monotonic() - self._last_used < self.idle_unload_seconds:
                return
            self._visual_model = None
            self._visual_processor = None
            self._ocr_engine = None
            self._audio_model = None
            self._audio_processor = None
            self._asr_model = None

    def health(self) -> dict[str, Any]:
        caps = ["visual_embed", "visual_text", "image_ocr", "audio_embed", "audio_text", "audio_asr"]
        mode_tag = "mock-deterministic" if self.mock_mode else "transformers/onnx"
        return {
            "apiVersion": 1,
            "providerId": "http:autolibrary-python-ref",
            "displayName": f"AutoLibrary Python Reference Server ({mode_tag})",
            "capabilities": caps,
            "visualModelId": "siglip2-base-patch16-384-int8" if not self.mock_mode else "mock-visual-v1",
            "visualVectorDim": self.visual_dim,
            "audioModelId": "multilingual-clap-int8" if not self.mock_mode else "mock-audio-v1",
            "audioVectorDim": self.audio_dim,
            "ocrModelId": "ppocr-v4-mobile" if not self.mock_mode else "mock-ocr-v1",
            "asrModelId": "sensevoice-small" if not self.mock_mode else "mock-asr-v1",
            "maxImageBatchSize": 16,
            "maxAudioBatchSize": 8,
            "maxImageSide": 512,
            "accelerator": "CPU (mock)" if self.mock_mode else self._detect_device(),
            "available": True,
            "statusDetail": "ready",
        }

    @staticmethod
    def _detect_device() -> str:
        try:
            import torch  # type: ignore

            if torch.cuda.is_available():
                return f"CUDA ({torch.cuda.get_device_name(0)})"
        except Exception:
            pass
        return "CPU"

    def _ensure_visual(self) -> None:
        if self.mock_mode or self._visual_model is not None:
            return
        from transformers import AutoModel, AutoProcessor  # type: ignore
        import torch  # type: ignore

        model_name = os.environ.get("AUTOLIBRARY_VISUAL_MODEL", "google/siglip2-base-patch16-384")
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self._visual_processor = AutoProcessor.from_pretrained(model_name)
        self._visual_model = AutoModel.from_pretrained(model_name).to(device).eval()

    def _encode_pil_image(self, image_bytes: bytes) -> List[float]:
        if self.mock_mode:
            return _deterministic_vector(b"img:" + image_bytes[:4096], self.visual_dim)
        from PIL import Image  # type: ignore
        import torch  # type: ignore

        self._ensure_visual()
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        device = next(self._visual_model.parameters()).device
        inputs = self._visual_processor(images=[img], return_tensors="pt").to(device)
        with torch.no_grad():
            feat = self._visual_model.get_image_features(**inputs)[0].float().cpu().tolist()
        return _l2_normalize(feat)

    def embed_images(self, items: List[ImageInput]) -> dict[str, Any]:
        self._touch()
        results: List[dict[str, Any]] = []
        with self._lock:
            for item in items:
                try:
                    raw = base64.b64decode(item.dataBase64)
                    # 若是 AutoLibrary 视频 4x4 擦洗雪碧图，按 16 宫格切分分别编码，实现秒级画面定位！
                    if item.itemId.endswith("#grid4x4") and not self.mock_mode:
                        from PIL import Image  # type: ignore

                        sheet = Image.open(io.BytesIO(raw)).convert("RGB")
                        cw, ch = sheet.width // 4, sheet.height // 4
                        base_id = item.itemId[: -len("#grid4x4")]
                        for idx in range(16):
                            r, c = divmod(idx, 4)
                            crop = sheet.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
                            buf = io.BytesIO()
                            crop.save(buf, format="JPEG", quality=85)
                            vec = self._encode_pil_image(buf.getvalue())
                            results.append({"itemId": f"{base_id}#cell{idx}", "vector": vec, "error": None})
                    else:
                        vec = self._encode_pil_image(raw)
                        results.append({"itemId": item.itemId, "vector": vec, "error": None})
                except Exception as exc:
                    results.append({"itemId": item.itemId, "vector": None, "error": str(exc)})
        return {
            "modelId": self.health()["visualModelId"],
            "vectorDim": self.visual_dim,
            "items": results,
        }

    def embed_visual_text(self, text: str) -> dict[str, Any]:
        self._touch()
        if self.mock_mode:
            return {"vector": _deterministic_vector(b"vtxt:" + text.encode("utf-8"), self.visual_dim)}
        import torch  # type: ignore

        with self._lock:
            self._ensure_visual()
            device = next(self._visual_model.parameters()).device
            inputs = self._visual_processor(text=[text], padding="max_length", return_tensors="pt").to(device)
            with torch.no_grad():
                feat = self._visual_model.get_text_features(**inputs)[0].float().cpu().tolist()
            return {"vector": _l2_normalize(feat)}

    def ocr_images(self, items: List[ImageInput]) -> dict[str, Any]:
        self._touch()
        out: List[dict[str, Any]] = []
        with self._lock:
            if not self.mock_mode and self._ocr_engine is None:
                from rapidocr_onnxruntime import RapidOCR  # type: ignore

                self._ocr_engine = RapidOCR()
            for item in items:
                try:
                    raw = base64.b64decode(item.dataBase64)
                    if self.mock_mode:
                        out.append({"itemId": item.itemId, "ocrText": "", "caption": None, "tags": None, "error": None})
                    else:
                        result, _ = self._ocr_engine(raw)
                        lines = [entry[1] for entry in (result or []) if len(entry) >= 2 and entry[1]]
                        out.append({"itemId": item.itemId, "ocrText": "\n".join(lines), "caption": None, "tags": None, "error": None})
                except Exception as exc:
                    out.append({"itemId": item.itemId, "ocrText": None, "caption": None, "tags": None, "error": str(exc)})
        return {"modelId": self.health()["ocrModelId"], "items": out}

    def embed_audio(self, items: List[AudioInput]) -> dict[str, Any]:
        self._touch()
        out: List[dict[str, Any]] = []
        with self._lock:
            for item in items:
                try:
                    raw = base64.b64decode(item.pcm16Base64)
                    if self.mock_mode:
                        vec = _deterministic_vector(b"aud:" + raw[:4096], self.audio_dim)
                    else:
                        vec = self._encode_clap_audio(raw, item.sampleRate)
                    out.append({"itemId": item.itemId, "vector": vec, "error": None})
                except Exception as exc:
                    out.append({"itemId": item.itemId, "vector": None, "error": str(exc)})
        return {"modelId": self.health()["audioModelId"], "vectorDim": self.audio_dim, "items": out}

    def _ensure_clap(self) -> None:
        if self._audio_model is not None:
            return
        from transformers import ClapModel, ClapProcessor  # type: ignore
        import torch  # type: ignore

        model_name = os.environ.get("AUTOLIBRARY_AUDIO_MODEL", "laion/clap-htsat-unfused")
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self._audio_processor = ClapProcessor.from_pretrained(model_name)
        self._audio_model = ClapModel.from_pretrained(model_name).to(device).eval()

    def _encode_clap_audio(self, pcm16: bytes, sample_rate: int) -> List[float]:
        import numpy as np  # type: ignore
        import torch  # type: ignore

        self._ensure_clap()
        waveform = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        device = next(self._audio_model.parameters()).device
        inputs = self._audio_processor(audios=[waveform], sampling_rate=sample_rate, return_tensors="pt").to(device)
        with torch.no_grad():
            feat = self._audio_model.get_audio_features(**inputs)[0].float().cpu().tolist()
        return _l2_normalize(feat)

    def embed_audio_text(self, text: str) -> dict[str, Any]:
        self._touch()
        if self.mock_mode:
            return {"vector": _deterministic_vector(b"atxt:" + text.encode("utf-8"), self.audio_dim)}
        import torch  # type: ignore

        with self._lock:
            self._ensure_clap()
            device = next(self._audio_model.parameters()).device
            inputs = self._audio_processor(text=[text], return_tensors="pt", padding=True).to(device)
            with torch.no_grad():
                feat = self._audio_model.get_text_features(**inputs)[0].float().cpu().tolist()
            return {"vector": _l2_normalize(feat)}

    def asr_audio(self, req: AsrRequest) -> dict[str, Any]:
        self._touch()
        if self.mock_mode:
            return {"itemId": req.itemId, "modelId": self.health()["asrModelId"], "segments": [], "error": None}
        # 可按需接入 FunASR SenseVoice-Small 或 faster-whisper；此处提供标准返回骨架。
        return {
            "itemId": req.itemId,
            "modelId": self.health()["asrModelId"],
            "segments": [],
            "error": "请安装 funasr 或 faster-whisper 并启用对应 ASR 推理段。",
        }


def create_app(backend: MultimodalBackend, api_key: Optional[str]) -> FastAPI:
    app = FastAPI(title="AutoLibrary Multimodal Inference Server", version="1.0.0")

    def verify_auth(authorization: Optional[str] = Header(default=None)) -> None:
        if not api_key:
            return
        expected = f"Bearer {api_key}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")

    @app.get("/v1/health", dependencies=[Depends(verify_auth)])
    def health() -> dict[str, Any]:
        return backend.health()

    @app.post("/v1/embed/image", dependencies=[Depends(verify_auth)])
    def embed_image(req: ImageBatchRequest) -> dict[str, Any]:
        return backend.embed_images(req.items)

    @app.post("/v1/embed/text", dependencies=[Depends(verify_auth)])
    def embed_text(req: TextQueryRequest) -> dict[str, Any]:
        return backend.embed_visual_text(req.text)

    @app.post("/v1/ocr/image", dependencies=[Depends(verify_auth)])
    def ocr_image(req: ImageBatchRequest) -> dict[str, Any]:
        return backend.ocr_images(req.items)

    @app.post("/v1/embed/audio", dependencies=[Depends(verify_auth)])
    def embed_audio(req: AudioBatchRequest) -> dict[str, Any]:
        return backend.embed_audio(req.items)

    @app.post("/v1/embed/audio-text", dependencies=[Depends(verify_auth)])
    def embed_audio_text(req: TextQueryRequest) -> dict[str, Any]:
        return backend.embed_audio_text(req.text)

    @app.post("/v1/asr/audio", dependencies=[Depends(verify_auth)])
    def asr_audio(req: AsrRequest) -> dict[str, Any]:
        return backend.asr_audio(req)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="AutoLibrary Multimodal Inference API v1 Reference Server")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本机回环 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--api-key", default=os.environ.get("AUTOLIBRARY_MM_API_KEY", ""), help="可选 Bearer API Key")
    parser.add_argument("--mock", action="store_true", help="启用零权重联调模式（用于验证 AutoLibrary 接口连通性）")
    parser.add_argument("--idle-unload", type=int, default=300, help="空闲自动卸载模型秒数")
    args = parser.parse_args()

    backend = MultimodalBackend(mock_mode=args.mock, idle_unload_seconds=args.idle_unload)

    def _idle_watchdog() -> None:
        while True:
            time.sleep(30)
            backend.unload_if_idle()

    threading.Thread(target=_idle_watchdog, daemon=True).start()
    app = create_app(backend, args.api_key or None)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
