# AutoPlay 外部媒体解码器插件开发指南（API v4 / 独立进程 Worker 协议 v1）

> **适用版本**：AutoPlay / AutoCard / AutoLibrary **1.18.5**（Build `1796` 起全量安全加固，全发行渠道 Desktop / Microsoft Store / Steam 开放）
>
> **配套契约文件**：
> - **C99/C11 协议头文件**：[autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)
> - **JSON Schema 契约**：[package.schema.json](package.schema.json)（`$defs/playerManifest` + `$defs/externalDecoderWorker`）
> - **总览指南**：[API_DEVELOPER_GUIDE.md](API_DEVELOPER_GUIDE.md) · [English Guide](API_DEVELOPER_GUIDE.en.md)

本文档说明第三方或社区开发者如何为 **AutoPlay / AutoCard / AutoLibrary** 编写独立进程外部媒体解码器插件（`.autoplayex`），在**不向宿主进程加载任何第三方 `.NET` 程序集或原生 DLL** 的前提下，以格式中立方式接入自定义视频、音频或电影机 RAW 解码器。

---

## 1. 架构特性与安全不变量

1. **纯独立进程隔离（零宿主代码加载）**：
   - Worker 可使用 C / C++ / Rust / Go / Zig / NativeAOT 等任意语言编译为原生可执行文件，放置在 `workers/<rid>/` 目录下。
   - 清单中 **`assembly` 与 `entryType` 可完全省略**；宿主启用此类插件时不会加载任何托管或原生 DLL 进主进程。
2. **宿主中立路由与防劫持门禁**：
   - 宿主仅依据 `manifest.json` 的 `match` 规则（扩展名、MXF Picture Essence / Container UL、文件前 64 KiB 魔数）进行只读预筛；未命中规则的文件绝不启动 Worker。
   - 默认 `fallbackOnly: true`：**内置原生与 FFmpeg 解码器永远优先**，仅当内置管线未识别有效视频时才尝试外部解码器，彻底杜绝劫持 `.mp4`/`.mkv`/`.mov` 等标准格式。
   - 匹配 `.mxf` 时，**强制**声明 `mxfPictureEssenceUls` 或 `magicBytes` 至少其一。
   - **自定义扩展名自动准入**：插件启用且未熔断时，其声明的自定义扩展名（如 `.sraw`、`.mlv` 等）会被 AutoPlay 文件打开、拖放、常驻实例以及同目录播放队列自动识别为视频；一旦插件禁用、卸载或触发熔断，该扩展名准入与探测/音轨指纹缓存（基于 `RegistryGeneration`）会**即时失效**。
3. **主程序与伴随库（DLL 侧加载）双重完整性校验**：
   - 包检查器在全部平台 RID 上**无条件拒绝** `workers/` 目录内任何外壳或解释器脚本（`.sh`/`.bat`/`.cmd`/`.ps1`/`.vbs`/`.js`/`.py`/`.mjs`/`.cjs`）；Windows 平台（`win-*`）入口必须以 `.exe` 结尾。
   - `workers/<rid>/` 下允许的伴随文件后缀仅限 `.dll`、`.so`、`.dylib`、`.exe`、`.json`、`.txt`，且全部文件均须登记在 `manifest.files` 的 64 位十六进制 SHA-256 中。
   - 宿主在**每次启动 Worker 进程前**都会实时校验：提取根目录与文件本身不是符号链接/重解析点、路径严格收敛于提取目录内、主可执行文件及全部已登记伴随库（`CompanionFileSha256`）的实际磁盘 SHA-256 一致，彻底封堵磁盘侧加载篡改。
4. **进程树强管控、内存硬限与 3 次崩溃熔断**：
   - Windows 上每个 Worker 绑定独立单进程 **Job Object**（`KILL_ON_JOB_CLOSE | PROCESS_MEMORY`）并纳入托管子进程树追踪；POSIX 上回收整个子进程组，确保退出/取消/异常时零进程泄漏。
   - 连续 **3 次**异常崩溃、超时、协议违约或返回损坏 JSON / 非法 UTF-8 时自动触发熔断停用（支持设置页/重装复位）；错误码 `1001`（不支持子格式）、`1002`（GPU 不可用）与 `1003`（缺少用户侧外部依赖）不计入崩溃熔断。
