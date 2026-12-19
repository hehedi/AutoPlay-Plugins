# AutoCard 工具箱第三方扩展开发规范（API v2.0）

本规范基于 AutoCard 现行开放契约（`AutoCard.Toolbox.Abstractions`）以及随包工具（「在线导入」`autocard.tools.online-ingest` 与「快捷格式转换」`autocard.tools.format-convert`）制定，面向希望为 AutoCard「工具箱」页面开发独立功能工具的第三方开发者。

- 宿主语义版本：`1.18.5`（目标运行时 `.NET 10.0` / SDK `10.0.400`）
- 界面框架版本：Avalonia `12.1.2` + FluentAvaloniaUI `3.1.0`
- 工具箱扩展 API 版本：`2.0`（完全向后兼容 `1.0`）
- 统一安全与开放 API 指南：[API_DEVELOPER_GUIDE.md](API_DEVELOPER_GUIDE.md)
- 清单 Schema：[toolbox-manifest.schema.json](toolbox-manifest.schema.json)
- 最小可参考示例：[examples/toolbox-sample/](examples/toolbox-sample/README.md)

---

## 1. 架构定位与边界

AutoCard 的工具箱采用**松耦合发现 + 故障隔离**机制：

- 主程序不静态引用任何具体工具插件；单个工具 DLL 损坏、清单校验失败、版本不兼容或构造抛出异常时，仅在工具箱列表显示灰色“加载失败”占位卡片，**绝不影响**导卡、转码、素材浏览器等核心主功能。
- **内置工具与第三方工具的分层参考**：
  1. **宿主托底工具（如「在线导入」`AutoCard.Tools.OnlineIngest`）**：强依赖主程序导卡引擎、存储卡监听与任务队列，因此工具箱 DLL 仅提供入口元数据，视图由宿主 `IToolboxHost.TryCreateHostProvidedView` 创建。
  2. **独立功能工具（如「快捷格式转换」`AutoCard.Tools.FormatConvert`）**：推荐的第三方开发范式——只引用 `AutoCard.Toolbox.Abstractions.dll`（及匹配版本的 Avalonia / FluentAvalonia），通过 `IToolboxHost` 复用宿主文件选择器、随包 `ffmpeg`/`ffprobe`、只读转码预设、嵌入式转码参数面板、独立数据目录与进程生命周期托管。

---

## 2. 两种部署形态

AutoCard 在每次启动首次进入「工具箱」页面时扫描 `<AutoCard安装目录>/tools/toolbox/`（界面目前没有单独的刷新按钮，放入或更新扩展后重启 AutoCard 即可生效），支持以下两种部署形态：

### 形态 A：目录清单扩展包（推荐，API v2.0）

适用于携带私有依赖 DLL、原生库、图标或多语言文件的第三方工具：

```text
<AutoCard安装目录>/
  tools/
    toolbox/
      org.example.media-audit/
        toolbox-manifest.json          # 必需：扩展清单与可选 SHA-256 校验表
        Example.MediaAudit.dll         # 必需：实现 IToolboxTool 的入口程序集
        Example.MediaAudit.deps.json   # 推荐：供 AssemblyDependencyResolver 解析私有依赖
        Example.MediaAudit.lang.json   # 可选：外置多语言文件（优先于 DLL 内嵌语言资源）
        PrivateHelper.dll              # 可选：插件私有依赖（隔离加载，不污染主程序）
```

**加载隔离规则**：
- 每个清单扩展在独立的 `AssemblyLoadContext`（`ToolboxExtensionLoadContext`）中加载，通过 `AssemblyDependencyResolver` 解析自身私有托管与原生依赖；
- 宿主共享契约与 UI 框架程序集（`AutoCard.Toolbox.Abstractions`、`AutoCard.Core`、`AutoCard.UI.Common`、`Avalonia*`、`FluentAvalonia*`、`SkiaSharp*`）强制回落至默认加载上下文，避免跨上下文类型不匹配。

### 形态 B：单 DLL 直放兼容模式（API v1.0 兼容）

