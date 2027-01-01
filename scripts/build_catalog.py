#!/usr/bin/env python3
"""
Aggregate online plugin catalog into dist/catalog.v1.json.

Supports THREE workflows seamlessly (can be used together):
1. Zero-config GitHub Releases upload (recommended for > 25 MB up to 2 GiB large packages,
   such as VideoEnhancer 25.2 MiB or MultiModalSearch 732 MiB — or ANY .autoplayex):
   Simply attach .autoplayex files to any published GitHub Release in the repository!
   With --scan-releases, this script queries the GitHub Releases API, inspects each .autoplayex
   in sub-second time via HTTP Range requests (without copying huge binaries into GitHub Pages),
   verifies/computes SHA-256, extracts icons/locales/docs, and publishes the Release downloadUrl.
2. Zero-config folder upload (convenient for <= 25 MB packages via Web UI drag-and-drop):
   Drop .autoplayex files directly into:
     - packages/official/         (Desktop + MicrosoftStore; OnlineMetadata auto-scoped by script modules)
     - packages/official-store/   (MicrosoftStore-specific variants)
     - packages/community/        (Community .autoplayex files)
3. Explicit JSON registry (optional rich metadata overrides or external community PRs):
     - registry/official/<id>.json
     - registry/community/<id>.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import errno
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import quote

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)+$")
VER_RE = re.compile(r"^[0-9]{1,4}\.[0-9]{1,4}(?:\.[0-9]{1,4})?$")
SHA_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
ALLOWED_CATEGORIES = {"playback", "audio", "video", "metadata", "theme", "library-server", "utility"}
SPECIFIC_RIDS = ("win-x64", "win-arm64", "linux-x64", "linux-arm64", "osx-arm64", "osx-x64")
ALLOWED_RIDS = {"any", *SPECIFIC_RIDS}
ALLOWED_CHANNELS = {"Desktop", "MicrosoftStore"}
MAX_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_ICON_BYTES = 64 * 1024
MAX_README_BYTES = 64 * 1024
MAX_RAW_README_BYTES = 256 * 1024
MAX_MANIFEST_BYTES = 256 * 1024
MAX_LOCALE_BYTES = 1024 * 1024
MAX_SIGNATURE_BYTES = 4096
MAX_PREVIEW_IMAGE_BYTES = 512 * 1024
MAX_RELEASES_PER_PLUGIN = 32
RANGE_CHUNK_BYTES = 256 * 1024
MAX_SINGLE_RANGE_READ_BYTES = 16 * 1024 * 1024
DEFAULT_GITHUB_REPO = "hehedi/AutoPlay-Plugins"
DEFAULT_PAGES_BASE_URL = "https://hehedi.github.io/AutoPlay-Plugins"
DEFAULT_REPO_URL = "https://github.com/hehedi/AutoPlay-Plugins"
USER_AGENT = "AutoPlay-Plugins-Catalog-Builder/1.1"
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LANG_TAG_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}$")
TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


class RangeNotSupportedError(RuntimeError):
    """Raised when an HTTP server does not honor HTTP 206 Partial Content byte ranges."""


class SafeCrossHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strip Authorization headers across host redirects (e.g. github.com -> objects.githubusercontent.com)."""

    def __init__(self, allow_insecure_http: bool = False) -> None:
        super().__init__()
        self._allow_insecure_http = allow_insecure_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is None:
            return None
        orig_parsed = urllib.parse.urlsplit(req.full_url)
        new_parsed = urllib.parse.urlsplit(redirected.full_url)
        if not self._allow_insecure_http and new_parsed.scheme.lower() != "https":
            raise urllib.error.URLError(f"Refusing non-HTTPS redirect target: {redirected.full_url}")
        if orig_parsed.netloc.lower() != new_parsed.netloc.lower():
            for header_map in (redirected.headers, redirected.unredirected_hdrs):
                for key in list(header_map.keys()):
                    if key.lower() == "authorization":
                        del header_map[key]
        return redirected


def build_url_opener(allow_insecure_http: bool = False) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(SafeCrossHostRedirectHandler(allow_insecure_http=allow_insecure_http))


def urlopen_with_retry(
    opener: urllib.request.OpenerDirector,
    req: urllib.request.Request,
    timeout: int = 60,
    retries: int = 3,
):
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt + 1 < retries:
                time.sleep(1.5 * (2**attempt))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(1.5 * (2**attempt))
                continue
            raise
    assert last_exc is not None
    raise last_exc


