# 开放音频歌词页接口（Audio Lyrics Page API）

> **适用版本**：AutoPlay / AutoLibrary **1.18.5**（OpenAPI `1.4.0` · `apiMinor = 4`）
> **架构声明**：AutoCard / AutoPlay **不内置 WebView、嵌入式浏览器或任意 HTML/CSS/JS 渲染引擎**。
> - **外部 Web 风格插件**：通过本机回环 HTTP + SSE（或 API v4 进程内提供方）订阅完整音频歌词页状态、封面与实时时钟，由插件自己的本地服务/浏览器窗口完成自由渲染；同时回环服务继续保持严格 `403 cross_origin_denied`（拒绝任意浏览器跨源直连）。
> - **原生主播放器与副屏克隆对齐**：通过声明式 `audioLyricsPage`（支持受限白名单 `--ap-*` 变量令牌）或 `POST /v1/playback/audio-page/style`，即可原子同步调整**主播放器（`MainPlayer`）与所有副屏克隆窗口（`DisplayCloneWindow`）**的布局、背景、封面、元数据、歌词排版与进度条外观，且自动保持副屏物理 DPI 字号基准（`IsProjectedDisplay`）。

---

## 一、权限、能力与共存规则

| 项 | 值 | 说明 |
| --- | --- | --- |
| 权限标识 | `playback.audio_page` | 适用于 API v1 与 API v4 清单；**不占用全局外观主题互斥锁**，可与 `WindowsXpTheme` 等全局主题插件同时启用而不互相顶掉 |
| API v4 能力 | `audio-lyrics-page` | 实现 `AutoCard.Player.Extensibility.IAudioLyricsPageProvider`（纯 `net10.0`，零 Avalonia/AutoCard 引用） |
| 兼容读取权限 | `session.read` + `playback.subtitles.read` | 无 `playback.audio_page` 时也可只读 `/v1/playback/audio-page`、`/stream` 与 `/lyrics`；读取 `/artwork`、`/waveform` 需 `playback.audio_page` 或 `session.read`；调用 `/style` 需 `playback.audio_page` 或 `appearance.lyrics` |
| 扩展包文件 | `audio-pages/*.json`（≤128 KiB） | 须在 `manifest.files` 中登记 SHA-256，并在 `preset.audioLyricsPageFile` 引用（与内联 `preset.audioLyricsPage` 二选一） |

---

## 二、回环 HTTP 与 SSE 端点（`127.0.0.1:<port>`）

所有端点均须携带 `Authorization: Bearer <token>`，并校验本机 `Host`、拒绝任何浏览器 `Origin` 头（`403 cross_origin_denied`）。`GET /v1/capabilities` 返回 `apiMinor: 4` 及 `audioLyricsPage` 能力摘要（包含 `supportsDisplayCloneAlignment: true` 与 `embeddedWebView: false`）。

| 端点 | 方法 | 权限 | 说明 |
| --- | --- | --- | --- |
| `/v1/playback/audio-page` | `GET` | `playback.audio_page` 或（`session.read` + `playback.subtitles.read`） | 读取完整 `ExtensionAudioLyricsPageSnapshot` JSON（含曲目、去路径 `mediaId`、封面摘要、播放时钟、背景/墨迹/强调色调色板、当前与下一句歌词、同时演唱多行索引、间奏倒计时进度、波形、主/副屏 `surfaces[]` 与当前生效样式） |
| `/v1/playback/audio-page/stream` | `GET` | 同上 | SSE 实时推送流（`text/event-stream`，独立上限 **4** 条并发流，15 秒保活注释，5 秒写超时）：`event: state`（首次建连及曲目/配色/表面拓扑变化）、`event: timeline`（约 15–20 Hz 节流时钟与逐字进度）、`event: lyrics_changed`、`event: style_changed` |
| `/v1/playback/audio-page/lyrics` | `GET` | `playback.audio_page` 或 `playback.subtitles.read` | 读取完整富歌词文档第 0 页（每页上限 **100** 行），完整保留 TTML/LRC 译文、注音（罗马音/拼音）、逐字时间区间、注音逐字区间、双人对唱角色/左右方位、背景和声与前奏/间奏空隙 |
| `/v1/playback/audio-page/lyrics/page/{page}` | `GET` | 同上 | 分页读取第 `page` 页（从 0 开始，每页最多 100 行） |
| `/v1/playback/audio-page/artwork` | `GET` | `playback.audio_page` 或 `session.read` | 返回当前曲目的原始或重编码二进制专辑封面（`image/png` 或 `image/jpeg`，≤ 4 MiB），附带 `ETag: "<artworkId>"` 与 `Cache-Control: no-store`；无封面返回 `404` |
| `/v1/playback/audio-page/waveform` | `GET` | `playback.audio_page` 或 `session.read` | 返回降采样归一化音频波形（`durationSeconds`、`loadedFraction`、最多 256 个 `0..1` 浮点峰值）；无波形返回 `404` |
| `/v1/playback/audio-page/style` | `POST` | `playback.audio_page` 或 `appearance.lyrics` | 需携带 `X-Operation-Id`（UUID），正文 ≤ 32 KiB：`{ "sessionToken": "...", "clear": false, "style": { ... } }`；校验后同步应用至主播放器与全部活跃/后续新开的副屏克隆窗口。传 `clear: true` 恢复预设或宿主默认样式 |

