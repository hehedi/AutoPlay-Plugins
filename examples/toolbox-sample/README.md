# AutoCard 工具箱第三方扩展示例（`toolbox-sample`）

本目录提供一个最小可参考的 AutoCard 工具箱第三方扩展模板，演示：
- 实现 `IToolboxTool` + `IToolboxLocalizationAware`
- 通过 `IToolboxHost` 选择文件、跨平台定位随包 `ffprobe`、经受控进程边界 `StartBundledProcessAsync` 执行并记录诊断日志
- 实现 `IToolboxToolLifecycle` 与 `IDisposable`，接入 AutoCard 窗口关闭确认与子进程安全回收
- 使用 `toolbox-manifest.json` 隔离目录部署

完整规范请参阅 [TOOLBOX_EXTENSION_SPEC.md](../../TOOLBOX_EXTENSION_SPEC.md) 与 [toolbox-manifest.schema.json](../../toolbox-manifest.schema.json)。