class HttpRangeSeekableFile(io.RawIOBase):
    """
    Seekable read-only file-like wrapper backed by 256 KiB HTTP Range requests.
    Allows Python's zipfile.ZipFile to inspect a 732 MiB - 2 GiB .autoplayex archive
    in < 0.5s by transferring only the Central Directory and small metadata entries (~512 KiB).
    """

    def __init__(
        self,
        url: str,
        size_bytes: int,
        opener: urllib.request.OpenerDirector,
        chunk_size: int = RANGE_CHUNK_BYTES,
        max_cached_chunks: int = 32,
    ) -> None:
        super().__init__()
        self._url = url
        self._resolved_url: str | None = None
        self._size = size_bytes
        self._opener = opener
        self._chunk_size = chunk_size
        self._max_cached_chunks = max_cached_chunks
        self._pos = 0
        self._chunks: dict[int, bytes] = {}
        self._chunk_order: list[int] = []
        self.bytes_fetched = 0
        self.range_requests = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new_pos = offset
        elif whence == io.SEEK_CUR:
            new_pos = self._pos + offset
        elif whence == io.SEEK_END:
            new_pos = self._size + offset
        else:
            raise OSError(errno.EINVAL, f"Invalid whence: {whence}")
        if new_pos < 0:
            raise OSError(errno.EINVAL, f"Negative seek offset: {new_pos}")
        self._pos = new_pos
        return self._pos

    def _fetch_range(self, start: int, end: int) -> bytes:
        expected_len = end - start + 1
        target_url = self._resolved_url or self._url
        for attempt in range(2):
            req = urllib.request.Request(
                target_url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Range": f"bytes={start}-{end}",
                },
            )
            try:
                with urlopen_with_retry(self._opener, req, timeout=45) as resp:
                    status = getattr(resp, "status", None) or resp.getcode()
                    final_url = resp.geturl()
                    if status == 206:
                        data = resp.read(expected_len + 1)
                        if len(data) != expected_len:
                            raise RangeNotSupportedError(
                                f"Partial read length mismatch for {self._url}: expected {expected_len}, got {len(data)}"
                            )
                        self._resolved_url = final_url
                        self.bytes_fetched += len(data)
                        self.range_requests += 1
                        return data
                    if status == 200 and start == 0 and end == self._size - 1:
                        data = resp.read(expected_len + 1)
                        if len(data) == expected_len:
                            self._resolved_url = final_url
                            self.bytes_fetched += len(data)
                            self.range_requests += 1
                            return data
                    raise RangeNotSupportedError(
                        f"Server returned HTTP {status} instead of 206 Partial Content for {self._url}"
                    )
            except urllib.error.HTTPError as exc:
                if attempt == 0 and self._resolved_url is not None and exc.code in {401, 403}:
                    # Pre-signed CDN URL may have expired; retry once via original GitHub URL.
                    self._resolved_url = None
                    target_url = self._url
                    continue
                if exc.code == 416:
                    raise RangeNotSupportedError(f"HTTP 416 Range Not Satisfiable for {self._url}") from exc
                raise
        raise RangeNotSupportedError(f"Unable to fetch byte range {start}-{end} from {self._url}")

    def _get_chunk(self, chunk_index: int) -> bytes:
        cached = self._chunks.get(chunk_index)
        if cached is not None:
            return cached
        start = chunk_index * self._chunk_size
        end = min(self._size - 1, start + self._chunk_size - 1)
        data = self._fetch_range(start, end)
        if len(self._chunks) >= self._max_cached_chunks:
            oldest = self._chunk_order.pop(0)
            self._chunks.pop(oldest, None)
        self._chunks[chunk_index] = data
        self._chunk_order.append(chunk_index)
        return data

    def read(self, size: int = -1) -> bytes:
        if self._pos >= self._size or size == 0:
            return b""
        end = self._size if (size is None or size < 0) else min(self._size, self._pos + size)
        total_to_read = end - self._pos
        if total_to_read > MAX_SINGLE_RANGE_READ_BYTES:
            raise RangeNotSupportedError(
                f"Refusing single Range read of {total_to_read} bytes (> {MAX_SINGLE_RANGE_READ_BYTES})"
            )
        out = bytearray()
        cur = self._pos
        while cur < end:
            chunk_idx = cur // self._chunk_size
            chunk_start = chunk_idx * self._chunk_size
            chunk = self._get_chunk(chunk_idx)
            offset_in_chunk = cur - chunk_start
            take = min(end - cur, len(chunk) - offset_in_chunk)
            if take <= 0:
                raise RangeNotSupportedError("Unexpected EOF while slicing cached HTTP Range chunk")
            out.extend(chunk[offset_in_chunk : offset_in_chunk + take])
            cur += take
        self._pos = end
        return bytes(out)

    def close(self) -> None:
        self._chunks.clear()
        self._chunk_order.clear()
        super().close()