适用于无额外第三方依赖的轻量工具（与现有 `AutoCard.Tools.FormatConvert.dll` 一致）：

```text
<AutoCard安装目录>/
  tools/
    toolbox/
      Example.SimpleTool.dll
      Example.SimpleTool.lang.json     # 可选；省略时读取 DLL 内嵌 *.lang.json
```

> 扫描与去重规则：扫描器先加载 `<toolbox>` 根目录下的单 DLL（官方 `AutoCard.Tools.*.dll` 排最前，其余按文件名排序），再按目录名顺序扫描各子目录下的 `toolbox-manifest.json`；相同 `Id` 保留先加载的条目。`toolbox-manifest.json` 禁止使用 `autocard.tools.*` 官方前缀（清单校验与 Schema 均会拦截），文件限制 UTF-8 ≤ 256 KiB、JSON 深度 ≤ 16、`files` ≤ 256 项且不能是重解析点（`ReparsePoint`）。如果指定了 `entryType` 但在入口程序集里找不到对应类型，加载器会跳过该目录而不显示失败卡片，请核对完整命名空间与类型名。
>
> 注：当前版本的 `permissions` 字段用于清晰声明和审核工具用途，运行时尚未在 UI 展示或做单独开关拦截；真正强制落地的隔离由 `IToolboxHost` 边界（文件/进程/数据目录/日志校验）保证。

---

## 3. 清单规范（`toolbox-manifest.json`）

清单必须为 UTF-8 JSON 对象，严格遵守 [toolbox-manifest.schema.json](toolbox-manifest.schema.json)。

### 3.1 字段定义

| 字段 | 必需 | 类型 | 说明 |
| --- | --- | --- | --- |
| `schemaVersion` | 是 | `integer` | 固定为 `1`。 |
| `apiMajor` | 是 | `integer` | 目标扩展 API 主版本，支持 `1` 或 `2`；超出宿主支持上限时拒绝加载。 |
| `id` | 是 | `string` | 反向域名唯一标识，匹配 `^[a-z0-9]+(?:[.-][a-z0-9]+)+$`，最长 80 字符；严禁使用 `autocard.tools.*` 官方前缀。 |
| `name` | 是 | `string` | 扩展名称。 |
| `author` | 否 | `string` | 作者或组织名称。 |
| `version` | 是 | `string` | 三段语义版本 `Major.Minor.Patch`（每段 `0..9999`）。 |
| `minimumHostVersion` | 是 | `string` | 要求的最低 AutoCard 版本（如 `1.18.5`）；低于要求时拒绝加载并提示。 |
| `entryAssembly` | 是 | `string` | 入口 `.dll` 的相对路径（正斜线，禁止绝对路径、`..` 穿越或盘符冒号）。 |
| `entryType` | 否 | `string` | 显式指定实现 `IToolboxTool` 的完整类型名；省略时扫描入口程序集内所有公开非抽象实现。 |
| `supportedPlatforms` | 否 | `string[]` | 枚举值 `windows` / `linux` / `macos`；省略表示跨平台。 |
| `permissions` | 否 | `string[]` | 声明本扩展所使用的宿主能力（见下表）。 |
| `files` | 否 | `object` | 相对路径 → 64 位十六进制 SHA-256 映射；提供时必须覆盖 `entryAssembly`，启动前逐项校验。 |

### 3.2 能力权限声明表

| 权限标识 | 说明 |
| --- | --- |
| `files.pick` | 调用 `IToolboxHost.PickInputPathsAsync` 或 `TopLevel.StorageProvider` 选择本机文件/目录 |
| `process.bundled` | 调用 `IToolboxHost.FindBundledExecutable` 与 `StartBundledProcessAsync` 启动随包 `ffmpeg`/`ffprobe` |
| `transcode.presets` | 通过 `IToolboxHost.TranscodePresets` 只读获取主程序转码预设 |
| `transcode.panel` | 通过 `IToolboxHost.TranscodeParameterEditor` 嵌入主程序转码参数面板 |
| `storage.toolData` | 在 `IToolboxHost.ToolDataDirectory` 专属目录内读写插件配置/缓存 |
| `logs.write` | 通过 `IToolboxHost.WriteLog` 输出诊断信息 |

