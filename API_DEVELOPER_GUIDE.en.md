# AutoCard / AutoPlay / AutoLibrary Open API & Plugin Development Guide

**Language:** [简体中文](API_DEVELOPER_GUIDE.md) | **English**

> Target host version: **1.18.5** (.NET 10.0 / SDK `10.0.400` · Avalonia `12.1.2` · FluentAvalonia `3.1.0` · Jint `4.17.0`)
>
> Machine-readable contracts & examples: [OpenAPI (v1.4.0)](openapi.json) · [Package Schema](package.schema.json) · [Metadata Schema](metadata.schema.json) · [Open Audio Lyrics Page API](AUDIO_LYRICS_PAGE_API.md) · [Reserved Custom Cursor API](CUSTOM_CURSOR_API.md) · [External Media Decoder API (v4)](EXTERNAL_DECODER_PLUGIN_API.md) · [Toolbox Manifest Schema](toolbox-manifest.schema.json) · [Runnable Examples](examples/README.md)

This guide covers every public API and plugin system currently open in AutoCard, AutoPlay, and AutoLibrary. Whether you want to tweak the UI, hook up a new online scraper, write an audio/video processor, add a tool to AutoCard's Toolbox, or hand this page to an AI assistant to help write the plugin for you, everything you need is here.

Runtime checks are always the final word. Whenever a feature is still evolving or an older example file lags behind what 1.18.5 actually runs, we call it out plainly so you don't waste time debugging a mismatch.

---

## 1. Pick Your Track: What Are You Building?

Here's how the three apps split things up: **AutoPlay** and **AutoLibrary** share the `.autoplayex` plugin format (API v1–v4), while **AutoCard** has its own **Toolbox extension system (Toolbox API v2.0)** and automatically mirrors whatever appearance theme you turn on in AutoPlay/AutoLibrary.

Match your goal to the right track:

