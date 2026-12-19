# AutoPlay / AutoLibrary Official & Community Plugin Repository

这是 **AutoPlay / AutoLibrary** 的官方与社区在线插件目录仓库（`https://github.com/hehedi/AutoPlay-Plugins`）。

客户端（独立 Desktop 版与 Microsoft Store 版）默认直接从 GitHub Pages 拉取静态索引 `https://hehedi.github.io/AutoPlay-Plugins/catalog.v1.json`；Steam 发行版统一走 Steam 创意工坊。

## 两种上架方式（可同时混用）

### 方式 A：文件夹直传（最省事，推荐用于 ≤ 25 MB 的官方与社区插件）
直接将 `.autoplayex` 拖进对应目录提交，**无需创建 Release、无需手写 JSON、无需算 SHA-256**：
- `packages/official/`：官方插件（全部 7 个内置插件均在 25 MB 以内，最大 21.3 MB，可直接用 GitHub 网页拖拽上传）
- `packages/official-store/`：仅限 Microsoft Store 渠道的官方变体（例如商店合规版 `OnlineMetadata.autoplayex`）
- `packages/community/`：小型社区插件直传目录（PR 提交，≤ 25 MB）

提交后 GitHub Actions 会自动读取每个 `.autoplayex` 里的 `manifest.json`、多语言词典与图标，自动生成 `catalog.v1.json` 并把 `.autoplayex` 一起托管在 GitHub Pages 上，软件里几十秒后直接可见并支持一键安装。

### 方式 B：JSON 注册 + GitHub Releases（适用于 > 50 MB 的大体积插件，如多模态 528 MB）
- `registry/official/<plugin-id>.json`：官方大体积插件或额外元数据补充（如多语言标签/简介；若同名插件同时放在 `packages/official/`，会自动以文件夹内的最新 `.autoplayex` 覆盖版本号、大小、SHA-256 和下载地址）。
- `registry/community/<plugin-id>.json`：社区开发者通过 PR 登记 GitHub Release 下载链接。

## 首次启用 GitHub Pages

1. 在仓库 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
2. 将 `packages/official/`、更新后的 `scripts/build_catalog.py` 和 `.github/workflows/publish-catalog.yml` 推送到 `main` 分支。
3. 把 `V:\autoSD\release\Windows\AutoCard\Plugin\*.autoplayex` 全部上传到仓库的 `packages/official/` 目录并提交。
4. 等待 **Actions → Publish Plugin Catalog to GitHub Pages** 变绿后，打开软件「设置 → 插件 → 获取插件」即可看到并一键下载安装。