def parse_version_key(ver: str) -> tuple[int, ...]:
    parts = [int(p) for p in ver.split(".") if p.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def infer_category(manifest: dict) -> str:
    if manifest.get("serverModule"):
        return "library-server"
    perms = set(manifest.get("permissions") or [])
    if "metadata.online" in perms or "metadata.propose" in perms:
        return "metadata"
    if (
        "playback.audio.dsp" in perms
        or "playback.audio.object_output" in perms
        or "playback.audio.read" in perms
        or "playback.audio_page" in perms
    ):
        return "audio"
    if (
        "playback.video.enhancement" in perms
        or "playback.video.frame_interpolation" in perms
        or "playback.video.overlay" in perms
        or "playback.decoder.external" in perms
    ):
        return "video"
    if (
        "appearance.theme" in perms
        or "appearance.layout" in perms
        or "appearance.lyrics" in perms
        or "appearance.cursor" in perms
    ):
        return "theme"
    if "playback.subtitles.read" in perms or "playback.control" in perms:
        return "playback"
    return "utility"


def infer_rids(file_name: str, manifest: dict) -> tuple[str, ...]:
    lower = file_name.lower()
    for rid in SPECIFIC_RIDS:
        if rid in lower:
            return (rid,)

    # One archive may bundle multiple native implementations (e.g. VideoEnhancer win-x64 + win-arm64).
    # Catalog v1 selects one RID per process, so each RID row points to the very same archive bytes.
    files_map = manifest.get("files") or {}
    native_rids = [
        rid
        for rid in SPECIFIC_RIDS
        if any(p.startswith(f"native/{rid}/") and p.count("/") >= 2 for p in files_map)
    ]
    if native_rids:
        return tuple(native_rids)

    pm = manifest.get("playerModule") or {}
    worker = pm.get("decoderWorker") or {}
    executables = worker.get("executables")
    if isinstance(executables, dict) and executables:
        worker_rids = [rid for rid in SPECIFIC_RIDS if rid in executables]
        if worker_rids:
            return tuple(worker_rids)

    platforms = [str(p).lower() for p in (pm.get("supportedPlatforms") or [])]
    if platforms == ["windows"]:
        return ("win-x64",)
    if platforms == ["linux"]:
        return ("linux-x64",)
    if platforms == ["macos"]:
        return ("osx-arm64",)
    return ("any",)


def has_token(text: str, candidates: set[str]) -> bool:
    tokens = {t for t in TOKEN_SPLIT_RE.split(text.lower()) if t}
    return bool(tokens & candidates)


def is_steam_only_artifact(file_name: str, release_tag: str = "") -> bool:
    stem = Path(file_name).stem
    return has_token(stem, {"steam"}) or has_token(release_tag, {"steam"})


def is_store_tagged_artifact(file_name: str, release_tag: str = "") -> bool:
    stem = Path(file_name).stem
    lower_stem = stem.lower()
    lower_tag = release_tag.lower()
    if "microsoftstore" in lower_stem or "msstore" in lower_stem:
        return True
    if "microsoftstore" in lower_tag or "msstore" in lower_tag:
        return True
    return has_token(stem, {"store"}) or has_token(release_tag, {"store"})


def infer_channels(
    plugin_id: str,
    folder_kind: str,
    file_name: str = "",
    manifest: dict | None = None,
    release_tag: str = "",
) -> list[str]:
    if folder_kind == "official-store" or is_store_tagged_artifact(file_name, release_tag):
        return ["MicrosoftStore"]

    # OnlineMetadata: Desktop bundle contains NetEase/QQ Music script modules;
    # Microsoft Store compliant bundle strips both modules at build time.
    if plugin_id.lower() == "com.autocard.online-metadata":
        script_obj = (manifest or {}).get("script")
        modules = script_obj.get("modules") if isinstance(script_obj, dict) else None
        if isinstance(modules, list) and modules:
            has_restricted_music = any(
                "netease" in str(mod).lower() or "qqmusic" in str(mod).lower() for mod in modules
            )
            if not has_restricted_music:
                return ["MicrosoftStore"]
        return ["Desktop"]

    return ["Desktop", "MicrosoftStore"]


def read_bounded_zip_entry(zf: zipfile.ZipFile, entry_name: str, max_bytes: int) -> bytes:
    info = zf.getinfo(entry_name)
    if info.file_size > max_bytes:
        raise ValueError(f"ZIP entry '{entry_name}' exceeds {max_bytes} B limit ({info.file_size} B)")
    with zf.open(info, "r") as fp:
        data = fp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"ZIP entry '{entry_name}' uncompressed payload exceeds {max_bytes} B limit")
    return data


