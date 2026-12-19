#!/usr/bin/env python3
"""
Aggregate online plugin catalog into dist/catalog.v1.json.

Supports TWO workflows seamlessly (can be used together):
1. Zero-config folder upload (recommended for <= 25 MB / <= 100 MB packages):
   Drop .autoplayex files directly into:
     - packages/official/         (Desktop + MicrosoftStore; OnlineMetadata auto-scoped to Desktop)
     - packages/official-store/   (MicrosoftStore-specific variants, e.g. Store OnlineMetadata)
     - packages/community/        (Community .autoplayex files)
   This script inspects each ZIP's manifest.json, locales/*.json, and iconAsset automatically,
   computes sizeBytes + SHA-256, extracts icons, copies the .autoplayex files to the GitHub Pages
   output directory, and publishes their downloadUrl directly under GitHub Pages.
2. JSON registry + GitHub Releases (for large > 50 MB packages such as MultiModalSearch 554 MB,
   or community PRs referencing external GitHub Releases, or optional rich metadata overrides):
     - registry/official/<id>.json
     - registry/community/<id>.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)+$")
VER_RE = re.compile(r"^[0-9]{1,4}\.[0-9]{1,4}(?:\.[0-9]{1,4})?$")
SHA_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
ALLOWED_CATEGORIES = {"playback", "audio", "video", "metadata", "theme", "library-server", "utility"}
ALLOWED_RIDS = {"any", "win-x64", "win-arm64", "linux-x64", "linux-arm64", "osx-arm64", "osx-x64"}
ALLOWED_CHANNELS = {"Desktop", "MicrosoftStore"}
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_ICON_BYTES = 64 * 1024
DEFAULT_PAGES_BASE_URL = "https://hehedi.github.io/AutoPlay-Plugins"
DEFAULT_REPO_URL = "https://github.com/hehedi/AutoPlay-Plugins"


def infer_category(manifest: dict) -> str:
    if manifest.get("serverModule"):
        return "library-server"
    perms = set(manifest.get("permissions") or [])
    if "metadata.online" in perms or "metadata.propose" in perms:
        return "metadata"
    if "playback.audio.dsp" in perms or "playback.audio.object_output" in perms or "playback.audio.read" in perms:
        return "audio"
    if "playback.video.enhancement" in perms or "playback.video.frame_interpolation" in perms or "playback.video.overlay" in perms:
        return "video"
    if "appearance.theme" in perms or "appearance.layout" in perms or "appearance.lyrics" in perms:
        return "theme"
    if "playback.subtitles.read" in perms or "playback.control" in perms:
        return "playback"
    return "utility"


def infer_rid(file_name: str, manifest: dict) -> str:
    lower = file_name.lower()
    for rid in ("win-x64", "win-arm64", "linux-x64", "linux-arm64", "osx-arm64", "osx-x64"):
        if rid in lower:
            return rid
    pm = manifest.get("playerModule") or {}
    platforms = [str(p).lower() for p in (pm.get("supportedPlatforms") or [])]
    if platforms == ["windows"]:
        return "win-x64"
    if platforms == ["linux"]:
        return "linux-x64"
    if platforms == ["macos"]:
        return "osx-arm64"
    return "any"


def infer_channels(plugin_id: str, folder_kind: str) -> list[str]:
    if folder_kind == "official-store":
        return ["MicrosoftStore"]
    # OnlineMetadata 默认桌面包包含网易云/QQ音乐，自动限定 Desktop；商店版请放入 packages/official-store/
    if plugin_id.lower() == "com.autocard.online-metadata":
        return ["Desktop"]
    return ["Desktop", "MicrosoftStore"]


def extract_locales(zf: zipfile.ZipFile) -> tuple[dict[str, str], dict[str, str]]:
    names: dict[str, str] = {}
    summaries: dict[str, str] = {}
    for entry_name in zf.namelist():
        if not entry_name.startswith("locales/") or not entry_name.endswith(".json"):
            continue
        try:
            data = json.loads(zf.read(entry_name).decode("utf-8"))
        except Exception:
            continue
        locales_obj = data.get("locales") if isinstance(data, dict) else None
        if not isinstance(locales_obj, dict):
            continue
        for lang, table in locales_obj.items():
            if not isinstance(lang, str) or not isinstance(table, dict):
                continue
            loc_name = table.get("manifest.name")
            if isinstance(loc_name, str) and loc_name.strip():
                names[lang] = loc_name.strip()[:120]
            loc_desc = (
                table.get("manifest.description")
                or table.get("manifest.summary")
                or table.get("panel.subtitle")
            )
            if isinstance(loc_desc, str) and loc_desc.strip():
                summaries[lang] = loc_desc.strip()[:400]
    return names, summaries


def inspect_autoplayex(
    pkg_path: Path,
    folder_kind: str,
    expected_tier: str,
    pages_base_url: str,
    icons_out_dir: Path,
    packages_out_dir: Path,
) -> tuple[dict, dict]:
    raw_bytes = pkg_path.read_bytes()
    size_bytes = len(raw_bytes)
    if not (22 <= size_bytes <= 2 * 1024 * 1024 * 1024):
        raise ValueError(f"{pkg_path}: invalid archive size {size_bytes}")
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest().upper()

    with zipfile.ZipFile(pkg_path, "r") as zf:
        if "manifest.json" not in zf.namelist():
            raise ValueError(f"{pkg_path}: missing root manifest.json")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        loc_names, loc_summaries = extract_locales(zf)

        icon_rel_path: str | None = None
        icon_asset = manifest.get("iconAsset")
        if isinstance(icon_asset, str) and icon_asset in zf.namelist():
            icon_bytes = zf.read(icon_asset)
            if 8 <= len(icon_bytes) <= MAX_ICON_BYTES:
                ext = Path(icon_asset).suffix.lower()
                if ext in {".png", ".jpg", ".jpeg"}:
                    icons_out_dir.mkdir(parents=True, exist_ok=True)
                    icon_file = f"{manifest['id']}{ext}"
                    (icons_out_dir / icon_file).write_bytes(icon_bytes)
                    icon_rel_path = f"icons/{icon_file}"

    plugin_id = str(manifest["id"])
    if expected_tier == "community" and plugin_id.lower().startswith("com.autocard."):
        raise ValueError(f"{pkg_path}: community plugin cannot use reserved prefix 'com.autocard.'")

    # Copy package into Pages output directory so GitHub Pages serves it directly with zero Release step
    dest_dir = packages_out_dir / folder_kind
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pkg_path, dest_dir / pkg_path.name)

    download_url = f"{pages_base_url.rstrip('/')}/packages/{folder_kind}/{quote(pkg_path.name)}"
    rid = infer_rid(pkg_path.name, manifest)
    channels = infer_channels(plugin_id, folder_kind)
    published_utc = dt.datetime.fromtimestamp(pkg_path.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    pkg_obj = {
        "rid": rid,
        "channels": channels,
        "fileName": pkg_path.name,
        "sizeBytes": size_bytes,
        "sha256": sha256_hex,
        "downloadUrl": download_url,
    }

    default_summary = (
        loc_summaries.get("zh-CN")
        or loc_summaries.get("en-US")
        or next(iter(loc_summaries.values()), None)
        or f"{manifest['name']} (v{manifest['version']})"
    )

    entry: dict = {
        "id": plugin_id,
        "tier": expected_tier,
        "target": "server" if manifest.get("serverModule") else "client",
        "category": infer_category(manifest),
        "name": str(manifest["name"]),
        "summary": default_summary,
        "author": str(manifest["author"]),
        "homepageUrl": DEFAULT_REPO_URL,
        "repositoryUrl": DEFAULT_REPO_URL,
        "releases": [
            {
                "version": str(manifest["version"]),
                "publishedUtc": published_utc,
                "apiMajor": int(manifest.get("apiMajor", 1)),
                "minimumHostVersion": str(manifest.get("minimumHostVersion", "1.18.5")),
                "requiresComponents": list(manifest.get("requiresComponents") or ["autoplay"]),
                "permissions": list(manifest.get("permissions") or []),
                "packages": [pkg_obj],
            }
        ],
    }
    if loc_names:
        entry["localizedNames"] = loc_names
    if loc_summaries:
        entry["localizedSummaries"] = loc_summaries
    if icon_rel_path:
        entry["iconPath"] = icon_rel_path
    elif isinstance(manifest.get("iconGlyph"), str) and len(manifest["iconGlyph"]) == 1:
        entry["iconGlyph"] = manifest["iconGlyph"]

    return entry, pkg_obj


def merge_package_into_entry(base_entry: dict, scanned_entry: dict, scanned_pkg: dict) -> dict:
    """Merge a folder-uploaded .autoplayex into an existing metadata entry (preserving rich localized text/tags)."""
    merged = dict(base_entry)
    # Preserve richer metadata from registry JSON if present; fill missing icons/locales from ZIP
    if "iconPath" not in merged and "iconPath" in scanned_entry:
        merged["iconPath"] = scanned_entry["iconPath"]
    if "iconGlyph" not in merged and "iconGlyph" in scanned_entry:
        merged["iconGlyph"] = scanned_entry["iconGlyph"]
    if "localizedNames" not in merged and "localizedNames" in scanned_entry:
        merged["localizedNames"] = scanned_entry["localizedNames"]
    if "localizedSummaries" not in merged and "localizedSummaries" in scanned_entry:
        merged["localizedSummaries"] = scanned_entry["localizedSummaries"]

    scanned_rel = scanned_entry["releases"][0]
    releases = [dict(r) for r in merged.get("releases", [])]

    # Replace or append package inside matching version, or prepend new version
    target_rel = next((r for r in releases if r.get("version") == scanned_rel["version"]), None)
    if target_rel is None:
        releases.insert(0, scanned_rel)
    else:
        target_rel["apiMajor"] = scanned_rel["apiMajor"]
        target_rel["minimumHostVersion"] = scanned_rel["minimumHostVersion"]
        target_rel["requiresComponents"] = scanned_rel["requiresComponents"]
        target_rel["permissions"] = scanned_rel["permissions"]
        existing_pkgs = list(target_rel.get("packages") or [])
        # Drop any stale placeholder package with same rid and overlapping channels
        scanned_channels = set(scanned_pkg["channels"])
        kept_pkgs = [
            p for p in existing_pkgs
            if not (p.get("rid", "any") == scanned_pkg["rid"] and set(p.get("channels", [])) & scanned_channels)
        ]
        kept_pkgs.append(scanned_pkg)
        target_rel["packages"] = kept_pkgs

    merged["releases"] = releases
    return merged


def validate_entry(entry: dict, expected_tier: str, source_label: str, enforce_filename: bool = False, source_file: Path | None = None) -> None:
    plugin_id = entry.get("id", "")
    if not isinstance(plugin_id, str) or len(plugin_id) > 80 or not ID_RE.match(plugin_id):
        raise ValueError(f"{source_label}: invalid plugin id '{plugin_id}'")
    if enforce_filename and source_file is not None and source_file.stem != plugin_id:
        raise ValueError(f"{source_label}: file stem '{source_file.stem}' must equal id '{plugin_id}'")
    if entry.get("tier") != expected_tier:
        raise ValueError(f"{source_label}: tier '{entry.get('tier')}' does not match '{expected_tier}'")
    if expected_tier == "community" and plugin_id.lower().startswith("com.autocard."):
        raise ValueError(f"{source_label}: community plugin cannot use reserved prefix 'com.autocard.'")
    if entry.get("target", "client") not in {"client", "server"}:
        raise ValueError(f"{source_label}: invalid target '{entry.get('target')}'")
    if entry.get("category", "utility") not in ALLOWED_CATEGORIES:
        raise ValueError(f"{source_label}: invalid category '{entry.get('category')}'")

    releases = entry.get("releases")
    if not isinstance(releases, list) or not (1 <= len(releases) <= 32):
        raise ValueError(f"{source_label}: releases must contain 1..32 entries")
    seen_versions: set[str] = set()
    for rel in releases:
        ver = rel.get("version", "")
        if not isinstance(ver, str) or not VER_RE.match(ver):
            raise ValueError(f"{source_label}: invalid release version '{ver}'")
        if ver in seen_versions:
            raise ValueError(f"{source_label}: duplicate release version '{ver}'")
        seen_versions.add(ver)
        packages = rel.get("packages")
        if not isinstance(packages, list) or not (1 <= len(packages) <= 16):
            raise ValueError(f"{source_label}: release {ver} must have 1..16 packages")
        for pkg in packages:
            rid = pkg.get("rid", "any")
            if rid not in ALLOWED_RIDS:
                raise ValueError(f"{source_label}: unsupported rid '{rid}'")
            channels = pkg.get("channels", [])
            if not channels or any(ch not in ALLOWED_CHANNELS for ch in channels):
                raise ValueError(f"{source_label}: invalid channels {channels}")
            sha = pkg.get("sha256", "")
            if not isinstance(sha, str) or not SHA_RE.match(sha):
                raise ValueError(f"{source_label}: invalid sha256 '{sha}'")
            url = pkg.get("downloadUrl", "")
            if not isinstance(url, str) or not url.startswith("https://"):
                raise ValueError(f"{source_label}: downloadUrl must be https://")
            size_bytes = pkg.get("sizeBytes", 0)
            if not isinstance(size_bytes, int) or not (22 <= size_bytes <= 2 * 1024 * 1024 * 1024):
                raise ValueError(f"{source_label}: invalid sizeBytes {size_bytes}")


def load_json_tier(directory: Path, expected_tier: str) -> list[dict]:
    if not directory.is_dir():
        return []
    entries: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        validate_entry(data, expected_tier, str(path), enforce_filename=True, source_file=path)
        entries.append(data)
    return entries


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--pages-base-url", type=str, default=DEFAULT_PAGES_BASE_URL)
    args = parser.parse_args()

    repo_root: Path = args.repo_root.resolve()
    out_dir: Path = (args.output or (repo_root / "dist")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    icons_out = out_dir / "icons"
    packages_out = out_dir / "packages"

    # 1. Copy static icons first
    icons_src = repo_root / "assets" / "icons"
    if icons_src.is_dir():
        icons_out.mkdir(parents=True, exist_ok=True)
        for icon in icons_src.iterdir():
            if not icon.is_file():
                continue
            if icon.stat().st_size > MAX_ICON_BYTES:
                raise ValueError(f"Icon exceeds 64 KiB limit: {icon}")
            shutil.copy2(icon, icons_out / icon.name)

    # 2. Load explicit JSON registry entries (optional metadata & Release-hosted large packages)
    plugins_by_id: dict[str, dict] = {}
    for item in load_json_tier(repo_root / "registry" / "official", "official"):
        plugins_by_id[item["id"].lower()] = item
    for item in load_json_tier(repo_root / "registry" / "community", "community"):
        key = item["id"].lower()
        if key in plugins_by_id:
            raise ValueError(f"Duplicate plugin id across registry: {item['id']}")
        plugins_by_id[key] = item

    # 3. Auto-scan folder-uploaded .autoplayex packages (zero JSON / zero Release hassle!)
    folder_specs = [
        ("official", "official"),
        ("official-store", "official"),
        ("community", "community"),
    ]
    scanned_count = 0
    for folder_kind, expected_tier in folder_specs:
        pkg_dir = repo_root / "packages" / folder_kind
        if not pkg_dir.is_dir():
            continue
        for pkg_path in sorted(pkg_dir.glob("*.autoplayex")):
            scanned_entry, scanned_pkg = inspect_autoplayex(
                pkg_path,
                folder_kind=folder_kind,
                expected_tier=expected_tier,
                pages_base_url=args.pages_base_url,
                icons_out_dir=icons_out,
                packages_out_dir=packages_out,
            )
            key = scanned_entry["id"].lower()
            if key in plugins_by_id:
                existing = plugins_by_id[key]
                if existing.get("tier") != expected_tier:
                    raise ValueError(f"Tier conflict for plugin id '{scanned_entry['id']}' ({pkg_path})")
                merged = merge_package_into_entry(existing, scanned_entry, scanned_pkg)
                validate_entry(merged, expected_tier, str(pkg_path))
                plugins_by_id[key] = merged
            else:
                validate_entry(scanned_entry, expected_tier, str(pkg_path))
                plugins_by_id[key] = scanned_entry
            scanned_count += 1

    plugins = sorted(
        plugins_by_id.values(),
        key=lambda p: (0 if p.get("tier") == "official" else 1, str(p.get("id", "")).lower()),
    )

    catalog = {
        "schemaVersion": 1,
        "generatedUtc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "catalogName": "AutoPlay Official & Community Plugins",
        "plugins": plugins,
    }

    encoded = json.dumps(catalog, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > MAX_CATALOG_BYTES:
        raise ValueError(f"catalog.v1.json exceeds {MAX_CATALOG_BYTES} bytes ({len(encoded)} B)")

    (out_dir / "catalog.v1.json").write_bytes(encoded)
    schema_src = repo_root / "catalog.schema.json"
    if schema_src.is_file():
        shutil.copy2(schema_src, out_dir / "catalog.schema.json")

    print(
        f"Built {out_dir / 'catalog.v1.json'} "
        f"({len(plugins)} plugins, {scanned_count} folder-scanned .autoplayex, {len(encoded)} bytes)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
