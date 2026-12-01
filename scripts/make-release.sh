#!/bin/bash
# Build SortFootage-<version>.zip for a macOS-friendly double-click install.
# Prefers ditto -c -k --keepParent when available (macOS), omitting resource
# forks and extended attributes so a quarantine or provenance flag from the
# build machine is not packed. On other systems it falls back to zip(1) or
# Python's zipfile module. Default output is /workspace/footage-sorter-dist,
# or a footage-sorter-dist folder next to this repository, never a folder
# named dist or build.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

version="$(
  python3 - "$root/src/sort_footage.py" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
match = re.search(r'^VERSION\s*=\s*"([^"]+)"', text, re.M)
if not match:
    raise SystemExit("Could not read VERSION from sort_footage.py")
print(match.group(1))
PY
)"

default_out=""
if [[ -d /workspace/footage-sorter-dist || -w /workspace ]]; then
  default_out="/workspace/footage-sorter-dist"
else
  default_out="$(cd "$root/.." && pwd)/footage-sorter-dist"
fi
OUT_DIR="${FOOTAGE_SORTER_DIST:-$default_out}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

name="SortFootage-${version}"
stage="${OUT_DIR}/.stage-${name}"
payload="${stage}/${name}"
rm -rf "$stage"
mkdir -p "$payload/payload"

cp "$root/Install Sort Footage.command" "$payload/"
cp "$root/Uninstall Sort Footage.command" "$payload/"
cp "$root/install.sh" "$payload/"
cp "$root/uninstall.sh" "$payload/"
cp "$root/LICENSE" "$payload/"
cp "$root/packaging/README.txt" "$payload/README.txt"
cp "$root/src/sort_footage.py" "$payload/payload/sort_footage.py"

# Bundled ExifTool and the Finder workflow.
if command -v ditto >/dev/null 2>&1; then
  ditto "$root/vendor/exiftool" "$payload/payload/exiftool"
  ditto "$root/workflow/Sort Footage.workflow" "$payload/payload/Sort Footage.workflow"
else
  cp -R "$root/vendor/exiftool" "$payload/payload/exiftool"
  cp -R "$root/workflow/Sort Footage.workflow" "$payload/payload/Sort Footage.workflow"
fi

chmod +x "$payload/Install Sort Footage.command"
chmod +x "$payload/Uninstall Sort Footage.command"
chmod +x "$payload/install.sh"
chmod +x "$payload/uninstall.sh"
chmod +x "$payload/payload/sort_footage.py"
chmod +x "$payload/payload/exiftool/exiftool"

# Keep the zip tidy.
find "$payload" -name '.DS_Store' -delete
find "$payload" -name '._*' -delete
find "$payload" -name '__pycache__' -type d -exec rm -rf {} +
find "$payload" -name '*.pyc' -delete

# Do not pack a quarantine flag from a downloaded or copied tree.
if command -v xattr >/dev/null 2>&1; then
  xattr -cr "$payload" >/dev/null 2>&1 || true
fi

zip_path="${OUT_DIR}/${name}.zip"
rm -f "$zip_path"

# ditto --keepParent puts SortFootage-<version>/ at the top of the zip.
if command -v ditto >/dev/null 2>&1; then
  (cd "$stage" && ditto -c -k --keepParent --norsrc --noextattr "$name" "$zip_path")
elif command -v zip >/dev/null 2>&1; then
  (cd "$stage" && zip -r -X "$zip_path" "$name")
else
  python3 - "$stage" "$name" "$zip_path" <<'PYZIP'
import sys, zipfile
from pathlib import Path
stage, name, zip_path = sys.argv[1], sys.argv[2], sys.argv[3]
root = Path(stage) / name
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(stage).as_posix()
        if path.is_dir():
            zf.write(path, rel + "/")
        else:
            zf.write(path, rel)
PYZIP
fi

rm -rf "$stage"

echo "Wrote $zip_path"