def extract_locales(zf: zipfile.ZipFile) -> tuple[dict[str, str], dict[str, str]]:
    names: dict[str, str] = {}
    summaries: dict[str, str] = {}
    for entry_name in zf.namelist():
        if not (
            (entry_name.startswith("locales/") and entry_name.endswith(".json"))
            or entry_name == "data/locales/strings.json"
        ):
            continue
        try:
            raw = read_bounded_zip_entry(zf, entry_name, MAX_LOCALE_BYTES)
            data = json.loads(raw.decode("utf-8"))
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
    zip_names = set(zf.namelist()) if zf is not None else set()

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
            if not zip_rel.startswith("..") and zip_rel in zip_names:
                img_bytes = read_bounded_zip_entry(zf, zip_rel, MAX_PREVIEW_IMAGE_BYTES)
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
        raw_embedded = read_bounded_zip_entry(zf, "docs/README.md", MAX_RAW_README_BYTES)
        embedded = raw_embedded.decode("utf-8", errors="replace").strip()
        if embedded:
            fallback_dir = pkg_path.parent if pkg_path is not None else repo_root
            default_readme_rel = stage_markdown_and_images(
                embedded,
                fallback_dir,
                repo_root,
                plugin_id,
                f"{plugin_id}.md",
                docs_out_dir,
                zf=zf,
                zip_doc_dir="docs",
            )

    if default_readme_rel is None and localized_readmes:
        default_readme_rel = (
            localized_readmes.get("zh-CN")
            or localized_readmes.get("en-US")
            or next(iter(localized_readmes.values()))
        )

    return default_readme_rel, localized_readmes


