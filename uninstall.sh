#!/bin/bash
# Remove DJI Clip Organizer and any leftover Sort Footage install.
# Safe to run more than once. Use --gui for the double-click uninstaller dialogs.
# Log files are left in place.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: uninstall.sh [--gui] [--help]

Removes the DJI Clip Organizer Quick Action and the installed script plus
bundled ExifTool from your home Library folder. A leftover Sort Footage
install in this account is also removed. Log files are left in place.

  --gui    Show macOS dialogs (used by Uninstall DJI Clip Organizer.command)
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

dialogs_allowed() {
  [[ "$GUI" == "1" && -z "${DJI_CLIP_ORGANIZER_NO_DIALOG:-${FOOTAGE_SORTER_NO_DIALOG:-}}" && -x /usr/bin/osascript ]]
}

die() {
  local message="$1"
  echo "Error: $message" >&2
  gui_alert "$message"
  exit 1
}

gui_alert() {
  local message="$1"
  if dialogs_allowed; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display alert "DJI Clip Organizer" message (item 1 of argv) as critical buttons {"OK"} default button "OK"
end run
APPLESCRIPT
  fi
}

show_success() {
  local message="$1"
  echo "$message"
  if dialogs_allowed; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display dialog (item 1 of argv) buttons {"OK"} default button "OK" with title "DJI Clip Organizer"
end run
APPLESCRIPT
  fi
}

if [[ "$(uname -s)" != "Darwin" ]]; then
  die "DJI Clip Organizer can only be uninstalled on macOS."
fi

DEST_BASE="${HOME}/Library/Scripts/DJIClipOrganizer"
DEST_WF="${HOME}/Library/Services/DJI Clip Organizer.workflow"
LEGACY_BASE="${HOME}/Library/Scripts/FootageSorter"
LEGACY_WF="${HOME}/Library/Services/Sort Footage.workflow"

removed=0
for path in "$DEST_WF" "$DEST_BASE" "$LEGACY_WF" "$LEGACY_BASE"; do
  if [[ -e "$path" ]]; then
    rm -rf "$path"
    removed=1
  fi
done

if [[ -x /System/Library/CoreServices/pbs ]]; then
  /System/Library/CoreServices/pbs -update >/dev/null 2>&1 || true
fi

if [[ "$removed" == "1" ]]; then
  show_success "DJI Clip Organizer has been removed. Any leftover Sort Footage install was removed as well. Log files were left in place at ~/Library/Logs/DJIClipOrganizer.log, ~/Library/Logs/FootageSorter.log, and in any dump/.dji-clip-organizer-log.txt or dump/.sort-log.txt files.

You can close this window if it is no longer needed."
else
  show_success "DJI Clip Organizer was not installed in this account, so there was nothing to remove.

You can close this window if it is no longer needed."
fi
