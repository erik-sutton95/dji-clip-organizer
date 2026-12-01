#!/bin/bash
# Install Sort Footage into the current user's Library folder.
# Safe to run more than once. Use --gui for the double-click installer dialogs.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: install.sh [--gui] [--help]

Installs the Sort Footage Finder Quick Action, the sorter script, and the
bundled copy of ExifTool into your home Library folder.

  --gui    Show macOS dialogs (used by Install Sort Footage.command)
  --help   Show this help
USAGE
}

GUI=0
for arg in "$@"; do
  case "$arg" in
    --gui) GUI=1 ;;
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

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() {
  local message="$1"
  echo "Error: $message" >&2
  gui_alert "$message"
  exit 1
}

gui_alert() {
  local message="$1"
  if [[ "$GUI" == "1" && -z "${FOOTAGE_SORTER_NO_DIALOG:-}" && -x /usr/bin/osascript ]]; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display alert "Sort Footage" message (item 1 of argv) as critical buttons {"OK"} default button "OK"
end run
APPLESCRIPT
  fi
}

show_success() {
  local message="$1"
  echo "$message"
  if [[ "$GUI" == "1" && -z "${FOOTAGE_SORTER_NO_DIALOG:-}" && -x /usr/bin/osascript ]]; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display dialog (item 1 of argv) buttons {"OK"} default button "OK" with title "Sort Footage"
end run
APPLESCRIPT
  fi
}

find_sources() {
  local root="$1"
  if [[ -f "$root/src/sort_footage.py" && -d "$root/vendor/exiftool" && -d "$root/workflow/Sort Footage.workflow" ]]; then
    SRC_SCRIPT="$root/src/sort_footage.py"
    SRC_EXIF="$root/vendor/exiftool"
    SRC_WF="$root/workflow/Sort Footage.workflow"
    return 0
  fi
  if [[ -f "$root/payload/sort_footage.py" && -d "$root/payload/exiftool" && -d "$root/payload/Sort Footage.workflow" ]]; then
    SRC_SCRIPT="$root/payload/sort_footage.py"
    SRC_EXIF="$root/payload/exiftool"
    SRC_WF="$root/payload/Sort Footage.workflow"
    return 0
  fi
  if [[ -f "$root/sort_footage.py" && -d "$root/exiftool" && -d "$root/Sort Footage.workflow" ]]; then
    SRC_SCRIPT="$root/sort_footage.py"
    SRC_EXIF="$root/exiftool"
    SRC_WF="$root/Sort Footage.workflow"
    return 0
  fi
  return 1
}

if ! find_sources "$here"; then
  # When install.sh lives in payload/ of a release zip.
  if ! find_sources "$(cd "$here/.." && pwd)"; then
    die "Could not find the Sort Footage payload next to install.sh."
  fi
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
  die "Sort Footage can only be installed on macOS."
fi

if [[ ! -x /usr/bin/python3 ]]; then
  die "macOS Python 3 was not found at /usr/bin/python3. Install Apple's command line tools, or use a Mac that already has Python 3, and try again."
fi

if ! /usr/bin/python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)'; then
  die "Python 3.8 or later is required at /usr/bin/python3."
fi

if [[ ! -f "$SRC_EXIF/exiftool" ]]; then
  die "The bundled ExifTool is missing. Download the official Sort Footage zip and run the installer again, or install ExifTool yourself (for example: brew install exiftool) and re-run this script."
fi
chmod +x "$SRC_EXIF/exiftool" || true

# Prefer the bundled copy we are about to install. PATH and Homebrew copies
# remain available at runtime if the bundle is later removed.
DEST_BASE="${HOME}/Library/Scripts/FootageSorter"
DEST_SCRIPT="${DEST_BASE}/sort_footage.py"
DEST_EXIF="${DEST_BASE}/exiftool"
DEST_WF="${HOME}/Library/Services/Sort Footage.workflow"
DEST_CONFIG="${DEST_BASE}/exiftool.path"

mkdir -p "$DEST_BASE"
mkdir -p "${HOME}/Library/Services"
mkdir -p "${HOME}/Library/Logs"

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

cp "$SRC_SCRIPT" "$DEST_SCRIPT"
chmod +x "$DEST_SCRIPT"

rm -rf "$DEST_EXIF"
copy_tree "$SRC_EXIF" "$DEST_EXIF"
chmod +x "$DEST_EXIF/exiftool"

rm -rf "$DEST_WF"
copy_tree "$SRC_WF" "$DEST_WF"

RESOLVED_EXIF="$DEST_EXIF/exiftool"
if [[ ! -x "$RESOLVED_EXIF" ]]; then
  die "The bundled ExifTool was copied but is not executable at $RESOLVED_EXIF."
fi

# Confirm the bundled tool can actually start with macOS Perl.
if ! "$RESOLVED_EXIF" -ver >/dev/null 2>&1; then
  die "The bundled ExifTool could not be run. macOS should provide Perl at /usr/bin/perl."
fi

umask 022
cat > "$DEST_CONFIG" <<CFG
# Path chosen by the Sort Footage installer.
# Override at runtime with the FOOTAGE_SORTER_EXIFTOOL environment variable.
$RESOLVED_EXIF
CFG

clear_quarantine() {
  local target="$1"
  if ! command -v xattr >/dev/null 2>&1; then
    return 0
  fi
  # Only the files this installer just wrote. Ignore if the flag is absent.
  xattr -dr com.apple.quarantine "$target" >/dev/null 2>&1 || true
}

clear_quarantine "$DEST_SCRIPT"
clear_quarantine "$DEST_EXIF"
clear_quarantine "$DEST_CONFIG"
clear_quarantine "$DEST_WF"

if [[ -x /System/Library/CoreServices/pbs ]]; then
  /System/Library/CoreServices/pbs -update >/dev/null 2>&1 || true
fi

show_success "Sort Footage is installed. In Finder, right-click a folder named dump and choose Quick Actions > Sort Footage.

If it does not appear, open System Settings > General > Login Items & Extensions, click the info button next to Finder, and turn on Sort Footage.

You can close this window if it is no longer needed."