def build_entry_from_open_zip(
    zf: zipfile.ZipFile,
    file_name: str,
    size_bytes: int,
    sha256_hex: str,
    download_url: str,
    published_utc: str,
    folder_kind: str,
    expected_tier: str,
    repo_root: Path,
    icons_out_dir: Path,
    docs_out_dir: Path,
    pkg_path: Path | None = None,
    release_tag: str = "",
    repository_url: str = DEFAULT_REPO_URL,
) -> tuple[dict, dict]:
    namelist = set(zf.namelist())
    if "manifest.json" not in namelist:
        raise ValueError(f"{file_name}: missing root manifest.json")
    manifest_bytes = read_bounded_zip_entry(zf, "manifest.json", MAX_MANIFEST_BYTES)
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    loc_names, loc_summaries = extract_locales(zf)

    icon_rel_path: str | None = None
    icon_asset = manifest.get("iconAsset")
    if isinstance(icon_asset, str) and icon_asset in namelist:
        info = zf.getinfo(icon_asset)
        if 8 <= info.file_size <= MAX_ICON_BYTES:
            icon_bytes = read_bounded_zip_entry(zf, icon_asset, MAX_ICON_BYTES)
            ext = Path(icon_asset).suffix.lower()
            if ext in {".png", ".jpg", ".jpeg"} and is_valid_image_magic(icon_bytes):
                icons_out_dir.mkdir(parents=True, exist_ok=True)
                icon_file = f"{manifest['id']}{ext}"
                (icons_out_dir / icon_file).write_bytes(icon_bytes)
                icon_rel_path = f"icons/{icon_file}"

    readme_rel_path, localized_readmes = discover_plugin_readmes(
        pkg_path, zf, str(manifest["id"]), repo_root, docs_out_dir
    )

    plugin_id = str(manifest["id"])
    if expected_tier == "community" and plugin_id.lower().startswith("com.autocard."):
        raise ValueError(f"{file_name}: community plugin cannot use reserved prefix 'com.autocard.'")

    rids = infer_rids(file_name, manifest)
    channels = infer_channels(
        plugin_id,
        folder_kind=folder_kind,
        file_name=file_name,
        manifest=manifest,
        release_tag=release_tag,
    )

    pkg_obj = {
        "rid": rids[0],
        "channels": channels,
        "fileName": file_name,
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
        "homepageUrl": repository_url,
        "repositoryUrl": repository_url,
        "releases": [
            {
                "version": str(manifest["version"]),
                "publishedUtc": published_utc,
                "apiMajor": int(manifest.get("apiMajor", 1)),
                "minimumHostVersion": str(manifest.get("minimumHostVersion", "1.18.5")),
                "requiresComponents": list(manifest.get("requiresComponents") or ["autoplay"]),
                "permissions": list(manifest.get("permissions") or []),
                "packages": [dict(pkg_obj, rid=rid) for rid in rids],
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


def compute_file_sha256(path: Path) -> tuple[int, str]:
    sha = hashlib.sha256()
    total = 0
    with path.open("rb") as fp:
        while True:
            chunk = fp.read(262144)
            if not chunk:
                break
            total += len(chunk)
            sha.update(chunk)
    return total, sha.hexdigest().upper()


def inspect_autoplayex(
    pkg_path: Path,
    folder_kind: str,
    expected_tier: str,
    pages_base_url: str,
    repo_root: Path,
    icons_out_dir: Path,
    docs_out_dir: Path,
    packages_out_dir: Path,
    repository_url: str = DEFAULT_REPO_URL,
) -> tuple[dict, dict]:
    size_bytes, sha256_hex = compute_file_sha256(pkg_path)
    if not (22 <= size_bytes <= MAX_ARCHIVE_BYTES):
        raise ValueError(f"{pkg_path}: invalid archive size {size_bytes}")

    download_url = f"{pages_base_url.rstrip('/')}/packages/{folder_kind}/{quote(pkg_path.name)}"
    published_utc = dt.datetime.fromtimestamp(pkg_path.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with zipfile.ZipFile(pkg_path, "r") as zf:
        entry, pkg_obj = build_entry_from_open_zip(
            zf=zf,
            file_name=pkg_path.name,
            size_bytes=size_bytes,
            sha256_hex=sha256_hex,
            download_url=download_url,
            published_utc=published_utc,
            folder_kind=folder_kind,
            expected_tier=expected_tier,
            repo_root=repo_root,
            icons_out_dir=icons_out_dir,
            docs_out_dir=docs_out_dir,
            pkg_path=pkg_path,
            repository_url=repository_url,
        )

    # Copy package into Pages output directory so GitHub Pages serves it directly with zero Release step
    dest_dir = packages_out_dir / folder_kind
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pkg_path, dest_dir / pkg_path.name)
    return entry, pkg_obj


def parse_api_sha256_digest(raw_digest: object) -> str | None:
    if not isinstance(raw_digest, str):
        return None
    trimmed = raw_digest.strip()
    if not trimmed.lower().startswith("sha256:"):
        return None
    candidate = trimmed[7:].strip().upper()
    return candidate if SHA_RE.match(candidate) else None


def normalize_iso_utc(raw_ts: object) -> str:
    if isinstance(raw_ts, str) and raw_ts.strip():
        txt = raw_ts.strip()
        try:
            parsed = dt.datetime.fromisoformat(txt.replace("Z", "+00:00"))
            return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            pass
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def infer_release_asset_tier(release_tag: str, file_name: str, existing_entries: dict[str, dict]) -> str:
    lower_tag = release_tag.lower()
    lower_name = file_name.lower()
    if lower_tag.startswith(("community-", "community/", "community_")) or lower_name.startswith("community-"):
        return "community"
    return "official"


def inspect_remote_release_asset(
    asset: dict,
    release_tag: str,
    release_published_utc: str,
    existing_entries: dict[str, dict],
    opener: urllib.request.OpenerDirector,
    repo_root: Path,
    icons_out_dir: Path,
    docs_out_dir: Path,
    repository_url: str,
) -> tuple[dict, dict]:
    file_name = str(asset["name"])
    size_bytes = int(asset["size"])
    if not (22 <= size_bytes <= MAX_ARCHIVE_BYTES):
        raise ValueError(f"Release asset '{file_name}' ({release_tag}): invalid archive size {size_bytes}")

    download_url = str(asset["browser_download_url"]).strip()
    published_utc = normalize_iso_utc(asset.get("updated_at") or release_published_utc)
    default_tier = infer_release_asset_tier(release_tag, file_name, existing_entries)
    api_sha256 = parse_api_sha256_digest(asset.get("digest"))

    # Fast path: when GitHub Releases API supplies the server-verified SHA-256 digest,
    # inspect only the ZIP Central Directory + tiny metadata entries via 256 KiB HTTP Range blocks!
    if api_sha256 is not None:
        range_file = HttpRangeSeekableFile(download_url, size_bytes=size_bytes, opener=opener)
        try:
            with zipfile.ZipFile(range_file, "r") as zf:
                probe_manifest = json.loads(
                    read_bounded_zip_entry(zf, "manifest.json", MAX_MANIFEST_BYTES).decode("utf-8")
                )
                existing = existing_entries.get(str(probe_manifest.get("id", "")).lower())
                effective_tier = str(existing["tier"]) if existing and "tier" in existing else default_tier
                entry, pkg_obj = build_entry_from_open_zip(
                    zf=zf,
                    file_name=file_name,
                    size_bytes=size_bytes,
                    sha256_hex=api_sha256,
                    download_url=download_url,
                    published_utc=published_utc,
                    folder_kind="release",
                    expected_tier=effective_tier,
                    repo_root=repo_root,
                    icons_out_dir=icons_out_dir,
                    docs_out_dir=docs_out_dir,
                    pkg_path=None,
                    release_tag=release_tag,
                    repository_url=repository_url,
                )
                print(
                    f"  [RELEASE-RANGE] {release_tag}/{file_name} -> {entry['id']} v{entry['releases'][0]['version']} "
                    f"({size_bytes} B, fetched {range_file.bytes_fetched} B in {range_file.range_requests} range reqs)"
                )
                return entry, pkg_obj
        except RangeNotSupportedError as exc:
            print(f"  [RANGE-FALLBACK] {release_tag}/{file_name}: {exc}; falling back to full stream.")
        finally:
            range_file.close()

    # Fallback path: stream asset to a temporary file, compute exact SHA-256, inspect ZIP, and delete immediately.
    with tempfile.TemporaryDirectory(prefix="autoplay-rel-") as tmp_dir:
        tmp_path = Path(tmp_dir) / "asset.autoplayex"
        sha = hashlib.sha256()
        total = 0
        req = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
        with urlopen_with_retry(opener, req, timeout=120) as resp, tmp_path.open("wb") as out_fp:
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                total += len(chunk)
                if total > size_bytes or total > MAX_ARCHIVE_BYTES:
                    raise ValueError(
                        f"Release asset '{file_name}' streamed bytes ({total}) exceeded declared size ({size_bytes})"
                    )
                sha.update(chunk)
                out_fp.write(chunk)
        if total != size_bytes:
            raise ValueError(f"Release asset '{file_name}' incomplete download: expected {size_bytes} B, got {total} B")
        computed_sha256 = sha.hexdigest().upper()
        if api_sha256 is not None and computed_sha256 != api_sha256:
            raise ValueError(
                f"Release asset '{file_name}' SHA-256 mismatch against API digest: {computed_sha256} != {api_sha256}"
            )

        with zipfile.ZipFile(tmp_path, "r") as zf:
            probe_manifest = json.loads(read_bounded_zip_entry(zf, "manifest.json", MAX_MANIFEST_BYTES).decode("utf-8"))
            existing = existing_entries.get(str(probe_manifest.get("id", "")).lower())
            effective_tier = str(existing["tier"]) if existing and "tier" in existing else default_tier
            entry, pkg_obj = build_entry_from_open_zip(
                zf=zf,
                file_name=file_name,
                size_bytes=size_bytes,
                sha256_hex=computed_sha256,
                download_url=download_url,
                published_utc=published_utc,
                folder_kind="release",
                expected_tier=effective_tier,
                repo_root=repo_root,
                icons_out_dir=icons_out_dir,
                docs_out_dir=docs_out_dir,
                pkg_path=None,
                release_tag=release_tag,
                repository_url=repository_url,
            )
            print(
                f"  [RELEASE-STREAM] {release_tag}/{file_name} -> {entry['id']} v{entry['releases'][0]['version']} "
                f"({size_bytes} B, sha256={computed_sha256[:16]}...)"
            )
            return entry, pkg_obj


def fetch_github_releases(
    github_repo: str,
    opener: urllib.request.OpenerDirector,
    releases_api_url: str | None = None,
    github_token: str | None = None,
    max_pages: int = 3,
) -> list[dict]:
    base_api = (
        releases_api_url.rstrip("/")
        if releases_api_url
        else f"https://api.github.com/repos/{github_repo}/releases"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER_AGENT,
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    all_releases: list[dict] = []
    for page in range(1, max_pages + 1):
        sep = "&" if "?" in base_api else "?"
        page_url = f"{base_api}{sep}per_page=50&page={page}"
        req = urllib.request.Request(page_url, headers=headers)
        with urlopen_with_retry(opener, req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if not isinstance(payload, list) or not payload:
            break
        all_releases.extend(payload)
        if len(payload) < 50 or releases_api_url:
            break
    return all_releases


def merge_package_into_entry(base_entry: dict, scanned_entry: dict, scanned_pkg: dict) -> dict:
    """Merge a Release or folder-uploaded .autoplayex into an existing metadata entry."""
    merged = dict(base_entry)
    if "iconPath" not in merged and "iconPath" in scanned_entry:
        merged["iconPath"] = scanned_entry["iconPath"]
    if "iconGlyph" not in merged and "iconGlyph" in scanned_entry:
        merged["iconGlyph"] = scanned_entry["iconGlyph"]
    # Keep curated text for existing locales and fill language gaps from the package.
    for field in ("localizedNames", "localizedSummaries"):
        if scanned_entry.get(field):
            merged[field] = {**scanned_entry[field], **(merged.get(field) or {})}
    if "readmePath" in scanned_entry:
        merged["readmePath"] = scanned_entry["readmePath"]
    if "localizedReadmePaths" in scanned_entry:
        merged["localizedReadmePaths"] = scanned_entry["localizedReadmePaths"]

    scanned_rel = scanned_entry["releases"][0]
    releases = [dict(r) for r in merged.get("releases", [])]

    # Replace or append package inside matching version, or insert new version
    target_rel = next((r for r in releases if r.get("version") == scanned_rel["version"]), None)
    if target_rel is None:
        releases.append(scanned_rel)
    else:
        target_rel["publishedUtc"] = scanned_rel.get("publishedUtc") or target_rel.get("publishedUtc")
        target_rel["apiMajor"] = scanned_rel["apiMajor"]
        target_rel["minimumHostVersion"] = scanned_rel["minimumHostVersion"]
        target_rel["requiresComponents"] = scanned_rel["requiresComponents"]
        target_rel["permissions"] = scanned_rel["permissions"]
        existing_pkgs = list(target_rel.get("packages") or [])
        # Replace only the matching targets and channels. A repeated import stays idempotent.
        scanned_rids = {p["rid"] for p in scanned_rel["packages"]}
        scanned_channels = set(scanned_pkg["channels"])
        kept_pkgs = [
            p
            for p in existing_pkgs
            if not (p.get("rid", "any") in scanned_rids and set(p.get("channels", [])) & scanned_channels)
        ]
        kept_pkgs.extend(scanned_rel["packages"])
        target_rel["packages"] = kept_pkgs

    releases.sort(key=lambda r: parse_version_key(str(r.get("version", "0.0.0"))), reverse=True)
    merged["releases"] = releases[:MAX_RELEASES_PER_PLUGIN]
    return merged


def validate_entry(
    entry: dict,
    expected_tier: str,
    source_label: str,
    enforce_filename: bool = False,
    source_file: Path | None = None,
    allow_insecure_http: bool = False,
) -> None:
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
    if not isinstance(releases, list) or not (1 <= len(releases) <= MAX_RELEASES_PER_PLUGIN):
        raise ValueError(f"{source_label}: releases must contain 1..{MAX_RELEASES_PER_PLUGIN} entries")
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
            valid_scheme = url.startswith("https://") or (
                allow_insecure_http and url.startswith(("http://127.0.0.1:", "http://localhost:"))
            )
            if not isinstance(url, str) or not valid_scheme:
                raise ValueError(f"{source_label}: downloadUrl must be https://")
            size_bytes = pkg.get("sizeBytes", 0)
            if not isinstance(size_bytes, int) or not (22 <= size_bytes <= MAX_ARCHIVE_BYTES):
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
    parser.add_argument(
        "--scan-releases",
        action="store_true",
        help="Automatically discover and index .autoplayex assets attached to published GitHub Releases",
    )
    parser.add_argument(
        "--github-repo",
        type=str,
        default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_GITHUB_REPO,
        help="GitHub owner/repo to query for Releases (default: $GITHUB_REPOSITORY or hehedi/AutoPlay-Plugins)",
    )
    parser.add_argument(
        "--releases-api-url",
        type=str,
        default=None,
        help="Optional override URL for GitHub Releases REST API endpoint",
    )
    parser.add_argument(
        "--releases-json",
        type=Path,
        default=None,
        help="Optional local JSON file containing GitHub Releases API payload (for offline testing)",
    )
    parser.add_argument(
        "--include-prereleases",
        action="store_true",
        help="Also index assets from Releases marked as pre-release",
    )
    parser.add_argument(
        "--allow-insecure-test-http",
        action="store_true",
        help="Allow http://127.0.0.1 loopback URLs for local integration testing only",
    )
    args = parser.parse_args()

    repo_root: Path = args.repo_root.resolve()
    out_dir: Path = (args.output or (repo_root / "dist")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    icons_out = out_dir / "icons"
    docs_out = out_dir / "docs"
    packages_out = out_dir / "packages"
    repository_url = f"https://github.com/{args.github_repo}" if args.github_repo else DEFAULT_REPO_URL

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

    # 2. Load explicit JSON registry entries (optional metadata & external community PRs)
    plugins_by_id: dict[str, dict] = {}
    for item in load_json_tier(repo_root / "registry" / "official", "official"):
        plugins_by_id[item["id"].lower()] = item
    for item in load_json_tier(repo_root / "registry" / "community", "community"):
        key = item["id"].lower()
        if key in plugins_by_id:
            raise ValueError(f"Duplicate plugin id across registry: {item['id']}")
        plugins_by_id[key] = item

    # 3. Auto-discover .autoplayex assets attached directly to GitHub Releases (zero JSON / zero Pages bloat!)
    release_asset_count = 0
    if args.scan_releases or args.releases_json is not None or args.releases_api_url is not None:
        opener = build_url_opener(allow_insecure_http=args.allow_insecure_test_http)
        if args.releases_json is not None:
            raw_releases = json.loads(args.releases_json.read_text(encoding="utf-8"))
        else:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
            raw_releases = fetch_github_releases(
                github_repo=args.github_repo,
                opener=opener,
                releases_api_url=args.releases_api_url,
                github_token=token,
            )

        eligible_releases = [
            rel
            for rel in raw_releases
            if isinstance(rel, dict)
            and not rel.get("draft", False)
            and (args.include_prereleases or not rel.get("prerelease", False))
        ]
        # Process oldest -> newest so newer Releases deterministically override identical version+rid+channel re-uploads.
        eligible_releases.sort(
            key=lambda r: (str(r.get("published_at") or r.get("created_at") or ""), int(r.get("id") or 0))
        )

        for rel in eligible_releases:
            rel_tag = str(rel.get("tag_name") or "")
            rel_pub = normalize_iso_utc(rel.get("published_at") or rel.get("created_at"))
            assets = rel.get("assets") or []
            if not isinstance(assets, list):
                continue
            for asset in sorted(assets, key=lambda a: str(a.get("name") or "")):
                if not isinstance(asset, dict):
                    continue
                asset_name = str(asset.get("name") or "")
                if not asset_name.lower().endswith(".autoplayex"):
                    continue
                if asset.get("state", "uploaded") != "uploaded":
                    print(f"  [SKIP] Release asset '{rel_tag}/{asset_name}' state is '{asset.get('state')}' (not uploaded)")
                    continue
                if is_steam_only_artifact(asset_name, rel_tag):
                    print(f"  [SKIP] Skipping Steam-channel package '{rel_tag}/{asset_name}' (Steam uses Workshop)")
                    continue

                scanned_entry, scanned_pkg = inspect_remote_release_asset(
                    asset=asset,
                    release_tag=rel_tag,
                    release_published_utc=rel_pub,
                    existing_entries=plugins_by_id,
                    opener=opener,
                    repo_root=repo_root,
                    icons_out_dir=icons_out,
                    docs_out_dir=docs_out,
                    repository_url=repository_url,
                )
                key = scanned_entry["id"].lower()
                expected_tier = str(scanned_entry["tier"])
                if key in plugins_by_id:
                    existing = plugins_by_id[key]
                    if existing.get("tier") != expected_tier:
                        raise ValueError(
                            f"Tier conflict for plugin id '{scanned_entry['id']}' in Release '{rel_tag}/{asset_name}'"
                        )
                    merged = merge_package_into_entry(existing, scanned_entry, scanned_pkg)
                    validate_entry(
                        merged,
                        expected_tier,
                        f"release:{rel_tag}/{asset_name}",
                        allow_insecure_http=args.allow_insecure_test_http,
                    )
                    plugins_by_id[key] = merged
                else:
                    validate_entry(
                        scanned_entry,
                        expected_tier,
                        f"release:{rel_tag}/{asset_name}",
                        allow_insecure_http=args.allow_insecure_test_http,
                    )
                    plugins_by_id[key] = scanned_entry
                release_asset_count += 1

    # 4. Auto-scan folder-uploaded .autoplayex packages (zero JSON / zero Release hassle for <= 25 MB files)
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
            if is_steam_only_artifact(pkg_path.name):
                print(f"  [SKIP] Skipping Steam-channel folder package '{pkg_path.name}'")
                continue
            scanned_entry, scanned_pkg = inspect_autoplayex(
                pkg_path,
                folder_kind=folder_kind,
                expected_tier=expected_tier,
                pages_base_url=args.pages_base_url,
                repo_root=repo_root,
                icons_out_dir=icons_out,
                docs_out_dir=docs_out,
                packages_out_dir=packages_out,
                repository_url=repository_url,
            )
            key = scanned_entry["id"].lower()
            if key in plugins_by_id:
                existing = plugins_by_id[key]
                if existing.get("tier") != expected_tier:
                    raise ValueError(f"Tier conflict for plugin id '{scanned_entry['id']}' ({pkg_path})")
                merged = merge_package_into_entry(existing, scanned_entry, scanned_pkg)
                validate_entry(
                    merged,
                    expected_tier,
                    str(pkg_path),
                    allow_insecure_http=args.allow_insecure_test_http,
                )
                plugins_by_id[key] = merged
            else:
                validate_entry(
                    scanned_entry,
                    expected_tier,
                    str(pkg_path),
                    allow_insecure_http=args.allow_insecure_test_http,
                )
                plugins_by_id[key] = scanned_entry
            scanned_count += 1

    # 5. Stage repo-level docs/<id>.md for any entry without a discovered readme yet
    for item in plugins_by_id.values():
        item["releases"] = sorted(
            item["releases"],
            key=lambda r: parse_version_key(str(r.get("version", "0.0.0"))),
            reverse=True,
        )[:MAX_RELEASES_PER_PLUGIN]
        if not item.get("readmePath") and not item.get("localizedReadmePaths"):
            doc_rel, loc_docs = discover_plugin_readmes(None, None, str(item["id"]), repo_root, docs_out)
            if doc_rel:
                item["readmePath"] = doc_rel
            if loc_docs:
                item["localizedReadmePaths"] = loc_docs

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
        f"({len(plugins)} plugins, {release_asset_count} release-scanned, "
        f"{scanned_count} folder-scanned .autoplayex, {len(encoded)} bytes)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
