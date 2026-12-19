"""Build the owned declarative fixture; the application never executes this file."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

source = Path(sys.argv[1]).resolve(strict=True)
output = Path(sys.argv[2]).resolve()
if output.suffix.lower() != ".autoplayex":
    raise ValueError("The package filename must end in .autoplayex")
manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
files = {}
for path in sorted(source.rglob("*")):
    if path.is_symlink():
        raise ValueError("Symbolic links are not package resources")
    if path.is_file() and path.name != "manifest.json":
        if not path.resolve().is_relative_to(source):
            raise ValueError("Resource leaves source root")
        name = path.relative_to(source).as_posix()
        if not (name.startswith("presets/") or name.startswith("themes/") or name.startswith("layouts/") or name.startswith("assets/")):
            raise ValueError("Unsupported resource directory")
        if path.suffix.lower() not in (".json", ".png", ".jpg", ".jpeg"):
            raise ValueError("Unsupported resource type")
        if path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Resource exceeds package budget")
        files[name] = path.read_bytes()
if output.is_relative_to(source):
    raise ValueError("Write package outside the source resources")
manifest["files"] = {name: hashlib.sha256(data).hexdigest().upper() for name, data in files.items()}
with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as package:
    for name, data in files.items():
        package.writestr(name, data)
    package.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
print(output)