5. **全像素格式直通与宿主 D3D11 GPU 去拜耳**：
   - 支持 `bgra8`、`rgba16`（16-bit UNORM）、`rgba16f`（16-bit 线性 FP16）以及 4 种 16-bit 原始拜耳阵列（`bayer16_rggb` / `bayer16_bggr` / `bayer16_grbg` / `bayer16_gbrg`）。
   - `bayer16_*` 由宿主原生 Windows D3D11 着色器完成 GPU 去拜耳、黑/白电平归一化、白平衡、3×3 色彩矩阵、双线性缩放与 OETF（带与着色器逐项对齐的 CPU 精确回退与 `DXGI_ERROR_DEVICE_REMOVED` 自动纹理回收），插件无需自写 GPU 去马赛克代码。
6. **只读数据安全边界**：
   - 外部解码器仅服务于播放、缩略图、静帧与技术信息展示，绝不写回原文件，也**绝不参与 AutoCard 导卡复制校验或源存储卡删除决策**。

---

## 2. `.autoplayex` 打包规格与清单示例

### 2.1 包体预算与目录白名单

| 项目 | 上限 / 规则 |
| --- | --- |
| 压缩包 / 展开 / 单文件上限 | **64 MiB** / **96 MiB** / **32 MiB** |
| ZIP 总条目 / `manifest.files` 上限 | **144** 条 / **128** 文件 |
| 权限上限 | 最多 6 项（必选 `playback.decoder.external`，可选 `ui.panel`、`storage.plugin`） |
| 允许平台 RID（`workers/<rid>/`） | `win-x64`、`win-arm64`、`linux-x64`、`osx-arm64` |
| 允许附加目录 | `presets/`、`panels/`、`data/`、`locales/`、`docs/`、`assets/`、`native/`、`models/`、`shaders/` |
| 严禁出现 | 加密条目、符号链接、任何脚本后缀（`.sh`/`.bat`/`.cmd`/`.ps1`/`.vbs`/`.js`/`.py`/`.mjs`/`.cjs`）、未登记在 `manifest.files` 的额外文件 |

### 2.2 完整 `manifest.json` 示例

```json
{
  "schemaVersion": 4,
  "apiMajor": 4,
  "id": "com.example.decoder.sample",
  "name": "Sample External Decoder",
  "author": "Example Author",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "requiresComponents": ["autoplay"],
  "permissions": ["playback.decoder.external", "ui.panel"],
  "defaultPreset": "presets/default.json",
  "controlPanel": "panels/decoder-controls.json",
  "toolbarActions": [
    {
      "id": "decoder-panel",
      "slot": "footer.trailing",
      "label": "RAW",
      "tooltip": "外部解码器参数",
      "iconPath": "M4 6H20V18H4Z",
      "compactIconOnly": true,
      "panelId": "sample-decoder-panel",
      "mediaTypes": ["video"]
    }
  ],
  "playerModule": {
    "capability": "external-media-decoder",
    "supportedPlatforms": ["windows", "linux", "macos"],
    "decoderWorker": {
      "protocolVersion": 1,
      "formatId": "sample-raw",
      "formatLabel": "Sample RAW",
      "fallbackOnly": true,
      "executables": {
        "win-x64": "workers/win-x64/sample-worker.exe",
        "linux-x64": "workers/linux-x64/sample-worker"
      },
      "match": {
        "extensions": [".sraw", ".mxf"],
        "mxfPictureEssenceUls": ["060e2b340401010d0401020203010101"],
        "magicBytes": [{ "offset": 0, "hex": "53524157" }]
      },
      "capabilities": {
        "modes": ["probe", "video", "audio", "still"],
        "persistentSession": true,
        "divisors": [1, 2, 4, 8],
        "pixelFormats": ["bgra8", "rgba16", "rgba16f", "bayer16_rggb"],
        "liveClockSkip": true,
        "audioCatalogModes": ["container-demux", "worker"],
        "gpuBackends": ["cpu", "d3d11", "vulkan"],
        "boundSourceIo": false
      },
      "limits": {
        "maxMemoryMiB": 2048,
        "probeTimeoutSeconds": 10,
        "frameTimeoutSeconds": 15
      }
    }
  },
  "files": {
    "presets/default.json": "<64-hex-sha256>",
    "panels/decoder-controls.json": "<64-hex-sha256>",
    "workers/win-x64/sample-worker.exe": "<64-hex-sha256>",
    "workers/win-x64/helper.dll": "<64-hex-sha256>",
    "workers/linux-x64/sample-worker": "<64-hex-sha256>"
  }
}
```

