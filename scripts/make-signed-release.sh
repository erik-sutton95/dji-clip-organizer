#!/bin/bash
# Build DJIClipOrganizer-<version>.pkg, a per-user macOS Installer package that
# matches install.sh (Quick Action in ~/Library/Services, script and bundled
# ExifTool in ~/Library/Scripts/DJIClipOrganizer).
#
# Default (once the Developer ID certificates and notarytool profile exist):
#   ./scripts/make-signed-release.sh
#
# That signs the product with "Developer ID Installer", submits it with
#   xcrun notarytool submit --keychain-profile noterizedapps --wait
# and staples the ticket with
#   xcrun stapler staple
#
# It also signs the double-click .command files with Developer ID Application
# when that identity is available, and writes a zip next to the package.
#
# Test a package without signing or notarizing (safe to inspect, do not
# install into a real home folder):
#   FOOTAGE_SORTER_DIST=/tmp/dji-clip-organizer-pkg-test ./scripts/make-signed-release.sh --unsigned
#
# Environment:
#   FOOTAGE_SORTER_DIST              Output directory
#   FOOTAGE_SORTER_INSTALLER_ID      pkgbuild/productbuild identity
#   FOOTAGE_SORTER_APP_ID            codesign identity for .command files
#   NOTARY_PROFILE                   notarytool keychain profile
#                                    (default: noterizedapps).
#                                    FOOTAGE_SORTER_NOTARY_PROFILE is also accepted.
#   FOOTAGE_SORTER_UNSIGNED=1        Same as --unsigned
#
# Options:
#   --unsigned        Build the package without signing or notarizing
#   --skip-notarize   Sign the package but skip notarytool and stapler
#   --help            Show this help
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: make-signed-release.sh [--unsigned] [--skip-notarize] [--help]

Build DJIClipOrganizer-<version>.pkg for a per-user install that matches
install.sh. The default path signs with Developer ID Installer, submits
with notarytool (keychain profile noterizedapps), and staples the ticket.

  --unsigned        Build without signing or notarizing (for payload tests)
  --skip-notarize   Sign but do not submit to Apple or staple
  --help            Show this help

Default output is a dji-clip-organizer-dist folder next to this repository,
or /workspace/dji-clip-organizer-dist when that path exists. Override with
FOOTAGE_SORTER_DIST.
USAGE
}

UNSIGNED=0
SKIP_NOTARIZE=0
if [[ -n "${FOOTAGE_SORTER_UNSIGNED:-}" ]]; then
  UNSIGNED=1
fi
for arg in "$@"; do
  case "$arg" in
    --unsigned) UNSIGNED=1 ;;
    --skip-notarize) SKIP_NOTARIZE=1 ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Error: this script must run on macOS (pkgbuild and productbuild)." >&2
  exit 1
fi

for tool in pkgbuild productbuild pkgutil; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Error: $tool was not found. Install Xcode or Apple's command line tools and try again." >&2
    exit 1
  fi
done

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

version="$(
  python3 - "$root/src/dji_clip_organizer.py" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
match = re.search(r'^VERSION\s*=\s*"([^"]+)"', text, re.M)
if not match:
    raise SystemExit("Could not read VERSION from dji_clip_organizer.py")
print(match.group(1))
PY
)"

identifier="com.dji-clip-organizer"
default_installer_id="Developer ID Installer: Erik Sutton (4V4EGQ6LZA)"
default_app_id="Developer ID Application: Erik Sutton (4V4EGQ6LZA)"
notary_profile="${NOTARY_PROFILE:-${FOOTAGE_SORTER_NOTARY_PROFILE:-noterizedapps}}"

default_out=""
if [[ -d /workspace/dji-clip-organizer-dist || -w /workspace ]]; then
  default_out="/workspace/dji-clip-organizer-dist"
else
  default_out="$(cd "$root/.." && pwd)/dji-clip-organizer-dist"
fi
OUT_DIR="${DJI_CLIP_ORGANIZER_DIST:-${FOOTAGE_SORTER_DIST:-$default_out}}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

name="DJIClipOrganizer-${version}"
stage="${OUT_DIR}/.stage-pkg-${name}"
payload="${stage}/payload"
scripts_dir="${stage}/scripts"
resources="${stage}/resources"
component_pkg="${stage}/${name}-component.pkg"
product_pkg="${OUT_DIR}/${name}.pkg"

cleanup_stage() {
  rm -rf "$stage"
}

rm -rf "$stage"
mkdir -p "$payload/Library/Scripts/DJIClipOrganizer"
mkdir -p "$payload/Library/Services"
mkdir -p "$scripts_dir"
mkdir -p "$resources"

