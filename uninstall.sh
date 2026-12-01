#!/bin/bash
# Remove the Sort Footage Quick Action and its installed script bundle.
# Safe to run more than once. Use --gui for the double-click uninstaller dialogs.
# Log files are left in place.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: uninstall.sh [--gui] [--help]

Removes the Sort Footage Quick Action and the installed script plus bundled
ExifTool from your home Library folder. Log files are left in place.

  --gui    Show macOS dialogs (used by Uninstall Sort Footage.command)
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

if [[ "$(uname -s)" != "Darwin" ]]; then
  die "Sort Footage can only be uninstalled on macOS."
fi

DEST_BASE="${HOME}/Library/Scripts/FootageSorter"
DEST_WF="${HOME}/Library/Services/Sort Footage.workflow"

removed=0
if [[ -e "$DEST_WF" ]]; then
  rm -rf "$DEST_WF"
  removed=1
fi
if [[ -e "$DEST_BASE" ]]; then
  rm -rf "$DEST_BASE"
  removed=1
fi

if [[ -x /System/Library/CoreServices/pbs ]]; then
  /System/Library/CoreServices/pbs -update >/dev/null 2>&1 || true
fi

if [[ "$removed" == "1" ]]; then
  show_success "Sort Footage has been removed. Log files were left in place at ~/Library/Logs/FootageSorter.log and in any dump/.sort-log.txt files.

You can close this window if it is no longer needed."
else
  show_success "Sort Footage was not installed in this account, so there was nothing to remove.

You can close this window if it is no longer needed."
fi