### 3.3 清单示例

```json
{
  "schemaVersion": 1,
  "apiMajor": 2,
  "id": "org.example.media-audit",
  "name": "Media Audit Tool",
  "author": "Example Studio",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "entryAssembly": "Example.MediaAudit.dll",
  "entryType": "Example.MediaAudit.MediaAuditTool",
  "supportedPlatforms": ["windows", "linux"],
  "permissions": ["files.pick", "process.bundled", "storage.toolData", "logs.write"]
}
```

---

## 4. 开放 API 参考（`AutoCard.Toolbox.Abstractions`）

第三方插件项目只需引用部署目录中 `modules/AutoCard.Toolbox.Abstractions.dll`（编译期引用，不随插件拷贝发布）。

### 4.1 `IToolboxTool`（必需入口）

实现类必须为 `public`、非抽象且具备公开无参构造函数：

| 成员 | 类型 | 说明 |
| --- | --- | --- |
| `Id` | `string` | 稳定唯一标识（与清单 `id` 保持一致，去重与数据目录命名依据） |
| `Title` | `string` | 工具卡片标题（支持随当前语言动态返回） |
| `Description` | `string` | 一句话简介（显示在工具列表卡片与工具页标题栏下方） |
| `Glyph` | `string` | Segoe Fluent / 随包图标字体 PUA 字形（如 `"\uE8AB"`，空值回退 `"\uE71D"`） |
| `Order` | `int` | 卡片排序值；官方内置工具保留 `0..99`，第三方工具建议从 `100` 起 |
| `CreateView(IToolboxHost host)` | `Control` | 创建并返回工具主界面（每次点开新建实例） |

### 4.2 `IToolboxHost`（宿主服务）

宿主在调用 `CreateView(host)` 时注入 `IToolboxHost` 实例：

| 成员 | 引入版本 | 说明 |
| --- | --- | --- |
| `HostApiVersion` | v2.0 | 返回 `"2.0"`，用于运行时版本能力探测 |
| `WindowHandle` | v1.0 | 主窗口原生句柄（`IntPtr`） |
| `TopLevel` | v1.0 | 承载工具的顶层 `Avalonia.Controls.TopLevel`，用于弹框与文件选择器 |
| `BaseDirectory` | v1.0 | AutoCard 程序根目录（`AppContext.BaseDirectory`） |
| `Localization` | v1.0 | 当前工具专属的 `IToolboxLocalization` 实例 |
| `ToolDataDirectory` | v2.0 | 当前工具隔离数据目录（`<DataHome>/toolbox-data/<toolId>`，自动遵循 `AUTOCARD_DATA_HOME`） |
| `PickInputPathsAsync(folders, title, ct)` | v1.0 | 异步打开多选文件或文件夹选择器 |
| `FindBundledExecutable(toolName)` | v2.0 | 跨平台定位随包工具（传 `"ffmpeg"` / `"ffprobe"`，Windows 自动补 `.exe`） |
| `StartBundledProcessAsync(process, ct)` | v2.0 | **推荐/强制**：经宿主信任校验并纳入 AutoCard 专属进程跟踪器（Windows Job Object）启动随包工具 |
| `WriteLog(level, message)` | v2.0 | 写入宿主诊断日志（`Info` / `Warning` / `Error`） |
| `TranscodePresets` | v1.0 | 只读访问主程序转码预设列表（`IToolboxTranscodePresetProvider?`） |
| `TranscodeParameterEditor` | v1.0 | 嵌入主程序同一份转码参数编辑控件（`IToolboxTranscodeParameterHost?`，**禁止**再次嵌套进 `ContentDialog`） |
| `TryCreateHostProvidedView(toolId)` | v1.0 | 仅内置宿主托底工具使用；第三方工具不依赖此接口 |

### 4.3 `IToolboxToolLifecycle` 与 `IDisposable`（推荐生命周期）