> **提示**：
> - 未申请 `appearance.theme` 时，`presets/default.json` 只需放 `{"name": "Default"}`，**切勿包含 `theme` 字段**。
> - `capabilities.modes` 必须包含 `"probe"` 与 `"video"`；`capabilities.divisors` 必须包含 `1`（仅允许 `1`/`2`/`4`/`8`/`16` 的子集）。
> - `match.extensions` 最多 16 项（`^\.[a-z0-9]{1,11}$`）；`mxfPictureEssenceUls` 最多 32 项（32 位十六进制 UL）；`magicBytes` 最多 16 条（`offset` 在 `0..65535`，`hex` 为 2..128 位偶数十六进制且不越出 64 KiB 前缀窗）。
> - `limits` 合法范围：`maxMemoryMiB` ∈ `[64, 8192]`（默认 `2048`）、`probeTimeoutSeconds` ∈ `[1, 60]`（默认 `10`）、`frameTimeoutSeconds` ∈ `[1, 120]`（默认 `15`）。

### 2.3 声明式解码控制面板（`ui.panel`）

声明 `ui.panel` 权限后，可在 `panels/*.json` 中将 `"binding"` 设为 **`"playback.decoder.external"`**。用户调整滑块/开关/下拉选项时：
- 宿主将参数键值序列化为 UTF-8 JSON（≤ 16 KiB）并持久化；
- 对命令模式 Worker 通过环境变量 `AUTOCARD_DECODER_PARAMS_JSON` 传入；
- 对活跃的常驻 `session` 会话，宿主实时广播 `set_params` 指令热生效（无需重启进程）；
- 底部工具栏按钮自动启用 `VisualMediaOnly` 门控（仅视觉媒体显示）与面板开启高亮态。

---

## 3. 环境变量与进程启动契约

宿主直接以 `UseShellExecute = false`、`CreateNoWindow = true`、工作目录为 `workers/<rid>/` 启动 Worker，并注入以下环境变量（对应 `autocard_extdec_protocol.h` 中的 `AUTOCARD_EXTDEC_ENV_*` 宏）：

| 环境变量 | 说明 |
| --- | --- |
| `AUTOCARD_DECODER_PROTOCOL` | 协议版本号，当前固定为 `"1"` |
| `AUTOCARD_DECODER_OUTPUT_PIPE` | 私有高吞吐二进制输出端点：Windows 为当前用户独占命名管道 `\\.\pipe\autocard-extdec-<uuid>`（`PipeOptions.CurrentUserOnly`，4 MiB 缓冲）；POSIX 为权限 `0600` 的 Unix Domain Socket 路径。仅在 `video`/`audio`/`still`/`session` 模式下提供 |
| `AUTOCARD_DECODER_CACHE_DIR` | 宿主为该插件分配的专属有界缓存目录（已提前创建），请将索引或临时缓存写于此目录，勿写安装目录或素材所在目录 |
| `AUTOCARD_DECODER_PARAMS_JSON` | 可选：当前控制面板生效的参数 JSON 字符串（UTF-8，≤ 16 KiB） |

---

## 4. 标准命令模式（`probe` / `video` / `audio` / `still`）

### 4.1 `probe`：探测剪辑规格（必选）

