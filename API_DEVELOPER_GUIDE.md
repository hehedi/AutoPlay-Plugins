# AutoCard / AutoPlay / AutoLibrary 开放 API 与插件开发指南

**语言 / Language：** **简体中文** | [English](API_DEVELOPER_GUIDE.en.md)

> 适用版本：**1.18.5**（.NET 10.0 / SDK `10.0.400` · Avalonia `12.1.2` · FluentAvalonia `3.1.0` · Jint `4.17.0`）
>
> 配套契约与示例：[OpenAPI (v1.4.0)](openapi.json) · [插件包 Schema](package.schema.json) · [元数据字段 Schema](metadata.schema.json) · [开放音频歌词页 API](AUDIO_LYRICS_PAGE_API.md) · [自定义鼠标指针预留 API](CUSTOM_CURSOR_API.md) · [外部媒体解码器 API (v4)](EXTERNAL_DECODER_PLUGIN_API.md) · [工具箱清单 Schema](toolbox-manifest.schema.json) · [可运行示例](examples/README.md)

这份指南整理了 AutoCard、AutoPlay 和 AutoLibrary 目前对外开放的全部接口和插件开发方式。不管你是想自己动手改个界面、接一个在线刮削源、写个音频/视频处理模块、给 AutoCard 工具箱添个小工具，还是打算把文档直接丢给 AI 让它帮你出代码，从这里就能找到对应的入口和完整细节。

所有接口以软件运行时的实际校验为准；文档里如果提到某项能力还在演进或与旧示例有字段出入，都会直接写明，避免你照着抄却踩坑。

---

## 一、先选路：你想做什么，就用哪一套

三款软件分工比较明确：**AutoPlay** 和 **AutoLibrary** 共用 `.autoplayex` 插件体系（分 API v1～v4），**AutoCard** 有自己的**工具箱插件体系（Toolbox API v2.0）**，同时会自动同步你在 AutoPlay/AutoLibrary 里启用的外观主题。

按你的目标对号入座就行：

