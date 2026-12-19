# AutoLibrary Multimodal Inference API v1 开放接口说明

如果你不想写 C# 服务端插件，想直接用 Python（FastAPI / PyTorch / ONNX Runtime）、Ollama 适配层或局域网里的独立 GPU 主机给 AutoLibrary 提供搜图、搜音频、OCR 和语音转写能力，实现这 7 个 HTTP/JSON 端点就行。

AutoLibrary 服务端会把算出的向量和识别文字统一**加密写入独立目录 `<library>.ai-index/`**，自动接入 6 路 RRF 融合搜索。

---

## 1. 网络、安全与超时

- **允许的地址**：默认放行本机回环（`http://127.0.0.1:*`、`http://[::1]:*`、`http://localhost:*`）和公网 `https://`。
- **局域网明文 HTTP**：如果要连局域网内另一台 GPU 机器（例如 `http://192.168.1.50:8765`），需要管理员在服务端配置中开启 `AllowLanInferenceEndpoint = true`。**注意**：当前 1.18.5 校验要求局域网明文 `http://` 使用**私网字面量 IP**（如 `192.168.x.x` / `10.x.x.x`），不接受 `http://gpu.local:8765` 这类局域网主机名；用 `https://` 则没有这个限制。
- **反 SSRF 与令牌防泄漏**：客户端禁用系统代理、禁用 3xx 重定向、响应体上限 **8 MiB**；始终拦截 `169.254.0.0/16` 与 `fe80::/10` 链路本地地址，并防止公网域名 DNS 重绑定到回环。配置了 ≥ 8 字符的 Bearer API Key 时，响应正文里绝不能把密钥原样回显出来，否则会被直接丢弃。
- **隐私边界**：AutoLibrary **不会**把素材在本机的路径或数据库资产 ID 发给推理服务，只发临时匿名 ID 和受控的图片或单声道 PCM 片段。
- **超时**：`/v1/health` 固定 5 秒；文本检索向量接口默认 4 秒（可配 `300..10000` ms，实际建议压在 1.5 秒以内）；批量图片/音频/OCR/ASR 默认 30 秒（可配 `5..120` s）。
- **如何接入**：当前桌面界面简化了外接推理地址的表单入口，外部端点地址、API Key 和局域网开关目前通过服务端配置或管理员 RPC（`multimodal-settings-save`）设置；如果同时装了 v3 本地多模态插件，默认优先用插件，设 `PreferExternalOverPlugin = true` 可切到外部 HTTP 服务。

---

## 2. 7 条端点详解（与当前 1.18.5 客户端实际字段对齐）

所有 `POST` 请求都使用 JSON（`Content-Type: application/json`），如配置了密钥会携带 `Authorization: Bearer <token>`。

> **重要兼容性提示**：
> 仓库里的早期 Python 参考服务 [examples/multimodal-search-python/server.py](examples/multimodal-search-python/server.py) 使用的是 `itemId`/`mimeType`、`items[]`、`visual_text`/`audio_text` 等字段名，而当前 1.18.5 服务端实际运行的 [HttpMultimodalInferenceClient.cs](../../Shared/src/library/AutoCard.Library.Server/HttpMultimodalInferenceClient.cs) 发送和解析的是下面列出的线上传输字段（`id`/`mime`、`embeddings[]`/`results[]`、`text_embed`/`audio_text_embed`）。
>
> **下面直接按当前 1.18.5 实测可通的字段写明**。如果你自己实现服务并希望未来也兼容统一版，请求里兼容 `id`/`itemId` 与 `mime`/`mimeType`，`capabilities` 里同时把两组名称都带上即可。

### 2.1 `GET /v1/health`

返回提供方信息、能力集合、模型标识与向量维度。AutoLibrary 通过比对 `visualModelId` / `audioModelId` 自动发现模型切换并重建对应维度的索引。

```json
{
  "apiVersion": 1,
  "provider": "Local Python Multimodal Server",
  "capabilities": [
    "visual_embed",
    "text_embed",
    "image_ocr",
    "audio_embed",
    "audio_text_embed",
    "audio_asr"
  ],
  "visualModelId": "siglip2-base-patch16-384-int8",
  "visualVectorDim": 768,
  "audioModelId": "multilingual-clap-int8",
  "audioVectorDim": 512,
  "ocrModelId": "ppocr-v4-mobile",
  "asrModelId": "sensevoice-small",
  "maxImageBatchSize": 16,
  "maxAudioBatchSize": 8,
  "maxImageSide": 512,
  "accelerator": "CUDA / DirectML / CPU"
}
```

