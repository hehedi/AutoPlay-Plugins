# 第三方资料字段映射建议

本表是接口设计参考，不是已接入的平台列表。本表不触发联网或授予权限；实际提供方请求与凭据保存由已启用插件及用户授权控制，见SCRIPT_API_V2.md，不发送库目录、不替第三方调用方处理其服务许可。以下映射是本项目的设计选择；平台字段仍以链接的官方规范为准。核对日期：2026-11-05。

| 平台 | 常用来源字段 | 建议目标 |
| --- | --- | --- |
| AniList | title、synonyms、description、startDate/endDate、genres、format、status、episodes、duration、studios、staff、characters、averageScore、id/idMal | title/originalTitle/aliases、overview、releaseDate/endDate、genres、format/status、totalEpisodes、editorialRuntimeSeconds、studios/credits、ratings、externalIds |
| TVmaze | name、summary、premiered/ended、genres、language、runtime/averageRuntime、rating、externals、嵌入的 cast/crew、season/episode 信息 | title、overview、releaseDate/endDate、genres、languages、editorialRuntimeSeconds、ratings/externalIds、credits、season/episode/totalSeasons/totalEpisodes |
| Cinemeta / Stremio meta | name、description、releaseInfo/released、genres、runtime、imdbRating、director、cast、videos、id | title、overview、year/releaseDate、genres、editorialRuntimeSeconds、ratings、credits、episode 信息、externalIds |
| OMDb | Title、Year、Released、Genre、Director、Writer、Actors、Plot、Language、Country、Awards、Ratings、Runtime、imdbID、Season/Episode/totalSeasons | title、year/releaseDate、genres、credits、overview、languages/countries、ratings、editorialRuntimeSeconds、externalIds、season/episode/totalSeasons |
| TMDB | title/name、original_title/original_name、overview、release_date/first_air_date/last_air_date、genres、production_companies、production_countries、spoken_languages、credits、external_ids、vote_average/vote_count、runtime/episode_run_time、seasons/episodes | title/originalTitle、overview、releaseDate/endDate、genres、studios/countries/languages、credits、externalIds、ratings、editorialRuntimeSeconds、剧集编号与总数 |

来源：[AniList Media](https://docs.anilist.co/reference/object/media)、[TVmaze API](https://www.tvmaze.com/api)、[Stremio Meta 规范](https://github.com/Stremio/stremio-addon-sdk/blob/master/docs/api/responses/meta.md)、[OMDb 参数](https://www.omdbapi.com/)、[OMDb 模式](https://www.omdbapi.com/swagger.json)、[TMDB OpenAPI](https://developer.themoviedb.org/openapi/tmdb-api.json)。

## 归一化规则

- 标题按用户需要选择本地化标题；原语标题单独保存，罗马字、英文和其它别名可放 aliases。多语言字段没有可靠值时省略，不能拿文件名覆盖已确认标题。
- 日期保留来源精度：只有年则 YYYY，只有年月则 YYYY-MM，完整日期才用 YYYY-MM-DD。AniList 的模糊日期不能补成虚构的 1 月 1 日。AniList 的 season 是季度枚举，不能直接写入本 API 的剧集季号整数。
- description/summary/Plot 转为纯文本；不在 UI 中执行 HTML、脚本、链接或样式。平台的空值、“N/A”或未知值通常应省略，不自动清空原资料。
- 演职员按稳定 `role` 归类：常用如 `actor`、`director`、`writer`、`producer`、`studio`、`composer`、`artist`、`albumArtist`、`lyricist`、`conductor`、`performer`、`photographer` 等，当前规范共开放 **41 种标准工种**（完整枚举见 [metadata.schema.json](metadata.schema.json)）。不在列表内的细分工种先由资料工具归并，不传任意内部类型。角色名放 `character`，排序放 `order`。
- ratings 是外部评分，不是用户收藏星标。把来源、数值、量程和可选票数一起保留；例如 8.2/10 与 82/100 不应混淆。奖项 Awards 没有专用 v1 字段，不伪装成评分或认证；可由用户决定是否并入文字介绍。
- externalIds 只放标识，例如 imdb: tt1234567、tmdb: 12345、tvmaze: 123、anilist: 123。不要放完整 URL、凭据或图片路径。
- 平台分钟转换为秒后写 editorialRuntimeSeconds；它是编辑性资料，不能覆盖服务端实际分析的正片时长。剧集单集时长不能直接当全集时长，菜单/花絮不加入本机正片统计。超过 v1 单项范围或无法可靠确定时省略。
- format 是编辑性发行类型，例如 TV、OVA、Movie；不是源文件的 FLAC、HEVC、HDR 或分辨率检测结果。技术规格不可写。
- 海报、背景、预告 URL 与人物照片不在 v1 元数据建议中开放。扩展包的静态图片只作为安装时检查的主题资源，不是任意网络抓图入口。
- 每次只提出当前对象的稀疏改动，带上该次 metadataVersion。用户可逐字段拒绝。库里其它歌曲、整专、整季不能因相似标题被无条件批量覆盖。

## 后续提供方适配

资料工具应自己完成关键词查询、候选身份消歧、速率限制和来源条款检查，再提交当前对象建议。API 不提供“相信某个平台即可自动应用”的绕过入口。新增平台不应要求修改核心数据库结构或把其响应对象直接序列化进内部实体；先映射到当前规范开放的 **58 个可写编辑性字段**（详见 [metadata.schema.json](metadata.schema.json)），不支持的内容等待未来版本的明确契约。
