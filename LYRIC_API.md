# 实时歌词接口

AutoPlay 与 AutoLibrary 复用插件设置页授权的回环 API。请求须同时具有 session.read 和 playback.subtitles.read，使用设置中显示的临时端口与扩展 Bearer 令牌。响应为 UTF-8 JSON，禁止 HTTP 缓存。

| GET 路径 | 内容 |
| --- | --- |
| /v1/playback/lyrics | 第一页歌词及实时状态 |
| /v1/playback/lyrics/page/{page} | 从零开始的页序号，每页最多 32 行 |
| /v1/playback/lyrics/current | 当前行及当前词。播放中轮询这个端点 |

响应包含 sessionToken 和 data。未打开音频时 data 为 null。音频没有已选歌词时 total 为 0，lines 为空。关闭歌词显示后 enabled 为 false。切歌过程中收到 409 时重新读取第一页。sessionToken 或 lyricId 改变时清除旧页。

时间均以秒计。positionSeconds 和 durationSeconds 相对当前播放条目，clipStartSeconds 是条目在整曲中的起点，delaySeconds 为正表示延后。整曲歌词位置等于 positionSeconds + clipStartSeconds − delaySeconds。currentLine 和 currentWord 从零开始，-1 表示未命中。wordProgress 为当前词的 0～1 进度。暂停及拖动后的查询反映实际播放位置。

每行含 index、start、end、text、translation 和 words，未提供句尾且没有下一行时 end 为空。每个词的 start、end 为绝对时间，from、length 为原文的 UTF-16 偏移和长度。没有逐字时间的原文返回空词数组。每行返回最多 512 个原文或译文 UTF-16 单元及 128 个词；truncated 标出截断。越过最后一页返回空数组。请在限频内轮询，遇到 429 时延后请求。[OpenAPI 响应结构](openapi.json)

例如，一行原文在 33.920 秒开始，三个词分别在 33.920、34.620 和 35.190 秒进入，最后一个词在 38.180 秒结束。整曲播放且没有偏移时，35.190 秒的 currentWord 为 2，38.180 秒起该行不再是当前唱句；下一句尚未开始时 lines 为空。想读取完整歌词页时可分别请求首页和后续页，读到所有 total 行即可停止。现有的[本机只读请求示例](examples/read-current.py)也适用于这些端点，将其中的请求路径改为 /v1/playback/lyrics/current 即可。

行、逐字时间轴和剪辑起点的设计参考了 [Folia 歌词 API](https://github.com/chthollyphile/folia-major/blob/main/docs/lyric-api.md)。两者使用各自的授权、地址和字段约定。

> **进阶完整音频歌词页与主/副屏对齐**：如果你还需要专辑封面二进制流、音频波形、自适应调色板、TTML 注音/双人对唱/间奏空隙、SSE 实时推送以及与副屏克隆窗口（DisplayClone）同步的声明式样式覆盖（零嵌入式 WebView），请参阅 [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md)（权限 `playback.audio_page`，OpenAPI v1.4.0）。