当工具界面可执行耗时任务（例如批量转码、导出、扫描）时，工具返回的 `Control`（视图）**应当实现** `IToolboxToolLifecycle` 与 `IDisposable`：

```csharp
public interface IToolboxToolLifecycle
{
    bool HasActiveTask { get; }
    Task CancelActiveTaskAsync(CancellationToken ct = default);
}
```

- **关闭保护**：当 `HasActiveTask == true` 时，用户点击关闭 AutoCard 主窗口会触发统一确认提示（“当前有任务正在进行，是否关闭AutoCard？”）。
- **优雅回收**：用户确认关闭 AutoCard 或点击工具箱「返回」按钮时，宿主会调用 `CancelActiveTaskAsync(ct)`，随后在 `CloseTool` 时调用 `IDisposable.Dispose()`。

### 4.4 `IToolboxLocalization` 与 `IToolboxLocalizationAware`

工具多语言完全独立于主程序语言表：
1. 实现 `IToolboxLocalizationAware.AttachLocalization(IToolboxLocalization localization)`——宿主在读取 `Title`/`Description` 之前注入语言对象。
2. 同目录 `<EntryAssemblyName>.lang.json` 优先覆盖 DLL 内嵌 `*.lang.json` 资源。
3. 语言回退顺序：主程序当前语言（如 `en-US`）→ 简体/繁体中文互配（当前为 `zh*` 时）→ 同语系前缀（如 `en`）→ 清单 `defaultLanguage` → 首项可用语言；查找具体键时依次查当前解析语言 → `defaultLanguage` → 任一包含该键的语言 → 键名本身。

`.lang.json` 结构示例：
```json
{
  "toolId": "org.example.media-audit",
  "defaultLanguage": "zh-CN",
  "languages": {
    "zh-CN": {
      "name": "简体中文",
      "strings": {
        "Title": "媒体体检",
        "Description": "只读检查音视频封装与流信息。"
      }
    },
    "en-US": {
      "name": "English",
      "strings": {
        "Title": "Media Audit",
        "Description": "Inspect container and stream metadata read-only."
      }
    }
  }
}
```

### 4.5 辅助工具类

- `ToolboxPaths.FindExecutable(baseDirectory, fileName, searchPaths?)`：底层定位 `<base>/tools/<file>` → `<base>/<file>`（Release 模式不扫全局 `PATH`）。建议优先使用 `host.FindBundledExecutable("ffmpeg")`。
- `ToolboxFormat.Duration(double seconds)`：统一将秒数格式化为 `mm:ss` 或 `h:mm:ss`。

---

## 5. UI、主题与交互规范

1. **严格响应式布局**：宿主 `ToolboxPage` 将工具视图承载在 `HorizontalScrollBarVisibility="Disabled"` 的 `ScrollViewer` 内，所有根布局与长文本必须支持换行或自适应收缩，禁止写死超出 580px 窗口下限的固定宽度。
2. **浅色/深色主题动态适配**：卡片背景、边框与辅助文本必须使用 `DynamicResourceExtension` 绑定 FluentAvalonia 标准资源键，禁止在构造函数内硬编码浅/深色 `SolidColorBrush`：
   - 卡片背景：`CardBackgroundFillColorDefaultBrush`
   - 卡片边框：`CardStrokeColorDefaultBrush`
   - 次级填充：`SubtleFillColorSecondaryBrush`
3. **按钮语义类**：可复用主程序全局按钮样式类 `action-start`（主操作）、`danger-delete`（危险清空/删除）。
4. **弹窗规则**：
   - 使用 `FluentAvalonia.UI.Controls.FAContentDialog` 并指定宿主 `TopLevel.GetTopLevel(this) ?? host.TopLevel`；
   - **禁止**把 `IToolboxTranscodeParameterHost.CreatePanel(...)` 放入第二层 `ContentDialog`；
   - 严禁在 UI 线程执行磁盘扫描、媒体解码或同步等待（`GetResult()` / `Thread.Sleep`）。

---

## 6. 进程、并发与安全红线

