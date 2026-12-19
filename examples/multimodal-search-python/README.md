# AutoLibrary 多模态推理参考服务（Python FastAPI）

本示例实现完整的 **AutoLibrary Multimodal Inference API v1**，适合希望接入自定义本地模型（SigLIP 2、Qwen2.5-VL、CLAP、PP-OCR、SenseVoice、Whisper 等）或在局域网独立 GPU 主机上为 NAS 提供远程算力的用户。

## 快速启动（本机联调）

```bash
pip install -r requirements.txt
# 零权重快速联调连通性：
python server.py --host 127.0.0.1 --port 8765 --mock

# 或加载真实本地模型（需要安装 torch / transformers / rapidocr-onnxruntime）：
python server.py --host 127.0.0.1 --port 8765 --api-key "your-secret-token"
```

## 在 AutoLibrary 中接入

1. 打开 **AutoLibrary 设置 → 多模态内容检索与独立识别数据**；
2. 在「自定义本地 / 外部 HTTP 推理接口」填写 `http://127.0.0.1:8765`（如在局域网独立 GPU 主机运行，填写其局域网 IP 并开启「允许访问局域网私网 HTTP 推理端点」）；
3. 如设置了 `--api-key`，填入对应 Bearer Key；
4. 点击 **保存配置** 与 **重新扫描识别**，AutoLibrary 服务端将自动完成识别并将全部向量与文本**加密写入 `<library>.ai-index/`**。
