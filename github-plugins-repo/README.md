# AutoPlay / AutoLibrary Official & Community Plugin Repository

这是 **AutoPlay / AutoLibrary** 的官方与社区在线插件目录仓库（`https://github.com/hehedi/AutoPlay-Plugins`）。

客户端（独立 Desktop 版与 Microsoft Store 版）默认直接从 GitHub Pages 拉取静态索引 `https://hehedi.github.io/AutoPlay-Plugins/catalog.v1.json`，并从 GitHub Releases 下载 `.autoplayex` 安装包；Steam 发行版统一走 Steam 创意工坊。

## 仓库结构

```text
.
├── catalog.schema.json                # 目录 JSON Schema（draft 2020-12）
├── registry/
│   ├── official/                      # 官方插件声明（仅维护者修改）
│   └── community/                     # 社区插件投稿（通过 Pull Request 提交）
├── assets/icons/                      # 受控尺寸插件列表图标（PNG/JPEG，≤ 64 KiB）
├── scripts/
│   ├── build_catalog.py               # 聚合 registry -> dist/catalog.v1.json
│   └── validate_pr.py                 # PR 自动化校验（下载并核对 manifest 与 SHA-256）
└── .github/workflows/
    ├── validate-pr.yml                # 社区 PR 自动验包
    └── publish-catalog.yml            # 合并 main 后自动发布至 GitHub Pages
```

## 首次启用 GitHub Pages

1. 将本模板目录中的所有文件推送到 `https://github.com/hehedi/AutoPlay-Plugins` 的 `main` 分支。
2. 在仓库 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
3. 将对应版本的 `.autoplayex` 文件上传至仓库的 **Releases**（Tag 与 `downloadUrl` 对齐；`OnlineMetadata` 需分别上传 Desktop 与 MicrosoftStore 两个变体）。
4. 合并后 `publish-catalog.yml` 会自动发布：
   - 索引地址：`https://hehedi.github.io/AutoPlay-Plugins/catalog.v1.json`
   - （可选）本地签名发布：在本地已配置官方 CNG 密钥的机器运行 `scripts/release/Build-PluginCatalog.ps1 -CatalogRepoRoot <本地克隆路径> -Sign`，将生成的 `catalog.v1.sig.json` 随目录发布以支持官方镜像源验签。

## 社区开发者如何投稿插件

1. 在你自己的 GitHub 仓库发布 Release，上传打包好的 `.autoplayex` 文件（单文件 ≤ 16 MiB；原生视频模块 ≤ 64 MiB；服务端多模态 ≤ 2 GiB）。
2. Fork 本仓库，在 `registry/community/` 新增 `<你的插件ID>.json`（参考 `registry/community/README.md`）：
   - `tier` 必须为 `"community"`；
   - `id` 不得使用官方保留前缀 `com.autocard.*`；
   - `downloadUrl` 必须为公开 HTTPS 链接，且 `sizeBytes`、`sha256`、`version`、`permissions`、`minimumHostVersion` 须与 `.autoplayex` 内 `manifest.json` 完全一致。
3. 提交 Pull Request，等待 `validate-pr.yml` 自动下载并核验包体通过，审核合并后即自动出现在软件的「设置 → 插件 → 获取插件」中。

## 安全机制说明

- **官方与社区严格隔离**：客户端绝不因目录声明的 `tier` 而跳过安全检查。所有 `.autoplayex` 下载后都会经过完整 SHA-256 校验、ZIP 结构审计与内置 ECDSA P-256 官方公钥验签；未含官方签名的社区包一律弹出二次安全确认提示。
- **镜像源强验签**：用户在客户端配置的官方加速镜像必须附带且通过 `catalog.v1.sig.json` 官方公钥验签，防止镜像被篡改。
