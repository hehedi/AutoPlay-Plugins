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
import posixpath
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
MAX_README_BYTES = 64 * 1024
MAX_PREVIEW_IMAGE_BYTES = 512 * 1024
DEFAULT_PAGES_BASE_URL = "https://hehedi.github.io/AutoPlay-Plugins"
DEFAULT_REPO_URL = "https://github.com/hehedi/AutoPlay-Plugins"
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LANG_TAG_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}$")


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


def is_valid_image_magic(data: bytes) -> bool:
    if len(data) < 12:
        return False
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if data[:3] == b"\xff\xd8\xff":
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def stage_markdown_and_images(
    markdown_text: str,
    source_dir: Path,
    repo_root: Path,
    plugin_id: str,
    out_file_name: str,
    docs_out_dir: Path,
    zf: zipfile.ZipFile | None = None,
    zip_doc_dir: str | None = None,
) -> str:
    """Copy local preview images referenced by Markdown into _site/docs/images/<id>/ and emit rewritten .md."""
    docs_out_dir.mkdir(parents=True, exist_ok=True)
    images_out_dir = docs_out_dir / "images" / plugin_id
    resolved_root = repo_root.resolve()

    def rewrite_image(match: re.Match[str]) -> str:
        alt = match.group(1)
        src = match.group(2).strip()
        if src.startswith("https://"):
            return match.group(0)
        if "://" in src or src.startswith("//"):
            return match.group(0)

        img_bytes: bytes | None = None
        img_name: str | None = None
        if zf is not None and zip_doc_dir is not None:
            zip_rel = posixpath.normpath(posixpath.join(zip_doc_dir, src)).lstrip("/")
            if not zip_rel.startswith("..") and zip_rel in zf.namelist():
                img_bytes = zf.read(zip_rel)
                img_name = Path(zip_rel).name

        if img_bytes is None:
            candidate = (source_dir / src).resolve()
            try:
                candidate.relative_to(resolved_root)
            except ValueError as exc:
                raise ValueError(f"{plugin_id}: preview image path escapes repository root: '{src}'") from exc
            if not candidate.is_file():
                return match.group(0)
            img_name = candidate.name
            img_bytes = candidate.read_bytes()

        assert img_name is not None
        ext = Path(img_name).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError(f"{plugin_id}: unsupported preview image format '{img_name}' (use PNG/JPEG/WebP)")
        size = len(img_bytes)
        if size <= 0 or size > MAX_PREVIEW_IMAGE_BYTES:
            raise ValueError(f"{plugin_id}: preview image '{img_name}' exceeds 512 KiB limit ({size} B)")
        if not is_valid_image_magic(img_bytes):
            raise ValueError(f"{plugin_id}: preview image '{img_name}' failed PNG/JPEG/WebP header check")
        images_out_dir.mkdir(parents=True, exist_ok=True)
        (images_out_dir / img_name).write_bytes(img_bytes)
        return f"![{alt}](images/{plugin_id}/{quote(img_name)})"

    rewritten = MD_IMAGE_RE.sub(rewrite_image, markdown_text)
    encoded = rewritten.encode("utf-8")
    if len(encoded) > MAX_README_BYTES:
        raise ValueError(f"{plugin_id}: Markdown introduction exceeds 64 KiB limit ({len(encoded)} B)")
    (docs_out_dir / out_file_name).write_bytes(encoded)
    return f"docs/{out_file_name}"