```text
<worker> probe --input <absolute_path>
```

向 `stdout` 输出单个 UTF-8 JSON 对象（**硬限 ≤ 256 KiB**），退出码 `0` 表示成功：

```json
{
  "protocolVersion": 1,
  "supported": true,
  "format": "SampleRAW",
  "codecProfile": "16-bit Linear",
  "model": "CinemaCam X1",
  "decoderVersion": "1.0.0",
  "width": 4096,
  "height": 2160,
  "pixelAspectRatio": "1:1",
  "frames": 1440,
  "frameRateNum": 24000,
  "frameRateDen": 1001,
  "timecode": "01:00:00:00",
  "resolutions": [
    { "divisor": 1, "width": 4096, "height": 2160 },
    { "divisor": 2, "width": 2048, "height": 1080 },
    { "divisor": 4, "width": 1024, "height": 540 }
  ],
  "color": {
    "primaries": "bt709",
    "transfer": "bt709",
    "range": "full",
    "isCinemaRaw": true,
    "bayerPattern": "rggb",
    "bitDepth": "16bit RAW"
  },
  "audioCatalogMode": "worker",
  "audioTracks": [
    {
      "ordinal": 0,
      "channels": 2,
      "sampleRate": 48000,
      "bitsPerSample": 24,
      "samples": 2882880,
      "startSample": 0,
      "codec": "pcm_s24le",
      "language": "und",
      "title": "Camera PCM"
    }
  ]
}
```

**宿主强制边界校验（超限立即按协议违约拒绝并计入熔断）**：
- `protocolVersion` 必须为 `1`；若 `supported == false` 则直接结束而不记熔断。
- `width` / `height` ∈ `[1, 16384]`，且 `width × height ≤ 128,000,000`（128 MP）。
- `frames` ∈ `[1, 100,000,000]`；计算帧率 `frameRateNum / frameRateDen` 有限且 ∈ `(0, 1000]`；总时长 `frames / fps` 有限且 ∈ `(0, 365 天]`。
- `resolutions` 最多 32 项，`divisor` 仅限 `1`/`2`/`4`/`8`/`16`。
- `audioCatalogMode` 仅限 `"none"`、`"worker"`、`"container-demux"`（设为 `"container-demux"` 时视频走外部解码器、音轨直接复用宿主原生/FFmpeg 容器解复用）。
- `audioTracks` 最多 32 轨；`ordinal` 须从 `0` 连续递增；`channels` ∈ `[1, 16]`；`sampleRate` ∈ `[8000, 384000]`；`bitsPerSample` ∈ `[8, 64]`；`samples` 与 `startSample` ∈ `[0, 384000 × 365 × 86400]`。

### 4.2 `video`：流式视频解码（必选）

```text
<worker> video --input <path> --start-frame <n> --count <n> --divisor <d> --pixfmt <fmt> --color <mode> --backend <auto|d3d11|vulkan|cuda|opencl|metal|cpu> [--live-clock] [--out-width <w> --out-height <h>]
```

- 打开 `AUTOCARD_DECODER_OUTPUT_PIPE`（写模式），顺序写入连续的 **ACDF v1** 帧（见第 6 节），流结束时写入一帧带 `AC_EXTDEC_FLAG_EOS` 的空载荷帧。
- 若命令行包含 `--live-clock`，宿主每约 10 ms 向 Worker `stdin` 写入固定 16 字节的小端 `ac_extdec_clock_packet`（`double media_seconds` + `float playback_rate` + `uint32_t flags`，bit 0 = `AC_EXTDEC_CLOCK_FLAG_PAUSED`）。Worker 可据此主动跳过已落后于主时钟的帧（暂停时不跳帧）。

### 4.3 `audio`：流式 PCM 音频解码（当 `audioCatalogMode == "worker"` 时）

```text
<worker> audio --input <path> --track <ordinal> --start-sample <sample_index> --format <s32le|f32le>
```