- `capabilities` 当前服务端识别的字符串（大小写不敏感）：
  - 图向量：`"visual_embed"` 或 `"image_embed"`
  - 搜图文本向量：`"text_embed"` 或 `"visual_text_embed"`
  - 图片 OCR：`"image_ocr"` 或 `"ocr"`
  - 音频向量：`"audio_embed"`
  - 搜音频文本向量：`"audio_text_embed"`
  - 语音转写：`"audio_asr"` 或 `"asr"`
- 约束：`apiVersion` 必须为 `1`；向量维度为 `0`（未使用）或 `64..4096`；`maxImageBatchSize` `1..64`（也兼容 `maxBatchSize`）；`maxAudioBatchSize` `1..32`；`maxImageSide` `64..4096`。

### 2.2 `POST /v1/embed/image`

批量编码照片或视频关键帧。服务端图片会按 `image/png`、`image/jpeg`（或无 `libwebp` 时的 `image/webp`）发送，普通批量上限 16，包含雪碧图时自动收紧到 4。

- 当 `id` 以 `#grid4x4` 结尾（如 `0#grid4x4`）时，图片是服务端生成的 **4×4 视频预览雪碧图（16 帧宫格）**；你的服务可以按 4×4 切开返回 16 条向量（`id` 为 `<base>#cell0` .. `<base>#cell15` 或 `<base>:0` .. `<base>:15`），也可以整图返回 1 条向量（原 `id`）。

请求：
```json
{
  "items": [
    { "id": "p:0", "mime": "image/png", "dataBase64": "..." }
  ]
}
```

响应：
```json
{
  "modelId": "siglip2-base-patch16-384-int8",
  "vectorDim": 768,
  "embeddings": [
    { "id": "p:0", "vector": [0.012, -0.044], "error": null }
  ]
}
```

### 2.3 `POST /v1/embed/text`

把用户的自然语言搜索词编码为与 `/v1/embed/image` 同空间的查询向量（`64..4096` 维有限浮点数组；超时后服务端静默降级到普通搜索，不卡界面）。

请求：`{ "text": "日落海边奔跑的金毛犬", "language": "zh-CN" }`  
响应：`{ "vector": [0.015, -0.039] }`

### 2.4 `POST /v1/ocr/image`

批量识别照片、视频关键帧或图形字幕（PGS/VobSub）里的文字，单批最多 8 张。

请求：
```json
{
  "items": [
    { "id": "p:0", "mime": "image/png", "dataBase64": "..." }
  ]
}
```

响应（客户端也兼容用 `text` 字段替代 `ocrText`）：
```json
{
  "modelId": "ppocr-v4-mobile",
  "results": [
    { "id": "p:0", "ocrText": "东京塔展望台 2026", "caption": null, "tags": null, "error": null }
  ]
}
```

### 2.5 `POST /v1/embed/audio` 与 `POST /v1/embed/audio-text`

编码音频片段（单声道 16-bit LE PCM，默认 48 kHz，每曲最多抽 3 段 × 10 秒）以及对应的声学搜索描述（曲风、乐器、情绪、环境音效等）。

`/v1/embed/audio` 请求：
```json
{
  "items": [
    { "id": "a:0", "sampleRate": 48000, "channels": 1, "pcm16Base64": "..." }
  ]
}
```

`/v1/embed/audio` 响应：
```json
{
  "modelId": "multilingual-clap-int8",
  "vectorDim": 512,
  "embeddings": [
    { "id": "a:0", "vector": [0.021, -0.018], "error": null }
  ]
}
```

`/v1/embed/audio-text` 请求：`{ "text": "深夜雨声与轻柔钢琴独奏", "language": "zh-CN" }`  
`/v1/embed/audio-text` 响应：`{ "vector": [0.019, -0.022] }`

### 2.6 `POST /v1/asr/audio`

对没有歌词或没有字幕的音轨片段做带时间戳的语音识别（单声道 16-bit LE PCM，16 kHz，每项最多抽 4 段 × 15 秒，逐段发送）。

请求：
```json
{
  "id": "asr:0",
  "sampleRate": 16000,
  "channels": 1,
  "languageHint": "auto",
  "pcm16Base64": "..."
}
```

响应（`startMs`/`endMs` 为相对该片段起点的毫秒偏移，服务端会自动加上该片段在原文件中的起始偏移）：
```json
{
  "modelId": "sensevoice-small",
  "error": null,
  "segments": [
    { "startMs": 1200, "endMs": 4800, "text": "夜空中最亮的星 能否听清", "acousticTags": "singing,guitar" }
  ]
}
```