| What you want to build | App | Track to use | What you write |
| --- | --- | --- | --- |
| Custom colors, background, corners, control styling, 85 UI icons, layout, or lyrics styling | AutoPlay / AutoLibrary (theme auto-syncs to AutoCard) | **API v1 (Declarative)** | Plain JSON + PNG/JPEG assets, no code needed |
| Native Fluent floating control panel + bottom toolbar button | AutoPlay / AutoLibrary | **API v1 / v4 + `ui.panel`** | One `panels/*.json` declaration |
| Desktop lyrics overlay, external web-style audio lyrics page (aligned with MainPlayer & DisplayClone), ambient light sync, remote playback controller, video danmaku, live audio DSP, or metadata helper | AutoPlay / AutoLibrary | **API v1 (Loopback HTTP / SSE)** | Any language (Python / Node / Go / C#, etc.) talking to `127.0.0.1` (no embedded WebView); see [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) |
| Custom mouse cursor scheme/provider reservation (metadata & validation only; no runtime cursor mutation yet) | AutoPlay / AutoLibrary | **API v1 / v2 / v4 (`appearance.cursor`)** | `cursors/*.json|cur|ani` or `ICustomCursorProvider`; see [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) |
| Custom library sections (comics, Emby, remote playlists) & thumbnail corner badges | AutoLibrary | **API v1 (`library.sections`)** | `manifest.json` rules + optional HTTP item push |
| New online music, film/TV, lyrics, or cover art source | AutoPlay / AutoLibrary | **API v2 (Sandboxed JavaScript)** | UTF-8 JS running inside the built-in Jint sandbox |
| New network playback terminal protocol on the server (like SlimProto / Squeezelite) | AutoLibrary Server | **API v3 (Server Plugin)** | C# `.dll` implementing `ILibraryServerPlugin` |
| Built-in local multimodal search engine (vision, OCR, audio, ASR) on the server | AutoLibrary Server | **API v3 (Multimodal Server Plugin)** | C# `.dll` + optional native inference runtime & weights |
| External Python / ONNX / LAN GPU multimodal search service | AutoLibrary Server | **Multimodal Inference HTTP API v1** | A small HTTP server with 7 endpoints — no `.autoplayex` needed |
| Spatial object-audio sink, ambient lighting hardware driver, real-time video frame interpolation, or video frame enhancement | AutoPlay | **API v4 (Player Managed / Native Module)** | C# `.dll`, optionally backed by C/C++/Rust native libs (C ABI v1) |
| Custom video, audio, or cinema RAW external decoder (any native language, out-of-process worker, zero host DLL loading) | AutoPlay / AutoCard / AutoLibrary | **API v4 (Out-of-process External Decoder `external-media-decoder`)** | Native executable in C/C++/Rust/Go/Zig/NativeAOT under `workers/<rid>/` using C99 header `autocard_extdec_protocol.h` + host D3D11 GPU Bayer16 debayering; see [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) |
| Standalone tool page inside AutoCard's Toolbox (media audit, batch utilities, export helpers) | AutoCard | **Toolbox API v2.0** | C# `.dll` + `toolbox-manifest.json` using Avalonia UI |
| Just drop in LUTs, a new UI language, custom fonts, or your own FFmpeg build | All | **No-code folder customization** | Drop files in the right folder or set an env var — see [Section 9](#9-autocard-toolbox-extensions-and-no-code-customization) |

---

## 2. Installation, Trust, and the Lines That Don't Move

### 2.1 How users install, upgrade, and recover

- **Installing & permissions**: Open **Settings → Plugins → Load Plugin** in AutoPlay or AutoLibrary and pick a `.autoplayex` file. The app inspects the entire ZIP in memory first (structure, SHA-256 hashes, minimum host version, required components), lists every requested permission, and only installs/enables the plugin once the user explicitly ticks them off. Dropping a `.autoplayex` into the app's `Plugin/` folder makes it show up in Settings too, still waiting for manual opt-in (only first-party bundled packages carrying a valid `.bundled.sha256` sidecar auto-upgrade).
- **Upgrading**: Load a package with the same `id` and a higher 3-part version. Downgrades and same-version content swaps are rejected. Upgrades stage into a fresh directory and switch atomically; if anything fails, the previous working version and user settings stay intact.
- **Safe-point switching**: While recording or editing a photo, visual theme/layout swaps are deferred until it's safe (HTTP returns `202 pending_safe_point`). Revoking permissions or disabling a plugin takes effect immediately without waiting.
- **Crash guardrails**:
  - If the same plugin fails or crashes **3 times** in a row at startup, the next launch skips it and offers to disable it or skip extensions for that session. Users can also launch cleanly with `AutoPlay.exe --no-extensions` (put file arguments after `--`).
  - If an audio/video processing plugin is active when the app exits uncleanly (crash, hang, forced kill), the runtime health guard automatically flips that plugin's **master toggle back off** on the next startup while keeping all user sliders and presets intact. Three unrecoverable runtime failures in a row trigger the same automatic switch-off.

### 2.2 Official signatures vs. community plugins

A `.autoplayex` package may include a root `signature.json` (ECDSA P-256 + SHA-256, 64-byte IEEE P1363 signature over `"AutoCard.Extension.OfficialSignature.v1\n"` + raw `manifest.json` bytes), verified against a compile-time pinned official public key:

- **Official signed packages**: Show a verified badge in the install dialog and follow the normal permission check.
- **Community packages (unsigned or signed with your own key)**: Install and run normally, with one extra confirmation prompt warning the user to only install plugins from sources they trust.
- If `signature.json` is malformed, disagrees with `manifest.json`'s SHA-256, or spoofs an official `keyId`, the package is rejected outright.

### 2.3 Four isolation tiers

Know where your code runs before picking a tier:

1. **API v1 (JSON + Loopback HTTP)**: Zero third-party code runs inside the host process. Colors, SVG paths, image headers, URIs, and value ranges are validated up front.
2. **API v2 (Jint JS Sandbox)**: No `eval`/`Function`, no CLR reflection, no filesystem access. Network access is locked to public HTTPS hosts listed in `manifest.json`, with hard caps on memory, statements, and runtime.
3. **API v4 External Media Decoder (Out-of-process Worker)**: Zero third-party `.NET` assemblies or native DLLs are loaded into the host process. Each worker runs in an isolated child process (Windows single-process Job Object with `KILL_ON_JOB_CLOSE` + memory limit; POSIX process group teardown), re-verifies SHA-256 and non-reparse-point containment on the main executable and **all** companion files under `workers/<rid>/` before every launch, streams frames over a private current-user named pipe / `0600` Unix socket, and trips an automatic 3-crash circuit breaker.
4. **API v3 / other API v4 / AutoCard Toolbox (In-process `.dll` & native libraries)**: Loaded inside isolated `AssemblyLoadContext`s with SHA-256 checks and path-containment guards, but managed/native binaries still share the host OS process privileges. If you distribute binary plugins, publish clear source links, third-party notices, and build details.

### 2.4 What the open APIs will never expose

No matter what permissions a plugin asks for, these stay off-limits:

- Local absolute file paths, UNC share paths, disk listings, SQLite database paths, or arbitrary SQL queries;
- Full-library dump endpoints, direct writes back to original media files, or full playback history;
- Host secrets, device private keys, or another plugin's tokens or data folder;
- Internal Avalonia visual trees (outside AutoCard Toolbox's standard `Control` view), internal ViewModels, DI containers, raw FFmpeg command passthrough, or undeclared GPU/vendor SDK handles;
- **No embedded WebView / browser / HTML/CSS/JS runtime**: external web-style audio lyrics pages consume the loopback HTTP + SSE API outside AutoPlay, while native MainPlayer & DisplayClone surfaces only accept whitelisted `--ap-*` tokens;
- **OS-global cursor and playback auto-hide protection**: the Custom Cursor API is currently reserved (`cursor_api_reserved`), strictly forbids the `"hidden"` slot, and never mutates runtime or OS-global cursors;
- **Camera source card protection**: No plugin, script, or Toolbox tool may delete, move, rename, or modify original files on a source camera card. Deleting source card media belongs exclusively to AutoCard's ingest core after all six verification checks pass and the user explicitly confirms.

---

## 3. Common `.autoplayex` Package Format (API v1–v4)

A `.autoplayex` file is a standard ZIP archive (older `.apx` files work too once renamed to `.autoplayex`) with `manifest.json` at the root.

### 3.1 JSON strictness & ZIP rules

Most first-time load failures are formatting issues, because the parser is deliberately strict:

- All JSON keys are **camelCase** and case-sensitive;
- **No** unknown fields, duplicate keys, comments, or trailing commas; max nesting depth is 32;
- All archive paths use forward slashes `/` (Unicode NFC), no leading `/`, no `\`, `:`, `..`, control characters, or Windows reserved device names (`CON`, `NUL`, `COM1`, etc.), and no case-only path collisions;
- No encrypted entries, symlinks/reparse points, or >100× compression bombs (checked on files > 1 MiB);
- Every file in the ZIP **except** `manifest.json` and optional `signature.json` must appear in `manifest.files` with its 64-character hex SHA-256 hash (upper or lower case). One unlisted file rejects the entire package.

### 3.2 Schema versions & size budgets

| Version | `schemaVersion` / `apiMajor` | Required block | Max permissions | Archive / Expanded / Single file | Max ZIP entries / `files` | Extra allowed folders |
| --- | --- | --- | --- | --- | --- | --- |
| **v1** | `1` / `1` | none | 6 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | `presets/`, `themes/`, `layouts/`, `audio-pages/` (with `playback.audio_page`/`appearance.lyrics`), `cursors/` (with `appearance.cursor`), `assets/`, `panels/`, `locales/`, `docs/` |
| **v2** | `2` / `2` | `script` | 9 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | Same + `scripts/*.js` (≤512 KiB), `data/*.json` (≤512 KiB) |
| **v3 (Terminal)** | `3` / `3` | `serverModule` | 6 | 16 MiB / 32 MiB / 8 MiB | 80 (server) / 128 | `modules/*.dll`, `presets/`, `data/`, `docs/*.md`, `assets/` |
| **v3 (Multimodal)** | `3` / `3` | `serverModule` + `library.multimodal_search` | 6 | **2 GiB / 4 GiB / 1.5 GiB** | 160 / 128 | Same + `native/`, `models/` (stream-verified & uploaded) |
| **v4 (Standard)** | `4` / `4` | `playerModule` (`object-audio-sink` / `ambient-lighting-sink` / `audio-lyrics-page` / `custom-cursor-provider`) | 6 | 16 MiB / 32 MiB / 8 MiB | 144 / 128 | `modules/*.dll`, `data/`, `presets/`, `audio-pages/`, `cursors/`, `panels/`, `locales/`, `docs/`, `assets/` |
| **v4 (Native Video)** | `4` / `4` | `playerModule` (`video-frame-interpolator` / `video-frame-enhancer`) | 6 | **64 MiB / 96 MiB / 32 MiB** | 144 / 128 | Same + `native/` (≤32 MiB), `models/` (≤32 MiB), `shaders/` (≤1 MiB) |
| **v4 (External Decoder)** | `4` / `4` | `playerModule` (`external-media-decoder` + `decoderWorker`; `assembly`/`entryType` optional) | 6 | **64 MiB / 96 MiB / 32 MiB** | 144 / 128 | `workers/<rid>/*` (≤32 MiB, scripts forbidden on all RIDs, `.exe` required for `win-*`), `presets/`, `panels/`, `data/`, `locales/`, `docs/`, `assets/`, `native/`, `models/`, `shaders/` |

> Other limits: static images (`assets/*.png|*.jpg|*.jpeg`) max **96** files, ≤ 8 MiB compressed total, ≤ 4096×4096 and ≤ 4,194,304 px per image, ≤ 8,388,608 total pixels (no SVG files or APNG). `manifest.json` max 64 KiB (256 KiB for streamed v3 multimodal packages); `panels/*.json` max 256 KiB; `docs/*.txt|*.md` max 256 KiB; `locales/*.json` max 1 MiB. Up to **64** installed / **16** simultaneously enabled client extensions.

### 3.3 `manifest.json` field reference

```json
{
  "schemaVersion": 1,
  "apiMajor": 1,
  "id": "org.example.my-plugin",
  "name": "My Plugin",
  "author": "Your Name",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "requiresComponents": ["autoplay"],
  "permissions": ["appearance.theme"],
  "iconGlyph": "\uE74C",
  "defaultPreset": "presets/default.json",
  "thirdPartyNoticeFile": "docs/THIRD-PARTY-NOTICES.txt",
  "thirdPartyComponents": [
    {
      "name": "ExampleLib",
      "version": "1.2.0",
      "license": "MIT",
      "copyright": "Copyright (c) 2026 Example",
      "purpose": "Short explanation of how this plugin uses the library",
      "website": "https://example.org",
      "licenseUrl": "https://opensource.org/licenses/MIT",
      "noticeFile": "docs/ExampleLib-LICENSE.txt"
    }
  ],
  "files": {
    "presets/default.json": "64-hex SHA-256 filled in by your build script",
    "docs/THIRD-PARTY-NOTICES.txt": "64-hex SHA-256 filled in by your build script"
  }
}
```

Key fields:

- **`id`** *(required)*: Reverse-DNS identifier matching `^[a-z0-9]+(?:[.-][a-z0-9]+)+$`, max 80 chars.
- **`name` / `author`** *(required)*: Display strings (1–120 chars), never used as security identity.
- **`version` / `minimumHostVersion`**: Three integers `Major.Minor.Patch` (`0..9999` each); `minimumHostVersion` defaults to `"1.18.5"`.
- **`requiresComponents`**: 1–2 items from `["autoplay", "autolibrary"]`. Include `"autolibrary"` whenever using `metadata.propose`, `library.sections`, or v3 server modules; include `"autoplay"` for v4 modules.
- **`iconGlyph` / `iconAsset`** *(optional)*: Card icon in Settings. `iconGlyph` is a single PUA character (`\uE000`–`\uF8FF`); `iconAsset` points to `assets/*.png|jpg|jpeg`.
- **`defaultPreset`** *(required)*: Path to `presets/*.json` (even non-theme packages currently need a minimal valid file like `{"name": "Default"}`).
- **`controlPanel` / `toolbarActions`** *(optional, requires `ui.panel`)*: Declarative control panel and toolbar buttons.
- **`librarySections` / `thumbnailBadges`** *(optional, requires `library.sections` + `autolibrary`)*: Custom library categories and thumbnail corner badges.
- **`script` / `serverModule` / `playerModule`**: Mutually exclusive blocks for v2 / v3 / v4.
- **`thirdPartyComponents` / `thirdPartyNoticeFile`** *(optional, all versions)*: Up to 32 component entries plus `docs/*.txt` or `docs/*.md`, automatically rendered inside the plugin's About dialog. *(Note: the v3 server-side file allowlist currently accepts `docs/*.md` and rejects `docs/*.txt` and `locales/*.json`, so use `.md` for v3 notice files.)*

### 3.4 All 26 permissions

| Permission | Allowed versions | What it unlocks |
| --- | --- | --- |
| `session.read` | v1, v2 | `GET /v1/session` (path-free summary); prerequisite for `metadata.propose` and `/v1/playback/lyrics*` |
| `playback.control` | v1 | `POST /v1/commands` (`play`, `pause`, `seek`, `volume`, `previous`, `next`, plus audio lyrics toggles `toggle-lyrics`/`show-lyrics`/`hide-lyrics`) |
| `playback.subtitles.read` | v1 | `GET /v1/playback/subtitles`; paired with `session.read` unlocks live lyrics and read-only audio lyrics page endpoints |
| `playback.audio.read` | v1 | `GET /v1/playback/audio` (bounded PCM slice) and read-only `GET /v1/playback/audio/dsp` |
| `playback.audio.dsp` | v1 | Read/write `/v1/playback/audio/dsp` and bind an audio DSP control panel |
| `playback.audio_page` | v1, v4 | Full Open Audio Lyrics Page loopback HTTP/SSE endpoints (`/v1/playback/audio-page*`), declarative `audio-pages/*.json` (with whitelisted `--ap-*` tokens synced across MainPlayer & DisplayClone), and v4 `audio-lyrics-page` providers (does not occupy the global theme lock) |
| `playback.video.read` | v1 | `GET /v1/playback/video` (video dimensions, frame rate, pixel format, color info) |
| `playback.video.overlay` | v1 | `POST /v1/playback/overlay` (timed text/danmaku layer on local video) |
| `playback.lighting.read` | v1, v4 | `GET /v1/playback/lighting`, SSE `/v1/playback/lighting/stream`, and v4 ambient lighting sinks |
| `metadata.propose` | v1, v2 | Reveals editorial metadata & `metadataVersion` in `/v1/session` and unlocks `POST /v1/metadata/proposals` (requires `session.read` + `autolibrary`) |
| `appearance.theme` | v1, v2 | Theme colors, icons, controls, and window chrome; appears in Settings → Theme |
| `appearance.layout` | v1, v2 | Predefined layout regions and bounded composition |
| `appearance.lyrics` | v1, v2 | Lyrics font size, alignment, spacing, animation, and `POST /v1/playback/audio-page/style` |
| `appearance.cursor` | v1, v2, v4 | Reserved Custom Mouse Cursor contract (`cursors/*.json|cur|ani`, `/v1/appearance/cursor`, and v4 `custom-cursor-provider`; returns `cursor_api_reserved`, never mutates runtime cursors, does not conflict with global themes) |
| `tips.append` | v1, v2 | `POST /v1/tips` to append plain-text daily tips |
| `ui.panel` | v1, v2, v4 | `controlPanel` floating panel and `toolbarActions` buttons |
| `library.sections` | v1, v2 | Custom library sections, thumbnail badges, and pushing remote items (requires `autolibrary`) |
| `metadata.online` | v2 *(required)* | Sandboxed JS online music/film/lyrics/cover provider |
| `network.request` | v2 *(required)* | Outbound HTTPS requests to hosts listed in `script.network` |
| `storage.plugin` | v2 *(required)*, v3, v4 | Isolated plugin data and cache directory |
| `library.terminal.server` | v3 | Server-side playback terminal protocol & managed terminals |
| `library.multimodal_search` | v3 | Server-side multimodal inference provider (unlocks 2 GiB / 4 GiB package limit) |
| `playback.audio.object_output` | v4 | Receive decoded spatial object audio PCM + 3D metadata for custom output |
| `playback.video.frame_interpolation` | v4 | Real-time video frame interpolation pipeline + control panel binding |
| `playback.video.enhancement` | v4 | Real-time video enhancement pipeline + control panel binding |
| `playback.decoder.external` | v4 | Run out-of-process external media decoder workers (`external-media-decoder`) for read-only video/audio/still decoding + control panel binding with live `set_params` updates |

### 3.5 Built-in plugin localization (`locales/`)

You don't touch the host app's language files. Drop `locales/strings.json` (all languages in one file) or per-locale `locales/en-US.json` files into your package and register them in `manifest.files` (up to 32 locales, 2,048 keys per locale, ≤ 1 MiB per file):

```json
{
  "defaultLocale": "en-US",
  "locales": {
    "zh-CN": {
      "manifest.name": "我的插件",
      "toolbar.open-panel.label": "音效",
      "panel.title": "音频效果器",
      "section.eq.title": "均衡器",
      "item.preampDb.label": "前置增益"
    }
  }
}
```

Standard key names:
- Extension name: `manifest.name`
- Toolbar actions: `toolbar.<actionId>.label`, `toolbar.<actionId>.tooltip`
- Control panel: `panel.title`, `panel.subtitle`, `panel.masterToggle.onLabel/offLabel`, `panel.panelPresets.saveLabel`
- Sections: `section.<sectionId>.title/subtitle/hint/statusOn/statusOff/resetLabel/presetsLabel/savePresetLabel`, `section.<sectionId>.preset.<index-or-label>`
- Controls: checks `section.<sectionId>.item.<key>.<label|description|tooltip|badge|unit>` first, then `item.<key>.*`; select options use `...option.<value>` (plus shared `option.default` when value is `"default"`)
- Script v2 credentials & credits: `credential.<id>.label`, `credit.<provider-or-index>.provider/notice`
- Third-party component purposes: `thirdParty.<lowercase-kebab-slug-or-index>.purpose`
- Custom script strings: `texts.<key>` (overrides matching keys returned by JS `plugin.texts()`)

Fallback order: exact locale → Traditional Chinese (`zh-TW`/`zh-HK`/`zh-Hant`) keeps Simplified Chinese document defaults instead of jumping to English → same language prefix → `en-US` → original text in manifest/panel JSON.

### 3.6 General packaging script (Python)

The repo's [build-example.py](examples/build-example.py) only packs basic v1 folders. Here's a drop-in Python script that works for v1–v4 packages (computes SHA-256 hashes, skips `signature.json`, and avoids over-compressing model weights):

```python
import hashlib, json, sys, zipfile
from pathlib import Path

ALLOWED_ROOTS = (
    "presets/", "themes/", "layouts/", "audio-pages/", "cursors/", "assets/",
    "panels/", "locales/", "docs/", "scripts/",
    "data/", "modules/", "workers/", "native/", "models/", "shaders/"
)

src = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2]).resolve()
if out.suffix.lower() != ".autoplayex":
    raise ValueError("Output filename must end with .autoplayex")
if out.is_relative_to(src):
    raise ValueError("Write the .autoplayex package outside the source folder")

manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
files = {}
for p in sorted(src.rglob("*")):
    if p.is_symlink():
        raise ValueError(f"Symlinks are not allowed: {p}")
    if not p.is_file() or p.name in ("manifest.json", "signature.json"):
        continue
    rel = p.relative_to(src).as_posix()
    if not rel.startswith(ALLOWED_ROOTS):
        raise ValueError(f"Unsupported package directory: {rel}")
    files[rel] = p.read_bytes()

manifest["files"] = {k: hashlib.sha256(v).hexdigest().upper() for k, v in files.items()}

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for rel, data in files.items():
        compress = zipfile.ZIP_STORED if rel.endswith((".onnx", ".bin")) else zipfile.ZIP_DEFLATED
        zf.writestr(rel, data, compress_type=compress)
    zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

print("Built:", out)
```

---

## 4. API v1: Appearance, Control Panels, Library Sections & Loopback HTTP / SSE

API v1 is the quickest way in and covers four independent building blocks — mix and match only what you need.

### 4.1 Themes, 85 icon slots, layouts & lyrics styling

Preset files live in `presets/*.json`. Each preset may define `theme` (or `themeFile` pointing to `themes/*.json`), `layout` (or `layoutFile` pointing to `layouts/*.json`), and `lyrics` — inline and file references cannot be set at the same time.

#### Themes (`appearance.theme`)

- **Light & dark palettes (`light` / `dark`)**: `accent`, `surface`, `panel`, `text`, `secondaryText` in `#RRGGBB` opaque hex. **WCAG contrast is checked at load time**: both `text` and `secondaryText` must reach at least **4.5:1** against both `surface` and `panel`. Omit either palette to keep the host default for that side.
- **Core tokens**:
  - `preferredColorScheme`: `"auto"` / `"light"` / `"dark"`
  - `backgroundAsset` (package image), `backgroundOpacity` (`0..1`), `shellOpacityPercent`/`contentOpacityPercent` (`0..100`), `shellBlurPercent`/`contentBlurPercent` (`0..100`)
  - `cornerRadius` (`0..24`), `spacing` (`0..24`), `textSize` (`10..24`), `font` (`"default"|"sans"|"mono"`), `fontFamily` (installed font name), `fontWeight` (`"default"|"normal"|"medium"|"semibold"|"bold"`), `followArtworkAccent` (bool)
- **Detailed style objects** (all optional — full field definitions in [package.schema.json](package.schema.json)):
  - `backgroundTheme`: `kind` (`default`/`solid`/`gradient`/`image`/`acrylic`), 2–5 gradient stops, angle, tint color/opacity, card surface/border, nav highlight.
  - `transitions`: `style` (`default`/`none`/`fade`/`slide`/`scale`), `durationScale` (`0..2.5`), `easing` (`linear`/`cubic-out`/`cubic-in-out`/`quintic-out`), `staggerMilliseconds` (`0..150`), `offsetPixels` (`0..600`).
  - `thumbnailMask`: `shape` (`rounded`/`square`/`circle`/`squircle`/`capsule`/`cut-corner`/`custom-path`), corner radius, `clipPath` (0..100 SVG path), border.
  - `buttonStyle`: `variant` (`default`/`pill`/`flat`/`outline`/`glass`/`beveled`), padding/radius/border, solid or 2–4 stop vertical gradients per state.
  - `windowChrome`: title bar gradient/foreground/shadow/height (`24..48`), window border/corner radius, caption & close button styles (`default`/`beveled`/`pill`/`flat` + gradients).
  - `controlStyle`: scrollbars (width `6..20`, always-expanded flag, track/thumb/arrow colors), sliders, checkboxes/radios, progress bars, selection highlight (paired ≥ 4.5:1), tooltips (paired ≥ 4.5:1), menus, and sidebar gradients (foreground must reach ≥ 4.5:1 against every gradient stop).
- **Icons (`icons` & `iconAssets`, 85 slots)**:
  - `icons` maps slot names to bounded SVG path strings (starts with `M`/`m`, only `MmLlHhVvCcSsQqTtAaZz`, coordinates `|x| <= 4096`, max 2048 chars — not full `<svg>` XML);
  - `iconAssets` maps slot names to `assets/*.png|jpg|jpeg` color bitmaps (takes priority over `icons`).
  - All 85 slot names:
    - Playback & media: `play`, `pause`, `previous`, `next`, `stop`, `queue`, `volume`, `mute`, `subtitle`, `projection`, `target`, `danmaku`, `audio-dsp`, `cast`, `display-clone`, `fullscreen`, `waveform`, `shuffle`, `repeat`, `mic`, `camera`
    - Library categories: `home`, `files`, `videos`, `photos`, `music`, `albums`, `artists`, `tracks`, `playlists`, `metadata`, `folder-open`
    - Navigation & actions: `settings`, `search`, `close`, `back`, `forward`, `more`, `favorite`, `favorite-outline`, `refresh`, `add`, `delete`, `edit`, `copy`, `save`, `undo`, `redo`, `menu`, `check`, `filter`, `sort`, `zoom-in`, `zoom-out`, `crop`, `rotate`, `pin`, `link`, `download`, `upload`, `print`, `view`, `grid`
    - Devices, system & status: `document`, `sd-card`, `hard-drive`, `optical-drive`, `network`, `usb`, `devices`, `toolbox`, `history`, `clock`, `calendar`, `lock`, `shield`, `warning`, `error`, `notification`, `appearance`, `language`, `keyboard`, `plugin`, `power`, `help`

#### Layouts (`appearance.layout`) & lyrics appearance (`appearance.lyrics`)

- `layout` arranges predefined host regions (it is not a general XAML engine):
  - `toolbar` (`top`|`bottom`, cannot hide), `transport` (`top`|`bottom`, cannot hide), `information` (`left`|`right`|`hidden`), `sidebar` (`left`|`right` + `sidebarCollapsed`);
  - `music`: `cover-left` / `lyrics-left` / `stacked` / `custom` (`custom` requires both `cover` and `lyrics` 0..1 rectangles, width/height ≥ 0.1);
  - Optional `composition` tree (`row`/`column`/`grid`/`slot`, max depth 8, max 64 nodes, max 8 children/node, unique slots from `toolbar`/`information`/`sidebar`/`transport`/`artwork`/`lyrics`, must keep `toolbar` and `transport`);
  - Motion: `animation` (`none`/`fade`/`slide`), `easing` (`linear`/`cubic-out`/`cubic-in-out`), `durationMilliseconds` (`0..800`).
- `lyrics` adjusts visual presentation only (never alters parsing or timing): `fontSize` (`12..64`), `lineSpacing` (`0..30`), `weight` (`normal`/`medium`/`bold`), `alignment` (`left`/`center`/`right`), `inactiveOpacity` (`0.25..1`), `animation` (`none`/`fade`/`slide`/`karaoke`), `easing`, `durationMilliseconds` (`0..800`).

See [examples/soft-player/](examples/soft-player/) for a minimal working package, or [AutoCard.Plugin.WindowsXpTheme](../../Shared/src/plugins/AutoCard.Plugin.WindowsXpTheme/manifest.json) for a full retro theme using `windowChrome`, `controlStyle`, and `iconAssets`.

---

### 4.2 Declarative floating control panels & toolbar actions (`ui.panel`)

If your plugin exposes tuning parameters (audio DSP, video interpolation, or video enhancement), you don't need to build custom UI windows. Declare `toolbarActions` and `controlPanel: "panels/my-panel.json"` in `manifest.json`, and the host renders a Fluent floating panel with auto-saved state, double-click slider reset, a title-bar About (`ⓘ`) button, and custom preset management.

- **`toolbarActions`** (up to 4): `id`, `slot` (`"footer.center"`, `"footer.trailing"`, or `"subtitle.menu"`), `label` (≤40), `tooltip` (≤160), `iconSlot` or `iconPath`, `compactIconOnly` (default `true`), `panelId`, and optional `mediaTypes` (`["video"|"photo"|"audio"]`).
- **`panels/*.json`**:
  - Top level: `id`, `title`, `subtitle?`, `binding` (`"playback.audio.dsp"`, `"playback.video.frame_interpolation"`, `"playback.video.enhancement"`, `"playback.decoder.external"`, or `"playback.subtitles.read"` — must also be declared in `manifest.permissions`; binding `"playback.decoder.external"` live-broadcasts `set_params` to active persistent decoder sessions and restricts its toolbar button to visual media with active highlight), `width` (`480..1120`), `height` (`400..960`), `navigation` (`"stack"` or `"tabs"`), `masterToggle?`, `panelPresets?` (attaches Save Preset + user preset storage to a target `select` control, with optional `excludedKeys`), and `sections` (1–12).
  - **Sections**: 6 layouts — `"vertical-eq"` (for `playback.audio.dsp`, the host automatically draws live EQ spectrum meters, ±15 dB grid lines, and 1–8 per-channel EQ toggles via `channelModeKey`/`perChannelKeyPrefix`/`maxChannels`), `"grid-sliders"`, `"mixer-faders"`, `"compact-grid"`, `"settings-form"`, and `"subtitle-browser"` (virtualized subtitle search/jump panel with `playback.subtitles.read`). Supports per-section `toggleKey`, status lights, `"buttons"` or `"managed"` preset bars, max 48 controls/section and 128 controls/panel.
  - **Controls**: `kind` (`"slider"`, `"toggle"`, `"select"`, `"heading"`), dotted/indexed `key` (e.g. `equalizer30Db[0]`, `spectralMixer.components.vocals`), declarative `visibleWhen` (`{ key, equalsValue?, oneOf?, notEqualsValue? }`), `scale` (`"linear"`/`"log"`), `format` (`"auto"`, `"hz"`, `"percent"`, `"multiplier"`, `"db"`, `"lufs"`, `"semitone"`, `"integer"`, `"balance"`), `valueScale`, `offValue` (sends `null` at that endpoint), and `select` options with optional `values` maps that batch-apply scene presets on selection.

Real production panels to copy from: [assets/plugins/audio-effects/panels/audio-effects.json](../../assets/plugins/audio-effects/panels/audio-effects.json) and [Shared/src/plugins/AutoCard.Plugin.VideoEnhancer/panels/video-enhance-control.json](../../Shared/src/plugins/AutoCard.Plugin.VideoEnhancer/panels/video-enhance-control.json).

---

### 4.3 Custom library sections & thumbnail badges (`library.sections`)

With `library.sections` and `requiresComponents: ["autolibrary"]`, your manifest can register:

- **`librarySections` (up to 8)**: `id` (registered as `ext:<pluginId>:<sectionId>`), `title`, `subtitle?`, `group?` (`root`/`materials`/`photos`/`audio` or custom label), `iconPath?`/`iconAsset?`, `kind` (`"local-files"`, `"remote-catalog"`, or `"hybrid"`), `defaultSort` (`name`/`added`/`modified`/`plays`/`size`), `supportedViews` (`grid`/`list`/`tree`), `groupingMode` (`flat`/`folder`/`series`/`album`), `supportsWatchFolder`, and `rules` (`fileExtensions`, `mediaTypes`, `pathContains`, `tagKeys`, `directoriesOnly`/`filesOnly`, `sourceProvider`, `remoteEndpoint`).
- **`thumbnailBadges` (up to 12)**: Overlay an icon, logo, or short text (≤12 chars) on any thumbnail corner (`top-left`/`top-right`/`bottom-left`/`bottom-right`), filtered by `sectionIds`, `fileExtensions`, `mediaTypes`, `pathContains`, `sourceProvider`, and `applyToDirectories`. Only one badge renders per corner to avoid overlap.
- **URI rules**: `remoteEndpoint`, `playbackUri`, and `thumbnailUri` only allow `https://` or explicit private LAN `http://` (RFC1918 / IPv6 ULA / `.local` / `.lan`) — never `file://`, UNC, embedded credentials, `127.0.0.1`, or FFmpeg pseudo-protocols.

---

### 4.4 Local loopback HTTP / SSE API (all 27 paths / 29 operations)

Once an extension with API permissions is enabled, open its **API Connection Info** in Settings → Plugins to grab the current window's ephemeral loopback URL `http://127.0.0.1:<port>/` and that plugin's Bearer token. Tokens are invalidated on restart, re-enable, upgrade, or removal.

#### Transport, rate limits & idempotency

- **Headers**: Send `Authorization: Bearer <token>` and an exact `Host: 127.0.0.1:<port>`. No CORS is served; cross-origin browser `Origin` headers get `403 cross_origin_denied`. **Always bypass system proxies** when connecting to `127.0.0.1`.
- **Lean HTTP/1.1**: Only `GET` and `POST` are accepted. Routes take **no query strings** (`?`, `%`, `#`, `:`, `\` return `400 invalid_http`). `Transfer-Encoding: chunked` and `Content-Encoding` are not supported. Header block max 8 KiB (3 s read timeout).
- **POST requirements**: Must include `Content-Type: application/json`, `Content-Length`, and `X-Operation-Id: <UUID in D format>`. Same extension + same UUID deduplicates for **120 seconds**; reusing a UUID with a different body returns `409 operation_id_reused`. Dedup pool cap: **32 per extension / 256 per window**.
- **Concurrency, timeouts & throttling**: Max **8** concurrent TCP connections per window; **10 s** request deadline; **8 req/s per extension** and **32 req/s total** (1–2 polls/sec is plenty for normal polling). `/v1/playback/lighting/stream` and `/v1/playback/audio-page/stream` bypass per-second throttling and each cap at **4** concurrent SSE streams (15 s `: keepalive`, 5 s write timeout).

#### All 27 paths / 29 operations at a glance

| # | Method & path | Required permission(s) | Body cap | Purpose |
| --- | --- | --- | --- | --- |
| 1 | `GET /v1/capabilities` | Valid token | — | Granted permissions, `apiMajor=1`/`apiMinor=4`, `hostVersion`, `sessionToken`, Dolby MFT flags, ambient lighting config, `audioLyricsPage`, and reserved `customCursor` summary |
| 2 | `GET /v1/session` | `session.read` | — | Current path-free session summary (`metadata`/`metadataVersion`/`metadataKind` omitted unless `metadata.propose` is granted) |
| 3 | `GET /v1/playback/audio-page` | `playback.audio_page` or (`session.read` + `playback.subtitles.read`) | — | Full synchronized audio lyrics page snapshot (track, palette, lyrics, waveform, MainPlayer & DisplayClone `surfaces[]`, active style); see [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) |
| 4 | `GET /v1/playback/audio-page/stream` | Same as above | — | Real-time SSE stream (`state`/`timeline`/`lyrics_changed`/`style_changed`, 15–20 Hz throttled, max 4 streams) |
| 5 | `GET /v1/playback/audio-page/lyrics` | `playback.audio_page` or `playback.subtitles.read` | — | Rich lyrics document page 0 (≤ 100 lines/page: translations, romanization, word spans, duet alignment, interludes) |
| 6 | `GET /v1/playback/audio-page/lyrics/page/{page}` | Same as above | — | Paginated rich lyrics page (`page` ≥ 0, ≤ 100 lines/page) |
| 7 | `GET /v1/playback/audio-page/artwork` | `playback.audio_page` or `session.read` | — | Binary album artwork (PNG/JPEG, ≤ 4 MiB, with `ETag`) |
| 8 | `GET /v1/playback/audio-page/waveform` | `playback.audio_page` or `session.read` | — | Downsampled normalized audio waveform (≤ 256 peaks) |
| 9 | `POST /v1/playback/audio-page/style` | `playback.audio_page` or `appearance.lyrics` | 32 KiB | Synchronously apply or clear audio lyrics page style across MainPlayer & DisplayClone (whitelisted `--ap-*` tokens) |
| 10 | `GET /v1/playback/lyrics` | `session.read` + `playback.subtitles.read` | — | First lyrics page + playback clock (≤ 32 lines/page); details in [LYRIC_API.md](LYRIC_API.md) *(Chinese)* |
| 11 | `GET /v1/playback/lyrics/current` | `session.read` + `playback.subtitles.read` | — | Active line, active word, and `0..1` word progress (poll this for live lyrics) |
| 12 | `GET /v1/playback/lyrics/page/{page}` | `session.read` + `playback.subtitles.read` | — | Specific lyrics page (`0..20000`) |
| 13 | `GET /v1/playback/subtitles` | `playback.subtitles.read` | — | Active subtitle enabled state, delay (s), language, and cues (≤ 2,000 × 512 chars; bitmap tracks return metadata only) |
| 14 | `GET /v1/playback/audio` | `playback.audio.read` | — | ~1 s of frame-aligned interleaved PCM from current position (`pcmBase64` ≤ 512 KiB; unavailable on remote/capture) |
| 15 | `GET /v1/playback/audio/dsp` | `playback.audio.dsp` or `playback.audio.read` | — | Active DSP profile, effective status, sample rates, LUFS gain, and diagnostic codes |
| 16 | `POST /v1/playback/audio/dsp` | `playback.audio.dsp` | 32 KiB | Apply live audio DSP (30/31/15-band & 8-ch EQ, balance, LUFS, FX chain, 7-stem spectral mixer, resample, DSD64–1024) |
| 17 | `GET /v1/playback/video` | `playback.video.read` | — | Active video track dimensions, frame rate, duration, pixel format, and color info |
| 18 | `GET /v1/playback/lighting` | `playback.lighting.read` | — | Latest edge ambient lighting snapshot (12 top/bottom zones, 7 left/right zones, `videoRect`, dominant RGB, avg luminance) |
| 19 | `GET /v1/playback/lighting/stream` | `playback.lighting.read` | — | Real-time SSE ambient lighting stream (`text/event-stream`, `event: lighting`, up to 15 fps) |
| 20 | `POST /v1/playback/overlay` | `playback.video.overlay` | 512 KiB | Submit, append, or clear timed plain-text/danmaku cues on local video |
| 21 | `POST /v1/commands` | `playback.control` | 64 KiB | Execute `play` / `pause` / `seek` / `volume` / `previous` / `next` / `toggle-lyrics` / `show-lyrics` / `hide-lyrics` |
| 22 | `POST /v1/metadata/proposals` | `metadata.propose` | 32 KiB | Queue an editorial metadata proposal for user review (`202 awaiting_review`) |
| 23 | `GET /v1/operations/{operationId}` | Valid token | — | Poll status of this extension's recent proposals/operations (UUID `D` format) |
| 24 | `POST /v1/appearance` | Matching `appearance.*` | 32 KiB | Switch preset or save full user override for this extension |
| 25 | `GET /v1/appearance/cursor` | `appearance.cursor` or `appearance.theme` | — | Read reserved cursor API state & registered scheme metadata (`supported: false`, `cursor_api_reserved`); see [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) |
| 26 | `POST /v1/appearance/cursor` | `appearance.cursor` | 32 KiB | Validate cursor request contract (`400` on invalid/`hidden` slot; `409 cursor_api_reserved` when valid) |
| 27 | `POST /v1/tips` | `tips.append` | 32 KiB | Append plain-text daily tips for `autoplay` or `autolibrary` |
| 28 | `GET /v1/library/sections` | `library.sections` | — | List custom sections and badges registered by this extension |
| 29 | `POST /v1/library/sections/{sectionId}/items` | `library.sections` | 2 MiB | Replace items in this extension's `remote-catalog`/`hybrid` section (up to 2,000 items) |

#### Key request payloads

**1. Playback commands (`POST /v1/commands`)**

`action` must be present in `/v1/session`'s `commands` array. Only `seek` (seconds, `0..durationSeconds`) and `volume` (`0..1`) accept `value`; omit `value` for all other actions:

```json
{ "sessionToken": "<from /v1/session>", "action": "seek", "value": 42.5 }
```

**2. Audio DSP (`GET` / `POST /v1/playback/audio/dsp`)**

Current 1.18.5 supports **30-band Audition EQ** (`<31` low-shelf, `40..20k` 28 peaking bands, `>25k` high-shelf auto-bypassed at ≤48 kHz), attenuation-only **channel balance** (preserving FC/LFE), **LUFS loudness normalization**, and **DSD1024**, while staying backward-compatible with legacy 31/15-band EQ payloads:

```json
{
  "sessionToken": "<optional; omit for global default>",
  "enabled": true,
  "bypass": false,
  "equalizerEnabled": true,
  "equalizer30Band": true,
  "equalizer30Db": [0,0,1.2,1.5,0.8,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.8,1.2,0.5,0],
  "equalizerPerChannel": false,
  "equalizerQ": 1.41,
  "preampDb": 0,
  "channelBalance": 0,
  "loudnessNormalizationEnabled": false,
  "loudnessTargetLufs": -14.0,
  "effectsChainEnabled": true,
  "highPassHz": null,
  "lowPassHz": null,
  "highPassSlopeOrder": 2,
  "lowPassSlopeOrder": 2,
  "lowShelfDb": 0,
  "highShelfDb": 0,
  "saturation": 0,
  "bitCrush": 0,
  "wowFlutter": 0,
  "vinylNoise": 0,
  "stereoWidth": 1.0,
  "compressorAmount": 0,
  "reverbMix": 0,
  "reverbDecaySeconds": 1.2,
  "reverbDamping": 0.45,
  "reverbPreDelayMs": 12,
  "pitchSemitones": 0,
  "spectralMixer": {
    "enabled": false,
    "fftSize": 2048,
    "components": { "drums": 1.0, "bass": 1.0, "guitar": 1.0, "piano": 1.0, "strings": 1.0, "vocals": 1.0, "other": 1.0 }
  },
  "sampleConversionEnabled": true,
  "resampleMode": "off",
  "targetSampleRate": 0,
  "resampleFilter": "precise_minimum",
  "pcmToDsdEnabled": false,
  "dsdTargetRate": "dsd64",
  "dsdModulatorOrder": 5,
  "dsdModulatorType": "5th_clans",
  "sdmGainDb": 0,
  "parallelSigmaDelta": true,
  "nativeDsdProcessing": true,
  "dsdToPcmFilter": "recommended_30k",
  "dsdToPcmGainDb": 6.0
}
```

> Range notes:
> - EQ bands: `-15..+15 dB`; per-channel matrix `perChannelEqualizer30Db` (or legacy `perChannelEqualizer31Db`) supports up to 8 channels (`FL, FR, FC, LFE, BL, BR, SL, SR`); `equalizerQ` left at `1.41` auto-resolves to ISO 1/3-octave `4.318` in 30/31-band or per-channel mode.
> - `channelBalance`: `-1.0` (left) to `+1.0` (right); `loudnessTargetLufs`: `-24..-6` (compensation clamped to `-15..+12 dB`); `preampDb`: `-18..+12`; `pitchSemitones`: `-12..+12`.
> - `spectralMixer`: `fftSize` `1024` or `2048`; 7 component gains `0..2.0` (legacy aliases `percussive`/`low-harmonic`/`plucked`/`keys`/`orchestra`/`center-vocal`/`residual` also accepted).
> - `resampleMode`: `off` / `compatibility` / `upsample` / `downsample` / `fixed` / `max_pcm` / `max_pcm_power2` / `dsd` / `custom`; `targetSampleRate`: `0` or `8000..768000`; `customSampleRates`: up to 24 entries; `resampleFilter`: `precise_linear`/`precise_minimum`/`smooth_linear`/`smooth_minimum`; `dsdTargetRate`: `dsd64`–`dsd1024`.
> - `GET /v1/playback/audio/dsp` reports `active`, `outputReady`, `resampleActive`, `inputSampleRate`, `outputSampleRate`, `statusCode` (`audio_dsp_awaiting_output`, `audio_dsp_resample_not_needed`, `audio_dsp_resample_output_unsupported`, `audio_dsp_pcm_to_dop_unsupported`, etc.), `activeSourceIntegratedLufs`, `activeLoudnessCompensationDb`, `lastErrorCode`, `lastErrorDetail`, and `runtimeFaulted`.

**3. Timed text / danmaku overlay (`POST /v1/playback/overlay`)**

Send the first batch with `replace: true`, then append in ascending `start` order (`replace: false`). Caps: **2,048 cues/batch**, **512 KiB** HTTP body, **50,000 cues/session**; send `replace: true` with `cues: []` to clear. Each cue lasts `0.05..20` s (max 256 chars). One extension owns the overlay per video; switching media or revoking permission clears it.

```json
{
  "sessionToken": "<from /v1/session>",
  "replace": true,
  "cues": [
    {
      "start": 12.5,
      "end": 18.5,
      "text": "Nice shot!",
      "rgb": 16777215,
      "fromX": 1.0,
      "toX": 0.0,
      "y": 0.15,
      "opacity": 0.9,
      "fontSize": 24,
      "mode": "scroll",
      "bold": false,
      "outlineRgb": 0
    }
  ]
}
```

**4. Metadata proposals (`POST /v1/metadata/proposals`)**

Targets only the currently playing item or single active library selection, and requires a server advertising `catalog-metadata-v1`. Returns `202` with a review receipt `operationId` — poll `GET /v1/operations/{operationId}` using that receipt ID (not the request's `X-Operation-Id`). Approved edits update library editorial metadata only and **never write back to source files** or overwrite probed duration, codec, resolution, or play stats.

```json
{
  "sessionToken": "<from /v1/session>",
  "expectedMetadataVersion": "<64-hex metadataVersion from /v1/session>",
  "provider": "example.tagger",
  "set": {
    "title": "Updated Title",
    "releaseDate": "2025-07",
    "genres": ["Animation", "Sci-Fi"],
    "credits": [{ "name": "Jane Doe", "role": "director", "order": 0 }],
    "ratings": [{ "source": "example", "value": 8.6, "scale": 10, "votes": 1200 }],
    "externalIds": { "imdb": "tt1234567" }
  },
  "clear": ["tagline"]
}
```

- `set` + `clear` must touch **1–72** disjoint fields (32 KiB HTTP body limit; 32 KiB cumulative stored editorial metadata per item); up to 20 pending proposals per window, expiring after 10 minutes.
- Covers **58 writable fields** and **41 credit roles** (full list in [metadata.schema.json](metadata.schema.json) and [provider-mapping.md](provider-mapping.md) *(Chinese)*):
  - Short text (22, ≤512 chars): `title`, `originalTitle`, `sortTitle`, `album`, `artist`, `albumArtist`, `composer`, `lyricist`, `conductor`, `publisher`, `label`, `copyright`, `status`, `format`, `certification`, `tagline`, `officialWebsite`, `sourceUrl`, `catalogNumber`, `barcode`, `releaseType`, `adaptationSource`
  - String lists (9, ≤128 chars/item, runtime max 64 items): `aliases`, `genres`, `tags`, `countries`, `languages`, `studios`, `networks`, `releaseSubtypes`, `isrcs`
  - Integers (10): `year`, `season`, `episode`, `totalSeasons`, `totalEpisodes`, `trackNumber`, `trackTotal`, `discNumber`, `discTotal`, `editorialRuntimeSeconds` (`1..86400`)
  - Booleans (3): `isAdult`, `explicit`, `recommended`
  - Dates & overview (4): `overview` (≤12,000 chars), `releaseDate`/`firstReleaseDate`/`endDate` (`yyyy`, `yyyy-MM`, or `yyyy-MM-dd`)
  - Structured (10): `externalIds` (≤16 keys), `credits` (≤192 entries, 41 roles), `ratings` (≤8), plus 7 structured object arrays (`filmReleaseEvents`, `filmSeasons`, `filmCrewDetails`, `releaseEvents`, `releaseMedia`, `musicCreditsDetails`, `discTitles`, max 128 entries and ≤20,000 raw JSON chars each).

**5. Remote library catalog items (`POST /v1/library/sections/{sectionId}/items`)**

Send a JSON array (up to 2,000 items, ≤ 2 MiB) replacing that section's remote catalog:

```json
[
  {
    "externalId": "emby-9812",
    "title": "Sample Film",
    "subtitle": "2025 · Animation",
    "detail": "1080p",
    "mediaType": "video",
    "playbackUri": "https://media.example.org/items/9812/stream.mp4",
    "thumbnailUri": "http://192.168.1.20:8096/Items/9812/Images/Primary",
    "groupKey": "series-100",
    "sourceProvider": "emby",
    "durationSeconds": 5400,
    "sizeBytes": 1073741824,
    "isDirectory": false,
    "metadata": { "codec": "hevc" }
  }
]
```

**6. Appearance switch (`POST /v1/appearance`) & daily tips (`POST /v1/tips`)**

```json
// POST /v1/appearance ("override" replaces the whole user override, not a partial patch)
{
  "sessionToken": "<from /v1/session>",
  "preset": "presets/default.json",
  "override": { "name": "My Override", "theme": { "cornerRadius": 6, "spacing": 8 } }
}

// POST /v1/tips (product: autoplay | autolibrary; 1..32 texts, <=2048 chars each, 512 total per product+language)
{
  "product": "autoplay",
  "language": "en-US",
  "texts": ["Press Space to toggle playback."]
}
```

#### HTTP status codes & stable `code` values

Always branch on the HTTP status and JSON `code` field, never on localized text:

| HTTP | Common `code` values | Meaning |
| --- | --- | --- |
| `200` | `ok` | Applied |
| `202` | `awaiting_review` / `pending_safe_point` | Queued for user review, or staged until an active recording/edit ends |
| `400` | `invalid_http` / `invalid_host` / `invalid_request` / `invalid_page` / `invalid_operation` / `invalid_section` / `operation_id_required` | Malformed HTTP/Host, invalid path, or out-of-range fields |
| `401` | `authorization_required` / `authorization_revoked` | Bad or revoked Bearer token |
| `403` | `permission_denied` / `cross_origin_denied` | Missing permission or disallowed `Origin` header |
| `404` | `not_found` / `section_not_found` | No active media resource or unknown section |
| `408` | `request_expired` | Exceeded 10 s request deadline |
| `409` | `context_changed` / `operation_id_reused` / `cursor_api_reserved` / `overlay_unavailable` / `overlay_in_use` / `proposal_budget` / `resource_unavailable` / `audio_dsp_unavailable` / `tips_unavailable` / `host_unavailable` | Track/library changed (re-fetch `/v1/session`), UUID reused with different payload, or write attempted on reserved cursor endpoint |
| `429` | `rate_limit` / `request_budget` / `stream_budget` | Hit rate limit, 120 s dedup pool cap, or 4-stream SSE cap |

#### Minimal Python client

```python
import json, urllib.request, uuid

PORT = 54321  # Copy from Settings -> Plugins -> API Connection Info
TOKEN = "paste-current-window-bearer-token-never-commit-this"

# Explicitly bypass system proxies for loopback
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api_get(path):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        headers={"Authorization": f"Bearer {TOKEN}"}
    )
    with opener.open(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))

def api_post(path, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "X-Operation-Id": str(uuid.uuid4()),
        },
    )
    with opener.open(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))

session = api_get("/v1/session")
print("Now playing:", session.get("title"), "| Commands:", session.get("commands"))
```

---

## 5. API v2: Sandboxed JavaScript Online Providers (Jint)

Use API v2 to plug in online music, film/TV, lyrics, or cover art providers. Scripts run inside **Jint 4.17.0** with no build step, and users can inspect the JS source directly inside the ZIP. See the official bundled reference under [assets/plugins/online-metadata/](../../assets/plugins/online-metadata/) and [SCRIPT_API_V2.md](SCRIPT_API_V2.md) *(Chinese)*.

### 5.1 Manifest (`schemaVersion: 2, apiMajor: 2`)

- **Required permissions**: `"metadata.online"`, `"network.request"`, `"storage.plugin"` (up to 9 total from `ScriptV2`; v3 server and v4 native permissions are disallowed).
- **`script` fields**:
  - `entryPoint` *(required)*: `scripts/*.js`, evaluated last.
  - `modules` (max 24): `scripts/*.js` evaluated in order before `entryPoint`. **Every `.js` file under `scripts/` must be listed in `modules` or `entryPoint`** (max 512 KiB each).
  - `musicSources` / `lyricsSources` / `filmSources`: up to 16 short IDs each (ASCII alphanumeric + `-`, ≤32 chars). *(Note: `videoSubtitleSources` is currently restricted at runtime to the official plugin ID `com.autocard.online-metadata`; do not declare it on third-party plugins.)*
  - `network` *(required, 1–48 entries)*: lowercase public DNS `host` (optional single leading wildcard `*.example.com`; blocks IP literals and `.localhost`/`.local`/`.internal`/`.lan`/`.home.arpa`/`.localdomain`), `minimumIntervalMilliseconds` (`0..60000`), `maximumConcurrency` (`1..4`), optional `userAgent` (default `"AutoCard-Plugin/1.18.5"`).
  - `credentials` (max 8): `id`, `label`, exact non-wildcard `host` (must also exist in `network`), `mode` (`"bearer"`, `"query"`, or `"api-key-or-bearer"`), `queryParameter` (default `"api_key"`). Saved with Windows DPAPI (`CryptProtectData`, CurrentUser) or mode `0600` on Unix. Scripts **never see plaintext secrets** — pass `credential: "<id>"` and the host injects it only when talking to that exact host.
  - `credits` (max 24): `provider`, `notice` (may be empty), optional `logoAsset` (PNG only), HTTPS `website` and `termsUrl` shown in the plugin's About dialog.

### 5.2 Frozen host object `globalThis.AutoCard`

Temporary C# bridge delegates are deleted from `globalThis` during bootstrap, leaving only frozen `AutoCard`, `AutoCard.host`, and `AutoCard.cache`:

| Member | Signature & behavior |
| --- | --- |
| `AutoCard.host` | Read-only `{ hostVersion: "1.18.5", apiMajor: 2 }` |
| `AutoCard.request(spec)` | `Promise<{ status, url, text, headers }>`. `spec`: `{ url, method?: "GET"\|"POST", body?, contentType?, headers?, credential?, timeoutMilliseconds? }`. `headers` only allows `Accept`, `Referer`, and `Origin` (`Referer`/`Origin` must also pass the `network` allowlist); `timeoutMilliseconds` clamps to `250..18000` ms (default 18 s); response body max 4 MiB; response `headers` exposes only `content-type` and `retry-after`. Up to 4 redirects (cross-host redirects are rejected when a credential is attached; `301/302/303` converts `POST` to `GET`). Auto-backs off on `429`/`503` and retries at most once. |
| `AutoCard.image(id, url, attribution?, license?)` | `Promise<string>`. Downloads and validates image header (PNG/JPEG/WebP, ≤ 4 MiB, `1..2048` px), reuses disk image cache without spending network budget, registers it for this call, and returns `id`. Put that `id` in `coverId` or artist image fields and leave `images: []` for the host to hydrate. |
| `AutoCard.hasCredential(id)` | `Promise<boolean>` — checks whether a credential slot is populated |
| `AutoCard.cache.get(key, resources=true)` | `Promise<{ value, savedUtc, viewedUtc } \| null>`. Expires after 30 days; pass `resources: false` to read JSON without loading cached images |
| `AutoCard.cache.put(key, value, viewed=false)` | `Promise<boolean>`. Atomically stores JSON (≤ 1 MiB) plus any registered images referenced in `value` (max 65). Disk caps: 48 snapshots / 24 MiB / 30 days; 128 images / 24 MiB / 30 days |
| `AutoCard.cache.list(prefix)` | `Promise<Array<{ key, savedUtc, viewedUtc, bytes }>>` (reads headers only) |
| `AutoCard.cache.viewed(key)` | `Promise<void>` (updates view timestamp, 15-minute throttle) |
| `AutoCard.plain(text)` | Strips HTML tags and decodes entities to plain text (≤ 1 MiB) |
| `AutoCard.xml(text)` | DTD-disabled bounded XML → JS object (≤ 256 KiB, depth ≤ 32; attributes and namespaces ignored) |
| `AutoCard.delay(ms)` | Cancellable delay (`0..60000` ms) |
| `AutoCard.warn(code)` | Appends an observable warning (≤ 128 chars, max 128 per call) merged into `warnings` |

> Per-call sandbox caps: **45 s**, **128 MiB** RAM, **3,000,000** statements, recursion depth **96**, **150 ms** regex timeout, **128** network fetches (`request` + cache-miss `image`), **96 images / 26 MiB** per snapshot, **64** artists, **2,000** tracks, **128** fields, **128** raw documents, **16 MiB** return JSON. Every connection is validated post-DNS by `PublicNetworkGuard` against private/loopback/IMDS/rebind IPs while still supporting user-configured local proxies and active VPN `198.18.0.0/15` Fake-IPs.

### 5.3 Callbacks on `globalThis.plugin`

Assign `globalThis.plugin = { ... }` in your entry script. All 10 methods take a single object argument and return JSON-serializable values or Promises (camelCase fields, camelCase enum strings like `"release"`, `"recording"`, `"artist"`, `"film"`):

| Method | Input | Expected return |
| --- | --- | --- |
| `texts` *(optional)* | `{ language }` | `Record<string, string>` (max 128 keys, key ≤128, value ≤2048; overridden by `locales/*.json` `texts.*`) |
| `search` | `{ query, source }` | `{ candidates: [...], document: { key, url, json }, sourceDocuments?, unavailableSources? }` |
| `lookup` | `{ candidate, language }` (may also include `automaticFilm: true`, `lyricsOnly: true`, or `lightweight: true`) | `{ provider, candidate, fields, tracks, artists, images: [], documents, coverId, warnings }` |
| `cover` | `{ candidate, fullSize? }` | Image resource `id` returned by `AutoCard.image(...)`, or `null` |
| `filmSources` | `{}` | Currently usable film source IDs `string[]` |
| `searchLyrics` | `{ title, artist, source?, matches? }` | `Array<{ id, title, artist, sourceLabel? }>` |
| `readLyrics` | `{ match }` | `{ lines, translation, timedWords, timedTranslation, ttml?, contributors?, sourceLabel? }` |
| `verifyCredential` | `{ id }` | `boolean` (invoked when the user clicks Verify in Settings) |
| `refresh` | `{}` | `{}` (periodic background cache refresh) |
| `markViewed` | `{ provider, id }` | `{}` (called when the user views an item) |

Minimal runnable skeleton:

```javascript
globalThis.plugin = {
  async texts({ language }) {
    return language && language.startsWith("zh")
      ? { title: "示例在线源" }
      : { title: "Example Online Source" };
  },

  async filmSources() {
    return (await AutoCard.hasCredential("mykey")) ? ["example-db"] : [];
  },

  async verifyCredential({ id }) {
    if (id !== "mykey") return false;
    const res = await AutoCard.request({
      url: "https://api.example.org/v1/ping",
      credential: "mykey"
    });
    return res.status >= 200 && res.status < 300;
  },

  async search({ query }) {
    const res = await AutoCard.request({
      url: "https://api.example.org/v1/search?q=" + encodeURIComponent(query.title || "")
    });
    const data = JSON.parse(res.text);
    return {
      candidates: (data.items || []).map(item => ({
        id: String(item.id),
        kind: query.kind,
        title: item.title || "",
        artist: item.artist || "",
        date: item.date || "",
        country: "",
        edition: "",
        tracks: 0,
        discs: 0,
        score: 0.9,
        provider: "example-db"
      })),
      document: { key: "search", url: res.url, json: res.text }
    };
  },

  async lookup({ candidate }) {
    return {
      provider: "example-db",
      candidate,
      fields: [{ key: "overview", value: AutoCard.plain("Sample description") }],
      tracks: [],
      artists: [],
      images: [],
      documents: [],
      coverId: null,
      warnings: []
    };
  },

  async cover() { return null; },
  async searchLyrics() { return []; },
  async readLyrics() { return { lines: null, translation: null, timedWords: null, timedTranslation: null }; },
  async refresh() { return {}; },
  async markViewed() { return {}; }
};
```

> Distribution-channel note: the official bundled `OnlineMetadata.autoplayex` keeps all sources in standalone `Desktop` installers, while `MicrosoftStore` and `Steam` builds strip NetEase, QQ Music, and AMLL TTML DB scripts/hosts/credits via `data/channel-flags.json`. Community plugins are not affected by that build flag.

---

## 6. API v3: AutoLibrary Server Plugins

Server plugins run inside `AutoLibrary.Server` (both Windows desktop local server and Linux/Docker headless server) in a collectible `AssemblyLoadContext`. **All server plugin management RPCs (install, enable/disable, settings, remove) require the local owner or a registered server administrator** — ordinary library password clients cannot install or alter server plugins.

### 6.1 Manifest & project setup

- `schemaVersion: 3`, `apiMajor: 3`, `requiresComponents: ["autolibrary"]`;
- `permissions` must include at least one of the following (plus optional `"storage.plugin"`):
  - `"library.terminal.server"`: playback terminal protocol (e.g. SlimProto / Squeezelite);
  - `"library.multimodal_search"`: local multimodal search engine (raises package cap to 2 GiB compressed / 4 GiB expanded, allows `native/` and `models/`).
- `serverModule` block:

```json
"serverModule": {
  "assembly": "modules/MyServerPlugin.dll",
  "entryType": "MyNamespace.MyServerPlugin",
  "protocol": "slimproto"
}
```

Reference `AutoCard.Library.Protocol.dll` at compile time with `Private="false"` — **do not** bundle `AutoCard.Library.Protocol.dll`, `AutoCard.Core.dll`, or `AutoCard.Player.Extensibility.dll` in your `.autoplayex`.

### 6.2 `ILibraryServerPlugin` & `ILibraryServerPluginHost`

Both terminal plugins and multimodal search plugins implement `AutoCard.Library.Protocol.ILibraryServerPlugin` ([LibraryServerPlugins.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryServerPlugins.cs)):

```csharp
public interface ILibraryServerPlugin : IAsyncDisposable
{
    string Id { get; } // Must match manifest.json "id" exactly
    Task StartAsync(ILibraryServerPluginHost host, string settingsJson, CancellationToken ct = default);
    Task<string> ApplySettingsAsync(string settingsJson, CancellationToken ct = default);
    Task<string> ReadSettingsAsync(CancellationToken ct = default);
    Task<LibraryServerPluginDiagnostics> ReadDiagnosticsAsync(CancellationToken ct = default);
    Task StopAsync(CancellationToken ct = default);
}
```

Inside `StartAsync`, the host hands you `ILibraryServerPluginHost`:

- **Context & folders**: `ActiveLibraryId`, `ActiveLibraryChanged`, `HostVersion`, `PluginDataDirectory` (writable config/state), `PluginInstallDirectory` (read-only extracted root for locating `native/` and `models/`), and `ToolsDirectory` (bundled `ffmpeg`).
- **Read-only library access**:
  - `FindAssetAsync` / `ReadAssetsAsync` / `ReadAssetsByCursorAsync(libraryId, afterCursor, limit, mediaTypes)` (`limit` clamped `1..64`)
  - `ReadPlaybackOrderAsync`
  - `OpenMediaLeaseAsync(libraryId, assetId)` → returns a tracked read-only `LibraryServerMediaLease` (`Stream`, metadata, duration, sample rate/bit depth; force-disposed if still open when the plugin stops)
  - `ReadArtworkAsync`, `ReadVideoScrubSpriteAsync` (4×4 video scrub sprite), `ReadLyricsAsync`
- **Logging & capability registration**:
  - `Log(level, message, error?)`
  - `host.RegisterTerminal(libraryId, descriptor, initialStatus, commandHandler)` → `ILibraryTerminalRegistration`
  - `host.RegisterMultimodalInferenceProvider(ILibraryMultimodalInferenceProvider provider)` → `IDisposable`

### 6.3 Two main plugin patterns

1. **Playback terminal plugins (`library.terminal.server`)**:
   - Reference implementation: [AutoCard.Plugin.Squeezelite](../../Shared/src/plugins/AutoCard.Plugin.Squeezelite/) and [SQUEEZELITE_PLUGIN.md](../development/SQUEEZELITE_PLUGIN.md) *(Chinese)*.
   - The broker assigns a deterministic `ClientId` from `(providerId, stableKey)` and preserves offline records for reconnects. Server-managed terminals are capped at **32** (separate from regular desktop/mobile clients) with a 14 s command timeout.
   - Listen on private/loopback networks only, enforce per-IP rate limits and IP-bound stream tokens, and if transcoding, invoke only `host.ToolsDirectory/ffmpeg(.exe)` with `-protocol_whitelist file,pipe`.
2. **Multimodal inference plugins (`library.multimodal_search`)**:
   - Reference implementation: [AutoCard.Plugin.MultiModalSearch](../../Shared/src/plugins/AutoCard.Plugin.MultiModalSearch/) and its out-of-process worker [AutoLibrary.MultiModalSearch.Worker](../../Shared/src/plugins/AutoLibrary.MultiModalSearch.Worker/).
   - Call `host.RegisterMultimodalInferenceProvider(...)` in `StartAsync` with an `ILibraryMultimodalInferenceProvider` implementation (health, compute tier, idle unload, query warmup, plus the 6 inference calls: image embed, visual query text, OCR, audio embed, audio query text, ASR).
   - For heavy runtimes (ONNX Runtime + weights), isolate inference in a child worker process over stdin/stdout NDJSON so idle models can exit cleanly and release RAM. On Linux/macOS, extensionless worker binaries under `native/` automatically receive `chmod 0750` during extraction.

> Current quirks to keep in mind:
> 1. Server plugin settings RPC accepts any valid JSON up to 128 KiB (seeded from `defaultPreset`), though the desktop UI doesn't have a generic schema form renderer yet (it currently shows tailored dialogs for Squeezelite and multimodal plugins).
> 2. Removing a plugin deletes the package and extracted folder and drops a `<id>.removed` tombstone (so bundled packages don't resurrect on restart), while leaving `settings/<id>.json` and `data/<id>/` untouched.

---

## 7. AutoLibrary Multimodal Inference HTTP API v1

If you'd rather run a standalone Python (FastAPI / PyTorch / ONNX), Ollama adapter, or dedicated LAN GPU server instead of writing a C# v3 plugin, implement these 7 HTTP/JSON endpoints. AutoLibrary encrypts all returned vectors and OCR/ASR text into `<library>.ai-index/` and feeds them into its 6-way RRF hybrid search.

### 7.1 Network, security & timeouts

- **Allowed targets**: Loopback (`http://127.0.0.1:*`, `http://[::1]:*`, `http://localhost:*`) and public `https://` by default.
- **Plaintext LAN HTTP**: Requires `AllowLanInferenceEndpoint = true` in server settings, **and currently requires a literal private IP** (e.g. `http://192.168.1.50:8765`, not `http://gpu.local:8765`; `https://` accepts hostnames).
- **SSRF & secret protection**: Disables HTTP proxies and 3xx redirects, caps responses at **8 MiB**, blocks link-local/cloud metadata (`169.254.0.0/16`, `fe80::/10`), and rejects responses that echo back a configured Bearer key (when key length ≥ 8).
- **Privacy**: AutoLibrary never sends local file paths or database asset IDs — only opaque per-batch IDs and bounded images or mono PCM clips.
- **Timeouts**: `/v1/health` = 5 s; text query embed = 4 s default (`300..10000` ms); batch calls = 30 s default (`5..120` s).

### 7.2 All 7 endpoints (exact 1.18.5 wire contract)

> **Important compatibility note**:
> The current 1.18.5 server client ([HttpMultimodalInferenceClient.cs](../../Shared/src/library/AutoCard.Library.Server/HttpMultimodalInferenceClient.cs)) uses slightly different JSON field names than the older reference script [examples/multimodal-search-python/server.py](examples/multimodal-search-python/server.py) (`id`/`mime` vs `itemId`/`mimeType`, `embeddings`/`results` vs `items`, `text_embed`/`audio_text_embed` vs `visual_text`/`audio_text`). Also, the desktop UI currently hides the manual external-URL input, so external endpoints are configured via server settings / admin RPC (`multimodal-settings-save`).
>
> **The table below documents what 1.18.5 actually sends and parses today.** If you want your server to work with both 1.18.5 and any future harmonized spec, accept both `id`/`itemId` and `mime`/`mimeType` on input and list both sets of names in `capabilities`.

| Endpoint | Request body (sent by 1.18.5) | Response body (parsed by 1.18.5) |
| --- | --- | --- |
| `GET /v1/health` | none | `apiVersion` (`1`), `provider` (display name), `capabilities` (recognized: `visual_embed`/`image_embed`, `text_embed`/`visual_text_embed`, `image_ocr`/`ocr`, `audio_embed`, `audio_text_embed`, `audio_asr`/`asr`), `visualModelId`, `visualVectorDim` (`0` or `64..4096`), `audioModelId`, `audioVectorDim`, `ocrModelId`, `asrModelId`, `maxImageBatchSize` (or `maxBatchSize`, `1..64`), `maxAudioBatchSize` (`1..32`), `maxImageSide` (`64..4096`), `accelerator` |
| `POST /v1/embed/image` | `{ "items": [{ "id": "p:0", "mime": "image/png", "dataBase64": "..." }] }` (4×4 video scrub sprites end in `#grid4x4`; return either 16 split vectors as `<base>#cell0..15` / `<base>:0..15` or 1 whole-image vector) | `{ "modelId": "...", "vectorDim": 768, "embeddings": [{ "id": "p:0", "vector": [0.01, ...], "error": null }] }` |
| `POST /v1/embed/text` | `{ "text": "golden retriever on sunset beach", "language": "en-US" }` | `{ "vector": [0.01, ...] }` (`64..4096` finite floats in image vector space) |
| `POST /v1/ocr/image` | `{ "items": [{ "id": "p:0", "mime": "image/png", "dataBase64": "..." }] }` | `{ "modelId": "...", "results": [{ "id": "p:0", "ocrText": "...", "caption": null, "tags": ["..."], "error": null }] }` (`text` is also accepted as an alias for `ocrText`) |
| `POST /v1/embed/audio` | `{ "items": [{ "id": "a:0", "sampleRate": 48000, "channels": 1, "pcm16Base64": "..." }] }` (mono 16-bit LE PCM, up to 3 × 10 s clips/track) | `{ "modelId": "...", "vectorDim": 512, "embeddings": [{ "id": "a:0", "vector": [0.02, ...], "error": null }] }` |
| `POST /v1/embed/audio-text` | `{ "text": "soft piano in the rain", "language": "en-US" }` | `{ "vector": [0.02, ...] }` |
| `POST /v1/asr/audio` | `{ "id": "asr:0", "sampleRate": 16000, "channels": 1, "languageHint": "auto", "pcm16Base64": "..." }` (up to 4 × 15 s clips/item, sent one clip at a time) | `{ "modelId": "...", "error": null, "segments": [{ "startMs": 1200, "endMs": 4800, "text": "...", "acousticTags": "singing,guitar" }] }` |

---

## 8. API v4: AutoPlay Player Managed, Native & Out-of-Process Modules

For low-latency audio/video pipeline extensions (spatial object audio, hardware ambient lighting, frame interpolation, GPU video enhancement, open audio lyrics page, reserved cursor provider) or **out-of-process external media decoders**, use API v4. Managed modules load inside a collectible `AssemblyLoadContext`; `external-media-decoder` runs purely as an **isolated child worker process** without loading any `.NET` assembly or native DLL into the host.

### 8.1 Manifest & multi-platform folder layout

- `schemaVersion: 4`, `apiMajor: 4`, `requiresComponents: ["autoplay"]`;
- Managed / native module `playerModule`:

```json
"playerModule": {
  "assembly": "modules/MyPlayerModule.dll",
  "entryType": "MyNamespace.MyProvider",
  "capability": "video-frame-enhancer",
  "supportedPlatforms": ["windows"]
}
```

- For `capability: "external-media-decoder"`, omit `assembly` and `entryType` and supply `decoderWorker` instead (place executables and private companion libs under `workers/<rid>/` for `win-x64`, `win-arm64`, `linux-x64`, `osx-arm64`; scripts are forbidden on all RIDs, `.exe` is required for `win-*`, and every executable + companion file SHA-256 is verified before every launch — see [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md)).
- `supportedPlatforms` accepts `"windows"`, `"linux"`, `"macos"`, `"android"` (omit for all platforms).
- For managed/native modules, place native shared libraries under `native/<rid>/` (`win-x64`, `win-arm64`, `linux-x64`, `linux-arm64`, `osx-x64`, `osx-arm64`, `android-x64`, `android-arm64`), model weights under `models/`, and shaders under `shaders/` (`.hlsl`/`.glsl`/`.hook`/`.spv`, ≤ 1 MiB).
- Reference `AutoCard.Player.Extensibility.dll` with `Private="false"` — **never** bundle it inside your package.

### 8.2 Seven capabilities & interfaces

| `capability` | Required permission | Entry interface / runtime mode | Summary & reference |
| --- | --- | --- | --- |
| `object-audio-sink` | `playback.audio.object_output` | `IObjectAudioSinkProvider` / `IObjectAudioOutputSink` | Receives decoded signed-24-bit object PCM (1–16 signals, 1–160 samples/frame) + 17-field DAMF/ADM 3D metadata events; includes Little-Endian binary frame codec `ObjectAudioBinaryFrameCodec` (magic `AOAF`) for IPC. See `assets/plugins/windows-spatial-audio/`. |
| `ambient-lighting-sink` | `playback.lighting.read` | `IAmbientLightingSinkProvider` / `IAmbientLightingSink` | Receives `OnLightingFrame(ExtensionAmbientLightingFrame)` callbacks (12/7/12/7 edge RGB + `videoRect`) to drive USB/BLE/LAN light strips. Never block the callback thread. |
| `video-frame-interpolator` | `playback.video.frame_interpolation` | `IVideoFrameInterpolatorProvider` / `IVideoFrameInterpolatorSession` | Synthesizes an intermediate frame at `TimeStep ∈ (0, 1)` between `PreviousFrame` and `NextFrame` and reports elapsed ms & scene-cut fallback. See [FRAME_INTERPOLATION_PLUGIN_API.md](../development/FRAME_INTERPOLATION_PLUGIN_API.md) *(Chinese)* and `AutoCard.Plugin.RifeInterpolator`. |
| `video-frame-enhancer` | `playback.video.enhancement` | `IVideoFrameEnhancerProvider` / `IVideoFrameEnhancerSession` | Supports both **GPU zero-copy** (Windows D3D11 Shared NT Handle + `IDXGIKeyedMutex` + matching `AdapterLuid` + `OutputLease`) and **CPU host memory**, preserving SDR/HDR PQ/HLG color info and live parameter updates. See `AutoCard.Plugin.VideoEnhancer`. |
| `external-media-decoder` | `playback.decoder.external` | **Pure out-of-process Worker Protocol v1** (no `assembly`/`entryType`; `workers/<rid>/`) | Any native language decodes custom video/audio/cinema RAW formats; supports command mode (`probe`/`video`/`audio`/`still`) and persistent `session` NDJSON RPC (single-PID warm seek, hot divisor/pixfmt switch, live `set_params`), all 7 pixel formats (including 4 `BAYER16_*` routed to host Windows D3D11 GPU debayering + exact CPU fallback), custom-extension file open & folder queue admission, companion DLL anti-side-loading verification, and a 3-crash circuit breaker. See [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md). |
| `audio-lyrics-page` | `playback.audio_page` | `IAudioLyricsPageProvider` / `IAudioLyricsPageSession` | In-process audio lyrics page subscriber and synchronized MainPlayer / DisplayClone style host (zero embedded WebView). See [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md). |
| `custom-cursor-provider` | `appearance.cursor` | `ICustomCursorProvider` | Reserved custom mouse cursor provider registration (metadata only via `CustomCursorRuntimeRegistry`; no runtime cursor mutation). See [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md). |

> **Composite capability**: If a `capability: "video-frame-enhancer"` entry type **also implements `IVideoFrameInterpolatorProvider`** and the manifest grants `playback.video.frame_interpolation`, the host registers both capabilities from one plugin (just like the bundled `VideoEnhancer` plugin).

### 8.3 Three pure C99 native ABI & protocol headers (C / C++ / Rust / Zig)

If your core engine is written in C, C++, Rust, or Zig, include the repo's C99 headers directly:

1. **Video Frame Interpolation C ABI v1**: [autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h) (every struct starts with `uint32_t struct_size`)
   - Required exports: `ac_vfi_get_abi_version`, `ac_vfi_probe`, `ac_vfi_create`, `ac_vfi_interpolate`, `ac_vfi_set_param`, `ac_vfi_reset`, `ac_vfi_destroy`.
2. **Video Frame Enhancement C ABI v1**: [autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h)
   - Required exports: `ac_venh_get_abi_version`, `ac_venh_probe`, `ac_venh_create`, `ac_venh_update_param`, `ac_venh_enhance_gpu`, `ac_venh_release_gpu_slot`, `ac_venh_enhance_cpu`, `ac_venh_reset`, `ac_venh_destroy`.
3. **External Media Decoder Out-of-Process Wire Protocol v1**: [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)
   - Defines the 56-byte little-endian `ac_extdec_frame_header` (magic `ACDF`, C11 `_Static_assert`), 16-byte `ac_extdec_clock_packet`, 7 `ac_extdec_pixel_format` values (`BGRA8`, `RGBA16_UNORM`, `RGBA16_FLOAT`, `BAYER16_{RGGB,BGGR,GRBG,GBRG}`), structured `stderr` error codes `1001..1006`, and environment variable macros; hard caps include **64 KiB** per NDJSON control line and **4096 chars** per `stderr` line. Full reference in [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md).

**Three practical native-library tips**:
- The host already handles review-safe bypasses (paused, frame-stepping, frame capture, non-1x speed, high-fps sources, and consecutive frame-budget cooldowns), so just report honest capabilities and timings.
- Wrap every C++ `extern "C"` entry point in `try { ... } catch (...)` so no exception ever crosses the ABI boundary.
- Drain worker thread pools, Vulkan/D3D11 contexts, and shared output slots cleanly before DLL unload (the official bridges also look for optional teardown hooks `ac_vfi_shutdown_runtime` / `ac_venh_release_shared_pools` to avoid Windows `DllMain` / GPU ICD deadlocks on exit).

---

## 9. AutoCard Toolbox Extensions and No-Code Customization

### 9.1 AutoCard Toolbox extensions (Toolbox API v2.0)

AutoCard's Toolbox discovers extensions dynamically and isolates failures: if a plugin fails to load, it renders as a disabled grey card without affecting card ingest, transcoding, or the media browser. Full reference in [TOOLBOX_EXTENSION_SPEC.md](TOOLBOX_EXTENSION_SPEC.md) *(Chinese)* and working sample in [examples/toolbox-sample/](examples/toolbox-sample/).

#### Deployment layout

AutoCard scans `<InstallDir>/tools/toolbox/` once on the first visit to the Toolbox page each run (**there is no in-UI Refresh button yet** — restart AutoCard after adding or updating a tool):

- **Manifest folder (recommended, API v2.0)**: Put `toolbox-manifest.json`, your entry `.dll`, optional `.deps.json`, private dependencies, and `.lang.json` under `tools/toolbox/<your-folder>/`. Each folder loads in its own `AssemblyLoadContext`.
- **Single DLL drop-in (v1.0 compatible)**: Simple zero-dependency tools can drop `<Tool>.dll` + optional `<Tool>.lang.json` directly into `tools/toolbox/`.

#### `toolbox-manifest.json` example

```json
{
  "$schema": "https://autocard.invalid/schemas/toolbox-manifest.schema.json",
  "schemaVersion": 1,
  "apiMajor": 2,
  "id": "org.example.media-audit",
  "name": "Media Audit",
  "author": "Example Studio",
  "version": "1.0.0",
  "minimumHostVersion": "1.18.5",
  "entryAssembly": "Example.MediaAudit.dll",
  "entryType": "Example.MediaAudit.MediaAuditTool",
  "supportedPlatforms": ["windows", "linux"],
  "permissions": ["files.pick", "process.bundled", "storage.toolData", "logs.write"],
  "files": {
    "Example.MediaAudit.dll": "replace-with-64-hex-sha256"
  }
}
```

> Good to know:
> - `id` uses reverse-DNS format and **cannot** start with `autocard.tools.` (reserved for built-ins). Top-level `AutoCard.Tools.*.dll` always load first, and duplicate `Id`s keep the first loaded entry.
> - If `files` is provided, it must cover `entryAssembly` with matching SHA-256 hashes (max 256 files, manifest ≤ 256 KiB, no symlinks).
> - If `entryType` has a typo and matches nothing in the DLL, the loader skips the directory silently instead of showing an error card — double-check the full namespace.

#### Core interfaces (`AutoCard.Toolbox` namespace)

Reference `<InstallDir>/modules/AutoCard.Toolbox.Abstractions.dll` (`Private="false"`) plus `Avalonia 12.1.2` and `FluentAvaloniaUI 3.1.0` (`ExcludeAssets="runtime"` — **do not** copy host/UI DLLs into your plugin folder):

1. **`IToolboxTool` *(required, public parameterless constructor)***:
   - `Id` (match manifest `id`), `Title`, `Description`, `Glyph` (PUA icon glyph like `"\uE8AB"`), `Order` (`0..99` reserved for built-ins; start at `100`+), and `Control CreateView(IToolboxHost host)`.
2. **`IToolboxHost`**:
   - `HostApiVersion` (`"2.0"`), `WindowHandle`, `TopLevel`, `BaseDirectory`, `Localization`
   - `ToolDataDirectory`: isolated `<DataHome>/toolbox-data/<toolId>` (honors `AUTOCARD_DATA_HOME` — store configs/caches here, never in the install folder)
   - `PickInputPathsAsync(folders, title, ct)`: multi-file or folder picker
   - `FindBundledExecutable(toolName)`: locates bundled `ffmpeg` / `ffprobe` (appends `.exe` on Windows)
   - `StartBundledProcessAsync(process, ct)`: starts bundled tools with trust checks and host child-process tracking (`UseShellExecute = false` required; **never kill processes by name** like `ffmpeg`)
   - `WriteLog(level, message)`: writes sanitized logs (`Info`/`Warning`/`Error`, capped at 2,048 chars)
   - `TranscodePresets`: read-only access to the app's transcode presets
   - `TranscodeParameterEditor`: embeds the app's own transcode parameter editor panel (**do not** nest it inside a `ContentDialog`)
3. **`IToolboxToolLifecycle` + `IDisposable` *(recommended for any long-running task)***:
   - Implement `HasActiveTask` and `CancelActiveTaskAsync(ct)` on your `Control` so closing AutoCard warns the user if a job is running and cancels cleanly (5 s budget on page close, 2 s on app shutdown) before `Dispose()`.
4. **`IToolboxLocalizationAware` + `.lang.json`**:
   - Implement `AttachLocalization(IToolboxLocalization localization)`; a sibling `<AssemblyName>.lang.json` overrides an embedded `*.lang.json`.
5. **UI & safety habits**:
   - Views sit inside a horizontally non-scrolling `ScrollViewer`, so keep layouts responsive down to 580 px wide and enable text wrapping;
   - Bind card brushes with `DynamicResourceExtension` (`CardBackgroundFillColorDefaultBrush`, `CardStrokeColorDefaultBrush`, `SubtleFillColorSecondaryBrush`) so light/dark themes switch cleanly;
   - Reuse button classes `action-start` and `danger-delete`, use `FAContentDialog` for modals, and never block the UI thread or call `Thread.Sleep`;
   - **Never modify or delete original files on source camera cards**; write outputs to a temp file first and move atomically without overwriting existing files.

### 9.2 No-code customization across the suite

- **AutoCard theme sync**: AutoCard doesn't have its own plugin manager page, but it automatically reads AutoPlay/AutoLibrary's `extensions/state.json` and applies your active `.autoplayex` `preset.theme` (colors, window chrome, 85 icon slots, fonts). Layout, lyrics, and separate user overrides are not synced to AutoCard.
- **Custom LUTs**: Drop `.cube`, `.3dl`, `.dat`, `.m3d`, or `.csp` files into `<InstallDir>/tools/lut/` (subfolders supported; user LUTs on macOS go in `<DataHome>/tools/lut/`).
- **Custom UI languages**: Edit or add `<lang-code>.json` files under `<InstallDir>/language/`.
- **Custom fonts**: Pick any system font or external `.ttf`/`.otf`/`.ttc` file in Settings (stored under `<DataHome>/appearance/ui-font.json` and `lyrics-font.json`).
- **Custom FFmpeg**:
  - GPL encoders/optical helpers live isolated under `tools/ffmpeg-gpl/`. Deleting that folder cleanly decouples GPL and falls back to 8-bit SDR Windows Media Foundation. You can also point to your own GPL FFmpeg folder in AutoCard Settings or via `AUTOCARD_GPL_FFMPEG_DIR`.
  - To swap the LGPL shared libraries under `tools/`, set `AUTOCARD_ALLOW_CUSTOM_LGPL=1` (logs a warning instead of blocking).
- **Handy CLI flags & environment variables**:
  - `AutoPlay.exe` / `AutoLibrary.exe`: `--no-extensions`, `--fullscreen` / `-f`, `--asset-library`, `--asset-library-path <path>`, `-- <files...>` (up to 128)
  - `AutoLibrary.Server` (headless): `--data <dir>`, `--show-init-code`, `--healthcheck`, `--trust-certificate <fp>`, `--revoke-certificate <fp>`, `--version`, `--about`
  - Environment variables:
    - `AUTOCARD_DATA_HOME`: redirect all app data, caches, plugin data, and toolbox data
    - `AUTOLIBRARY_DATA` / `AUTOLIBRARY_PORT` / `AUTOLIBRARY_MEDIA_ROOTS` / `AUTOLIBRARY_HOST_NAME`: headless server settings
    - `AUTOLIBRARY_DOCKER=1`: instant LAN activation without an init code (first LAN client to create/restore the initial library claims admin); set `AUTOLIBRARY_REQUIRE_INIT_CODE=1` to restore one-time init codes
    - `AUTOCARD_MUSICBRAINZ_MIRROR`: custom public HTTPS MusicBrainz mirror base URL
    - `AUTOCARD_GPL_FFMPEG_DIR` / `AUTOCARD_ALLOW_CUSTOM_LGPL=1`: FFmpeg overrides

---

## 10. LAN Casting, DLNA & Internal Protocols

Just to be clear on what's open vs. internal:

- **Open / standard protocols**:
  - **UPnP / DLNA MediaRenderer 1.0**: AutoPlay can both cast to LAN DLNA renderers and act as a DLNA receiver (requires explicit user approval before proxying an upstream stream, restricts to private networks, blocks loopback/IMDS/CallStranger).
  - **LAN Web Casting**: Tokenized browser casting with optional HTTPS and password cookies, plus a legacy compat fullscreen HTTP mode.
- **Internal protocols (not third-party stability contracts)**:
  - **AutoLibrary mTLS RPC** (default TCP `23334` + UDP `23335` LAN discovery): Mutual TLS 1.2/1.3 (client certs require ECDSA ≥ 256 bit or RSA ≥ 2048 bit), TOFU server fingerprint pinning, LAN-only by default (`AllowExternalAccess = false`), and dual fingerprint + IP brute-force locking. External integrations should use **API v1 loopback HTTP**, **API v3 server plugins**, or **Multimodal Inference HTTP API v1** instead of coupling to the internal RPC wire format.
  - **AutoCard LAN Project / Task Sync** (UDP `53000` / `53001`): User-authorized same-subnet sync, also internal.

---

## 11. Using AI to Help Build Plugins

Because these APIs have crisp schemas and clear boundaries, AI coding tools (ChatGPT, Claude, Gemini, Cursor, Antigravity, etc.) are genuinely good at scaffolding plugins here — usually working in one or two tries if you give them the right context.

### 11.1 What files to hand your AI

Don't dump the whole repo into context. Attach **2–3 focused files** matching your track:

| Plugin type | Files to attach |
| --- | --- |
| Theme / layout / lyrics / control panel (API v1) | This guide + [package.schema.json](package.schema.json) + [examples/soft-player/](examples/soft-player/) (plus [audio-effects.json](../../assets/plugins/audio-effects/panels/audio-effects.json) for panels) |
| Local loopback script (lyrics, lighting, overlay, DSP, metadata) | This guide + [openapi.json](openapi.json) (+ [LYRIC_API.md](LYRIC_API.md) or [metadata.schema.json](metadata.schema.json) if relevant) |
| Online metadata / lyrics source (API v2 JS) | This guide + [assets/plugins/online-metadata/scripts/main.js](../../assets/plugins/online-metadata/scripts/main.js) as a working reference |
| AutoLibrary server plugin (API v3) | This guide + [LibraryServerPlugins.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryServerPlugins.cs) (+ [LibraryMultimodalSearch.cs](../../Shared/src/library/AutoCard.Library.Protocol/LibraryMultimodalSearch.cs) for multimodal) |
| Standalone Python multimodal server | Section 7 of this guide + [examples/multimodal-search-python/server.py](examples/multimodal-search-python/server.py) |
| AutoPlay player managed / native module (API v4) | This guide + the matching `Extension*.cs` contract + `autocard_vfi_abi.h` or `autocard_venh_abi.h` |
| AutoPlay out-of-process external decoder (API v4) | [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) + [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h) + [package.schema.json](package.schema.json) |
| AutoCard Toolbox plugin | Section 9 of this guide + [examples/toolbox-sample/SampleTool.cs](examples/toolbox-sample/SampleTool.cs) |

### 11.2 Copy-paste prompt templates

**Template 1: AutoPlay / AutoLibrary theme package**

```text
Using the AutoCard / AutoPlay / AutoLibrary Open API v1 spec, build a .autoplayex theme package named "<Theme Name>":
- id: org.example.<slug>, version: 1.0.0, minimumHostVersion: 1.18.5
- Style: <describe palette, light/dark preference, corner radius, buttons, or window chrome>
- Request only the appearance.theme permission and verify WCAG contrast >= 4.5:1 for both text and secondaryText against both surface and panel
- Output the directory files, a strict camelCase manifest.json (no comments, no trailing commas, no unknown keys), and a Python build script that computes 64-hex SHA-256 hashes for every file and zips the .autoplayex.
```

**Template 2: Local loopback HTTP / SSE tool**

```text
Write a standalone Python script that connects to AutoPlay / AutoLibrary's API v1 loopback server to <e.g., display live lyrics from /v1/playback/lyrics/current, or stream /v1/playback/lighting/stream to my desk LED strip>.
Requirements:
- Read the port and Bearer token from interactive input or env vars; never hardcode or log the token
- Explicitly disable HTTP proxies when calling 127.0.0.1
- Re-fetch /v1/session on 409 context_changed and back off on 429
- Include Content-Type: application/json and a UUID X-Operation-Id header on every POST request.
```

**Template 3: API v2 sandboxed JS metadata / lyrics source**

```text
Using the API v2 (Jint JS sandbox) guide, build a .autoplayex script plugin for <target API>:
- schemaVersion: 2, apiMajor: 2; permissions: metadata.online, network.request, storage.plugin
- Declare all public HTTPS hosts in script.network and use script.credentials for any API key (no hardcoded secrets)
- Use only the frozen AutoCard host object (request, image, cache, hasCredential, plain, xml, delay, warn) — no fetch, eval, Function, or Node globals
- Implement the required globalThis.plugin methods (including verifyCredential) and include a Python packager script.
```

**Template 4: AutoCard Toolbox tool**

```text
Using AutoCard Toolbox API v2.0 (net10.0 / Avalonia 12.1.2 / FluentAvaloniaUI 3.1.0), build a Toolbox extension that <e.g., inspects video streams and color metadata in batch and exports a CSV>.
Requirements:
- Use id org.example.<name> (never autocard.tools.*)
- Provide .csproj (compile-time references only for AutoCard.Toolbox.Abstractions, Avalonia, and FluentAvaloniaUI), toolbox-manifest.json, bilingual .lang.json, and full C# source
- Implement IToolboxToolLifecycle and IDisposable on the view with proper CancellationToken handling
- Launch ffprobe via host.FindBundledExecutable and host.StartBundledProcessAsync, never block the UI thread, and never modify or delete source files
- Bind brushes with DynamicResource for light/dark theme compatibility.
```

**Template 5: API v4 out-of-process external media decoder (C / C++ / Rust / Zig)**

```text
Using the AutoPlay External Media Decoder Plugin spec (API v4 external-media-decoder / Wire Protocol v1) and autocard_extdec_protocol.h, build an out-of-process .autoplayex decoder plugin for <target format>:
- schemaVersion: 4, apiMajor: 4; permissions: ["playback.decoder.external"] (plus "ui.panel" if adding a control panel); omit assembly and entryType
- Place the worker binary and all private companion shared libraries under workers/win-x64/ (entry must end in .exe, zero script files allowed on any RID) and hash every file in manifest.files with 64-hex SHA-256; if matching .mxf, declare mxfPictureEssenceUls or magicBytes and keep fallbackOnly: true
- #include "autocard_extdec_protocol.h" directly; implement probe / video / still (plus optional audio and persistent session NDJSON RPC — flush stdout immediately after every reply and keep lines <= 64 KiB)
- For camera RAW sensor data, emit bayer16_{rggb,bggr,grbg,gbrg} frames with color side-data JSON so the host's Windows D3D11 GPU debayer shader handles demosaicing
- Include build instructions and a Python packager script (presets/default.json must be {"name":"Default"} without a theme field).
```

### 11.3 Twelve common mistakes AI makes (quick checklist)

1. **Inventing fields or leaving trailing commas**: The `.autoplayex` JSON loader rejects unknown properties, duplicate keys, comments, and trailing commas.
2. **Missing a file in `manifest.files`**: Even an extra `README.md` or an unhashed companion `.dll` under `workers/<rid>/` makes package inspection or worker launch fail.
3. **Low contrast grays**: AI-picked `secondaryText` colors often dip below 4.5:1 — check contrast ratios before packaging.
4. **Loopback calls hitting a local proxy or missing `X-Operation-Id`**: Always disable proxy lookup for `127.0.0.1` and attach a fresh UUID on every POST.
5. **Calling `fetch` or `setTimeout` inside API v2 JS**: The Jint sandbox uses `AutoCard.request` and `AutoCard.delay`, not browser or Node globals.
6. **Bundling host DLLs**: Never copy `AutoCard.Player.Extensibility.dll`, `AutoCard.Library.Protocol.dll`, `AutoCard.Core.dll`, `AutoCard.Toolbox.Abstractions.dll`, `Avalonia*`, or `FluentAvalonia*` into your plugin output.
7. **Assuming Schemas cover every incremental DSP/runtime rule**: [package.schema.json](package.schema.json) and [openapi.json](openapi.json) are synced with all 26 permissions, 27 loopback paths, `externalDecoderWorker`, `audioLyricsPage`, and `cursorScheme`, while incremental DSP options (30-band EQ, channel balance, LUFS, DSD1024) and runtime constraints follow this guide.
8. **Copying old `server.py` field names verbatim for Multimodal HTTP API v1**: Match 1.18.5's live wire fields (`id`/`mime`, `embeddings`/`results`, `text_embed`/`audio_text_embed`) as noted in Section 7 so you don't hit HTTP 422.
9. **Looking for a Toolbox "Refresh" button**: AutoCard scans `tools/toolbox/` once on first Toolbox visit per launch — restart AutoCard after copying files in.
10. **Uncaught C++ exceptions or unsafe DLL teardown**: Wrap every `extern "C"` export in `try/catch (...)` and stop threads/GPU resources cleanly before unload.
11. **Shipping scripts under `workers/`, omitting `.mxf` match rules, or adding `theme` to `presets/default.json`**: Scripts (`.bat`/`.cmd`/`.ps1`/`.sh`/`.py`/etc.) are rejected under `workers/` on every RID, `.mxf` requires `mxfPictureEssenceUls` or `magicBytes`, and packages without `appearance.theme` must keep `presets/default.json` to `{"name":"Default"}`.
12. **Forgetting `fflush(stdout)` in `session` mode or writing binary frames in text mode**: Buffered `stdout` stalls NDJSON RPC until timeout, and Windows text-mode `stdout` corrupts binary ACDF headers by translating `\n` to `\r\n`.

---

## 12. Related Docs, Contracts & Source Index

- **Guides**:
  - [Extensions Directory Overview (English)](README.en.md) · [中文入口](README.md) · [中文完整指南](API_DEVELOPER_GUIDE.md)
  - [Live Lyrics API](LYRIC_API.md) *(Chinese)*
  - [Open Audio Lyrics Page API (`playback.audio_page`)](AUDIO_LYRICS_PAGE_API.md) *(Chinese)*
  - [Reserved Custom Mouse Cursor API (`appearance.cursor`)](CUSTOM_CURSOR_API.md) *(Chinese)*
  - [AutoPlay External Media Decoder Plugin Guide (API v4 Out-of-Process Protocol v1)](EXTERNAL_DECODER_PLUGIN_API.md) *(Chinese)*
  - [JavaScript Provider API v2](SCRIPT_API_V2.md) *(Chinese)*
  - [Third-Party Metadata Mapping Reference](provider-mapping.md) *(Chinese)*
  - [AutoLibrary Multimodal Inference HTTP API v1](MULTIMODAL_INFERENCE_API_V1.md) *(Chinese)*
  - [AutoLibrary Squeezelite Server Plugin Notes](../development/SQUEEZELITE_PLUGIN.md) *(Chinese)*
  - [AutoPlay Frame Interpolation Plugin Guide (API v4 / C ABI v1)](../development/FRAME_INTERPOLATION_PLUGIN_API.md) *(Chinese)*
  - [AutoCard Toolbox Extension Spec (API v2.0)](TOOLBOX_EXTENSION_SPEC.md) *(Chinese)*
- **Machine-readable contracts & C headers**:
  - [openapi.json](openapi.json) · [package.schema.json](package.schema.json) · [metadata.schema.json](metadata.schema.json) · [toolbox-manifest.schema.json](toolbox-manifest.schema.json) · [plugin-catalog.schema.json](plugin-catalog.schema.json)
  - [autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h) · [autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h) · [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h)
- **Examples & bundled references**:
  - [examples/](examples/README.md) (`soft-player`, `toolbox-sample`, `multimodal-search-python`, `build-example.py`, `read-current.py`)
  - Official reference source under `assets/plugins/` (`audio-effects`, `online-metadata`, `video-enhancer`, `windows-spatial-audio`, `squeezelite-terminal`, `multimodal-search`) and `Shared/src/plugins/`.
