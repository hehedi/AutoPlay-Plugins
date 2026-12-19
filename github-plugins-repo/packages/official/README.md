# 官方插件直传目录（免建 Release、免手改 JSON）

直接将构建好的官方 `.autoplayex` 文件上传到此目录（单文件 ≤ 25 MB 支持 GitHub 网页直接拖拽上传，≤ 100 MB 支持 `git push`）：

- 提交后 GitHub Actions 会自动解析包内 `manifest.json`、多语言名称/简介与图标、自动计算大小与 SHA-256，并通过 GitHub Pages 直接发布下载地址。
- 后续插件升版只需**直接覆盖此目录下的 `.autoplayex` 文件**，无需手动修改 JSON 或创建 Release。
- `OnlineMetadata.autoplayex` 放入此目录会自动限定 `Desktop` 渠道；如需为 Microsoft Store 提供已剥离网易云/QQ 音乐的商店版，请将商店版 `OnlineMetadata.autoplayex` 放入 `packages/official-store/`。
- 超过 100 MB 的超大模型插件（如多模态检索 528 MB）受 GitHub 单文件上限限制，仍通过 `registry/official/<id>.json` + GitHub Releases 发布。