| 你想做什么 | 适用软件 | 选哪一套 | 需要写什么 |
| --- | --- | --- | --- |
| 换配色、背景、圆角、控件样式、85 个界面图标、布局或歌词样式 | AutoPlay / AutoLibrary（主题部分自动同步到 AutoCard） | **API v1（声明式）** | 纯 JSON + PNG/JPEG 图片，不用写代码 |
| 给播放器加一个原生 Fluent 风格浮动参数面板和底部工具栏按钮 | AutoPlay / AutoLibrary | **API v1 / v4 + `ui.panel`** | 一份 `panels/*.json` 声明文件 |
| 写桌面歌词、Web 风格外部音频歌词页（与主/副屏同步）、外设屏幕条灯、播放控制器、弹幕层、音频 DSP 调音或资产库资料补全工具 | AutoPlay / AutoLibrary | **API v1（本机回环 HTTP / SSE）** | 任意语言（Python / Node / Go / C# 等）调 `127.0.0.1` 接口（宿主不内置 WebView），详见 [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) |
| 预留自定义鼠标指针主题/提供方契约（仅声明与元数据登记，暂不改运行时光标） | AutoPlay / AutoLibrary | **API v1 / v2 / v4（`appearance.cursor`）** | `cursors/*.json|cur|ani` 或 `ICustomCursorProvider`，详见 [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) |
| 给资产库加自定义分类/远端片单（如漫画、Emby、在线歌单）和缩略图角标 | AutoLibrary | **API v1（`library.sections`）** | `manifest.json` 声明 + 可选 HTTP 推送条目 |
| 接入新的在线音乐、影视、歌词或封面资料站 | AutoPlay / AutoLibrary | **API v2（受限 JavaScript）** | UTF-8 JS 脚本，跑在内置 Jint 沙箱里 |
| 给 AutoLibrary 服务端加新的网络播放终端协议（如 SlimProto / Squeezelite） | AutoLibrary 服务端 | **API v3（服务端插件）** | C# `.dll`，实现 `ILibraryServerPlugin` |
| 给 AutoLibrary 服务端加内置本地多模态搜图/搜音频/OCR/ASR 引擎 | AutoLibrary 服务端 | **API v3（服务端多模态插件）** | C# `.dll` + 可选原生推理库与模型权重 |
| 用 Python / ONNX / 独立 GPU 主机给 AutoLibrary 提供多模态搜索 | AutoLibrary 服务端 | **多模态推理 HTTP API v1** | 写一个实现 7 个 HTTP 端点的服务，不用打包 `.autoplayex` |
| 接入空间对象音频输出、氛围灯硬件、视频实时插帧或视频实时画面增强 | AutoPlay | **API v4（播放器托管/原生模块）** | C# `.dll`，可选配 C/C++/Rust 原生库（支持 C ABI v1） |
| 接入自定义视频、音频或电影机 RAW 外部解码器（任意语言独立进程，不向宿主加载 DLL） | AutoPlay / AutoCard / AutoLibrary | **API v4（独立进程外部解码器 `external-media-decoder`）** | C/C++/Rust/Go/Zig/NativeAOT 原生可执行文件（放 `workers/<rid>/`，支持 C99 协议头 `autocard_extdec_protocol.h` 与宿主 D3D11 GPU 去拜耳），详见 [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) |
| 给 AutoCard「工具箱」加一个独立功能页（如媒体体检、批量处理、导出辅助） | AutoCard | **Toolbox API v2.0** | C# `.dll` + `toolbox-manifest.json`，复用 Avalonia 界面 |
| 只想加几个调色 LUT、翻译一门界面语言、换字体或换自定义 FFmpeg | 全部 | **免代码目录定制** | 往对应目录放文件或改设置，见[第九节](#九autocard-工具箱扩展与免代码定制) |

---

## 二、安装、信任与几条不会松动的边界

### 2.1 用户怎么装插件、更新和排障

- **安装与授权**：在 AutoPlay 或 AutoLibrary 的「设置 → 插件 → 载入插件」选择 `.autoplayex` 文件。软件先在内存里把 ZIP 结构、文件 SHA-256、最低宿主版本和组件依赖检查一遍，再把插件要申请的权限列给用户，勾选同意后才会安装启用。把 `.autoplayex` 放进安装目录的 `Plugin/` 文件夹里也会被扫描到，但仍需用户手动启用（只有带官方随包摘要侧车 `.bundled.sha256` 的随包插件才会走自动更新）。
- **版本升级**：用同一个 `id` 和更高的三段版本号重新载入即可升级，不支持降级，也不允许同版本号换内容覆盖。升级时先写到独立暂存目录，准备好了再原子切换；如果失败会保留旧版本和用户设置。
- **重要任务期保护**：正在录像或照片编辑等关键操作时，界面主题/布局替换会先暂存，等安全时机再切换（HTTP 接口返回 `202 pending_safe_point`）；但撤销权限会立刻生效，不会等界面切换。
- **防崩溃兜底**：
  - 同一个插件连续 **3 次** 在启动加载阶段失败或闪退，下次打开会直接跳过它并提示用户禁用或本次跳过；也可以用命令行 `AutoPlay.exe --no-extensions` 干净启动（传文件名时放在 `--` 后面）。
  - 如果开启音频/视频处理插件后软件异常退出（闪退、卡死或强杀），重启时运行健康守卫会自动把对应插件面板的**总开关拨回关闭**，但保留你的滑块参数和自定义预设，不至于进死循环。运行中遇到连续 **3 次** 不可恢复异常同样会自动关掉总开关。

### 2.2 官方签名与社区插件

软件支持在 `.autoplayex` 根目录附带可选的 `signature.json`（ECDSA P-256 + SHA-256，IEEE P1363 64 字节签名，签名对象为 `"AutoCard.Extension.OfficialSignature.v1\n"` 拼接 `manifest.json` 原始字节），并用编译期写死的官方公钥验签：

- **官方签名包**：安装页显示已验证标识，按正常流程确认权限即可安装。
- **社区插件（不带 `signature.json`，或用第三方自定义密钥签名）**：完全可以正常安装和使用，只是会在权限确认后**多弹一次安全提示框**，提醒用户只安装自己信任的来源。
- 如果 `signature.json` 格式损坏、和 `manifest.json` 摘要对不上，或伪造官方 `keyId`，安装包会被直接拒绝。

### 2.3 四档隔离等级

写插件前最好先知道自己的代码跑在哪里：

1. **API v1（纯 JSON + 回环 HTTP）**：宿主进程里不跑任何第三方代码，所有颜色、SVG 路径、图片头、数值范围都会先校验，隔离最彻底。
2. **API v2（Jint JS 沙箱）**：没有 `eval` / `Function`、没有反射、不能碰本地文件系统，只能访问 `manifest.json` 里登记过的公开 HTTPS 域名，并有内存、语句数和超时兜底。
3. **API v4 外部媒体解码器（独立子进程 Worker）**：不向宿主进程加载任何 `.NET` 程序集或原生 DLL；Worker 在独立子进程运行（Windows 绑定单进程 Job Object + 内存硬限，POSIX 回收进程组），每次启动前实时复核主程序与全部伴随库 SHA-256 及非重解析点，通过私有命名管道 / Unix Socket 传输帧数据，连续 3 次异常自动熔断停用。
4. **API v3 / 其余 API v4 / AutoCard 工具箱（进程内 `.dll` 与原生库）**：虽然放在独立的 `AssemblyLoadContext` 里加载，且有 SHA-256 和路径防穿越检查，但本质上仍是跑在宿主进程里的托管/原生代码，具备和主程序一样的系统权限。发给别人用时请务必把源码、依赖和许可说明写清楚。

### 2.4 明确不开放的边界

下面这些东西，不管申请什么权限都不会通过开放接口暴露：

- 素材的本机绝对路径、UNC 共享路径、磁盘目录枚举、SQLite 数据库路径或任意 SQL 查询；
- 全库一键枚举接口、直接改写原始音视频文件的接口、完整播放历史；
- 宿主凭据、设备私钥、其他插件的令牌或私有数据目录；
- Avalonia 内部控件树（AutoCard 工具箱标准 `Control` 除外）、内部 ViewModel、DI 容器、任意 FFmpeg 命令行透传、未声明的 GPU 裸指针或厂商 SDK 句柄；
- **不内置嵌入式 WebView / 浏览器 / HTML/CSS/JS 运行时**：外部 Web 风格音频歌词页请使用回环 HTTP + SSE 接口在外部渲染，原生页仅接受受限 `--ap-*` 变量令牌；
- **操作系统全局鼠标指针与播放自动隐藏光标保护**：自定义鼠标指针接口当前仅作预留（`cursor_api_reserved`），严禁 `hidden` 槽位与全局系统光标覆盖；
- **源相机存储卡原件保护**：任何插件、脚本或工具箱工具都不能删除、移动、重命名或修改源相机存储卡里的原始文件。删源只归 AutoCard 导卡核心在满足六项校验并经用户确认后执行。

---

## 三、`.autoplayex` 插件包通用格式（API v1～v4）

`.autoplayex` 本质上就是一个标准 ZIP 文件（早期 `.apx` 改后缀为 `.autoplayex` 也能加载），根目录必须有 `manifest.json`。

### 3.1 JSON 写法与 ZIP 安全规则

写 `.autoplayex` 时最容易被拦下的地方不是业务逻辑，而是格式细节——解析器开了严格模式：

- 全部字段名用 **camelCase**、区分大小写；
- **不允许**未知字段、重复键、JSON 注释和尾随逗号，嵌套深度上限 32；
- 路径一律用正斜线 `/`（NFC 编码），不能以 `/` 开头，不能含 `\`、`:`、`..`、控制字符或 Windows 保留设备名（`CON`/`NUL`/`COM1` 等），也不能出现只有大小写不同的两个路径；
- 不能包含加密条目、符号链接/重解析点或压缩比超过 100 倍（针对 > 1 MiB 文件）的条目；
- 除了 `manifest.json` 和可选的 `signature.json` 之外，**包里的每一个文件都必须在 `manifest.files` 中登记 64 位十六进制 SHA-256**（大小写十六进制都接受），哪怕它暂时没被引用；多出一个未登记文件整包都会被拒。

### 3.2 四套版本与体积上限

| 版本 | `schemaVersion` / `apiMajor` | 必选块 | 权限上限 | 压缩包 / 展开 / 单文件上限 | ZIP 条目 / `files` 上限 | 允许额外目录 |
| --- | --- | --- | --- | --- | --- | --- |
| **v1** | `1` / `1` | 无 | 6 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | `presets/`、`themes/`、`layouts/`、`audio-pages/`（需 `playback.audio_page`/`appearance.lyrics`）、`cursors/`（需 `appearance.cursor`）、`assets/`、`panels/`、`locales/`、`docs/` |
| **v2** | `2` / `2` | `script` | 9 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | 同上 + `scripts/*.js`（≤512 KiB）、`data/*.json`（≤512 KiB） |
| **v3（终端）** | `3` / `3` | `serverModule` | 6 | 16 MiB / 32 MiB / 8 MiB | 80（服务端）/ 128 | `modules/*.dll`、`presets/`、`data/`、`docs/*.md`、`assets/` |
| **v3（多模态）** | `3` / `3` | `serverModule` + `library.multimodal_search` | 6 | **2 GiB / 4 GiB / 1.5 GiB** | 160 / 128 | 同上 + `native/`、`models/`（支持流式校验与上传） |
| **v4（常规）** | `4` / `4` | `playerModule`（`object-audio-sink` / `ambient-lighting-sink` / `audio-lyrics-page` / `custom-cursor-provider`） | 6 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | `modules/*.dll`、`data/`、`presets/`、`audio-pages/`、`cursors/`、`panels/`、`locales/`、`docs/`、`assets/` |
| **v4（视频原生）** | `4` / `4` | `playerModule`（`video-frame-interpolator` / `video-frame-enhancer`） | 6 | **64 MiB / 96 MiB / 32 MiB** | 144 / 128 | 同上 + `native/`（≤32 MiB）、`models/`（≤32 MiB）、`shaders/`（≤1 MiB） |
| **v4（外部解码器）** | `4` / `4` | `playerModule`（`external-media-decoder` + `decoderWorker`，可省 `assembly`/`entryType`） | 6 | **64 MiB / 96 MiB / 32 MiB** | 144 / 128 | `workers/<rid>/*`（≤32 MiB，严禁脚本，Windows 入口须 `.exe`）、`presets/`、`panels/`、`data/`、`locales/`、`docs/`、`assets/`、`native/`、`models/`、`shaders/` |

> 补充限制：包内静态图片（`assets/*.png|*.jpg|*.jpeg`）最多 **96 张**、压缩总体积 ≤ 8 MiB、单图边长 ≤ 4096 且像素 ≤ 4,194,304、全部图片总像素 ≤ 8,388,608；不接受 SVG 文件、APNG 或动态图。`manifest.json` 常规上限 64 KiB（服务端流式包上限 256 KiB）；`panels/*.json` 上限 256 KiB；`docs/*.txt|*.md` 上限 256 KiB；`locales/*.json` 上限 1 MiB。客户端最多同时安装 **64** 个扩展、同时启用 **16** 个。

### 3.3 `manifest.json` 完整字段速查

```json
{
  "schemaVersion": 1,
  "apiMajor": 1,
  "id": "org.example.my-plugin",
  "name": "我的插件",
  "author": "Your Name",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "requiresComponents": ["autoplay"],
  "permissions": ["appearance.theme"],
  "iconGlyph": "\uE74C",
  "defaultPreset": "presets/default.json",
  "thirdPartyNoticeFile": "docs/THIRD-PARTY-NOTICES.txt",
  "thirdPartyComponents": [
    {
      "name": "ExampleLib",
      "version": "1.2.0",
      "license": "MIT",
      "copyright": "Copyright (c) 2026 Example",
      "purpose": "用于说明本插件用到的第三方组件",
      "website": "https://example.org",
      "licenseUrl": "https://opensource.org/licenses/MIT",
      "noticeFile": "docs/ExampleLib-LICENSE.txt"
    }
  ],
  "files": {
    "presets/default.json": "由打包脚本填入64位十六进制SHA-256",
    "docs/THIRD-PARTY-NOTICES.txt": "由打包脚本填入64位十六进制SHA-256"
  }
}
```

字段说明：

- **`id`**（必填）：反向域名格式 `^[a-z0-9]+(?:[.-][a-z0-9]+)+$`，最长 80 字符。
- **`name` / `author`**（必填）：1～120 字符，仅作展示，不作为安全身份。
- **`version` / `minimumHostVersion`**：三段数字 `Major.Minor.Patch`（每段 `0..9999`）；`minimumHostVersion` 默认 `"1.18.5"`。
- **`requiresComponents`**：1～2 项，取值 `"autoplay"`、`"autolibrary"`。凡是用到 `metadata.propose`、`library.sections` 或 v3 服务端模块，必须包含 `"autolibrary"`；v4 必须包含 `"autoplay"`。
- **`iconGlyph` / `iconAsset`**（可选）：插件列表卡片图标。`iconGlyph` 是单个 PUA 码位（`\uE000`～`\uF8FF`）；`iconAsset` 是 `assets/*.png|jpg|jpeg`。
- **`defaultPreset`**（必填）：`presets/*.json` 路径（所有 v1～v4 包目前都需要提供一个合法的默认预设文件，非外观插件放一个最小 `{"name": "Default"}` 即可）。
- **`controlPanel` / `toolbarActions`**（可选，需 `ui.panel`）：声明式控制面板和底部工具栏按钮。
- **`librarySections` / `thumbnailBadges`**（可选，需 `library.sections` + `autolibrary`）：资产库自定义分区与缩略图角标。
- **`script` / `serverModule` / `playerModule`**：分别对应 v2 / v3 / v4，三者互斥。
- **`thirdPartyComponents` / `thirdPartyNoticeFile`**（可选，v1～v4 通用）：最多 32 个组件条目；指向的 `docs/*.txt` 或 `docs/*.md` 会和组件表一起在软件的「插件关于」弹窗里展示。*(注意：在 v3 服务端校验中，目前服务端白名单只放行 `docs/*.md`、不放行 `docs/*.txt` 和 `locales/*.json`，写 v3 插件时许可文档请用 `.md` 后缀。)*

### 3.4 全部 26 个权限一览

| 权限 | 可用版本 | 解锁的能力 |
| --- | --- | --- |
| `session.read` | v1, v2 | `GET /v1/session`（不含文件路径）；是 `metadata.propose` 和 `/v1/playback/lyrics*` 的前置权限 |
| `playback.control` | v1 | `POST /v1/commands`（播放、暂停、定位、音量、上下曲，以及音频歌词开关 `toggle-lyrics`/`show-lyrics`/`hide-lyrics`） |
| `playback.subtitles.read` | v1 | `GET /v1/playback/subtitles`；配合 `session.read` 解锁实时歌词与只读音频歌词页端点 |
| `playback.audio.read` | v1 | `GET /v1/playback/audio`（有界 PCM）和只读 `GET /v1/playback/audio/dsp` |
| `playback.audio.dsp` | v1 | 读写 `/v1/playback/audio/dsp`，以及绑定音频 DSP 控制面板 |
| `playback.audio_page` | v1, v4 | 开放音频歌词页全套回环 HTTP/SSE 端点（`/v1/playback/audio-page*`）、声明式 `audio-pages/*.json` 外观（含白名单 `--ap-*` 变量，同步主/副屏）及 v4 `audio-lyrics-page` 提供方；不触发全局主题互斥 |
| `playback.video.read` | v1 | `GET /v1/playback/video`（视频分辨率、帧率、色彩资料） |
| `playback.video.overlay` | v1 | `POST /v1/playback/overlay`（本地视频定时纯文本/弹幕叠加） |
| `playback.lighting.read` | v1, v4 | `GET /v1/playback/lighting`、SSE 实时流 `/v1/playback/lighting/stream`，以及 v4 氛围灯模块 |
| `metadata.propose` | v1, v2 | 在 `/v1/session` 中返回编辑字段与版本，并通过 `POST /v1/metadata/proposals` 提交待审核建议（需同申 `session.read` + `autolibrary`） |
| `appearance.theme` | v1, v2 | 主题配色、图标、控件与窗口外观；启用后会出现在「设置 → 主题」列表 |
| `appearance.layout` | v1, v2 | 预定义布局区域与组合规则 |
| `appearance.lyrics` | v1, v2 | 歌词字号、对齐、行距、动效，以及调用 `POST /v1/playback/audio-page/style` |
| `appearance.cursor` | v1, v2, v4 | 自定义鼠标指针预留契约：`cursors/*.json|cur|ani` 校验、`/v1/appearance/cursor` 只读元数据登记及 v4 `custom-cursor-provider`（当前版本返回 `cursor_api_reserved`，不改运行时光标、不触发全局主题互斥） |
| `tips.append` | v1, v2 | `POST /v1/tips` 追加每日提醒纯文本 |
| `ui.panel` | v1, v2, v4 | 声明 `controlPanel` 浮动控制面板与 `toolbarActions` 工具栏按钮 |
| `library.sections` | v1, v2 | 注册资产库自定义分区、缩略图角标与推送远端条目（需 `autolibrary`） |
| `metadata.online` | v2（必选） | JS 在线音乐/影视/歌词/封面提供方 |
| `network.request` | v2（必选） | JS 沙箱中访问 `script.network` 白名单内的公开 HTTPS 主机 |
| `storage.plugin` | v2（必选）, v3, v4 | 读写本插件隔离的数据与缓存目录 |
| `library.terminal.server` | v3 | 在 AutoLibrary 服务端运行播放终端协议并注册受控播放终端 |
| `library.multimodal_search` | v3 | 在 AutoLibrary 服务端注册本地多模态推理提供方（放宽包体至 2 GiB / 4 GiB） |
| `playback.audio.object_output` | v4 | 接收解码后的原始空间对象音频与 3D 元数据并负责渲染输出 |
| `playback.video.frame_interpolation` | v4 | 接入实时视频插帧管线，以及绑定插帧控制面板 |
| `playback.video.enhancement` | v4 | 接入实时视频画面增强管线，以及绑定画面增强控制面板 |
| `playback.decoder.external` | v4 | 在独立受控子进程运行外部媒体解码器 Worker（`external-media-decoder`），只读解码视频/音频/静帧并支持绑定外部解码器控制面板与常驻会话热调参 |

### 3.5 插件内置多语言（`locales/`）

不用动宿主语言包，直接在插件包里放 `locales/strings.json`（汇总式）或 `locales/en-US.json`（单语言文件），登记到 `manifest.files` 就能自动随软件语言切换（最多 32 种语言，单语言最多 2,048 个键，单文件 ≤ 1 MiB）：

```json
{
  "defaultLocale": "zh-CN",
  "locales": {
    "en-US": {
      "manifest.name": "My Plugin",
      "toolbar.open-panel.label": "Effects",
      "panel.title": "Audio Effects",
      "section.eq.title": "Equalizer",
      "item.preampDb.label": "Preamp"
    }
  }
}
```

常用键名规则：
- 插件名：`manifest.name`
- 工具栏按钮：`toolbar.<actionId>.label`、`toolbar.<actionId>.tooltip`
- 控制面板：`panel.title`、`panel.subtitle`、`panel.masterToggle.onLabel/offLabel`、`panel.panelPresets.saveLabel`
- 面板分区：`section.<sectionId>.title/subtitle/hint/statusOn/statusOff/resetLabel/presetsLabel/savePresetLabel`、`section.<sectionId>.preset.<索引或原Label>`
- 面板控件：优先匹配 `section.<sectionId>.item.<key>.<label|description|tooltip|badge|unit>`，找不到再退到 `item.<key>.*`；下拉选项用 `...option.<value>`（值为 `default` 时还可复用全局 `option.default`）
- JS v2 凭据与署名：`credential.<id>.label`、`credit.<provider或索引>.provider/notice`
- 第三方组件说明：`thirdParty.<小写连字符slug或索引>.purpose`
- 脚本自定义文案：`texts.<key>`（会覆盖 JS `plugin.texts()` 返回的同名键）

回退顺序：精确匹配语言代码 → 繁体中文（`zh-TW`/`zh-HK`/`zh-Hant`）缺键时先保底保留简体原文而不跳英文 → 同语系前缀 → `en-US` → 文档原文。

### 3.6 通用打包脚本示例（Python）

官方示例里的 [build-example.py](examples/build-example.py) 只处理 v1 基础目录。下面这段脚本稍微扩了一下，可以打包常见的 v1 / v2 / v3 / v4 扩展目录（自动算 SHA-256、跳过 `signature.json`、检查路径安全）：

```python
import hashlib, json, sys, zipfile
from pathlib import Path

ALLOWED_ROOTS = (
    "presets/", "themes/", "layouts/", "audio-pages/", "cursors/", "assets/",
    "panels/", "locales/", "docs/", "scripts/",
    "data/", "modules/", "workers/", "native/", "models/", "shaders/"
)

src = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2]).resolve()
if out.suffix.lower() != ".autoplayex":
    raise ValueError("输出文件名必须以 .autoplayex 结尾")
if out.is_relative_to(src):
    raise ValueError("请把输出包写到源码目录外面")

manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
files = {}
for p in sorted(src.rglob("*")):
    if p.is_symlink():
        raise ValueError(f"不能包含符号链接: {p}")
    if not p.is_file() or p.name in ("manifest.json", "signature.json"):
        continue
    rel = p.relative_to(src).as_posix()
    if not rel.startswith(ALLOWED_ROOTS):
        raise ValueError(f"不支持的目录路径: {rel}")
    files[rel] = p.read_bytes()

manifest["files"] = {k: hashlib.sha256(v).hexdigest().upper() for k, v in files.items()}

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for rel, data in files.items():
        # 大体积模型文件可以用 ZIP_STORED 或低压缩级别加快加载
        compress = zipfile.ZIP_STORED if rel.endswith((".onnx", ".bin")) else zipfile.ZIP_DEFLATED
        zf.writestr(rel, data, compress_type=compress)
    zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

print("打包完成:", out)
```

---

## 四、API v1：声明式外观、控制面板、资产库扩展与回环接口

API v1 是门槛最低、覆盖面最广的一套，分成四个互相独立的模块，按需要挑着用就行。

### 4.1 主题、85 个图标槽位、布局与歌词外观

预设文件放在 `presets/*.json`，一个预设里可以放 `theme`（或 `themeFile` 引用 `themes/*.json`）、`layout`（或 `layoutFile` 引用 `layouts/*.json`）和 `lyrics`，注意内联和外链不能同时写。

#### 主题（`appearance.theme`）

- **亮暗调色板（`light` / `dark`）**：包含 `accent`、`surface`、`panel`、`text`、`secondaryText`，全部用 `#RRGGBB` 6 位不透明十六进制色。**运行时会自动算 WCAG 对比度**：`text` 和 `secondaryText` 对 `surface` 和 `panel` 都必须 ≥ **4.5:1**，不够会直接加载失败。只配亮色或暗色时，另一侧沿用宿主默认。
- **常用全局参数**：
  - `preferredColorScheme`：`"auto"` / `"light"` / `"dark"`
  - `backgroundAsset`（包内图片）、`backgroundOpacity`（`0..1`）、`shellOpacityPercent`/`contentOpacityPercent`（`0..100`）、`shellBlurPercent`/`contentBlurPercent`（`0..100`）
  - `cornerRadius`（`0..24`）、`spacing`（`0..24`）、`textSize`（`10..24`）、`font`（`"default"|"sans"|"mono"`）、`fontFamily`（已安装字体名）、`fontWeight`（`"default"|"normal"|"medium"|"semibold"|"bold"`）、`followArtworkAccent`（布尔）
- **细分样式对象**（均为可选，完整字段见 [package.schema.json](package.schema.json)）：
  - `backgroundTheme`：`kind`（`default`/`solid`/`gradient`/`image`/`acrylic`）、2～5 色渐变、角度、叠加色调、卡片与选中导航底色。
  - `transitions`：`style`（`default`/`none`/`fade`/`slide`/`scale`）、`durationScale`（`0..2.5`）、`easing`（`linear`/`cubic-out`/`cubic-in-out`/`quintic-out`）、列表错峰 `staggerMilliseconds`（`0..150`）、`offsetPixels`（`0..600`）。
  - `thumbnailMask`：`shape`（`rounded`/`square`/`circle`/`squircle`/`capsule`/`cut-corner`/`custom-path`）、圆角、自定义裁剪路径 `clipPath`（归一化 0..100 坐标系）与边框。
  - `buttonStyle`：`variant`（`default`/`pill`/`flat`/`outline`/`glass`/`beveled`）、圆角/内边距/边框、各状态纯色或 2～4 色垂直渐变。
  - `windowChrome`：标题栏渐变/前景/阴影/高度（`24..48`）、窗口边框与圆角、标题栏三键与关闭键样式（`default`/`beveled`/`pill`/`flat` 及渐变）。
  - `controlStyle`：滚动条（宽 `6..20`、是否常驻展开、轨道/滑块/箭头色）、滑块、复选/单选框、进度条、列表/菜单高亮（前景与底色成对检查 ≥ 4.5:1）、提示框（成对 ≥ 4.5:1）、右键菜单、侧栏渐变（前景须与每个停靠点 ≥ 4.5:1）。
- **图标替换（`icons` 与 `iconAssets`，共 85 个槽位）**：
  - `icons` 填有界 SVG Path 数据（必须 `M`/`m` 开头，仅允许 `MmLlHhVvCcSsQqTtAaZz`，坐标绝对值 ≤ 4096，最长 2048 字符，不是完整 `<svg>` 文档）；
  - `iconAssets` 填包内 `assets/*.png|jpg|jpeg`（彩色位图，优先于 `icons`）。
  - 全部 85 个槽位名：
    - 播放与媒体：`play`, `pause`, `previous`, `next`, `stop`, `queue`, `volume`, `mute`, `subtitle`, `projection`, `target`, `danmaku`, `audio-dsp`, `cast`, `display-clone`, `fullscreen`, `waveform`, `shuffle`, `repeat`, `mic`, `camera`
    - 资产库分类：`home`, `files`, `videos`, `photos`, `music`, `albums`, `artists`, `tracks`, `playlists`, `metadata`, `folder-open`
    - 导航与通用操作：`settings`, `search`, `close`, `back`, `forward`, `more`, `favorite`, `favorite-outline`, `refresh`, `add`, `delete`, `edit`, `copy`, `save`, `undo`, `redo`, `menu`, `check`, `filter`, `sort`, `zoom-in`, `zoom-out`, `crop`, `rotate`, `pin`, `link`, `download`, `upload`, `print`, `view`, `grid`
    - 设备、系统与状态：`document`, `sd-card`, `hard-drive`, `optical-drive`, `network`, `usb`, `devices`, `toolbox`, `history`, `clock`, `calendar`, `lock`, `shield`, `warning`, `error`, `notification`, `appearance`, `language`, `keyboard`, `plugin`, `power`, `help`

#### 布局（`appearance.layout`）与歌词外观（`appearance.lyrics`）

- `layout` 只能组合宿主预定义区域，不是自由 XAML 引擎：
  - `toolbar`（`top`|`bottom`，不可隐藏）、`transport`（`top`|`bottom`，不可隐藏）、`information`（`left`|`right`|`hidden`）、`sidebar`（`left`|`right` + `sidebarCollapsed`）；
  - `music`：`cover-left` / `lyrics-left` / `stacked` / `custom`（选 `custom` 时同时给 `cover` 和 `lyrics` 的 0..1 归一化矩形，宽高 ≥ 0.1）；
  - 可选 `composition` 布局树（`row`/`column`/`grid`/`slot`，最多 8 层、64 节点、单节点 ≤ 8 子项，槽位仅限 `toolbar`/`information`/`sidebar`/`transport`/`artwork`/`lyrics` 且必须保留 `toolbar` 与 `transport`，不重复）；
  - 动效：`animation`（`none`/`fade`/`slide`）、`easing`（`linear`/`cubic-out`/`cubic-in-out`）、`durationMilliseconds`（`0..800`）。
- `lyrics` 只管呈现不管歌词源与对轴：`fontSize`（`12..64`）、`lineSpacing`（`0..30`）、`weight`（`normal`/`medium`/`bold`）、`alignment`（`left`/`center`/`right`）、`inactiveOpacity`（`0.25..1`）、`animation`（`none`/`fade`/`slide`/`karaoke`）、`easing`、`durationMilliseconds`（`0..800`）。

完整可构建的主题样例直接看 [examples/soft-player/](examples/soft-player/)，复杂复古主题可参考仓库里的 [AutoCard.Plugin.WindowsXpTheme](../../Shared/src/plugins/AutoCard.Plugin.WindowsXpTheme/manifest.json)。

---

### 4.2 声明式浮动控制面板与工具栏按钮（`ui.panel`）

如果你的插件需要给用户调参（音频 DSP、视频插帧或视频画面增强），不用自己画窗口——在 `manifest.json` 里声明 `toolbarActions` 和 `controlPanel: "panels/my-panel.json"`，宿主会自动按当前软件的 Fluent 主题渲染浮动弹窗，还自带参数持久化、双击滑块重置、标题栏关于按钮 `ⓘ` 和自定义预设保存。

- **`toolbarActions`**（最多 4 项）：
  - `id`、`slot`（`"footer.center"`、`"footer.trailing"` 或 `"subtitle.menu"` 字幕右键菜单槽位）、`label`（≤40）、`tooltip`（≤160）、`iconSlot` 或 `iconPath`、`compactIconOnly`（默认 `true`，窄窗自动收成图标）、`panelId`（对应面板 `id`）、`mediaTypes`（可选 `["video"|"photo"|"audio"]`，省略时按插件能力推断）。
- **`panels/*.json` 核心结构**：
  - 顶层：`id`、`title`、`subtitle?`、`binding`（支持 `"playback.audio.dsp"`、`"playback.video.frame_interpolation"`、`"playback.video.enhancement"`、`"playback.decoder.external"`、`"playback.subtitles.read"`，必须同步声明在 `manifest.permissions`；绑定 `"playback.decoder.external"` 时调参会实时热广播至活跃常驻会话，且工具栏入口默认仅在视觉媒体显示并支持面板高亮）、`width`（`480..1120`）、`height`（`400..960`）、`navigation`（`"stack"` 纵向堆叠或 `"tabs"` 分页签）、`masterToggle?`（右上角总开关）、`panelPresets?`（绑定到某个下拉 `select` 键，自动提供保存/管理整窗自定义预设，可用 `excludedKeys` 排除分屏对比等瞬时键）、`sections`（1～12 个）。
  - **分区 `sections[]`**：
    - `layout` 支持 6 种：`"vertical-eq"`（垂直推子，绑 `playback.audio.dsp` 时宿主自动叠画实时频谱电平条和 ±15 dB 刻度，还可配 `channelModeKey`/`perChannelKeyPrefix`/`maxChannels` 切换 1～8 独立声道）、`"grid-sliders"`（三列滑块网格）、`"mixer-faders"`（多轨垂直调音台）、`"compact-grid"`（紧凑表单）、`"settings-form"`（带说明行的设置表）、`"subtitle-browser"`（独立虚拟化字幕浏览、检索与跳转窗口，配合 `playback.subtitles.read` 使用）。
    - `toggleKey`/`toggleDefault`/`statusOn`/`statusOff` 控制分区开关和状态灯；`presetBarMode` 支持 `"buttons"`（快捷预设按钮）和 `"managed"`（重置 + 下拉菜单 + 保存自定义预设）；每分区最多 48 控件，整面板最多 128 控件。
  - **控件 `controls[]`**：
    - `kind`：`"slider"`、`"toggle"`、`"select"`、`"heading"`；
    - `key`：支持点路径和下标（如 `equalizer30Db[0]`、`spectralMixer.components.vocals`）；
    - `visibleWhen`：`{ key, equalsValue?, oneOf?, notEqualsValue? }` 实现纯声明式条件显隐；
    - `scale`：`"linear"` 或 `"log"`（`log` 要求 `min > 0`）；`format`：`"auto"`、`"hz"`、`"percent"`、`"multiplier"`、`"db"`、`"lufs"`、`"semitone"`、`"integer"`、`"balance"`；`valueScale`（UI 值到实际参数的缩放系数，如 0..100 滑块用 `0.01` 映射到 `0..1`）；`offValue`（拖到端点时发送 `null` 表示关闭）；
    - `select` 的每个 `option` 还能带 `values` 字典，选中某个场景模式时一键联动写入多个参数。

真实生产样例可以直接抄作业：[assets/plugins/audio-effects/panels/audio-effects.json](../../assets/plugins/audio-effects/panels/audio-effects.json) 和 [Shared/src/plugins/AutoCard.Plugin.VideoEnhancer/panels/video-enhance-control.json](../../Shared/src/plugins/AutoCard.Plugin.VideoEnhancer/panels/video-enhance-control.json)。

---

### 4.3 自定义资产库分区与缩略图角标（`library.sections`）

申请 `library.sections` 且要求 `autolibrary` 组件后，可以在 `manifest.json` 声明两项内容：

- **`librarySections`（最多 8 个）**：
  - `id`（slug，注册后完整键为 `ext:<pluginId>:<sectionId>`）、`title`、`subtitle?`、`group?`（`root`/`materials`/`photos`/`audio` 或自定义分组名）、`iconPath?` / `iconAsset?`；
  - `kind`：`"local-files"`（按规则筛本地库）、`"remote-catalog"`（由外部程序通过 HTTP 推送远端片单）或 `"hybrid"`（混合）；
  - `defaultSort`（`name`/`added`/`modified`/`plays`/`size`）、`supportedViews`（`grid`/`list`/`tree`）、`groupingMode`（`flat`/`folder`/`series`/`album`）、`supportsWatchFolder`；
  - `rules`：`fileExtensions`（如 `[".cbz", ".epub"]`）、`mediaTypes`、`pathContains`、`tagKeys`、`directoriesOnly` / `filesOnly`、`sourceProvider`、`remoteEndpoint`。
- **`thumbnailBadges`（最多 12 条）**：
  - 在缩略图四角（`top-left`/`top-right`/`bottom-left`/`bottom-right`）叠加图标、Logo 或短文字（≤12 字符），每个角只显示命中的第一条，避免叠在一起；可按 `sectionIds`、`fileExtensions`、`mediaTypes`、`pathContains`、`sourceProvider`、`applyToDirectories` 过滤。
- **远端地址安全校验**：`remoteEndpoint`、`playbackUri`、`thumbnailUri` 仅允许 `https://` 或明确私网局域网的 `http://`（RFC1918 / IPv6 ULA / `.local` / `.lan`），拒绝 `file://`、UNC、内嵌凭据、本机 `127.0.0.1` 和 FFmpeg 伪协议。

---

### 4.4 本机回环 HTTP / SSE 接口（全部 27 条路径 / 29 项操作）

启用带相应权限的插件后，在「设置 → 插件」点开该插件的「API 连接信息」，可以看到当前窗口的回环地址 `http://127.0.0.1:<随机端口>/` 和该插件专属的 Bearer 令牌。每次重启、重启用、更新或卸载后旧令牌都会立刻作废。

#### 通信约定与限额

- **请求头**：所有请求带 `Authorization: Bearer <token>` 和精确匹配的 `Host: 127.0.0.1:<port>`。不支持 CORS，浏览器跨源带 `Origin` 会返 `403 cross_origin_denied`；调用客户端务必**禁用系统代理**直连 `127.0.0.1`。
- **HTTP/1.1 精简约束**：仅支持 `GET` 和 `POST`，路由不支持查询参数（路径含 `?`、`%`、`#`、`:`、`\` 会直接返 `400 invalid_http`）；不支持 `Transfer-Encoding: chunked` 和 `Content-Encoding`；请求头总计 ≤ 8 KiB（3 秒读完）。
- **POST 必填项**：必须带 `Content-Type: application/json`、`Content-Length` 和 `X-Operation-Id: <标准D格式UUID>`。同扩展 + 同 UUID 在 **120 秒** 内自动幂等去重；同一个 UUID 换了正文会返 `409 operation_id_reused`。去重池上限：单扩展 **32 条**、整窗口 **256 条**。
- **并发、超时与限速**：单窗口最多 **8** 条并发连接；普通请求超时 **10 秒**；速率上限为**单扩展 8 req/s、整窗口 32 req/s**（常规状态同步建议 1～2 次/秒）。`/v1/playback/lighting/stream` 与 `/v1/playback/audio-page/stream` 不计入每秒频控，各自单独限最多 **4** 条并发流（15 秒发 `: keepalive`，单次写入超时 5 秒）。

#### 全部 27 条路径 / 29 项操作总表

| # | 方法与路径 | 所需权限 | 正文上限 | 用途 |
| --- | --- | --- | --- | --- |
| 1 | `GET /v1/capabilities` | 有效令牌 | — | 查当前权限、`apiMajor=1`/`apiMinor=4`、`hostVersion`、`sessionToken`、Dolby MFT 能力、氛围灯区数、`audioLyricsPage` 与 `customCursor` 预留摘要 |
| 2 | `GET /v1/session` | `session.read` | — | 当前播放/选中摘要（无 `metadata.propose` 时自动隐藏 `metadata`/`metadataVersion`/`metadataKind`） |
| 3 | `GET /v1/playback/audio-page` | `playback.audio_page` 或（`session.read` + `playback.subtitles.read`） | — | 完整音频歌词页同步快照（曲目、调色板、歌词、波形、主/副屏 `surfaces[]` 与当前样式）；详见 [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) |
| 4 | `GET /v1/playback/audio-page/stream` | 同上 | — | 音频歌词页 SSE 实时流（`state`/`timeline`/`lyrics_changed`/`style_changed`，15–20 Hz 节流，上限 4 路） |
| 5 | `GET /v1/playback/audio-page/lyrics` | `playback.audio_page` 或 `playback.subtitles.read` | — | 富歌词文档第 0 页（每页 ≤ 100 行，含译文、注音、逐字区间、双人对唱与间奏） |
| 6 | `GET /v1/playback/audio-page/lyrics/page/{page}` | 同上 | — | 分页读取富歌词第 `page` 页（每页 ≤ 100 行） |
| 7 | `GET /v1/playback/audio-page/artwork` | `playback.audio_page` 或 `session.read` | — | 当前曲目二进制专辑封面（PNG/JPEG，≤ 4 MiB，附 `ETag`） |
| 8 | `GET /v1/playback/audio-page/waveform` | `playback.audio_page` 或 `session.read` | — | 降采样归一化音频波形（≤ 256 峰值点） |
| 9 | `POST /v1/playback/audio-page/style` | `playback.audio_page` 或 `appearance.lyrics` | 32 KiB | 同步更新或清除主播放器与全部副屏克隆窗口的音频歌词页样式（支持白名单 `--ap-*` 变量） |
| 10 | `GET /v1/playback/lyrics` | `session.read` + `playback.subtitles.read` | — | 第一页歌词与播放时钟（每页 ≤ 32 行）；详见 [LYRIC_API.md](LYRIC_API.md) |
| 11 | `GET /v1/playback/lyrics/current` | `session.read` + `playback.subtitles.read` | — | 当前唱句、当前词和词内进度 `0..1`（做桌面歌词轮询这个） |
| 12 | `GET /v1/playback/lyrics/page/{page}` | `session.read` + `playback.subtitles.read` | — | 读取第 `page` 页歌词（`0..20000`） |
| 13 | `GET /v1/playback/subtitles` | `playback.subtitles.read` | — | 当前字幕启用状态、延迟（秒）、语言与文本提示（≤ 2,000 条 × 512 字符；位图轨只返轨道信息） |
| 14 | `GET /v1/playback/audio` | `playback.audio.read` | — | 从当前播放位置起约 1 秒的有界交错 PCM（`pcmBase64` ≤ 512 KiB；远控与采集无此资源） |
| 15 | `GET /v1/playback/audio/dsp` | `playback.audio.dsp` 或 `playback.audio.read` | — | 读取当前音频 DSP 配置、生效状态、采样率、LUFS 补偿及诊断码 |
| 16 | `POST /v1/playback/audio/dsp` | `playback.audio.dsp` | 32 KiB | 应用实时音频 DSP 配置（30/31/15 段与 8 声道 EQ、声道平衡、LUFS、效果链、7 轨分离、升降频、DSD64–1024） |
| 17 | `GET /v1/playback/video` | `playback.video.read` | — | 当前视频轨的序号、宽高、帧率、时长、像素格式与色彩信息 |
| 18 | `GET /v1/playback/lighting` | `playback.lighting.read` | — | 最新一帧边缘氛围灯快照（上/下各 12 区，左/右各 7 区，`videoRect`、主色、平均亮度） |
| 19 | `GET /v1/playback/lighting/stream` | `playback.lighting.read` | — | 实时边缘氛围灯 SSE 推送流（`text/event-stream`，`event: lighting`，最高 15 fps） |
| 20 | `POST /v1/playback/overlay` | `playback.video.overlay` | 512 KiB | 向当前本地视频提交、追加或清空定时纯文本/弹幕层 |
| 21 | `POST /v1/commands` | `playback.control` | 64 KiB | 执行 `play` / `pause` / `seek` / `volume` / `previous` / `next` / `toggle-lyrics` / `show-lyrics` / `hide-lyrics` |
| 22 | `POST /v1/metadata/proposals` | `metadata.propose` | 32 KiB | 对当前播放/单选素材提交待审核元数据建议（返回 `202 awaiting_review`） |
| 23 | `GET /v1/operations/{operationId}` | 有效令牌 | — | 查询本扩展近期提交的审核/操作结果（UUID `D` 格式） |
| 24 | `POST /v1/appearance` | 对应 `appearance.*` | 32 KiB | 切换本扩展包内预设或保存完整用户覆盖 |
| 25 | `GET /v1/appearance/cursor` | `appearance.cursor` 或 `appearance.theme` | — | 查询自定义鼠标指针预留态与已登记方案元数据（返回 `supported: false`, `cursor_api_reserved`）；详见 [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) |
| 26 | `POST /v1/appearance/cursor` | `appearance.cursor` | 32 KiB | 校验鼠标指针请求契约（非法/`hidden` 槽位返 `400`，合法请求在预留阶段返 `409 cursor_api_reserved`） |
| 27 | `POST /v1/tips` | `tips.append` | 32 KiB | 向 `autoplay` 或 `autolibrary` 追加每日提醒纯文本 |
| 28 | `GET /v1/library/sections` | `library.sections` | — | 查本扩展已注册的自定义资产库分区与角标 |
| 29 | `POST /v1/library/sections/{sectionId}/items` | `library.sections` | 2 MiB | 替换本扩展自有 `remote-catalog`/`hybrid` 分区的条目（最多 2,000 条） |

#### 高频端点请求体速查

**1. 播放控制（`POST /v1/commands`）**

`action` 必须出现在 `/v1/session` 返回的 `commands` 列表里；只有 `seek`（秒，`0..durationSeconds`）和 `volume`（`0..1`）带 `value`，其余命令不能带 `value`：

```json
{ "sessionToken": "<来自 /v1/session>", "action": "seek", "value": 42.5 }
```

**2. 音频 DSP（`GET` / `POST /v1/playback/audio/dsp`）**

当前版本已经升级到 **30 段 Audition EQ**（`<31` 低架 + `40..20k` 28 段峰值 + `>25k` 高架，≤48 kHz 自动旁路末段）、**声道平衡**（仅衰减防削波，保留 FC/LFE）、**LUFS 响度平衡**和 **DSD1024**，同时完全兼容旧版 31/15 段 EQ 字段：

```json
{
  "sessionToken": "<可选；留空则按全局默认配置应用>",
  "enabled": true,
  "bypass": false,
  "equalizerEnabled": true,
  "equalizer30Band": true,
  "equalizer30Db": [0,0,1.2,1.5,0.8,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.8,1.2,0.5,0],
  "equalizerPerChannel": false,
  "equalizerQ": 1.41,
  "preampDb": 0,
  "channelBalance": 0,
  "loudnessNormalizationEnabled": false,
  "loudnessTargetLufs": -14.0,
  "effectsChainEnabled": true,
  "highPassHz": null,
  "lowPassHz": null,
  "highPassSlopeOrder": 2,
  "lowPassSlopeOrder": 2,
  "lowShelfDb": 0,
  "highShelfDb": 0,
  "saturation": 0,
  "bitCrush": 0,
  "wowFlutter": 0,
  "vinylNoise": 0,
  "stereoWidth": 1.0,
  "compressorAmount": 0,
  "reverbMix": 0,
  "reverbDecaySeconds": 1.2,
  "reverbDamping": 0.45,
  "reverbPreDelayMs": 12,
  "pitchSemitones": 0,
  "spectralMixer": {
    "enabled": false,
    "fftSize": 2048,
    "components": { "drums": 1.0, "bass": 1.0, "guitar": 1.0, "piano": 1.0, "strings": 1.0, "vocals": 1.0, "other": 1.0 }
  },
  "sampleConversionEnabled": true,
  "resampleMode": "off",
  "targetSampleRate": 0,
  "resampleFilter": "precise_minimum",
  "pcmToDsdEnabled": false,
  "dsdTargetRate": "dsd64",
  "dsdModulatorOrder": 5,
  "dsdModulatorType": "5th_clans",
  "sdmGainDb": 0,
  "parallelSigmaDelta": true,
  "nativeDsdProcessing": true,
  "dsdToPcmFilter": "recommended_30k",
  "dsdToPcmGainDb": 6.0
}
```

> 关键取值范围：
> - 30/31/15 段 EQ 增益均为 `-15..+15 dB`；独立声道矩阵 `perChannelEqualizer30Db`（或兼容 `perChannelEqualizer31Db`）最多 8 声道（顺序 `FL, FR, FC, LFE, BL, BR, SL, SR`）；`equalizerQ` 在 30/31 段或独立声道模式下若保持 `1.41` 会自动使用 ISO 1/3 倍频程 `4.318`。
> - `channelBalance`：`-1.0`（纯左）到 `+1.0`（纯右）；`loudnessTargetLufs`：`-24..-6`（补偿钳位 `-15..+12 dB`）；`preampDb`：`-18..+12`；`pitchSemitones`：`-12..+12`。
> - `spectralMixer`：`fftSize` 仅 `1024`/`2048`，7 轨增益 `0..2.0`（兼容旧别名 `percussive`/`low-harmonic`/`plucked`/`keys`/`orchestra`/`center-vocal`/`residual`）。
> - `resampleMode`：`off` / `compatibility` / `upsample` / `downsample` / `fixed` / `max_pcm` / `max_pcm_power2` / `dsd` / `custom`；`targetSampleRate` 支持 `0` 或 `8000..768000`；`customSampleRates` 最多 24 条（如 `{"44100":"96000","48000":"dsd64"}`）；`resampleFilter`：`precise_linear`/`precise_minimum`/`smooth_linear`/`smooth_minimum`；`dsdTargetRate`：`dsd64`～`dsd1024`。
> - `GET /v1/playback/audio/dsp` 额外返回 `active`、`outputReady`、`resampleActive`、`inputSampleRate`、`outputSampleRate`、`statusCode`（如 `audio_dsp_awaiting_output`、`audio_dsp_resample_not_needed`、`audio_dsp_resample_output_unsupported`、`audio_dsp_pcm_to_dop_unsupported`）、`activeSourceIntegratedLufs`、`activeLoudnessCompensationDb`、`lastErrorCode`、`lastErrorDetail`、`runtimeFaulted`。

**3. 视频定时文字 / 弹幕叠加（`POST /v1/playback/overlay`）**

首批提交时设 `replace: true`，后续按 `start` 升序分批追加（`replace: false`），每批最多 **2,048 条** 且正文 ≤ 512 KiB，单会话最多 **50,000 条**；传 `replace: true` + `cues: []` 即清空。每条驻留 `0.05..20` 秒，单条文字 ≤ 256 字符。同一视频同时只允许一个扩展持有文字层，换片或撤权会自动清空。

```json
{
  "sessionToken": "<来自 /v1/session>",
  "replace": true,
  "cues": [
    {
      "start": 12.5,
      "end": 18.5,
      "text": "前方高能",
      "rgb": 16777215,
      "fromX": 1.0,
      "toX": 0.0,
      "y": 0.15,
      "opacity": 0.9,
      "fontSize": 24,
      "mode": "scroll",
      "bold": false,
      "outlineRgb": 0
    }
  ]
}
```

**4. 元数据建议（`POST /v1/metadata/proposals`）**

只能针对当前播放或当前单选/详情中的单个素材提建议，要求服务端支持 `catalog-metadata-v1`。提交后返回 `202` 和独立的审核 `operationId`（之后用 `GET /v1/operations/{operationId}` 查用户是否采纳，**不要**把请求头的 `X-Operation-Id` 当审核 ID）。建议只改库里的编辑资料，**绝不写回源文件**，也不会覆盖本机扫描的时长、码率、分辨率或播放次数。

```json
{
  "sessionToken": "<来自 /v1/session>",
  "expectedMetadataVersion": "<来自 /v1/session 的 64 位十六进制 metadataVersion>",
  "provider": "example.tagger",
  "set": {
    "title": "新的显示标题",
    "releaseDate": "2025-07",
    "genres": ["Animation", "Sci-Fi"],
    "credits": [{ "name": "张三", "role": "director", "order": 0 }],
    "ratings": [{ "source": "example", "value": 8.6, "scale": 10, "votes": 1200 }],
    "externalIds": { "imdb": "tt1234567" }
  },
  "clear": ["tagline"]
}
```

- `set` 与 `clear` 合计 **1～72** 个字段且不能重叠（HTTP 正文上限 32 KiB，单个素材累计编辑资料上限 32 KiB）；审核队列每窗最多 20 条，10 分钟未处理过期。
- 支持 **58 个可写字段**与 **41 种演职员工种**（完整定义见 [metadata.schema.json](metadata.schema.json) 和 [provider-mapping.md](provider-mapping.md)）：
  - 短文本（22，≤512 字）：`title`, `originalTitle`, `sortTitle`, `album`, `artist`, `albumArtist`, `composer`, `lyricist`, `conductor`, `publisher`, `label`, `copyright`, `status`, `format`, `certification`, `tagline`, `officialWebsite`, `sourceUrl`, `catalogNumber`, `barcode`, `releaseType`, `adaptationSource`
  - 字符串列表（9，运行时每项 ≤128 字、最多 64 项）：`aliases`, `genres`, `tags`, `countries`, `languages`, `studios`, `networks`, `releaseSubtypes`, `isrcs`
  - 整数（10）：`year`, `season`, `episode`, `totalSeasons`, `totalEpisodes`, `trackNumber`, `trackTotal`, `discNumber`, `discTotal`, `editorialRuntimeSeconds`（`1..86400`）
  - 布尔（3）：`isAdult`, `explicit`, `recommended`
  - 日期与长文本（4）：`overview`（≤12,000 字）、`releaseDate`/`firstReleaseDate`/`endDate`（`yyyy` / `yyyy-MM` / `yyyy-MM-dd`）
  - 结构化（10）：`externalIds`（≤16 键）、`credits`（≤192 人，41 种工种）、`ratings`（≤8 项）、以及 7 个结构化对象数组（`filmReleaseEvents`, `filmSeasons`, `filmCrewDetails`, `releaseEvents`, `releaseMedia`, `musicCreditsDetails`, `discTitles`，各 ≤128 项且原始 JSON ≤ 20,000 字符）。

**5. 推送自定义库远端条目（`POST /v1/library/sections/{sectionId}/items`）**

正文是条目数组（最多 2,000 条，≤ 2 MiB），整体替换该分区的远端列表：

```json
[
  {
    "externalId": "emby-9812",
    "title": "示例影片",
    "subtitle": "2025 · 动画",
    "detail": "1080p",
    "mediaType": "video",
    "playbackUri": "https://media.example.org/items/9812/stream.mp4",
    "thumbnailUri": "http://192.168.1.20:8096/Items/9812/Images/Primary",
    "groupKey": "series-100",
    "sourceProvider": "emby",
    "durationSeconds": 5400,
    "sizeBytes": 1073741824,
    "isDirectory": false,
    "metadata": { "codec": "hevc" }
  }
]
```

**6. 切换外观（`POST /v1/appearance`）与追加每日提醒（`POST /v1/tips`）**

```json
// POST /v1/appearance（override 是整份覆盖，不是局部 patch）
{
  "sessionToken": "<来自 /v1/session>",
  "preset": "presets/default.json",
  "override": { "name": "My Override", "theme": { "cornerRadius": 6, "spacing": 8 } }
}

// POST /v1/tips（product 仅限 autoplay / autolibrary；1..32 条，每条 ≤2048 字，单产品单语言总计 512 条，4/12/20 点轮换）
{
  "product": "autoplay",
  "language": "zh-CN",
  "texts": ["按下空格键可以快速暂停或继续播放。"]
}
```

#### 常见 HTTP 状态码与稳定 `code`

程序判断请认准 HTTP 状态码和返回的 `code` 字段，不要去匹配中文提示文案：

| HTTP | 常见 `code` | 含义与处理方式 |
| --- | --- | --- |
| `200` | `ok` | 成功生效 |
| `202` | `awaiting_review` / `pending_safe_point` | 已排队待用户审核，或正处于重要任务期、等安全时机再切换界面 |
| `400` | `invalid_http` / `invalid_host` / `invalid_request` / `invalid_page` / `invalid_operation` / `invalid_section` / `operation_id_required` | 请求格式、Host 头、路径或字段边界不对 |
| `401` | `authorization_required` / `authorization_revoked` | 令牌无效或刚刚被撤销 |
| `403` | `permission_denied` / `cross_origin_denied` | 没授权该权限，或带了非法 `Origin` 头 |
| `404` | `not_found` / `section_not_found` | 当前没有对应资源（如无音频/无字幕）或分区不存在 |
| `408` | `request_expired` | 请求超过 10 秒截止时间 |
| `409` | `context_changed` / `operation_id_reused` / `cursor_api_reserved` / `overlay_unavailable` / `overlay_in_use` / `proposal_budget` / `resource_unavailable` / `audio_dsp_unavailable` / `tips_unavailable` / `host_unavailable` | 切歌/切库导致 `sessionToken` 或版本变化（重新拉 `/v1/session` 即可），同 `X-Operation-Id` 换了正文，或调用了处于预留状态的鼠标指针写入端点 |
| `429` | `rate_limit` / `request_budget` / `stream_budget` | 触发限速、120 秒去重池满，或氛围灯 SSE 流超过 4 路上限 |

#### Python 快速联调片段

```python
import json, urllib.request, uuid

PORT = 54321  # 从「设置 -> 插件 -> API 连接信息」复制
TOKEN = "把当前窗口的 Bearer 令牌放这里，别写进公开仓库"

# 禁用代理，直连 127.0.0.1
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api_get(path):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        headers={"Authorization": f"Bearer {TOKEN}"}
    )
    with opener.open(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))

def api_post(path, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "X-Operation-Id": str(uuid.uuid4()),
        },
    )
    with opener.open(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))

session = api_get("/v1/session")
print("正在播放:", session.get("title"), "| 允许命令:", session.get("commands"))
```

---

## 五、API v2：JavaScript 在线元数据与歌词插件（Jint 沙箱）

如果你想给 AutoPlay / AutoLibrary 接新的音乐、影视、歌词或封面网站，用 API v2 最合适。脚本跑在内置的 **Jint 4.17.0** 解释器里，不需要编译，用户也能在包里直接查看源码。完整协议细节另见 [SCRIPT_API_V2.md](SCRIPT_API_V2.md) 和随包参考源码 [assets/plugins/online-metadata/](../../assets/plugins/online-metadata/)。

### 5.1 清单配置（`schemaVersion: 2, apiMajor: 2`）

- **必选权限**：`"metadata.online"`、`"network.request"`、`"storage.plugin"`（另外最多可从 `ScriptV2` 集合里多选到总计 9 个，不允许声明 v3 服务端或 v4 原生能力权限）。
- **`script` 字段**：
  - `entryPoint`（必填）：`scripts/*.js`，最后执行。
  - `modules`（最多 24 个）：按顺序在 `entryPoint` 之前加载；**包内 `scripts/` 下的每一个 `.js` 文件都必须出现在 `modules` 或 `entryPoint` 里**，单文件 ≤ 512 KiB。
  - `musicSources` / `lyricsSources` / `filmSources`：各最多 16 个短标识（ASCII 字母/数字/`-`，≤32 字）。*(注：`videoSubtitleSources` 目前运行时仅放行给官方插件 ID `com.autocard.online-metadata`，第三方插件不要声明该字段。)*
  - `network`（必填，1～48 条）：每条包含小写公网域名 `host`（支持单个通配前缀 `*.example.com`，拒绝 IP、`.localhost`/`.local`/`.internal`/`.lan`/`.home.arpa`/`.localdomain`）、`minimumIntervalMilliseconds`（`0..60000`）、`maximumConcurrency`（`1..4`）和可选 `userAgent`（默认 `"AutoCard-Plugin/1.18.5"`）。
  - `credentials`（最多 8 个）：`id`、`label`、`host`（必须精确命中 `network` 里的某个非通配主机）、`mode`（`"bearer"` / `"query"` / `"api-key-or-bearer"`）和 `queryParameter`（默认 `"api_key"`）。用户在设置页填完密钥后，Windows 上用 DPAPI 加密落盘；脚本**永远读不到明文密钥**，只传 `credential: "<id>"` 由宿主网络层在发往对应精确域名时自动注入。
  - `credits`（最多 24 条）：来源名称 `provider`、`notice`（可为空）、可选 `logoAsset`（仅 PNG）、`website`、`termsUrl`（HTTPS），展示在插件「关于」窗口里。

### 5.2 沙箱里可用的 `globalThis.AutoCard`

启动时宿主会把所有内部桥接从 `globalThis` 清掉，只留一个完全冻结（`Object.freeze`）的 `AutoCard` 对象：

| 接口 | 用法与说明 |
| --- | --- |
| `AutoCard.host` | 只读对象 `{ hostVersion: "1.18.5", apiMajor: 2 }` |
| `AutoCard.request(spec)` | `Promise<{ status, url, text, headers }>`。`spec`：`{ url, method?: "GET"\|"POST", body?, contentType?, headers?, credential?, timeoutMilliseconds? }`。`headers` 仅允许 `Accept`、`Referer`、`Origin`（其中 `Referer`/`Origin` 也必须在 `network` 白名单内）；`timeoutMilliseconds` 钳位 `250..18000` ms（默认 18s）；响应正文 ≤ 4 MiB；响应头仅返回 `content-type` 和 `retry-after`。最多跟 4 次重定向（带凭据时禁止跨主机重定向；`301/302/303` 会把 POST 转为 GET）；遇 `429`/`503` 自动限流退避并最多重试 1 次。 |
| `AutoCard.image(id, url, attribution?, license?)` | `Promise<string>`。下载并验证图片头（PNG/JPEG/WebP，≤ 4 MiB，宽高 `1..2048`），命中本地磁盘图片缓存时不扣网络次数；登记到本次调用后返回 `id`，把该 `id` 填进返回结果的 `coverId` 或艺人图片字段即可（`images` 数组留空，宿主会自动回填字节）。 |
| `AutoCard.hasCredential(id)` | `Promise<boolean>`，检查用户是否填了该凭据 |
| `AutoCard.cache.get(key, resources=true)` | `Promise<{ value, savedUtc, viewedUtc } \| null>`。30 天过期；`resources: false` 只读文本不加载关联图片 |
| `AutoCard.cache.put(key, value, viewed=false)` | `Promise<boolean>`。原子写入 JSON（≤ 1 MiB）并自动打包 `value` 中引用到的已登记图片（最多 65 张）；快照缓存保留最多 48 条 / 24 MiB / 30 天，图片缓存 128 张 / 24 MiB / 30 天 |
| `AutoCard.cache.list(prefix)` | `Promise<Array<{ key, savedUtc, viewedUtc, bytes }>>`，只读索引头不加载大正文 |
| `AutoCard.cache.viewed(key)` | `Promise<void>`，更新查看时间（15 分钟节流） |
| `AutoCard.plain(text)` | 去 HTML 标签并解码实体为纯文本（≤ 1 MiB） |
| `AutoCard.xml(text)` | 有界安全 XML 转 JS 对象（禁 DTD，≤ 256 KiB，深度 ≤ 32，忽略属性和命名空间） |
| `AutoCard.delay(ms)` | 可取消等待（`0..60000` ms） |
| `AutoCard.warn(code)` | 记录一条可观测警告（≤ 128 字符，单次最多 128 条，合并进返回结果的 `warnings`） |

> 预算提醒：单次调用最多 **45 秒**、**128 MiB** 内存、**300 万** 语句、**96** 层递归、**150 ms** 正则超时、**128 次** 网络请求（`request` 与未命中缓存的 `image` 共用），单次快照最多 **96 张图片 / 26 MiB**、**64** 位艺人、**2,000** 首曲目、**128** 个字段、**128** 份原始文档，返回 JSON ≤ 16 MiB。所有请求都在 DNS 解析后经 `PublicNetworkGuard` 检查实际连接 IP，防 DNS Rebinding 与私网/云元数据 SSRF（同时兼容用户配置的本地代理和 VPN Fake-IP `198.18.0.0/15`）。

### 5.3 脚本需要导出的 `globalThis.plugin` 方法

在入口脚本挂上 `globalThis.plugin = { ... }`，所有方法接收一个对象参数，返回普通值或 `Promise`（JSON 属性用 camelCase，枚举用 camelCase 字符串如 `"release"`、`"recording"`、`"artist"`、`"film"`）：

| 方法 | 收到什么参数 | 应该返回什么 |
| --- | --- | --- |
| `texts` *(可选)* | `{ language }` | `Record<string, string>`（最多 128 条，键 ≤128、值 ≤2048；会被 `locales/*.json` 的 `texts.*` 覆盖） |
| `search` | `{ query, source }` | `{ candidates: [...], document: { key, url, json }, sourceDocuments?, unavailableSources? }` |
| `lookup` | `{ candidate, language }`（按场景可能多带 `automaticFilm: true`、`lyricsOnly: true` 或 `lightweight: true`） | `{ provider, candidate, fields, tracks, artists, images: [], documents, coverId, warnings }` |
| `cover` | `{ candidate, fullSize? }` | 通过 `AutoCard.image(...)` 登记的资源 `id` 字符串，或 `null` |
| `filmSources` | `{}` | 当前可用影视源 `string[]`（例如没配 API Key 时把需要 Key 的源过滤掉） |
| `searchLyrics` | `{ title, artist, source?, matches? }` | `Array<{ id, title, artist, sourceLabel? }>` |
| `readLyrics` | `{ match }` | `{ lines, translation, timedWords, timedTranslation, ttml?, contributors?, sourceLabel? }` |
| `verifyCredential` | `{ id }` | `boolean`（用户在设置页点“验证凭据”时调用） |
| `refresh` | `{}` | `{}`（后台定期刷新缓存用） |
| `markViewed` | `{ provider, id }` | `{}`（用户打开条目详情后通知脚本标记查看时间） |

最小可运行骨架：

```javascript
globalThis.plugin = {
  async texts({ language }) {
    return language && language.startsWith("zh")
      ? { title: "示例在线源" }
      : { title: "Example Online Source" };
  },

  async filmSources() {
    return (await AutoCard.hasCredential("mykey")) ? ["example-db"] : [];
  },

  async verifyCredential({ id }) {
    if (id !== "mykey") return false;
    const res = await AutoCard.request({
      url: "https://api.example.org/v1/ping",
      credential: "mykey"
    });
    return res.status >= 200 && res.status < 300;
  },

  async search({ query }) {
    const res = await AutoCard.request({
      url: "https://api.example.org/v1/search?q=" + encodeURIComponent(query.title || "")
    });
    const data = JSON.parse(res.text);
    return {
      candidates: (data.items || []).map(item => ({
        id: String(item.id),
        kind: query.kind,
        title: item.title || "",
        artist: item.artist || "",
        date: item.date || "",
        country: "",
        edition: "",
        tracks: 0,
        discs: 0,
        score: 0.9,
        provider: "example-db"
      })),
      document: { key: "search", url: res.url, json: res.text }
    };
  },

  async lookup({ candidate }) {
    return {
      provider: "example-db",
      candidate,
      fields: [{ key: "overview", value: AutoCard.plain("示例简介") }],
      tracks: [],
      artists: [],
      images: [],
      documents: [],
      coverId: null,
      warnings: []
    };
  },

  async cover() { return null; },
  async searchLyrics() { return []; },
  async readLyrics() { return { lines: null, translation: null, timedWords: null, timedTranslation: null }; },
  async refresh() { return {}; },
  async markViewed() { return {}; }
};
```

> 顺带一提分发渠道差异：官方随包的 `OnlineMetadata.autoplayex` 在独立离线安装包（`Desktop`）里完整保留所有音乐与歌词源；在 `MicrosoftStore` / `Steam` 渠道打包时会按 `data/channel-flags.json` 剥离网易云音乐、QQ 音乐与 AMLL TTML DB 的脚本、来源声明和域名白名单。第三方社区插件不受此官方打包开关影响。

---

## 六、API v3：AutoLibrary 服务端插件

服务端插件直接跑在 `AutoLibrary.Server` 进程内（Windows 桌面本机服务端和 Linux / Docker 无头服务端都支持），装在服务端独立的 `AssemblyLoadContext` 中，卸载时释放并回收。**所有服务端插件管理操作（安装、启停、配置、卸载）都只允许本机所有者 / 服务端管理员执行**，普通库访客或仅持库密码的设备无法安装或改动插件。

### 6.1 清单与项目配置

- `schemaVersion: 3`、`apiMajor: 3`、`requiresComponents: ["autolibrary"]`；
- `permissions` 必须至少包含以下两项之一（可另加 `"storage.plugin"`）：
  - `"library.terminal.server"`：播放终端协议插件（如 SlimProto / Squeezelite）；
  - `"library.multimodal_search"`：本地多模态搜索推理插件（包体上限自动放宽到 2 GiB 压缩 / 4 GiB 解压，支持携带 `native/` 与 `models/`）。
- `serverModule` 块：

```json
"serverModule": {
  "assembly": "modules/MyServerPlugin.dll",
  "entryType": "MyNamespace.MyServerPlugin",
  "protocol": "slimproto"
}
```

C# 工程编译期引用 `AutoCard.Library.Protocol.dll`（设为 `Private="false"`，**不要**把 `AutoCard.Library.Protocol.dll`、`AutoCard.Core.dll`、`AutoCard.Player.Extensibility.dll` 打进插件包）。

### 6.2 统一入口 `ILibraryServerPlugin` 与宿主能力 `ILibraryServerPluginHost`

不管是做播放终端还是做多模态推理，入口类都实现同一个接口 `AutoCard.Library.Protocol.ILibraryServerPlugin`（定义见 [LibraryServerPlugins.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryServerPlugins.cs)）：

```csharp
public interface ILibraryServerPlugin : IAsyncDisposable
{
    string Id { get; } // 必须与 manifest.json 的 id 完全一致
    Task StartAsync(ILibraryServerPluginHost host, string settingsJson, CancellationToken ct = default);
    Task<string> ApplySettingsAsync(string settingsJson, CancellationToken ct = default);
    Task<string> ReadSettingsAsync(CancellationToken ct = default);
    Task<LibraryServerPluginDiagnostics> ReadDiagnosticsAsync(CancellationToken ct = default);
    Task StopAsync(CancellationToken ct = default);
}
```

宿主在 `StartAsync` 里传给你一个 `ILibraryServerPluginHost`，常用能力包括：

- **上下文与目录**：`ActiveLibraryId`、`ActiveLibraryChanged` 事件、`HostVersion`、`PluginDataDirectory`（持久化配置/数据目录）、`PluginInstallDirectory`（解包后的只读插件根目录，方便找 `native/` 和 `models/`）、`ToolsDirectory`（宿主随包工具目录，拿 `ffmpeg` 用）。
- **只读访问资产库**：
  - `FindAssetAsync` / `ReadAssetsAsync` / `ReadAssetsByCursorAsync(libraryId, afterCursor, limit, mediaTypes)`（分批扫描，单次 `1..64` 条）
  - `ReadPlaybackOrderAsync`（读取音频播放上下文顺序）
  - `OpenMediaLeaseAsync(libraryId, assetId)` → 返回受控只读 `LibraryServerMediaLease`（带 `Stream`、基础标签、采样率/位深/时长，插件停用时宿主会自动强制释放未关的租约）
  - `ReadArtworkAsync`、`ReadVideoScrubSpriteAsync`（读取 4×4 视频预览雪碧图）、`ReadLyricsAsync`（读取外挂或内嵌歌词）
- **日志与能力注册**：
  - `Log(level, message, error?)`
  - **注册播放终端**：`host.RegisterTerminal(libraryId, descriptor, initialStatus, commandHandler)` → 返回 `ILibraryTerminalRegistration`
  - **注册多模态推理提供方**：`host.RegisterMultimodalInferenceProvider(ILibraryMultimodalInferenceProvider provider)` → 返回 `IDisposable`

### 6.3 两种典型玩法

1. **播放终端插件（`library.terminal.server`）**：
   - 参考官方实现 [AutoCard.Plugin.Squeezelite](../../Shared/src/plugins/AutoCard.Plugin.Squeezelite/) 与 [SQUEEZELITE_PLUGIN.md](../development/SQUEEZELITE_PLUGIN.md)。
   - 宿主按 `(providerId, stableKey)` 生成稳定的终端 `ClientId`，离线后会保留历史记录并在重连时复用。服务端托管终端总上限 **32 台**（不挤占桌面/手机客户端名额），命令执行超时 14 秒。
   - 协议监听限制在私网/回环，做好每 IP 限速、并发上限与临时流令牌绑定来源 IP；需要转码时只调用 `host.ToolsDirectory` 里的 `ffmpeg`，并务必带上 `-protocol_whitelist file,pipe`。
2. **多模态搜索推理插件（`library.multimodal_search`）**：
   - 参考官方实现 [AutoCard.Plugin.MultiModalSearch](../../Shared/src/plugins/AutoCard.Plugin.MultiModalSearch/) 与独立进程 Worker [AutoLibrary.MultiModalSearch.Worker](../../Shared/src/plugins/AutoLibrary.MultiModalSearch.Worker/)。
   - 在 `StartAsync` 里调用 `host.RegisterMultimodalInferenceProvider(...)`，实现 `ILibraryMultimodalInferenceProvider`（支持 `CheckHealthAsync`、`ApplyComputeTier`、`UnloadIdleModelsAsync`、`WarmupQueryEncodersAsync` 以及 6 个推理方法：图向量、搜图文本向量、OCR、音频向量、搜音频文本向量、ASR 语音转写）。
   - 如果需要携带大型推理运行时（如 ONNX Runtime + 模型权重），推荐像官方插件一样把模型推理放进独立子进程 Worker，通过 stdin/stdout NDJSON 通信，空闲时自动退出释放内存，避免拖垮服务端。Linux/macOS 下 `native/` 里的无后缀 worker 可执行文件在解包时会自动赋予 `0750` 权限。

> 注意两点现状：
> 1. 服务端插件配置通过 RPC 支持任意 ≤ 128 KiB 的有效 JSON，并在安装时用 `defaultPreset` 初始化，但客户端设置页目前还没有通用的表单渲染器（界面目前按 Squeezelite 与多模态两类提供专用设置弹窗）。
> 2. 卸载插件会删除包和解包目录并写入 `.removed` 标记（防止随包目录重启复活），但不会自动删掉 `settings/<id>.json` 和 `data/<id>/`。

---

## 七、AutoLibrary 多模态推理 HTTP API v1

如果你不想写 C# 插件，手里正好有 Python 环境、本地 ONNX/PyTorch 模型、Ollama 适配层或局域网里一台带独显的机器，可以直接起一个 HTTP/JSON 服务对接 AutoLibrary 的多模态搜索。算出来的向量和 OCR/ASR 文本由 AutoLibrary 服务端统一加密存进 `<library>.ai-index/`，并自动并入 6 路 RRF 融合搜索。

### 7.1 网络与安全规则

- 默认放行本机回环（`http://127.0.0.1:*`、`http://[::1]:*`、`http://localhost:*`）和公网 `https://`；
- 访问局域网另一台机器的明文 HTTP（如 `http://192.168.1.50:8765`）时，需要管理员在服务端配置里打开 `AllowLanInferenceEndpoint = true`，**并且地址需要写明私网字面量 IP**（例如 `192.168.1.50`，不要用 `http://gpu.local:8765`；HTTPS 则支持域名）；
- 服务端禁用代理、禁用 3xx 重定向、响应体上限 **8 MiB**；如果配置了 ≥ 8 字符的 Bearer API Key，响应正文里绝不能原样回显该 Key，否则会被安全检查直接丢弃；
- AutoLibrary **不会**把文件路径或真实资产 ID 发给推理服务，只发临时匿名 `id` 和受控图片/单声道 PCM 片段。
- 超时：`/v1/health` 固定 5 秒；文本检索向量默认 4 秒（`300..10000` ms 可配）；批量图/音/OCR/ASR 默认 30 秒（`5..120` s 可配）。

### 7.2 7 条端点与当前 1.18.5 实际线上传输字段

> **重要兼容性提示（务必要看）**：
> 在当前 1.18.5 源码中，服务端客户端 [HttpMultimodalInferenceClient.cs](../../Shared/src/library/AutoCard.Library.Server/HttpMultimodalInferenceClient.cs) 实际收发的 JSON 字段名，与仓库里早期的 [MULTIMODAL_INFERENCE_API_V1.md](MULTIMODAL_INFERENCE_API_V1.md) 和 [examples/multimodal-search-python/server.py](examples/multimodal-search-python/server.py) 存在几处字段名差异（例如 `id`/`mime` vs `itemId`/`mimeType`，`embeddings`/`results` vs `items`，`text_embed` vs `visual_text`）；同时当前桌面 UI 精简了手动填写外部推理地址的按钮，外部地址与密钥目前通过服务端配置/管理 RPC（`multimodal-settings-save`）设置。
>
> **下面列出的是当前 1.18.5 服务端实际能跑通的字段格式**。如果你希望同时兼容未来统一版规范，在你的服务里把 `id`/`itemId`、`mime`/`mimeType` 做成双向别名兼容，并在 `capabilities` 同时返回两套名称即可无缝通吃。

| 端点 | 请求体（当前服务端实际发送） | 响应体（当前服务端实际解析） |
| --- | --- | --- |
| `GET /v1/health` | 无 | `apiVersion`（固定 `1`）、`provider`（显示名）、`capabilities`（识别：`visual_embed`/`image_embed`、`text_embed`/`visual_text_embed`、`image_ocr`/`ocr`、`audio_embed`、`audio_text_embed`、`audio_asr`/`asr`）、`visualModelId`、`visualVectorDim`（`0` 或 `64..4096`）、`audioModelId`、`audioVectorDim`、`ocrModelId`、`asrModelId`、`maxImageBatchSize`（或 `maxBatchSize`，`1..64`）、`maxAudioBatchSize`（`1..32`）、`maxImageSide`（`64..4096`）、`accelerator` |
| `POST /v1/embed/image` | `{ "items": [{ "id": "p:0", "mime": "image/png", "dataBase64": "..." }] }`（视频雪碧图 `id` 形如 `0#grid4x4`，服务可切成 16 格返回 `0#cell0`..`0#cell15` 或整图单向量） | `{ "modelId": "...", "vectorDim": 768, "embeddings": [{ "id": "p:0", "vector": [0.01, ...], "error": null }] }` |
| `POST /v1/embed/text` | `{ "text": "日落海边的金毛", "language": "zh-CN" }` | `{ "vector": [0.01, ...] }`（64..4096 有限浮点，与图向量同空间） |
| `POST /v1/ocr/image` | `{ "items": [{ "id": "p:0", "mime": "image/png", "dataBase64": "..." }] }` | `{ "modelId": "...", "results": [{ "id": "p:0", "ocrText": "...", "caption": null, "tags": ["..."], "error": null }] }`（也兼容 `text` 代替 `ocrText`） |
| `POST /v1/embed/audio` | `{ "items": [{ "id": "a:0", "sampleRate": 48000, "channels": 1, "pcm16Base64": "..." }] }`（单声道 16-bit LE PCM，每曲最多 3 段 × 10 秒） | `{ "modelId": "...", "vectorDim": 512, "embeddings": [{ "id": "a:0", "vector": [0.02, ...], "error": null }] }` |
| `POST /v1/embed/audio-text` | `{ "text": "深夜雨声与钢琴", "language": "zh-CN" }` | `{ "vector": [0.02, ...] }` |
| `POST /v1/asr/audio` | `{ "id": "asr:0", "sampleRate": 16000, "channels": 1, "languageHint": "auto", "pcm16Base64": "..." }`（每项最多 4 段 × 15 秒，逐段发送） | `{ "modelId": "...", "error": null, "segments": [{ "startMs": 1200, "endMs": 4800, "text": "...", "acousticTags": "singing,guitar" }] }` |

---

## 八、API v4：AutoPlay 播放器托管、原生与独立进程模块

做低延迟音视频管线扩展（空间对象音频、硬件氛围灯驱动、AI 视频插帧、GPU 画面增强、开放音频歌词页、预留光标提供方）或**独立进程外部媒体解码器**请用 API v4。托管模块由宿主在独立可回收 `AssemblyLoadContext` 中加载；`external-media-decoder` 则以**纯独立子进程 Worker** 运行，不向宿主加载任何 `.NET` 程序集或原生 DLL。

### 8.1 清单与多平台目录布局

- `schemaVersion: 4`、`apiMajor: 4`、`requiresComponents: ["autoplay"]`；
- 托管/原生模块 `playerModule` 示例：

```json
"playerModule": {
  "assembly": "modules/MyPlayerModule.dll",
  "entryType": "MyNamespace.MyProvider",
  "capability": "video-frame-enhancer",
  "supportedPlatforms": ["windows"]
}
```

- 独立进程外部解码器 `playerModule` 可直接省略 `assembly` 与 `entryType`，改为提供 `decoderWorker`（可执行文件放在 `workers/<rid>/` 下，支持 `win-x64`、`win-arm64`、`linux-x64`、`osx-arm64`，严禁夹带任何脚本后缀，Windows 入口须 `.exe`，主程序与同目录全部伴随库每次启动前均实时复核 SHA-256；完整示例见 [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md)）。
- `supportedPlatforms` 可选 `"windows"`、`"linux"`、`"macos"`、`"android"`（省略表示全平台）。
- 托管/原生模块的原生库按 RID 放在 `native/<rid>/` 下（支持 `win-x64`、`win-arm64`、`linux-x64`、`linux-arm64`、`osx-x64`、`osx-arm64`、`android-x64`、`android-arm64`），宿主解析 P/Invoke 时会自动按当前系统和架构在 `native/<rid>/` 中查找；模型权重放 `models/`，着色器放 `shaders/`（`.hlsl`/`.glsl`/`.hook`/`.spv`，≤ 1 MiB）。
- 托管模块编译期引用 `AutoCard.Player.Extensibility.dll`（`Private="false"`，**不要打进包里**，宿主强制共享同一契约身份）。

### 8.2 七种能力与对应接口

| `capability` | 必需权限 | 入口接口 / 运行模式 | 典型用途与参考 |
| --- | --- | --- | --- |
| `object-audio-sink` | `playback.audio.object_output` | `IObjectAudioSinkProvider` / `IObjectAudioOutputSink` | 接收 TrueHD/E-AC-3 等解码后的原始 signed 24-bit 对象 PCM（1..16 路，1..160 样本/帧）与 17 字段 DAMF/ADM 3D 元数据事件；自带 Little-Endian 二进制编解码器 `ObjectAudioBinaryFrameCodec`（魔数 `AOAF`），便于跨进程转发。参考 `assets/plugins/windows-spatial-audio/`。 |
| `ambient-lighting-sink` | `playback.lighting.read` | `IAmbientLightingSinkProvider` / `IAmbientLightingSink` | 接收非阻塞的 `OnLightingFrame(ExtensionAmbientLightingFrame)` 回调（12/7/12/7 四边 RGB 色彩与黑边矩形），直接驱动 USB / BLE / 局域网屏幕条灯。回调线程不能阻塞。 |
| `video-frame-interpolator` | `playback.video.frame_interpolation` | `IVideoFrameInterpolatorProvider` / `IVideoFrameInterpolatorSession` | 接收相邻两帧 `PreviousFrame`/`NextFrame` 与插值时刻 `TimeStep ∈ (0, 1)`，输出中间帧并回传耗时与硬切回退结果。详见 [FRAME_INTERPOLATION_PLUGIN_API.md](../development/FRAME_INTERPOLATION_PLUGIN_API.md) 与 `AutoCard.Plugin.RifeInterpolator`。 |
| `video-frame-enhancer` | `playback.video.enhancement` | `IVideoFrameEnhancerProvider` / `IVideoFrameEnhancerSession` | 支持 **GPU 零拷贝**（Windows D3D11 Shared NT Handle + `IDXGIKeyedMutex` + 同 `AdapterLuid` + `OutputLease` 租约保护）和 **CPU 主机内存** 双路径，完整保留 SDR/HDR PQ/HLG 色彩元信息与热更新参数。参考 `AutoCard.Plugin.VideoEnhancer`。 |
| `external-media-decoder` | `playback.decoder.external` | **纯独立进程 Worker 协议 v1**（免 `assembly`/`entryType`，`workers/<rid>/`） | 任意原生语言实现自定义视频/音频/电影机 RAW 解码；支持命令模式（`probe`/`video`/`audio`/`still`）与常驻 `session` NDJSON RPC（单 PID 热 Seek、热切分档与热调参）、7 种像素格式（含 4 种 `BAYER16_*` 直通宿主 D3D11 GPU 去拜耳 + CPU 精确回退）、自定义扩展名打开/目录队列准入、伴随 DLL 防侧加载与 3 次崩溃熔断。详见 [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md)。 |
| `audio-lyrics-page` | `playback.audio_page` | `IAudioLyricsPageProvider` / `IAudioLyricsPageSession` | 进程内订阅音频歌词页状态/时间轴/富歌词并通过 `IAudioLyricsPageHost` 同步更新主/副屏样式（零嵌入式 WebView）。详见 [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md)。 |
| `custom-cursor-provider` | `appearance.cursor` | `ICustomCursorProvider` | 自定义鼠标指针提供方预留登记（当前版本仅由 `CustomCursorRuntimeRegistry` 记录元数据，不修改运行时光标）。详见 [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md)。 |

> **复合插件支持**：如果一个 `capability: "video-frame-enhancer"` 的入口类**同时实现了 `IVideoFrameInterpolatorProvider`**，并且清单也申请了 `playback.video.frame_interpolation` 权限，宿主会自动把它的画面增强和插帧能力一并注册（官方 `VideoEnhancer` 插件就是这么做的）。

### 8.3 三套纯 C99 原生 ABI 与协议头文件（跨 C / C++ / Rust / Zig）

如果你用 C / C++ / Rust / Zig 写核心推理、渲染或外部解码引擎，不用从零定结构体，直接包含仓库里的标准 C99 头文件：

1. **视频插帧 Native C ABI v1**：[autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h)（所有结构体首字段为 `uint32_t struct_size`）
   - 必需导出：`ac_vfi_get_abi_version`、`ac_vfi_probe`、`ac_vfi_create`、`ac_vfi_interpolate`、`ac_vfi_set_param`、`ac_vfi_reset`、`ac_vfi_destroy`。
2. **视频画面增强 Native C ABI v1**：[autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h)
   - 必需导出：`ac_venh_get_abi_version`、`ac_venh_probe`、`ac_venh_create`、`ac_venh_update_param`、`ac_venh_enhance_gpu`、`ac_venh_release_gpu_slot`、`ac_venh_enhance_cpu`、`ac_venh_reset`、`ac_venh_destroy`。
3. **外部媒体解码器独立进程 Wire Protocol v1**：[autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)
   - 定义 56 字节小端 `ac_extdec_frame_header`（魔数 `ACDF`，C11 编译期 `_Static_assert`）、16 字节 `ac_extdec_clock_packet`、7 种 `ac_extdec_pixel_format`（`BGRA8`/`RGBA16_UNORM`/`RGBA16_FLOAT`/`BAYER16_{RGGB,BGGR,GRBG,GBRG}`）、结构化 `stderr` 错误码 `1001..1006` 与环境变量宏；单行 NDJSON 控制响应硬限 **64 KiB**，`stderr` 单行保留前 **4096 字符**。详情见 [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md)。

**写原生模块的三条实用经验**：
- 宿主已统一处理审片/截帧/暂停/非 1x 倍速/高帧率/连续超时熔断（插帧连续 3 帧超预算自动 5 秒旁路），你只需老实报告 `Capabilities` 和耗时即可；
- C++ 里所有 `extern "C"` 导出函数务必用 `try { ... } catch (...)` 兜住，不要让异常穿过 ABI 边界把播放器直接带崩；
- 进程退出或卸载动态库前，记得先把内部线程池、Vulkan/D3D11 上下文和输出槽干净排空（官方插帧与增强桥接还分别约定了可选清理导出 `ac_vfi_shutdown_runtime` / `ac_venh_release_shared_pools`，避免 Windows `DllMain` 卸载期死锁或访存崩溃）。

---

## 九、AutoCard 工具箱扩展与免代码定制

### 9.1 AutoCard 工具箱扩展（Toolbox API v2.0）

AutoCard 的「工具箱」页面采用松耦合扫描机制：单个工具出错只会变成一张灰色的失败占位卡，不会影响导卡、转码和素材浏览。完整规范见 [TOOLBOX_EXTENSION_SPEC.md](TOOLBOX_EXTENSION_SPEC.md)，可直接编译的最小代码见 [examples/toolbox-sample/](examples/toolbox-sample/)。

#### 放到哪里

AutoCard 在进入工具箱页面时扫描 `<安装目录>/tools/toolbox/`（**目前每次启动仅在首次进入工具箱时扫描一次**，放进新插件后重启 AutoCard 即可看到）：

- **目录清单包（推荐，API v2.0）**：在 `tools/toolbox/<你的目录>/` 放 `toolbox-manifest.json`、入口 `.dll`、可选 `.deps.json`、私有依赖 DLL 和 `.lang.json`。每个目录扩展跑在独立的 `AssemblyLoadContext` 里，不污染主程序依赖。
- **单 DLL 直放（兼容 v1.0）**：无额外私有依赖的小工具可以直接把 `.dll` 和同名的 `.lang.json` 放在 `tools/toolbox/` 根目录。

#### `toolbox-manifest.json` 示例

```json
{
  "$schema": "https://autocard.invalid/schemas/toolbox-manifest.schema.json",
  "schemaVersion": 1,
  "apiMajor": 2,
  "id": "org.example.media-audit",
  "name": "媒体体检",
  "author": "Example Studio",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "entryAssembly": "Example.MediaAudit.dll",
  "entryType": "Example.MediaAudit.MediaAuditTool",
  "supportedPlatforms": ["windows", "linux"],
  "permissions": ["files.pick", "process.bundled", "storage.toolData", "logs.write"],
  "files": {
    "Example.MediaAudit.dll": "替换为实际64位SHA-256"
  }
}
```

> 关键约定：
> - `id` 用反向域名格式，**不能**以 `autocard.tools.` 开头（官方保留前缀）；官方 `AutoCard.Tools.*.dll` 永远最先加载，同 `id` 按先加载者生效。
> - `files` 如果提供了，必须覆盖 `entryAssembly` 并写对 SHA-256（最多 256 项，清单 ≤ 256 KiB，不能指向符号链接）。
> - `entryType` 如果写错了导致程序集里找不到对应类型，加载器会直接跳过而不显示失败卡片，调试时留意核对完整命名空间。

#### 核心接口（`AutoCard.Toolbox` 命名空间）

项目编译期引用安装目录的 `modules/AutoCard.Toolbox.Abstractions.dll`（`Private="false"`），以及同版本 `Avalonia 12.1.2` + `FluentAvaloniaUI 3.1.0`（均设 `ExcludeAssets="runtime"`，**不要把这些宿主 DLL 拷进插件目录**）：

1. **`IToolboxTool`（必填入口，需公开无参构造）**：
   - `Id`（与清单 `id` 保持一致）、`Title`、`Description`、`Glyph`（图标 PUA 字形，如 `"\uE8AB"`）、`Order`（官方占 `0..99`，第三方建议 `100` 起）、`Control CreateView(IToolboxHost host)`。
2. **`IToolboxHost`（宿主传给你的服务）**：
   - `HostApiVersion`（`"2.0"`）、`WindowHandle`、`TopLevel`、`BaseDirectory`、`Localization`
   - `ToolDataDirectory`：本工具专属数据目录 `<DataHome>/toolbox-data/<toolId>`（自动跟随 `AUTOCARD_DATA_HOME`，配置文件和缓存请写这里，别写安装目录）
   - `PickInputPathsAsync(folders, title, ct)`：多选文件或文件夹
   - `FindBundledExecutable(toolName)`：跨平台找随包 `ffmpeg` / `ffprobe`（Windows 自动补 `.exe`）
   - `StartBundledProcessAsync(process, ct)`：通过宿主信任校验和进程树回收机制启动随包工具（必须 `UseShellExecute = false`，会自动纳入关闭回收，**千万别自己按进程名杀 `ffmpeg`**）
   - `WriteLog(level, message)`：写入诊断日志（`Info`/`Warning`/`Error`，自动过滤控制字符并截断到 2,048 字）
   - `TranscodePresets`：只读获取主程序转码预设列表
   - `TranscodeParameterEditor`：直接嵌入主程序同一份转码参数编辑面板（**不要**把它再套进 `ContentDialog`）
3. **`IToolboxToolLifecycle` + `IDisposable`（有耗时任务强烈建议实现）**：
   - 工具视图（`Control`）实现 `HasActiveTask` 和 `CancelActiveTaskAsync(ct)` 后，任务跑着时用户关主窗口会自动弹确认框；用户切走或关窗时宿主先给最多 5 秒取消（关机时 2 秒），再调 `Dispose()`。
4. **`IToolboxLocalizationAware` + `.lang.json`**：
   - 实现 `AttachLocalization(IToolboxLocalization localization)` 即可在读取 `Title`/`Description` 前拿到独立语言对象；同目录 `<程序集名>.lang.json` 会优先覆盖 DLL 内嵌语言资源。
5. **界面适配小提醒**：
   - 宿主把工具页面放在禁横向滚动的 `ScrollViewer` 里，布局要能缩到 580 px 宽，文字开启换行；
   - 卡片颜色用 `DynamicResourceExtension` 绑 `CardBackgroundFillColorDefaultBrush`、`CardStrokeColorDefaultBrush`、`SubtleFillColorSecondaryBrush`，别在构造函数里写死浅色/深色画刷；
   - 主按钮和危险按钮可以直接加样式类 `action-start` 和 `danger-delete`；弹窗用 `FAContentDialog`，禁止在 UI 线程做耗时扫描、解码或 `Thread.Sleep`；
   - **绝对不能修改或删除源相机存储卡里的原始素材**，输出文件请用临时文件写完再原子移动且不覆盖已有文件。

### 9.2 不用写插件也能定制的地方

- **AutoCard 主题同步**：AutoCard 本身没有独立插件管理页，但会自动读取 AutoPlay/AutoLibrary 的 `extensions/state.json`，把你启用的 `.autoplayex` 主题（配色、窗口框、85 个图标槽位、字体）同步过来。注意它只同步原始包里的 `preset.theme`，不同步布局、歌词或用户覆盖。
- **自定义 LUT**：把 `.cube`、`.3dl`、`.dat`、`.m3d`、`.csp` 文件放进 `<安装目录>/tools/lut/`（支持按品牌建子目录；macOS 用户 LUT 在 `<DataHome>/tools/lut/`），AutoCard 和 AutoPlay 都会自动扫到。
- **自定义界面语言**：`<安装目录>/language/*.json` 放着 9 门语言文本，可以直接改或丢进新的 `<语言代码>.json` 文件。
- **自定义字体**：在设置页选择系统字体或外部只读 `.ttf`/`.otf`/`.ttc` 即可，配置存在 `<DataHome>/appearance/ui-font.json`（及 `lyrics-font.json`）。
- **自定义 FFmpeg**：
  - GPL 编码/光盘工具默认独立放在 `tools/ffmpeg-gpl/`，删掉整个目录就会干净回退到系统 8-bit SDR Media Foundation 编码；也可以在 AutoCard 设置页或环境变量 `AUTOCARD_GPL_FFMPEG_DIR` 指向你自己的 GPL FFmpeg 目录；
  - 如果想自行替换 `tools/` 下的 LGPL 共享库，设环境变量 `AUTOCARD_ALLOW_CUSTOM_LGPL=1` 即可放行（仅告警不阻断）。
- **常用命令行参数与环境变量**：
  - `AutoPlay.exe` / `AutoLibrary.exe`：`--no-extensions`（安全启动不加载插件）、`--fullscreen` / `-f`、`--asset-library`、`--asset-library-path <路径>`、`-- <文件...>`（最多 128 个）
  - `AutoLibrary.Server`（无头服务端）：`--data <目录>`、`--show-init-code`、`--healthcheck`、`--trust-certificate <指纹>`、`--revoke-certificate <指纹>`、`--version`、`--about`
  - 常用环境变量：
    - `AUTOCARD_DATA_HOME`：把整套软件的数据、缓存、插件数据、工具箱数据挪到指定目录
    - `AUTOLIBRARY_DATA` / `AUTOLIBRARY_PORT` / `AUTOLIBRARY_MEDIA_ROOTS` / `AUTOLIBRARY_HOST_NAME`：无头服务端数据目录、端口、允许的媒体根目录和广播主机名
    - `AUTOLIBRARY_DOCKER=1`：Docker 局域网免初始化码即启激活（首个局域网建库/恢复的客户端自动认领管理员）；设 `AUTOLIBRARY_REQUIRE_INIT_CODE=1` 可切回传统一次性初始化码
    - `AUTOCARD_MUSICBRAINZ_MIRROR`：自定义 MusicBrainz 公开 HTTPS 镜像根地址
    - `AUTOCARD_GPL_FFMPEG_DIR` / `AUTOCARD_ALLOW_CUSTOM_LGPL=1`：自定义 FFmpeg 路径与 LGPL 替换开关

---

## 十、局域网投屏、DLNA 与内部协议说明

套件里还有几块网络协议，顺带说明哪些是开放标准、哪些属于内部实现，方便你排查联调或判断边界：

- **标准开放协议**：
  - **UPnP / DLNA MediaRenderer 1.0**：AutoPlay 既能搜索控制局域网里的 DLNA 渲染器，也能开启本机 DLNA 接收端（收到远端推送时必须经用户明确确认才开始代理拉流，仅限私网地址，自动防回环/云元数据穿透与 CallStranger）。
  - **局域网 Web 投屏**：提供带会话令牌与可选 HTTPS/密码保护的浏览器端投屏，以及面向老设备的兼容全屏 HTTP 模式。
- **内部私有协议（不承诺第三方兼容）**：
  - **AutoLibrary mTLS RPC**（默认 TCP `23334` + UDP `23335` 局域网发现）：客户端与服务端之间用 TLS 1.2/1.3 双向证书认证（客户端证书要求 ECDSA ≥ 256 bit 或 RSA ≥ 2048 bit），首次连接固定服务端证书 SHA-256 指纹（TOFU）；默认只允许局域网访问（`AllowExternalAccess = false`），密码校验同时按证书指纹和 IP 防爆破。这套协议会随版本迭代演进，外部工具想对接资产库请走 **API v1 回环接口**、**API v3 服务端插件** 或 **多模态推理 HTTP API v1**。
  - **AutoCard 局域网项目/任务同步**（UDP `53000` / `53001`）：同网段用户授权后的局域网协同，同样属于内部协议。

---

## 十一、用 AI 协助开发插件

这套接口就是按“机器可读 Schema + 清晰边界”设计的，用 AI 编程助手（ChatGPT / Claude / Gemini / Cursor / Antigravity 等）来写插件非常顺手。照下面这样做，通常一两轮就能跑起来。

### 11.1 给 AI 喂什么文件最省心

不用把整个仓库丢给 AI，按你要做的插件类型，挑 **2～3 个文件** 发给它就行：

| 插件类型 | 发给 AI 的文件 |
| --- | --- |
| 主题 / 布局 / 歌词 / 控制面板（API v1） | 本指南 + [package.schema.json](package.schema.json) + [examples/soft-player/](examples/soft-player/)（做控制面板再加 [audio-effects.json](../../assets/plugins/audio-effects/panels/audio-effects.json)） |
| 本地回环小工具（歌词、灯效、弹幕、DSP、元数据建议） | 本指南 + [openapi.json](openapi.json) +（涉及歌词加 [LYRIC_API.md](LYRIC_API.md)，涉及元数据加 [metadata.schema.json](metadata.schema.json)） |
| 在线元数据源 / 歌词源（API v2 JS） | 本指南 + [SCRIPT_API_V2.md](SCRIPT_API_V2.md) + [assets/plugins/online-metadata/scripts/main.js](../../assets/plugins/online-metadata/scripts/main.js)（作参考） |
| AutoLibrary 服务端插件（API v3） | 本指南 + [LibraryServerPlugins.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryServerPlugins.cs)（做多模态加 [LibraryMultimodalSearch.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryMultimodalSearch.cs)） |
| 独立 Python 多模态推理服务 | 本指南第七节 + [examples/multimodal-search-python/server.py](examples/multimodal-search-python/server.py) |
| AutoPlay 播放器托管/原生模块（API v4） | 本指南 + 对应的 `Extension*.cs` 接口文件 + 对应的 `autocard_vfi_abi.h` 或 `autocard_venh_abi.h` |
| AutoPlay 外部媒体解码器（API v4 独立进程） | [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) + [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h) + [package.schema.json](package.schema.json) |
| AutoCard 工具箱插件 | 本指南第九节 + [TOOLBOX_EXTENSION_SPEC.md](TOOLBOX_EXTENSION_SPEC.md) + [examples/toolbox-sample/SampleTool.cs](examples/toolbox-sample/SampleTool.cs) |

### 11.2 可直接改着用的提示词模板

**模板 1：做一个 AutoPlay / AutoLibrary 主题包**

```text
请帮我按《AutoCard / AutoPlay / AutoLibrary 开放 API 与插件开发指南》的 API v1 规范，做一个名为「<你的主题名>」的 .autoplayex 主题插件包：
- id: org.example.<slug>，version: 1.0.0，minimumHostVersion: 1.18.5
- 风格要求：<描述配色、明暗模式、圆角、按钮或窗口风格>
- 只申请 appearance.theme 权限，确保 light/dark 的 text 和 secondaryText 对 surface 和 panel 的对比度都 >= 4.5:1
- 给出完整目录文件、manifest.json（严格 camelCase，无注释和尾逗号）以及一段 Python 打包脚本自动计算所有文件的 64 位 SHA-256 并生成 .autoplayex。
```

**模板 2：写一个连接回环 HTTP / SSE 接口的小工具**

```text
请用 Python 写一个独立脚本，连接 AutoPlay / AutoLibrary 的 API v1 本机回环接口，实现：<例如：读取 /v1/playback/lyrics/current 做控制台实时歌词，或订阅 /v1/playback/lighting/stream 控制我的桌面灯带>。
要求：
- 端口和 Bearer Token 从命令行交互或环境变量读取，不硬编码也不打印 Token
- 明确禁用 HTTP 代理直连 127.0.0.1
- 遇到 409 context_changed 重新拉取 /v1/session，遇到 429 主动退避
- 如果用到 POST 请求，必须带 Content-Type: application/json 和标准 UUID 格式的 X-Operation-Id 请求头。
```

**模板 3：写一个 API v2 在线元数据源 / 歌词源**

```text
请按指南中的 API v2（Jint JS 沙箱）规范，为 <目标站点名及 API 文档> 写一个 .autoplayex 脚本插件：
- schemaVersion: 2, apiMajor: 2，权限为 metadata.online、network.request、storage.plugin
- 把需要访问的公开 HTTPS 域名都声明在 script.network 中，若需 API Key 用 script.credentials（不要在脚本里硬编码密钥）
- 只使用冻结宿主对象 AutoCard（request / image / cache / hasCredential / plain / xml / delay / warn），不使用 fetch、eval、Function 或 Node API
- 在 globalThis.plugin 上实现所需方法（含 verifyCredential），并附带打包脚本。
```

**模板 4：写一个 AutoCard 工具箱工具**

```text
请按 AutoCard Toolbox API v2.0 规范（net10.0 / Avalonia 12.1.2 / FluentAvaloniaUI 3.1.0），写一个工具箱扩展：<描述功能，如批量检查视频音轨与色彩空间并导出 CSV>。
要求：
- id 使用 org.example.<name>（不能用 autocard.tools. 前缀）
- 给出 .csproj（宿主契约与 Avalonia/FluentAvalonia 仅编译期引用不拷贝）、toolbox-manifest.json、中英双语 .lang.json 和完整 C# 代码
- 视图实现 IToolboxToolLifecycle 与 IDisposable，支持取消任务
- 调用 ffprobe 必须通过 host.FindBundledExecutable 和 host.StartBundledProcessAsync，不阻塞 UI 线程，绝不修改或删除源文件
- 样式用 DynamicResource 绑定 FluentAvalonia 画刷以自适应浅深色主题。
```

**模板 5：写一个 API v4 独立进程外部媒体解码器（C / C++ / Rust / Zig）**

```text
请按《AutoPlay 外部媒体解码器插件开发指南》（API v4 external-media-decoder / Wire Protocol v1）与 autocard_extdec_protocol.h，为 <目标媒体格式> 编写一个纯独立进程外部解码器 .autoplayex 插件：
- schemaVersion: 4, apiMajor: 4，权限为 playback.decoder.external（如需面板再加 ui.panel），省略 assembly 与 entryType
- Worker 可执行文件与全部私有伴随动态库放在 workers/win-x64/（入口为 .exe，严禁放任何脚本），并全部登记在 manifest.files 的 64 位 SHA-256 中；若匹配 .mxf 必须声明 mxfPictureEssenceUls 或 magicBytes，且保持 fallbackOnly: true
- 直接 #include "autocard_extdec_protocol.h"，实现 probe / video / still（及可选 audio 或 session 常驻 NDJSON 模式，每次响应立即 fflush(stdout)，单行严格 <= 64 KiB）
- 若源为 RAW 传感器数据，直接输出 bayer16_rggb/bggr/grbg/gbrg 帧并附带色彩侧数据 JSON，交由宿主 D3D11 GPU 着色器完成去拜耳
- 给出编译脚本与 Python 打包脚本（presets/default.json 仅写 {"name":"Default"}，不含 theme）。
```

### 11.3 AI 最容易写错的 12 个坑（生成后顺手查一遍）

1. **编造字段或留尾逗号**：`.autoplayex` 的 JSON 解析器严格拒绝未知字段、重复键、注释和尾逗号，写错一个键名整包就载不进去。
2. **忘了算 SHA-256 或漏登记文件**：除了 `manifest.json` 和 `signature.json`，包里多出一个 `README.md` 或 `workers/<rid>/` 下漏登记某个伴随 `.dll` 都会导致整包校验失败或启动被拒。
3. **配色对比度不够 4.5:1**：AI 挑的浅灰次要文字经常过不了 WCAG 检查，最好用脚本顺手算一下相对亮度比。
4. **回环 POST 漏了 `X-Operation-Id` 或走了系统代理**：本地开着代理软件时，Python `requests` / Node 经常会把 `127.0.0.1` 拐去代理导致 502，务必显式关代理。
5. **在 JS v2 里用了 `fetch` / `setTimeout` / `URLSearchParams`**：Jint 沙箱里网络要用 `AutoCard.request`，等待要用 `AutoCard.delay`，不要假定有浏览器或 Node 全局 API。
6. **把宿主 DLL 打进了插件包**：API v3 / v4 不能打入 `AutoCard.Player.Extensibility.dll` / `AutoCard.Library.Protocol.dll` / `AutoCard.Core.dll`；工具箱不能打入 `AutoCard.Toolbox.Abstractions.dll` 和 `Avalonia*` / `FluentAvalonia*`。
7. **把旧版 Schema 里的细节差异忽略掉**：当前 [package.schema.json](package.schema.json) 和 [openapi.json](openapi.json) 已同步全部 26 项权限、27 条回环路径、`externalDecoderWorker`、`audioLyricsPage` 与 `cursorScheme`，但部分增量 DSP 字段（如 30 段 EQ、声道平衡、LUFS、DSD1024）与服务端运行细则仍以本指南和运行时代码为准。
8. **外接多模态 HTTP 服务直接照抄旧 `server.py` 导致 422**：记得按第七节兼容当前 1.18.5 服务端实际发送的 `id`/`mime` 和期望的 `embeddings`/`results`、`text_embed`/`audio_text_embed`。
9. **工具箱插件放进去找不到「刷新」按钮**：当前 AutoCard 每次启动首次进工具箱才扫描，放好文件后直接重启软件即可。
10. **C++ 原生库没拦异常或卸载崩库**：导出函数全部 `try/catch (...)`，并在销毁/退出时按顺序释放 GPU 和线程资源。
11. **外部解码器在 `workers/` 放脚本、漏写 `.mxf` 预筛规则或在 `presets/default.json` 塞了 `theme`**：`workers/` 在全部平台严禁 `.bat`/`.cmd`/`.ps1`/`.sh`/`.py` 等脚本，匹配 `.mxf` 必须填 `mxfPictureEssenceUls` 或 `magicBytes`，未申 `appearance.theme` 时 `default.json` 只能写 `{"name":"Default"}`。
12. **外部解码器 `session` 模式忘记 `fflush(stdout)` 或文本模式写管道**：C/C++ 默认块缓冲会导致宿主等待 NDJSON 响应超时，Windows 下若不走命名管道而误用文本模式 `stdout` 会把 `\n` 改成 `\r\n` 破坏 56 字节 ACDF 帧头。

---

## 十二、相关文档、契约与源码索引

- **专项文档与英文版**：
  - [英文完整开发指南（English Guide）](API_DEVELOPER_GUIDE.en.md) · [英文入口（README.en.md）](README.en.md)
  - [插件体系入口速览（README）](README.md)
  - [实时歌词 API 详解](LYRIC_API.md)
  - [开放音频歌词页接口（`playback.audio_page`）](AUDIO_LYRICS_PAGE_API.md)
  - [自定义鼠标指针预留接口（`appearance.cursor`）](CUSTOM_CURSOR_API.md)
  - [AutoPlay 外部媒体解码器插件指南（API v4 独立进程协议 v1）](EXTERNAL_DECODER_PLUGIN_API.md)
  - [JavaScript 提供方 API v2 详解](SCRIPT_API_V2.md)
  - [第三方元数据字段映射参考](provider-mapping.md)
  - [AutoLibrary 多模态推理 HTTP API v1](MULTIMODAL_INFERENCE_API_V1.md)
  - [AutoLibrary Squeezelite 服务端插件说明](../development/SQUEEZELITE_PLUGIN.md)
  - [AutoPlay 视频插帧插件指南（API v4 / C ABI v1）](../development/FRAME_INTERPOLATION_PLUGIN_API.md)
  - [AutoCard 工具箱扩展规范（API v2.0）](TOOLBOX_EXTENSION_SPEC.md)
- **机器可读契约与 C 头文件**：
  - [openapi.json](openapi.json) · [package.schema.json](package.schema.json) · [metadata.schema.json](metadata.schema.json) · [toolbox-manifest.schema.json](toolbox-manifest.schema.json) · [plugin-catalog.schema.json](plugin-catalog.schema.json)
  - [autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h) · [autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h) · [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)
- **可运行示例与官方参考插件**：
  - [examples/](examples/README.md)（`soft-player`、`toolbox-sample`、`multimodal-search-python`、`build-example.py`、`read-current.py`）
  - 随包参考源码：`assets/plugins/audio-effects/`、`assets/plugins/online-metadata/`、`assets/plugins/video-enhancer/`、`assets/plugins/windows-spatial-audio/`、`assets/plugins/squeezelite-terminal/`、`assets/plugins/multimodal-search/`，以及 `Shared/src/plugins/` 下各对应工程。
