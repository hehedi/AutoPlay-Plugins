#!/usr/bin/env python3
"""Aggregate registry/official and registry/community JSON entries into dist/catalog.v1.json."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)+$")
VER_RE = re.compile(r"^[0-9]{1,4}\.[0-9]{1,4}(?:\.[0-9]{1,4})?$")
SHA_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
ALLOWED_CATEGORIES = {"playback", "audio", "video", "metadata", "theme", "library-server", "utility"}
ALLOWED_RIDS = {"any", "win-x64", "win-arm64", "linux-x64", "linux-arm64", "osx-arm64", "osx-x64"}
ALLOWED_CHANNELS = {"Desktop", "MicrosoftStore"}
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_ICON_BYTES = 64 * 1024


def validate_entry(entry: dict, expected_tier: str, source_file: Path) -> None:
    plugin_id = entry.get("id", "")
    if not isinstance(plugin_id, str) or len(plugin_id) > 80 or not ID_RE.match(plugin_id):
        raise ValueError(f"{source_file}: invalid plugin id '{plugin_id}'")
    if source_file.stem != plugin_id:
        raise ValueError(f"{source_file}: file stem '{source_file.stem}' must equal id '{plugin_id}'")
    if entry.get("tier") != expected_tier:
        raise ValueError(f"{source_file}: tier '{entry.get('tier')}' does not match directory '{expected_tier}'")
    if expected_tier == "community" and plugin_id.lower().startswith("com.autocard."):
        raise ValueError(f"{source_file}: community plugin cannot use reserved prefix 'com.autocard.'")
    if entry.get("target", "client") not in {"client", "server"}:
        raise ValueError(f"{source_file}: invalid target '{entry.get('target')}'")
    if entry.get("category", "utility") not in ALLOWED_CATEGORIES:
        raise ValueError(f"{source_file}: invalid category '{entry.get('category')}'")

    releases = entry.get("releases")
    if not isinstance(releases, list) or not (1 <= len(releases) <= 32):
        raise ValueError(f"{source_file}: releases must contain 1..32 entries")
    seen_versions: set[str] = set()
    for rel in releases:
        ver = rel.get("version", "")
        if not isinstance(ver, str) or not VER_RE.match(ver):
            raise ValueError(f"{source_file}: invalid release version '{ver}'")
        if ver in seen_versions:
            raise ValueError(f"{source_file}: duplicate release version '{ver}'")
        seen_versions.add(ver)
        packages = rel.get("packages")
        if not isinstance(packages, list) or not (1 <= len(packages) <= 16):
            raise ValueError(f"{source_file}: release {ver} must have 1..16 packages")
        for pkg in packages:
            rid = pkg.get("rid", "any")
            if rid not in ALLOWED_RIDS:
                raise ValueError(f"{source_file}: unsupported rid '{rid}'")
            channels = pkg.get("channels", [])
            if not channels or any(ch not in ALLOWED_CHANNELS for ch in channels):
                raise ValueError(f"{source_file}: invalid channels {channels}")
            sha = pkg.get("sha256", "")
            if not isinstance(sha, str) or not SHA_RE.match(sha):
                raise ValueError(f"{source_file}: invalid sha256 '{sha}'")
            url = pkg.get("downloadUrl", "")
            if not isinstance(url, str) or not url.startswith("https://"):
                raise ValueError(f"{source_file}: downloadUrl must be https://")
            size_bytes = pkg.get("sizeBytes", 0)
            if not isinstance(size_bytes, int) or not (22 <= size_bytes <= 2 * 1024 * 1024 * 1024):
                raise ValueError(f"{source_file}: invalid sizeBytes {size_bytes}")


def load_tier(directory: Path, expected_tier: str) -> list[dict]:
    if not directory.is_dir():
        return []
    entries: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        validate_entry(data, expected_tier, path)
        entries.append(data)
    return entries


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    repo_root: Path = args.repo_root.resolve()
    out_dir: Path = (args.output or (repo_root / "dist")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    official = load_tier(repo_root / "registry" / "official", "official")
    community = load_tier(repo_root / "registry" / "community", "community")

    seen_ids: set[str] = set()
    plugins: list[dict] = []
    for item in official + community:
        key = item["id"].lower()
        if key in seen_ids:
            raise ValueError(f"Duplicate plugin id across registry: {item['id']}")
        seen_ids.add(key)
        plugins.append(item)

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

    icons_src = repo_root / "assets" / "icons"
    if icons_src.is_dir():
        icons_dst = out_dir / "icons"
        icons_dst.mkdir(parents=True, exist_ok=True)
        for icon in icons_src.iterdir():
            if not icon.is_file():
                continue
            if icon.stat().st_size > MAX_ICON_BYTES:
                raise ValueError(f"Icon exceeds 64 KiB limit: {icon}")
            shutil.copy2(icon, icons_dst / icon.name)

    print(f"Built {out_dir / 'catalog.v1.json'} ({len(plugins)} plugins, {len(encoded)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