1. **进程回收与边界（运行时强制校验）**：
   - 任何外部工具（`ffmpeg`、`ffprobe`）必须使用 `UseShellExecute = false`、`CreateNoWindow = true`，并通过 `await host.StartBundledProcessAsync(process, ct)` 启动；宿主运行时拒绝 `UseShellExecute = true`、UNC 路径、相对路径、`ReparsePoint` 以及非随包目录内的任意外部可执行文件；`FindBundledExecutable` 同步拒绝包含路径分隔符、`..` 或控制字符的工具名；
   - 严禁按进程名称（如 `Process.GetProcessesByName("ffmpeg")`）扫描或结束其它进程，以免误杀 AutoPlay、AutoLibrary 或用户其它软件正在运行的进程；
   - 所有后台任务必须贯穿 `CancellationToken`，宿主在 `CloseTool` 切换离开前会自动调用 `CancelActiveTaskAsync`（5 秒上限）再释放视图；工具须在 `finally` 内主动回收自建子进程并清理未完成的随机临时文件（采用原子临时文件 + `File.Move(..., overwrite: false)` 提交，绝不覆盖源文件或已有目标）。
2. **数据目录与日志隔离**：
   - 配置文件与缓存必须写入 `host.ToolDataDirectory`（宿主强制执行目录 containment 检查，防止 `..` 路径逃逸），禁止向 AutoCard 安装目录写入可变数据，禁止读写主程序 `task-queue.json` / `settings.json`；`host.WriteLog` 自动过滤控制字符并限制单条日志 ≤ 2,048 字符。
3. **绝对安全红线（存储卡只读保护）**：
   - 第三方工具箱扩展**严禁**删除、移动、重命名或修改源相机存储卡内的原始素材；
   - 源存储卡删除权限仅归属 AutoCard 导卡核心并受六项强制校验条件约束，任何扩展接口均不得绕过该保护。
4. **信任模型说明**：
   - 在 `UnsignedRelease` 或 `SignedRelease` 模式下，未列入官方清单的第三方工具箱扩展均标记为“未认证用户扩展”（`UnverifiedExternalLoads`），用户应仅安装来自可信开发者的扩展，并在打包发布时提供完整的 `files` SHA-256 摘要表。

---

## 7. 项目配置与发布清单

### 7.1 推荐 `.csproj` 配置

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <CopyLocalLockFileAssemblies>true</CopyLocalLockFileAssemblies>
  </PropertyGroup>

  <ItemGroup>
    <!-- 仅编译期引用宿主契约与 UI 框架，Private=false / ExcludeAssets=runtime 避免重复拷贝宿主 DLL -->
    <Reference Include="AutoCard.Toolbox.Abstractions">
      <HintPath>$(AutoCardInstallDir)\modules\AutoCard.Toolbox.Abstractions.dll</HintPath>
      <Private>false</Private>
    </Reference>
    <PackageReference Include="Avalonia" Version="12.1.2" ExcludeAssets="runtime" />
    <PackageReference Include="FluentAvaloniaUI" Version="3.1.0" ExcludeAssets="runtime" />
  </ItemGroup>

  <ItemGroup>
    <EmbeddedResource Include="Example.MediaAudit.lang.json" />
  </ItemGroup>
</Project>
```

### 7.2 交付前自检清单

- [ ] `id` 使用反向域名格式且不与 `autocard.tools.*` 冲突；
- [ ] `toolbox-manifest.json` 通过 `toolbox-manifest.schema.json` 校验，且 `files` 已填入全部文件最新 SHA-256；
- [ ] 发布目录中**不包含** `AutoCard.Toolbox.Abstractions.dll`、`Avalonia.*.dll`、`FluentAvalonia.dll` 等宿主程序集副本；
- [ ] 在浅色/深色主题与 100%~200% 缩放下界面无截断、无横向溢出；
- [ ] 耗时操作期间 `HasActiveTask == true`，关闭 AutoCard 触发确认提示，确认关闭后无任何残留 `ffmpeg`/`ffprobe` 子进程；
- [ ] 所有读写仅限用户明确选择的目标路径或 `host.ToolDataDirectory`，绝不改写源素材。