- 宿主计算的 `--start-sample` 已自动叠加 `audioTracks[i].startSample + floor(seekSeconds * sampleRate)`。
- Worker 向 `AUTOCARD_DECODER_OUTPUT_PIPE` 连续输出交错小端 PCM（`s32le` 或 `f32le`，声道数与采样率须与 `probe` 声明一致），写完关闭管道并退出码 `0`。
- 若 `probe` 声明了 `samples > 0`，宿主会按 `(remainingSamples + 2 秒容差) × channels × 4` 字节施加硬上限，超额写入将触发 `InvalidDataException` 并中止进程。

### 4.4 `still`：单帧静帧提取（可选）

```text
<worker> still --input <path> --frame <n> --divisor <d> --pixfmt <fmt>
```

向 `AUTOCARD_DECODER_OUTPUT_PIPE` 写入 1 帧 ACDF v1 帧（及可选尾随 EOS）。若插件未在 `modes` 中声明 `"still"`，宿主自动回退调用 `video --count 1`。

---

## 5. 常驻会话模式（`session` NDJSON RPC）

当清单声明 `"persistentSession": true` 时，宿主优先启动单进程常驻会话：

```text
<worker> session
```

- **双通道分离**：`stdin`/`stdout` 仅走逐行 **UTF-8 NDJSON** 控制指令（**严格单行 ≤ 64 KiB**，无 BOM，`\n` 分隔；超限由宿主 `BoundedUtf8LineReader` 在读到换行前即拒绝并终止进程）；所有视频帧统一复用 `AUTOCARD_DECODER_OUTPUT_PIPE` 二进制管道。
- **并发建连兼容**：宿主并发等待 `open` 响应与二进制管道连接，Worker 可先连管道再回 `open`，也可先回 `open` 再连管道；若在连接管道前退出，宿主仍会读取完整 `stderr` 以解析结构化错误码（如 `1002`）。
- **单调 `streamId` 过滤**：每次 `stream_video`、`seek` 或 `still` 必须返回一个**正整数 `streamId`**，并写入随后 ACDF v1 帧头的 `stream_id` 字段。宿主自动丢弃旧 `streamId` 的在途帧与旧 `EOS`（并跳过旧代侧数据 JSON 解析），确保零冷启拖动无花屏、不串帧。
- **同 PID 零冷启热切流**：同一文件切换缩放分档、目标画幅或像素格式时，宿主直接在同一常驻进程上重发 `stream_video`（不重启进程）；仅时间位置变化时发送更轻量的 `seek`；仅 GPU 后端改变时才重开会话。

### 5.1 控制指令与响应格式

每条请求带单调递增整数 `"id"`；每条响应必须原样回传 `"id"` 与布尔 `"ok"`；失败时返回 `{"id":N,"ok":false,"code":1004,"error":"..."}`：

| 指令 | 请求 JSON（宿主 → `stdin`） | 成功响应 JSON（`stdout` → 宿主） |
| --- | --- | --- |
| `open` | `{"id":1,"cmd":"open","input":"<path>","backend":"auto"}` | `{"id":1,"ok":true,"backend":"MyDec-D3D11","clip":{...同 probe JSON...}}` |
| `stream_video` | `{"id":2,"cmd":"stream_video","startFrame":0,"count":120,"divisor":1,"pixfmt":"bayer16_rggb","color":"rec709","liveClock":false,"outWidth":1920,"outHeight":1080}` | `{"id":2,"ok":true,"streamId":1}` |
| `seek` | `{"id":3,"cmd":"seek","startFrame":48,"count":72}` | `{"id":3,"ok":true,"streamId":2}` |
| `set_params` | `{"id":4,"cmd":"set_params","params":{"exposure":0.5,"wb_temp":5600}}` | `{"id":4,"ok":true}` |
| `clock` | `{"id":5,"cmd":"clock","mediaSeconds":2.04,"rate":1.0,"paused":false}` | `{"id":5,"ok":true}` |
| `still` | `{"id":6,"cmd":"still","frame":10,"divisor":2,"pixfmt":"bgra8"}` | `{"id":6,"ok":true,"streamId":3}` |
| `close` | `{"id":7,"cmd":"close"}` | `{"id":7,"ok":true}`（随后尽快退出，宿主最多优雅等待 800 ms 后由 Job Object 强收） |

