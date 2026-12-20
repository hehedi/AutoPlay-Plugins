# 自定义鼠标指针预留接口（Custom Mouse Cursor API — Reserved）

> **适用版本**：AutoPlay / AutoLibrary **1.18.5**（OpenAPI `1.4.0` · `apiMinor = 4`）
> **当前状态**：**仅预留公开契约、包校验与只读元数据登记（`supported: false`, `statusCode: "cursor_api_reserved"`）**。
> 当前版本**绝不在运行时修改**任何 Avalonia `Window.Cursor` / `Control.Cursor`、Win32 窗口缩放边框 `WM_SETCURSOR` 或视频全屏/窗口自动隐藏光标（`PlaybackPage.WindowedCursor` / `HdrSetCursorHidden`）。

---

## 一、安全不变量与设计边界

1. **绝不修改操作系统全局指针**：所有作用域仅限应用内部（`application`、`playback-stage`、`audio-lyrics-page`、`library-browser`、`dialogs`）。
2. **显式禁止 `"hidden"` 槽位**：允许的 17 个标准槽位严格排除 `"hidden"`（包检查器、契约校验与 `POST /v1/appearance/cursor` 均返回 `400`），确保任何插件都无法劫持或破坏播放全屏自动隐藏光标。
3. **不顶掉全局主题插件**：`appearance.cursor` 不属于全局外观主题互斥权限（`IsVisualPermission`），可独立启用并与 `WindowsXpTheme` 等主题插件并存。
4. **诚实可观测预留**：在未来版本正式接入指针渲染管线前，查询接口始终返回 `supported: false` 与 `statusCode: "cursor_api_reserved"`，写入接口在校验请求格式后返回 `409 Conflict`（`code: "cursor_api_reserved"`），绝不静默伪造成功。

---

## 二、权限、能力与资源包规则

| 项 | 值 | 说明 |
| --- | --- | --- |
| 权限标识 | `appearance.cursor` | 支持 API v1、v2、v4 清单；不触发全局主题互斥 |
| API v4 能力 | `custom-cursor-provider` | 实现 `AutoCard.Player.Extensibility.ICustomCursorProvider`，由只读注册表 `CustomCursorRuntimeRegistry` 登记元数据（不修改真实光标） |
| 预设字段 | `preset.cursors` / `preset.cursorsFile` | 互斥二选一；外部文件须为 `cursors/*.json`（≤128 KiB） |
| 允许指针资源 | `assets/*.png`（≤256×256）、`cursors/*.cur`（≤256 KiB，校验 ICONDIR 头）、`cursors/*.ani`（≤1 MiB，校验 RIFF/ACON 头） | 须在 `manifest.files` 中登记 SHA-256，且仅在声明 `appearance.cursor` 时允许打包 |

### 允许的 17 个槽位（严格排除 `hidden`）

`crosshair` · `default` · `grab` · `grabbing` · `help` · `move` · `not-allowed` · `pointer` · `progress` · `resize-ew` · `resize-nesw` · `resize-ns` · `resize-nwse` · `text` · `wait` · `zoom-in` · `zoom-out`

### 允许的 5 个应用内作用域

`application` · `audio-lyrics-page` · `dialogs` · `library-browser` · `playback-stage`

---

## 三、回环 HTTP 端点（`127.0.0.1:<port>`）

`GET /v1/capabilities` 中同步宣告：

```json
{
  "customCursor": {
    "reserved": true,
    "runtimeApplied": false,
    "statusCode": "cursor_api_reserved",
    "endpoint": "/v1/appearance/cursor",
    "permission": "appearance.cursor",
    "slots": ["crosshair", "default", "..."],
    "scopes": ["application", "audio-lyrics-page", "dialogs", "library-browser", "playback-stage"]
  }
}
```

### 1. `GET /v1/appearance/cursor`

- **权限**：`appearance.cursor` 或 `appearance.theme`
- **响应**：`200 OK`，返回 `ExtensionCursorStateSnapshot`：

```json
{
  "supported": false,
  "statusCode": "cursor_api_reserved",
  "message": "Custom mouse cursor interface is reserved; runtime cursor mutation is not enabled in this release.",
  "registeredExtensionId": "org.example.my-cursor-pack",
  "registeredScheme": {
    "enabled": true,
    "scope": "application",
    "respectSystemHighContrast": true,
    "respectAutoHideInPlayback": true,
    "slots": {
      "pointer": {
        "kind": "cur",
        "asset": "cursors/hand.cur",
        "hotspotX": 4,
        "hotspotY": 2,
        "baseSizeDip": 32,
        "scale": 1.0,
        "fallbackSystemSlot": "pointer",
        "frameRateHz": null
      }
    }
  },
  "capabilities": {
    "runtimeApplicationEnabled": false,
    "supportsStaticImage": false,
    "supportsCur": false,
    "supportsAni": false,
    "supportedSlots": ["crosshair", "..."],
    "supportedScopes": ["application", "..."],
    "reservationStatus": "reserved_interface_only"
  }
}
```

### 2. `POST /v1/appearance/cursor`

- **权限**：`appearance.cursor`（须携带 `X-Operation-Id` UUID，正文 ≤ 32 KiB）
- **行为**：
  - 若请求格式不合法、作用域无效、资源路径越界，或包含禁止的 `"hidden"` 槽位（含 `fallbackSystemSlot: "hidden"`），返回 **`400 Bad Request`**。
  - 若请求通过全部契约校验，返回 **`409 Conflict`**：
    ```json
    {
      "accepted": false,
      "code": "cursor_api_reserved",
      "error": "cursor_api_reserved",
      "supported": false,
      "message": "Custom mouse cursor interface is reserved; runtime cursor mutation is not enabled in this release."
    }
    ```