def discover_plugin_readmes(
    pkg_path: Path | None,
    zf: zipfile.ZipFile | None,
    plugin_id: str,
    repo_root: Path,
    docs_out_dir: Path,
) -> tuple[str | None, dict[str, str]]:
    """
    Auto-discover Markdown introductions in priority order:
    1. Sidecar <FileStem>.md and <FileStem>.<lang>.md in the same folder as the .autoplayex
    2. Repo-level docs/<plugin-id>.md and docs/<plugin-id>.<lang>.md
    3. Embedded docs/README.md inside the .autoplayex archive
    """
    default_readme_rel: str | None = None
    localized_readmes: dict[str, str] = {}

    default_candidates: list[Path] = []
    localized_roots: list[tuple[Path, str]] = []
    if pkg_path is not None:
        pkg_dir = pkg_path.parent
        stem = pkg_path.stem
        default_candidates.extend([pkg_dir / f"{stem}.md", pkg_dir / f"{plugin_id}.md"])
        localized_roots.extend([(pkg_dir, stem), (pkg_dir, plugin_id)])
    default_candidates.append(repo_root / "docs" / f"{plugin_id}.md")
    localized_roots.append((repo_root / "docs", plugin_id))

    # 1. Default .md (sidecar next to .autoplayex or repo docs/<id>.md)
    for candidate in default_candidates:
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8")
            if text.strip():
                default_readme_rel = stage_markdown_and_images(
                    text, candidate.parent, repo_root, plugin_id, f"{plugin_id}.md", docs_out_dir
                )
                break

    # 2. Localized .<lang>.md (e.g. SubtitleBrowser.en-US.md / docs/<id>.en-US.md)
    for search_dir, prefix in localized_roots:
        if not search_dir.is_dir():
            continue
        for md_file in sorted(search_dir.glob(f"{prefix}.*.md")):
            suffix_part = md_file.name[len(prefix) + 1 : -3]
            if not LANG_TAG_RE.match(suffix_part) or suffix_part in localized_readmes:
                continue
            text = md_file.read_text(encoding="utf-8")
            if text.strip():
                localized_readmes[suffix_part] = stage_markdown_and_images(
                    text, md_file.parent, repo_root, plugin_id, f"{plugin_id}.{suffix_part}.md", docs_out_dir
                )

    # 3. Fallback to embedded docs/README.md inside the .autoplayex ZIP
    if default_readme_rel is None and zf is not None and "docs/README.md" in zf.namelist():
        embedded = zf.read("docs/README.md").decode("utf-8", errors="replace").strip()
        if embedded:
            fallback_dir = pkg_path.parent if pkg_path is not None else repo_root
            default_readme_rel = stage_markdown_and_images(
                embedded, fallback_dir, repo_root, plugin_id, f"{plugin_id}.md", docs_out_dir, zf=zf, zip_doc_dir="docs"
            )

    if default_readme_rel is None and localized_readmes:
        default_readme_rel = localized_readmes.get("zh-CN") or localized_readmes.get("en-US") or next(iter(localized_readmes.values()))

    return default_readme_rel, localized_readmes


def inspect_autoplayex(
    pkg_path: Path,
    folder_kind: str,
    expected_tier: str,
    pages_base_url: str,
    repo_root: Path,
    icons_out_dir: Path,
    docs_out_dir: Path,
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

        readme_rel_path, localized_readmes = discover_plugin_readmes(
            pkg_path, zf, str(manifest["id"]), repo_root, docs_out_dir
        )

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
    if readme_rel_path:
        entry["readmePath"] = readme_rel_path
    if localized_readmes:
        entry["localizedReadmePaths"] = localized_readmes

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
    if "readmePath" in scanned_entry:
        merged["readmePath"] = scanned_entry["readmePath"]
    if "localizedReadmePaths" in scanned_entry:
        merged["localizedReadmePaths"] = scanned_entry["localizedReadmePaths"]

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
    docs_out = out_dir / "docs"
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

    # Stage repo-level docs/<id>.md for JSON-only registry entries (e.g. >100 MB Release-hosted plugins)
    for item in plugins_by_id.values():
        if not item.get("readmePath") and not item.get("localizedReadmePaths"):
            doc_rel, loc_docs = discover_plugin_readmes(None, None, str(item["id"]), repo_root, docs_out)
            if doc_rel:
                item["readmePath"] = doc_rel
            if loc_docs:
                item["localizedReadmePaths"] = loc_docs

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
                repo_root=repo_root,
                icons_out_dir=icons_out,
                docs_out_dir=docs_out,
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
