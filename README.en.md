# AutoCard / AutoPlay / AutoLibrary Open API & Plugin Docs

**Language:** [简体中文](README.md) | **English**

> **Main Developer Guide (start here):** [AutoCard / AutoPlay / AutoLibrary Open API & Plugin Development Guide](API_DEVELOPER_GUIDE.en.md)

This folder holds all public API documentation, JSON Schemas, C ABI headers, and runnable examples for the AutoCard suite (host version **1.18.5**, .NET 10 / Avalonia 12.1.2 / FluentAvalonia 3.1.0). Pick the files you need whether you're building a plugin by hand or feeding specs to an AI coding assistant.

## Documentation Map

| File | What's inside |
| --- | --- |
| [API_DEVELOPER_GUIDE.en.md](API_DEVELOPER_GUIDE.en.md) | **Complete all-in-one guide (English)**: API v1–v4 `.autoplayex` plugins (26 permissions, 7 v4 capabilities including out-of-process external media decoders), all 27 loopback HTTP/SSE paths / 29 operations (`apiMinor=4`), Multimodal Inference HTTP API v1, AutoCard Toolbox API v2.0, no-code customization, and AI-assisted plugin development prompts & checklist |
| [API_DEVELOPER_GUIDE.md](API_DEVELOPER_GUIDE.md) | **Complete all-in-one guide (简体中文)** |
| [LYRIC_API.md](LYRIC_API.md) | Real-time lyrics & word-level timing loopback API *(Chinese)* |
| [AUDIO_LYRICS_PAGE_API.md](AUDIO_LYRICS_PAGE_API.md) | **Open Audio Lyrics Page API (`playback.audio_page`)**: MainPlayer ↔ DisplayClone alignment, SSE stream, binary artwork/waveform, whitelisted `--ap-*` tokens, zero embedded WebView *(Chinese)* |
| [CUSTOM_CURSOR_API.md](CUSTOM_CURSOR_API.md) | **Reserved Custom Mouse Cursor API (`appearance.cursor`)**: interface reservation, 17 slots / 5 in-app scopes, `cursors/*.cur|ani` packaging rules, `cursor_api_reserved` status *(Chinese)* |
| [SCRIPT_API_V2.md](SCRIPT_API_V2.md) | Sandboxed JavaScript online metadata & lyrics providers (API v2 / Jint) *(Chinese)* |
| [provider-mapping.md](provider-mapping.md) | Field mapping suggestions from common film/anime/music databases to the 58 editorial metadata fields *(Chinese)* |
| [MULTIMODAL_INFERENCE_API_V1.md](MULTIMODAL_INFERENCE_API_V1.md) | AutoLibrary Multimodal Inference HTTP API v1 for custom Python / ONNX / GPU servers *(Chinese)* |
| [TOOLBOX_EXTENSION_SPEC.md](TOOLBOX_EXTENSION_SPEC.md) | AutoCard Toolbox third-party extension spec (Toolbox API v2.0) *(Chinese)* |
| [SQUEEZELITE_PLUGIN.md](../development/SQUEEZELITE_PLUGIN.md) | AutoLibrary server playback terminal reference plugin (API v3 / SlimProto) *(Chinese)* |
| [FRAME_INTERPOLATION_PLUGIN_API.md](../development/FRAME_INTERPOLATION_PLUGIN_API.md) | AutoPlay video frame interpolation plugin & Native C ABI v1 guide (API v4) *(Chinese)* |
| [EXTERNAL_DECODER_PLUGIN_API.md](EXTERNAL_DECODER_PLUGIN_API.md) | AutoPlay out-of-process external media decoder Worker Protocol v1 guide (API v4 `external-media-decoder`, D3D11 GPU Bayer16 debayering, companion DLL SHA-256 checks) *(Chinese)* |

## Schemas, C Headers & Examples

- **Machine-readable contracts**: [openapi.json](openapi.json) · [package.schema.json](package.schema.json) · [metadata.schema.json](metadata.schema.json) · [toolbox-manifest.schema.json](toolbox-manifest.schema.json) · [plugin-catalog.schema.json](plugin-catalog.schema.json)
- **Native C99 ABI & protocol headers**: [autocard_vfi_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_vfi_abi.h) (frame interpolation) · [autocard_venh_abi.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_venh_abi.h) (video enhancement) · [autocard_extdec_protocol.h](../../Shared/src/extensions/AutoCard.Player.Extensibility/Native/autocard_extdec_protocol.h) (out-of-process external media decoder protocol v1)
- **Runnable samples**: [examples/README.md](examples/README.md) (`soft-player` declarative theme, `read-current.py` loopback reader, `build-example.py` packager, `toolbox-sample`, and `multimodal-search-python`)

## Quick User Guide: Install, Upgrade & Safe Launch

1. **Install a `.autoplayex` plugin**: In AutoPlay or AutoLibrary, go to **Settings → Plugins → Load Plugin**, pick a `.autoplayex` file, review the requested permissions, and confirm. Unsigned or third-party-signed community packages show one extra trust prompt before installing.
2. **Install an AutoCard Toolbox tool**: Copy the extension folder (with `toolbox-manifest.json`) or standalone DLL into `<AutoCardInstallDir>/tools/toolbox/` and restart AutoCard.
3. **Upgrades & rollbacks**: `.autoplayex` upgrades require the same `id` and a higher 3-part version (no same-version overwrite or downgrade). Failed upgrades keep your previous working version and settings intact.
4. **Recovery if a plugin misbehaves**: Three startup failures in a row automatically quarantine that plugin on the next launch, or run `AutoPlay.exe --no-extensions` (put media paths after `--`). If an audio/video processor was active during an unclean exit, its master toggle resets to off on the next launch without wiping your sliders or presets.