---

## 6. ACDF v1 二进制帧格式与色彩侧数据

单帧在输出管道中严格按三段顺序连续写入：

1. **56 字节小端帧头 `ac_extdec_frame_header`**（自然对齐，C11 头文件内含 `_Static_assert(sizeof == 56)`）
2. **可选 UTF-8 JSON 侧数据**（长度为 `side_data_bytes`，范围 `0..16384`）
3. **像素载荷**（长度为 `payload_bytes`，必须严格等于 `stride_bytes × height`，上限 1 GiB；`EOS` 帧必须为 `0`）

### 6.1 56 字节帧头字段表

| 偏移 | 大小 | 类型 | 字段 | 约束说明 |
| ---: | ---: | --- | --- | --- |
| `0` | 4 | `uint8_t[4]` | `magic` | 固定 ASCII `'A','C','D','F'` |
| `4` | 2 | `uint16_t` | `version` | 固定 `1` |
| `6` | 2 | `uint16_t` | `flags` | `0`=普通，`1`=`EOS`，`2`=`DISCONTINUITY`，`4`=`COLOR_CHANGED` |
| `8` | 4 | `uint32_t` | `stream_id` | 命令模式固定 `0`；`session` 模式须与指令响应 `streamId` 一致 |
| `12` | 4 | `uint32_t` | `pixel_format` | `1`=`BGRA8`(4B), `2`=`RGBA16_UNORM`(8B), `3`=`RGBA16_FLOAT`(8B), `10`=`BAYER16_RGGB`(2B), `11`=`BGGR`, `12`=`GRBG`, `13`=`GBRG` |
| `16` | 8 | `int64_t` | `frame_index` | 0-based 源帧号 |
| `24` | 8 | `int64_t` | `pts_us` | 显示时间戳（微秒） |
| `32` | 4 | `uint32_t` | `width` | `1..16384`；`BAYER16_*` 必须为偶数；`width × height ≤ 128 MP` |
| `36` | 4 | `uint32_t` | `height` | `1..16384`；`BAYER16_*` 必须为偶数 |
| `40` | 4 | `uint32_t` | `stride_bytes` | 每行跨距，须 `≥ width × bpp`（允许行对齐填充） |
| `44` | 4 | `uint32_t` | `payload_bytes` | 必须等于 `stride_bytes × height`（`EOS` 帧须为 `0`） |
| `48` | 4 | `uint32_t` | `side_data_bytes` | 侧数据 UTF-8 JSON 字节数（`0..16384`） |
| `52` | 4 | `uint32_t` | `reserved` | 保留字段，必须填 `0` |

### 6.2 逐帧色彩侧数据 JSON 与 GPU 去拜耳行为

输出 `BAYER16_*` 时建议在首帧及 `AC_EXTDEC_FLAG_COLOR_CHANGED` 帧附带侧数据 JSON（所有字段可选，缺省使用默认值）：

```json
{
  "blackLevel": 0.04,
  "whiteLevel": 0.94,
  "wbGain": [1.22, 1.0, 1.35],
  "cameraToXyz": [
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041]
  ],
  "gain": 1.12,
  "transfer": "srgb"
}
```

- **Windows D3D11 GPU 去拜耳管线**：自动完成 `blackLevel`/`whiteLevel` 归一化 → 4 种 CFA 双线性插值 → `wbGain` 白平衡 → `cameraToXyz × XYZ→BT.709 × gain` 矩阵 → 可选双线性缩放 → `srgb` 或 `linear` 输出（16-bit 高精度帧自动绑定至 `PreviewHdrFrame`）。当 GPU 不可用或发生 `DXGI_ERROR_DEVICE_REMOVED` 时自动释放缓存纹理并可观测回退到逐项对齐的 CPU 精确去拜耳管线。
- **FP16 异常值安全净化**：`RGBA16_FLOAT` 像素在生成 8-bit 辅助画面时自动将 `NaN`、`-Infinity` 与负值安全钳位至 `0`，将 `+Infinity` 钳位至 `1`，保证零异常与确定性输出。

