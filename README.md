# AutoCard / AutoPlay / AutoLibrary 开放接口与插件文档

**语言 / Language：** **简体中文** | [English](README.en.md)

> **主开发指南（推荐从这里开始）**：[简体中文版](API_DEVELOPER_GUIDE.md) · [English Version](API_DEVELOPER_GUIDE.en.md)

这里放的是 AutoCard 套件（宿主版本 **1.18.5**，.NET 10 / Avalonia 12.1.2 / FluentAvalonia 3.1.0）全部对外开放的接口文档、JSON Schema 和可运行样例。不管你是想自己写插件，还是准备把文档交给 AI 助手帮你生成代码，都可以从这里直接挑对应的材料。

## 文档导航

| 文件 | 里面有什么 |
| --- | --- |
| [API_DEVELOPER_GUIDE.md](API_DEVELOPER_GUIDE.md) | **完整一站式开放指南（简体中文）**：覆盖 v1～v4 插件包（全部 26 项权限、7 项 v4 能力含独立进程外部媒体解码器）、27 条回环 HTTP/SSE 路径 / 29 项操作（`apiMinor=4`，含开放音频歌词页与预留鼠标指针接口）、多模态推理 HTTP API、AutoCard 工具箱 API v2.0、免代码定制、以及用 AI 协助开发插件的提示词与避坑清单 |
| [API_DEVELOPER_GUIDE.en.md](API_DEVELOPER_GUIDE.en.md) | **Complete Open API & Plugin Development Guide (English)** |
| [LYRIC_API.md](LYRIC_API.md) | 实时歌词与逐字进度回环接口详解（适合做桌面歌词、状态栏歌词） |
| [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) | **开放音频歌词页接口（`playback.audio_page`）**：主播放器与副屏克隆（DisplayClone）同步对齐、SSE 实时流、二进制封面/波形、受限 `--ap-*` Web 风格变量（零嵌入式 WebView） |
| [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) | **自定义鼠标指针预留接口（`appearance.cursor`）**：接口契约、17 槽位与 5 作用域校验、`cursors/*.cur|ani` 打包规范与 `cursor_api_reserved` 预留状态说明 |
| [SCRIPT_API_V2.md](SCRIPT_API_V2.md) | JavaScript 在线元数据与歌词源（API v2 / Jint 沙箱）详解 |
| [provider-mapping.md](provider-mapping.md) | 常见影视/动漫/音乐站点到 58 个编辑性元数据字段的映射参考 |
| [MULTIMODAL_INFERENCE_API_V1.md](MULTIMODAL_INFERENCE_API_V1.md) | AutoLibrary 多模态推理 HTTP API v1（接入自定义 Python / ONNX / GPU 推理服务） |
| [TOOLBOX_EXTENSION_SPEC.md](TOOLBOX_EXTENSION_SPEC.md) | AutoCard 工具箱第三方扩展开发规范（Toolbox API v2.0） |
| [SQUEEZELITE_PLUGIN.md](../development/SQUEEZELITE_PLUGIN.md) | AutoLibrary 服务端播放终端插件参考实现（API v3 / SlimProto） |
| [FRAME_INTERPOLATION_PLUGIN_API.md](../development/FRAME_INTERPOLATION_PLUGIN_API.md) | AutoPlay 视频插帧插件与 Native C ABI v1 详解（API v4） |
| [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) | AutoPlay 外部媒体解码器独立进程 Worker 协议 v1 详解（API v4 `external-media-decoder` 子能力） |

## 契约文件、C 头文件与可运行样例

- **机器可读契约**：[openapi.json](openapi.json) · [package.schema.json](package.schema.json) · [metadata.schema.json](metadata.schema.json) · [toolbox-manifest.schema.json](toolbox-manifest.schema.json) · [plugin-catalog.schema.json](plugin-catalog.schema.json)
- **原生模块 C99 头文件**：[autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h)（视频插帧） · [autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h)（视频画面增强） · [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)（外部媒体解码器独立进程协议）
- **示例代码**：[examples/README.md](examples/README.md)（包含声明式主题包 `soft-player`、回环读取脚本 `read-current.py`、打包脚本 `build-example.py`、AutoCard 工具箱样例 `toolbox-sample`、Python 多模态服务参考 `multimodal-search-python`）

## 用户速查：怎么安装、更新与安全启动

1. **安装 `.autoplayex` 插件**：在 AutoPlay 或 AutoLibrary 打开「设置 → 插件 → 载入插件」，选单个 `.autoplayex` 文件；核对权限并同意后即可启用。非官方签名的社区插件会多弹一次安全确认框，确认来源可信后再装。
2. **安装 AutoCard 工具箱扩展**：把工具目录（含 `toolbox-manifest.json`）或单 DLL 放到 `<AutoCard安装目录>/tools/toolbox/`，重启 AutoCard 后在工具箱页面出现。
3. **升级与回退**：`.autoplayex` 升级需要相同 `id` 和更高的三段版本号，不允许同版本覆盖或降级；升级失败会自动保留上一个可用版本和你的设置。
4. **装了异常插件打不开怎么办**：同一个扩展连续 3 次在启动时失败会自动触发安全跳过；也可以用命令行 `AutoPlay.exe --no-extensions`（文件路径放在 `--` 后面）干净启动。开启音视频处理插件后如遇意外闪退，重启时宿主会自动把对应面板总开关拨回关闭，同时保留你的参数与预设。