copy_tree() {
  local from="$1"
  local to="$2"
  if command -v ditto >/dev/null 2>&1; then
    ditto "$from" "$to"
  else
    rm -rf "$to"
    mkdir -p "$(dirname "$to")"
    cp -R "$from" "$to"
  fi
}

cp "$root/src/dji_clip_organizer.py" "$payload/Library/Scripts/DJIClipOrganizer/dji_clip_organizer.py"
copy_tree "$root/vendor/exiftool" "$payload/Library/Scripts/DJIClipOrganizer/exiftool"
copy_tree "$root/workflow/DJI Clip Organizer.workflow" "$payload/Library/Services/DJI Clip Organizer.workflow"
chmod +x "$payload/Library/Scripts/DJIClipOrganizer/dji_clip_organizer.py"
chmod +x "$payload/Library/Scripts/DJIClipOrganizer/exiftool/exiftool"

# exiftool.path is written by postinstall so it can use the real home path.
cp "$root/packaging/pkg/postinstall" "$scripts_dir/postinstall"
chmod +x "$scripts_dir/postinstall"

cp "$root/LICENSE" "$resources/LICENSE"
cp "$root/packaging/pkg/welcome.txt" "$resources/welcome.txt"
cp "$root/packaging/pkg/conclusion.txt" "$resources/conclusion.txt"

# Keep the payload tidy and free of a quarantine flag from the build tree.
find "$payload" -name '.DS_Store' -delete
find "$payload" -name '._*' -delete
find "$payload" -name '__pycache__' -type d -exec rm -rf {} +
find "$payload" -name '*.pyc' -delete
if command -v xattr >/dev/null 2>&1; then
  xattr -cr "$payload" >/dev/null 2>&1 || true
fi

identity_exists() {
  local wanted="$1"
  security find-identity -v -p basic 2>/dev/null | grep -F "\"$wanted\"" >/dev/null 2>&1
}

first_identity_matching() {
  local pattern="$1"
  security find-identity -v -p basic 2>/dev/null \
    | awk -F'"' -v pat="$pattern" '$0 ~ pat {print $2; exit}'
}

resolve_installer_id() {
  if [[ -n "${FOOTAGE_SORTER_INSTALLER_ID:-}" ]]; then
    echo "$FOOTAGE_SORTER_INSTALLER_ID"
    return 0
  fi
  if identity_exists "$default_installer_id"; then
    echo "$default_installer_id"
    return 0
  fi
  first_identity_matching "Developer ID Installer:"
}

resolve_app_id() {
  if [[ -n "${FOOTAGE_SORTER_APP_ID:-}" ]]; then
    echo "$FOOTAGE_SORTER_APP_ID"
    return 0
  fi
  if identity_exists "$default_app_id"; then
    echo "$default_app_id"
    return 0
  fi
  first_identity_matching "Developer ID Application:"
}

INSTALLER_ID=""
APP_ID=""
if [[ "$UNSIGNED" -eq 0 ]]; then
  INSTALLER_ID="$(resolve_installer_id || true)"
  if [[ -z "$INSTALLER_ID" ]]; then
    echo "Error: no Developer ID Installer identity was found in the keychain." >&2
    echo "Add a Developer ID Installer certificate, or set FOOTAGE_SORTER_INSTALLER_ID." >&2
    echo "For a test package without signing, pass --unsigned." >&2
    exit 1
  fi
  APP_ID="$(resolve_app_id || true)"
  echo "Using installer identity: $INSTALLER_ID"
  if [[ -n "$APP_ID" ]]; then
    echo "Using application identity: $APP_ID"
  else
    echo "No Developer ID Application identity found; .command files will not be signed."
  fi
fi

# Prevent Installer from relocating the Quick Action bundle.
plist="${stage}/component.plist"
pkgbuild --analyze --root "$payload" "$plist" >/dev/null
python3 - "$plist" <<'PY'
import plistlib, sys
path = sys.argv[1]
with open(path, "rb") as fh:
    data = plistlib.load(fh)
entries = data if isinstance(data, list) else [data]
for entry in entries:
    if isinstance(entry, dict):
        entry["BundleIsRelocatable"] = False
        entry["BundleIsVersionChecked"] = False
with open(path, "wb") as fh:
    plistlib.dump(entries if isinstance(data, list) else entries[0], fh)
PY

pkgbuild_args=(
  --root "$payload"
  --identifier "$identifier"
  --version "$version"
  --install-location "/"
  --ownership recommended
  --scripts "$scripts_dir"
  --component-plist "$plist"
)
# Sign after finalize_component.py rewrites the payload. Signing first would
# be invalidated, and a raw pkgbuild payload includes AppleDouble files from
# macOS provenance attributes.
pkgbuild "${pkgbuild_args[@]}" "$component_pkg"
/usr/bin/python3 "$root/packaging/pkg/finalize_component.py" "$component_pkg"
if [[ "$UNSIGNED" -eq 0 ]]; then
  signed_component="${component_pkg}.signed"
  productsign --sign "$INSTALLER_ID" --timestamp "$component_pkg" "$signed_component"
  mv "$signed_component" "$component_pkg"