### 扩展播控命令（需 `playback.control`）

`POST /v1/commands` 在原有 `play`、`pause`、`seek`、`volume`、`previous`、`next` 基础上，音频会话现同步支持：

- `toggle-lyrics`：切换歌词显示/隐藏
- `show-lyrics`：显示歌词
- `hide-lyrics`：隐藏歌词

---

## 三、声明式 `audioLyricsPage` 与受限 `webStyle` 变量白名单

`preset.audioLyricsPage`（或 `audio-pages/*.json` / `POST /v1/playback/audio-page/style`）完整结构见 [package.schema.json](package.schema.json) `$defs/audioLyricsPage`：

- `applyToDisplayClone`（默认 `true`）：是否将样式同步至所有副屏克隆窗口。
- `displayCloneOverride`（可选，最多嵌套 1 层）：为副屏克隆窗口指定独立覆盖（例如副屏隐藏进度条或切换 `lyrics-only`）。
- `layout`：`mode`（`auto | cover-left | lyrics-left | stacked | centered | lyrics-only | cover-only | custom`）、`coverRect` / `detailsRect` / `lyricsRect` / `progressRect`、`safeAreaAspect`（`auto | 21:9 | 16:9 | none`）、`verticalSafeMarginPercent`（`0..18`）、`columnGapDip`（`0..96`）。
- `background`：`mode`（`artwork-adaptive | solid | gradient | image`）、`color`、`gradientColors`（2–5 项）、`gradientAngle`、`backgroundAsset`（须为包内已登记 `assets/*.png|jpg|jpeg`）、`opacity`、`dimOnPauseOpacity`、`motionEnabled`。
- `artwork`：`visible`、`cornerRadius`（`0..64`）、`shadowOpacity`、`maxScale`（`0.4..1.4`）。
- `metadata`：`showTitle` / `showAlbum` / `showArtist` / `showFormat`、`alignment`（`auto | left | center | right`）、`titleScale`、`subtitleScale`、`color`、`secondaryColor`。
- `lyrics`：`fontSize`（留空时主屏自适应且**副屏保留物理 DPI 投射字号**）、`fontFamily`、`lineSpacing`、`weight`、`alignment`（`auto` 保留双人对唱左右分侧）、`inactiveOpacity`、`animation`、`easing`、`durationMilliseconds`、`activeColor`、`inactiveColor`、`activeScale`（`1.0..1.35`）、`translationScale`、`romanizationScale`、`blurInactive`、`edgeFadeTopPercent` / `edgeFadeBottomPercent`。
- `progress`：`visible`、`style`（`waveform | bar | hidden`）、`opacity`（`0.1..1.0`）、`widthFraction`（`0.3..1.0`）、`bottomOffsetPercent`（`1..18`）、`activeColor`、`inactiveColor`。
- `webStyle.variables`：最多 **32** 个键值对，键必须匹配 `^--[a-z0-9-]{1,40}$`，值严格限制为安全颜色（`#RRGGBB`/`#AARRGGBB`）、有界尺寸（`px`/`rem`/`%`/`deg`）、字体族名或安全枚举令牌；**任何原始 CSS 规则、HTML、JS、`url(...)`、`@import`、分号/花括号/引号均会被直接拒绝（HTTP 400）**。

标准原生映射令牌（同时原样透传给外部 Web 渲染器）：

| 变量名 | 原生映射目标 |
| --- | --- |
| `--ap-bg` | 纯色背景色（当 `background.mode` 为默认 `artwork-adaptive` 且未显式指定颜色时） |
| `--ap-fg` | 元数据主文字色与歌词高亮色兜底 |
| `--ap-accent` | 音频强调色与进度条已播色兜底 |
| `--ap-lyric-active` / `--ap-lyric-inactive` | 歌词当前行 / 非当前行配色 |
| `--ap-lyric-font` / `--ap-lyric-size` | 歌词字体族与字号（`12px`–`64px`） |
| `--ap-cover-radius` | 专辑封面圆角半径（`0px`–`64px`） |
| `--ap-progress-active` / `--ap-progress-inactive` | 进度条/波形已播与未播颜色 |
| `--ap-stage-gap` | 分栏间距（`0px`–`96px`） |

---

## 四、API v4 进程内提供方（`audio-lyrics-page`）

C# 扩展仅引用纯 `net10.0` 契约库 `AutoCard.Player.Extensibility`，实现：

- `IAudioLyricsPageProvider`（`Capability => "audio-lyrics-page"`）
- `IAudioLyricsPageSession : IAsyncDisposable`（接收 `OnSnapshot`、`OnTimelineTick`、`OnLyricsDocumentChanged`）
- 通过宿主注入的 `IAudioLyricsPageHost` 读取快照、分页歌词、二进制封面、波形、下发样式或受限播控命令。

当没有任何 SSE 订阅者且没有任何已启用的 `audio-lyrics-page` v4 会话时，宿主不启动时间轴推送定时器，保持**零运行时开销**。
