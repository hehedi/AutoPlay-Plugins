# JavaScript 提供方 API v2（Jint 沙箱）

> 整套插件规范、打包流程与安全边界见主指南：[AutoCard / AutoPlay / AutoLibrary 开放 API 与插件开发指南](API_DEVELOPER_GUIDE.md)。

API v2 面向在线音乐、影视、歌词与封面资料站扩展。脚本以纯 UTF-8 JavaScript 存放在 `.autoplayex` 包内，由内置 **Jint 4.17.0**（+ Acornima 1.7.0）解释器在沙箱中执行，不用编译，也方便用户直接审阅代码。

仓库里的官方参考源码位于 [assets/plugins/online-metadata/](../../assets/plugins/online-metadata/)。如果你修改了官方参考包，可以用打包脚本重新计算 SHA-256（含分发渠道切换）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/release/Build-OnlineMetadataPlugin.ps1 `
  -OutputDirectory artifacts/plugin-build `
  -DistributionChannel Desktop
```

> 分发渠道差异：`-DistributionChannel` 支持 `Desktop`、`MicrosoftStore`、`Steam`（可用 `-EnableDomesticMusicSources` 显式覆盖）。`Desktop` 独立离线安装包保留全部来源；`MicrosoftStore` 与 `Steam` 打包时会剥离 `scripts/netease.js`、`scripts/qqmusic.js`、对应来源声明（含 `netease`、`qqmusic` 及 `lyricsSources` 中的 `amll`）、10 个关联域名白名单与 `AMLL TTML DB` 署名，并在 `data/channel-flags.json` 写入 `{"enableDomesticMusicSources": false}`。第三方社区插件不受该官方构建开关限制。

---

## 1. 清单（`manifest.json`）配置

API v2 清单使用 `schemaVersion: 2` 和 `apiMajor: 2`，保留 v1 的基本身份字段、`defaultPreset`、`files`、`locales/`、`thirdPartyComponents` 等规则，并增加 `script` 块。

- **权限要求**：必须包含 `"metadata.online"`、`"network.request"`、`"storage.plugin"`；除此之外可按需再从 `ScriptV2` 权限集合里加选（总数 ≤ 9），不能申请 v3 服务端或 v4 播放器原生模块权限。
- **随包默认状态**：手工放入 `Plugin/` 目录的第三方插件不会自动启用；即使带官方 `.bundled.sha256` 侧车的 `com.autocard.online-metadata`，首次随包安装时也保持默认关闭，由用户手动开启后升级才会延续启用状态。移除后保留禁用发现标记，防止下次启动悄悄重新导入。

### `script` 字段说明

| 字段 | 限制与说明 |
| --- | --- |
| `entryPoint`（必填） | `scripts/*.js`，最后加载执行，必须登记在 `manifest.files` |
| `modules` | 最多 **24** 个 `scripts/*.js`，按数组顺序在 `entryPoint` 之前加载，不能与 `entryPoint` 重复；包内 `scripts/` 下的每一个 `.js` 文件都必须出现在 `modules` 或 `entryPoint` 中，单文件 ≤ 512 KiB |
| `musicSources` / `lyricsSources` / `filmSources` | 各最多 **16** 个短标识（1～32 字符，仅 ASCII 字母/数字/`-`） |
| `videoSubtitleSources` | 仅限官方 `com.autocard.online-metadata`（最多 4 项：`thesubtitledb`/`subdl`/`opensubtitles`/`assrt`），走独立 C# 传输层，第三方插件不可声明 |
| `network`（必填，1～48 条） | 每项含小写公网域名 `host`（允许单个通配前缀 `*.example.com`，拒绝 IP 与 `.localhost`/`.local`/`.internal`/`.lan`/`.home.arpa`/`.localdomain`）、`minimumIntervalMilliseconds`（`0..60000`）、`maximumConcurrency`（`1..4`）、可选 `userAgent`（默认 `"AutoCard-Plugin/1.18.5"`） |
| `credentials`（最多 8 条） | 每项含唯一 `id`、`label`（可用 `locales` 键 `credential.<id>.label` 翻译）、精确非通配 `host`（必须原样出现在 `network` 里）、`mode`（`"bearer"` / `"query"` / `"api-key-or-bearer"`）、`queryParameter`（默认 `"api_key"`） |
| `credits`（最多 24 条） | `provider`、`notice`（可为空）、可选 `logoAsset`（仅 `assets/*.png`）、可选 HTTPS `website` 与 `termsUrl`，显示在插件「关于」窗 |

### 凭据加密与网络守卫

- **凭据不进脚本**：用户在设置页填写的密钥在 Windows 上用 DPAPI（`CryptProtectData` / `CurrentUser` + `dpapi:v1:` 前缀）加密存于 `<DataHome>/.../extensions/data/<pluginId>/credentials/`（非 Windows 下权限 `0600`）。脚本只能用 `AutoCard.hasCredential(id)` 查询有没有配置，发起请求时传 `credential: id`，由宿主网络层在发往对应精确 `host` 时自动注入。卸载插件会清理数据目录。
- **防 SSRF 与重定向保护**：请求只允许默认端口 `https://`，建立 TCP 连接前由 `PublicNetworkGuard` 二次核验 DNS 解析出的真实 IP（拦截回环、私网、CGNAT、链路本地、云元数据、6to4/NAT64、ULA 以及 `.nip.io`/`.sslip.io`/`.xip.io`/`.localtest.me`/`.lvh.me` 等重绑定域名，同时兼容用户显式配置的本机代理端口和活跃 VPN 的 `198.18.0.0/15` Fake-IP）。最多跟随 4 次重定向：每跳重查白名单；**携带凭据时直接拒绝跨主机重定向**；无凭据跨主机重定向会剥离 `Referer`；`301/302/303` 会把 `POST` 降为 `GET` 并清空正文。遇到 `429`/`503` 会按 `Retry-After` 退避并最多自动重试 1 次（等待 ≤ 6 秒）。

---

## 2. 宿主注入对象 `globalThis.AutoCard`

脚本运行前，宿主会把临时桥接委托收进闭包并从 `globalThis` 删除，只留下完全冻结的 `AutoCard`、`AutoCard.host` 和 `AutoCard.cache`：

| 成员 | 签名与行为 |
| --- | --- |
| `AutoCard.host` | `{ hostVersion: "1.18.5", apiMajor: 2 }` |
| `AutoCard.request(spec)` | `Promise<{ status, url, text, headers }>`。`spec` 支持 `url`、`method`（`"GET"`/`"POST"`）、`body`（≤256 KiB）、`contentType`、`headers`（最多 8 个，仅允许 `Accept`、`Referer`、`Origin`，后两者也必须通过白名单校验）、`credential`（凭据 `id`）、`timeoutMilliseconds`（`250..18000` ms，默认 18,000）。响应正文上限 4 MiB；响应 `headers` 只透出 `content-type` 和 `retry-after`。 |
| `AutoCard.image(id, url, attribution?, license?)` | `Promise<string>`。下载并校验图片头（PNG / JPEG / WebP，≤ 4 MiB，宽高 `1..2048`），命中插件本地图片缓存时不扣网络配额；登记到本次调用并返回 `id`。 |
| `AutoCard.hasCredential(id)` | `Promise<boolean>`，凭据是否已填且非空 |
| `AutoCard.cache.get(key, resources=true)` | `Promise<{ value, savedUtc, viewedUtc } \| null>`。超过 30 天视为失效；`resources: false` 仅读文字不载入图片 |
| `AutoCard.cache.put(key, value, viewed=false)` | `Promise<boolean>`。原子写入 JSON（≤ 1 MiB）并自动保存 `value` 中引用到的已登记图片（最多 65 张）。磁盘保留上限：快照 48 份 / 24 MiB / 30 天，图片 128 张 / 24 MiB / 30 天 |
| `AutoCard.cache.list(prefix)` | `Promise<Array<{ key, savedUtc, viewedUtc, bytes }>>`，只读索引头 |
| `AutoCard.cache.viewed(key)` | `Promise<void>`，记录查看时间（15 分钟节流） |
| `AutoCard.plain(text)` | 去 HTML 标签与解码实体，返回纯文本（≤ 1 MiB） |
| `AutoCard.xml(text)` | 禁 DTD 的安全 XML 转 JS 对象（≤ 256 KiB，深度 ≤ 32，忽略属性和命名空间） |
| `AutoCard.delay(ms)` | 可取消等待（`0..60000` ms） |
| `AutoCard.warn(code)` | 记一条警告（≤ 128 字符，单次上限 128 条，随结果进入 `warnings`） |

**沙箱执行预算**：单次调用最多 **45 秒**、**128 MiB** 内存、**300 万** 语句、**96** 层递归、**150 ms** 正则超时、**100,000** 数组长度上限、**128 次** 网络请求（`request` 与未命中缓存的 `image` 共用）；返回 JSON 不超过 **16 MiB**。无 `eval`/`Function`/CLR/反射/文件系统权限；插件停用或移除时会立即取消在途任务。

---

## 3. 脚本回调接口 `globalThis.plugin`

入口脚本定义 `globalThis.plugin`，以下 10 个方法接收单个对象参数，返回可 JSON 序列化的值或 `Promise`（模型定义位于 `AutoCard.Library.Protocol` 与 `AutoCard.Core.Abstractions.Media`，属性一律 camelCase，枚举用 camelCase 字符串如 `"release"`、`"recording"`、`"artist"`、`"film"`）：

| 方法 | 输入参数 | 返回值与说明 |
| --- | --- | --- |
| `texts` *(可选)* | `{ language }` | `Record<string, string>`（最多 128 项，键 ≤128、值 ≤2048）；若包内 `locales/*.json` 定义了 `texts.*`，会覆盖同名键 |
| `search` | `{ query, source }` | `LibraryOnlineSearch`：`{ candidates, document, sourceDocuments?, unavailableSources? }` |
| `lookup` | `{ candidate, language }`（按场景可能额外带 `automaticFilm: true`、`lyricsOnly: true` 或 `lightweight: true`） | `LibraryOnlineSnapshot`：`{ provider, candidate, fields, tracks, artists, images: [], documents, coverId, warnings }`。图片引用填 `AutoCard.image` 返回的 `id`，`images` 留空由宿主回填字节。单快照上限：**96 张图 / 26 MiB**、**64 位艺人**、**2,000 首曲目**、**128 个字段**、**128 份原始文档** |
| `cover` | `{ candidate, fullSize? }` | 已登记的图片 `id` 或 `null` |
| `filmSources` | `{}` | 当前可用影视源 ID 数组 `string[]` |
| `searchLyrics` | `{ title, artist, source?, matches? }` | `OnlineLyricsMatch[]`：`[{ id, title, artist, sourceLabel? }]` |
| `readLyrics` | `{ match }` | `OnlineLyricsContent`：`{ lines, translation, timedWords, timedTranslation, ttml?, contributors?, sourceLabel? }` |
| `verifyCredential` | `{ id }` | `boolean`，验证对应凭据是否可用 |
| `refresh` | `{}` | 后台缓存刷新完毕返回 `{}` |
| `markViewed` | `{ provider, id }` | 用户查看条目详情时调用，返回 `{}` |

> 说明：
> - 官方参考插件的 `scripts/strings.js` 已内置 9 种语言文案，其余语言回退英语；插件文案仅进入既有 UI 控件，不会作为 XAML、脚本或路径执行。
> - 「重新匹配库中全部项目」是由用户在资产库中主动触发并确认的宿主任务，确认后只对完整且唯一命中的作品及关联人物应用改动，不会由脚本自行发起批量写库。

---

## 4. 歌词与音乐匹配参考

官方在线元数据插件目前在桌面独立包中支持 **网易云音乐**、**QQ 音乐**、**LRCLIB** 与 **AMLL TTML DB** 四个歌词源（商店/Steam 渠道精简为 LRCLIB）。候选 `id` 带来源前缀，`sourceLabel` 用于界面区分来源；LRCLIB 使用 `AutoLibrary/1.18.5 (https://github.com/hehedi/AutoLibrary)` 标识并保持 1 秒请求间隔，仅采纳带时间轴的 `syncedLyrics` 参与同步预览；保存歌词、固化延迟和写入音频标签由共享歌词流程在用户确认后完成。

内置音乐匹配逻辑会综合比对主标题、来源别名、完整艺术家署名、全半角/日文假名/破折号和版本标记（Live / Instrumental / Remix 等），自动采用还会额外核对曲序、时长和候选唯一性；设计参考了 [Folia 的音乐匹配](https://github.com/chthollyphile/folia-major/blob/main/src/utils/lyrics/matchScore.ts)。