fi

dist_xml="${stage}/distribution.xml"
cat > "$dist_xml" <<DIST
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
    <title>DJI Clip Organizer</title>
    <organization>com.dji-clip-organizer</organization>
    <domains enable_anywhere="false" enable_currentUserHome="true" enable_localSystem="false"/>
    <options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64"/>
    <welcome file="welcome.txt"/>
    <license file="LICENSE"/>
    <conclusion file="conclusion.txt"/>
    <pkg-ref id="${identifier}"/>
    <choices-outline>
        <line choice="default">
            <line choice="${identifier}"/>
        </line>
    </choices-outline>
    <choice id="default"/>
    <choice id="${identifier}" visible="false">
        <pkg-ref id="${identifier}"/>
    </choice>
    <pkg-ref id="${identifier}" version="${version}" onConclusion="none">${name}-component.pkg</pkg-ref>
</installer-gui-script>
DIST

rm -f "$product_pkg"
productbuild_args=(
  --distribution "$dist_xml"
  --resources "$resources"
  --package-path "$stage"
)
if [[ "$UNSIGNED" -eq 0 ]]; then
  productbuild_args+=(--sign "$INSTALLER_ID" --timestamp)
fi
productbuild "${productbuild_args[@]}" "$product_pkg"

if [[ "$UNSIGNED" -eq 0 && "$SKIP_NOTARIZE" -eq 0 ]]; then
  if ! xcrun notarytool history --keychain-profile "$notary_profile" >/dev/null 2>&1; then
    # history may fail on a new profile; try a more direct check only if submit would fail later
    true
  fi
  echo "Submitting $product_pkg to Apple notarization (profile: $notary_profile)..."
  xcrun notarytool submit "$product_pkg" --keychain-profile "$notary_profile" --wait
  xcrun stapler staple "$product_pkg"
  xcrun stapler validate "$product_pkg"
elif [[ "$UNSIGNED" -eq 0 && "$SKIP_NOTARIZE" -eq 1 ]]; then
  echo "Skipping notarization (--skip-notarize)."
fi

# Optional: sign the double-click installers and write a zip beside the pkg.
if [[ "$UNSIGNED" -eq 0 && -n "$APP_ID" ]] && command -v codesign >/dev/null 2>&1; then
  zip_stage="${stage}/zip"
  mkdir -p "$zip_stage"
  # Reuse the zip layout from make-release.sh by copying into a temp tree,
  # signing the .command files, and packing.
  DJI_CLIP_ORGANIZER_DIST="$zip_stage" FOOTAGE_SORTER_DIST="$zip_stage" "$root/scripts/make-release.sh"
  unzip_dir="${stage}/zip-unpack"
  rm -rf "$unzip_dir"
  mkdir -p "$unzip_dir"
  ditto -x -k "${zip_stage}/${name}.zip" "$unzip_dir"
  install_cmd="${unzip_dir}/${name}/Install DJI Clip Organizer.command"
  uninstall_cmd="${unzip_dir}/${name}/Uninstall DJI Clip Organizer.command"
  if [[ -f "$install_cmd" ]]; then
    codesign --force --sign "$APP_ID" --options runtime --timestamp \
      --identifier "${identifier}.install" "$install_cmd"
  fi
  if [[ -f "$uninstall_cmd" ]]; then
    codesign --force --sign "$APP_ID" --options runtime --timestamp \
      --identifier "${identifier}.uninstall" "$uninstall_cmd"
  fi
  signed_zip="${OUT_DIR}/${name}.zip"
  rm -f "$signed_zip"
  # Keep extended attributes (and the AppleDouble copy ditto stores in a
  # zip) so Developer ID signatures on the .command files survive.
  # --norsrc or --noextattr would strip those signatures.
  (cd "$unzip_dir" && ditto -c -k --keepParent "$name" "$signed_zip")
  echo "Wrote signed zip $signed_zip"
elif [[ "$UNSIGNED" -eq 0 ]]; then
  true
fi

# Confirm the product payload has no AppleDouble files.
if pkgutil --payload-files "$product_pkg" 2>/dev/null | grep -E '(^|/)\._' >/dev/null; then
  echo "Error: the package still contains AppleDouble (._) files." >&2
  exit 1
fi

cleanup_stage

echo "Wrote $product_pkg"
if [[ "$UNSIGNED" -eq 1 ]]; then
  echo "Unsigned test package. Inspect with: pkgutil --payload-files \"$product_pkg\""
  echo "Do not install this package into a real home folder."
fi