---

## 7. `stderr` 遥测、错误码与熔断规则

`stderr` 按 UTF-8 行解析（**每行最多保留前 4096 字符，超长尾自动丢弃以防 OOM**）：

| 行格式 | 语义 |
| --- | --- |
| `AC_DECODER_BACKEND=<name>` | 上报实际解码后端（如 `MyDec-D3D11` / `MyDec-CPU`），用于界面诊断栏显示 |
| `AC_INPUT_READ <bytes> <seconds>` | 可选：上报底层文件读取吞吐（`bytes ∈ (0, 64 GiB]`，`seconds ∈ (0, 120]`），供缓冲统计 |
| `AC_DECODER_ERROR code=<int> reason=<utf8>` | 结构化错误上报 |

**标准错误码（`ac_extdec_error_code`）**：

| 错误码 | 宏名 | 宿主自动行为 | 是否计入 3 次熔断 |
| ---: | --- | --- | --- |
| `1001` | `AC_EXTDEC_ERR_UNSUPPORTED_FORMAT` | 正常拒绝不支持的子格式/档位，回退其他候选 | **否** |
| `1002` | `AC_EXTDEC_ERR_GPU_UNAVAILABLE` | 若尚未输出首帧，**自动改用 `--backend cpu` 重试一次** | **否** |
| `1003` | `AC_EXTDEC_ERR_MISSING_EXTERNAL_DEPENDENCY` | 提示缺少用户侧外部依赖（如厂商驱动/运行时） | **否** |
| `1004` | `AC_EXTDEC_ERR_CORRUPT_DATA` | 报告媒体损坏/截断并中止当前流 | **是** |
| `1005` | `AC_EXTDEC_ERR_IO_ERROR` | 报告文件或管道 I/O 错误 | **是** |
| `1006` | `AC_EXTDEC_ERR_OUT_OF_BUDGET` | 报告超出内存或画幅预算 | **是** |

> 其余非零退出码、帧超时、单行超 64 KiB、无效 UTF-8、损坏 JSON 或 ACDF 帧头越界均**计入崩溃熔断**。

---

## 8. 最小可编译参考实现与避坑清单

仓库端到端集成测试 [ExternalMediaDecoderIntegrationTests.cs](../../Windows/tests/AutoCard.MaterialBrowser.Tests/ExternalMediaDecoderIntegrationTests.cs) 内嵌了一份完整的纯 C11 参考 Worker（直接 `#include "autocard_extdec_protocol.h"`，可使用 `zig cc -target x86_64-windows-gnu -std=c11 -O2` 或 MSVC / Clang / GCC 编译），覆盖 `probe`/`video`/`audio`/`still`/`session` 全命令、4 种像素格式、热 Seek 与热调参。

**开发自查清单**：
1. 二进制模式打开输出管道（Windows 用 `CreateFileA(pipe_name, GENERIC_WRITE, ...)`；若走 `stdout` 兜底务必调用 `_setmode(_fileno(stdout), _O_BINARY)` 避免 `\n` 被转成 `\r\n` 破坏 ACDF 帧头）。
2. `session` 模式下每次写出 NDJSON 响应后**立即 `fflush(stdout)`**，避免 C 标准库全缓冲导致宿主等待响应超时。
3. 收到新的 `seek`/`stream_video` 后，允许旧线程有少量在途帧，但务必标记旧 `stream_id` 并在新流起播前发完或及时中断，确保新帧携带新 `stream_id`。
4. 把 Worker 依赖的所有私有动态库都放在同一个 `workers/<rid>/` 目录并全部登记进 `manifest.files`（含准确 SHA-256），不要依赖系统 `PATH`。
5. 若分发闭源或第三方专利编解码器适配插件，请遵守对应格式/SDK 许可，并在 `thirdPartyComponents` / `thirdPartyNoticeFile` 写明来源与许可，以社区独立插件形式发布。
