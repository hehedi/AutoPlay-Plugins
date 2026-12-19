#!/usr/bin/env python3
"""Validate community/official plugin registry PRs by inspecting manifest.json and SHA-256 of referenced .autoplayex packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from build_catalog import validate_entry

MAX_INSPECT_DOWNLOAD_BYTES = 128 * 1024 * 1024  # CI sanity cap for automatic remote verification


def verify_remote_package(entry: dict, release: dict, pkg: dict) -> None:
    url = pkg["downloadUrl"]
    expected_size = pkg["sizeBytes"]
    expected_sha = pkg["sha256"].upper()

    if expected_size > MAX_INSPECT_DOWNLOAD_BYTES:
        print(f"  [SKIP-LARGE] {pkg['fileName']} ({expected_size} B > CI cap); manual maintainer check required.")
        return

    req = urllib.request.Request(url, headers={"User-Agent": "AutoPlay-Plugins-PR-Validator/1.0"})
    with tempfile.NamedTemporaryFile(suffix=".autoplayex", delete=True) as tmp:
        sha = hashlib.sha256()
        total = 0
        with urllib.request.urlopen(req, timeout=60) as resp:
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status} downloading {url}")
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > expected_size:
                    raise RuntimeError(f"Downloaded bytes exceeded declared sizeBytes ({expected_size})")
                sha.update(chunk)
                tmp.write(chunk)
        tmp.flush()

        if total != expected_size:
            raise RuntimeError(f"Size mismatch: expected {expected_size}, got {total}")
        actual_sha = sha.hexdigest().upper()
        if actual_sha != expected_sha:
            raise RuntimeError(f"SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")

        with zipfile.ZipFile(tmp.name, "r") as zf:
            if "manifest.json" not in zf.namelist():
                raise RuntimeError("Archive missing root manifest.json")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            if manifest.get("id") != entry["id"]:
                raise RuntimeError(f"manifest.id '{manifest.get('id')}' != catalog id '{entry['id']}'")
            if manifest.get("version") != release["version"]:
                raise RuntimeError(f"manifest.version '{manifest.get('version')}' != release version '{release['version']}'")
            if manifest.get("apiMajor", 1) != release.get("apiMajor", 1):
                raise RuntimeError(f"manifest.apiMajor '{manifest.get('apiMajor')}' != release apiMajor '{release.get('apiMajor')}'")
            if sorted(manifest.get("permissions", [])) != sorted(release.get("permissions", [])):
                raise RuntimeError("manifest.permissions does not match catalog permissions declaration")
    print(f"  [OK] {pkg['fileName']} ({total} B, SHA-256 & manifest verified)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-downloads", action="store_true", help="Download and inspect each referenced .autoplayex")
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    targets = args.files
    if not targets:
        targets = sorted((repo_root / "registry" / "official").glob("*.json")) + sorted(
            (repo_root / "registry" / "community").glob("*.json")
        )

    for path in targets:
        if not path.is_file() or path.suffix.lower() != ".json":
            continue
        expected_tier = "official" if "official" in path.parts else "community"
        entry = json.loads(path.read_text(encoding="utf-8"))
        validate_entry(entry, expected_tier, str(path), enforce_filename=True, source_file=path)
        print(f"[SCHEMA OK] {path.name} ({entry['id']}, tier={expected_tier})")
        if args.verify_downloads:
            for release in entry["releases"]:
                for pkg in release["packages"]:
                    verify_remote_package(entry, release, pkg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
