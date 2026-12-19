# 社区插件投稿指南 / Community Plugin Submissions

在此目录新增 `<plugin-id>.json` 即可提交社区插件 Pull Request。

## 必填约束

1. 文件名与 JSON 内 `id` 一致（例如 `dev.alice.minimal-theme.json`），`id` 必须为反向域名格式且**不得以 `com.autocard.` 开头**。
2. `tier` 固定为 `"community"`。
3. `packages[].downloadUrl` 必须指向公开 HTTPS 的 GitHub Release Asset 地址（禁止提交二进制 `.autoplayex` 到本仓库 Git 历史）。
4. `packages[].sizeBytes` 与 `packages[].sha256` 必须与实际 `.autoplayex` 文件逐字节一致。
5. 如需自定义图标，可放一张 ≤ 64 KiB 的 PNG/JPEG 到 `assets/icons/<plugin-id>.png`，并在 JSON 中填 `"iconPath": "icons/<plugin-id>.png"`。

## 示例模板

```json
{
  "id": "dev.example.minimal-theme",
  "tier": "community",
  "target": "client",
  "category": "theme",
  "name": "Minimal Glass Theme",
  "localizedNames": {
    "zh-CN": "极简毛玻璃主题",
    "en-US": "Minimal Glass Theme"
  },
  "summary": "Clean translucent visual preset for AutoPlay.",
  "localizedSummaries": {
    "zh-CN": "适用于 AutoPlay 的极简半透明外观预设。",
    "en-US": "Clean translucent visual preset for AutoPlay."
  },
  "author": "Example Author",
  "license": "MIT",
  "homepageUrl": "https://github.com/example/minimal-theme",
  "repositoryUrl": "https://github.com/example/minimal-theme",
  "tags": ["theme", "minimal"],
  "releases": [
    {
      "version": "1.0.0",
      "publishedUtc": "2026-12-19T00:00:00Z",
      "apiMajor": 1,
      "minimumHostVersion": "1.18.5",
      "requiresComponents": ["autoplay"],
      "permissions": ["appearance.theme"],
      "packages": [
        {
          "rid": "any",
          "channels": ["Desktop", "MicrosoftStore"],
          "fileName": "MinimalTheme-1.0.0.autoplayex",
          "sizeBytes": 12345,
          "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
          "downloadUrl": "https://github.com/example/minimal-theme/releases/download/v1.0.0/MinimalTheme-1.0.0.autoplayex"
        }
      ]
    }
  ]
}
```
