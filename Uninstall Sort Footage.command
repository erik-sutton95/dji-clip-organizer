#!/bin/bash
# Double-click uninstaller for Sort Footage. Opens in Terminal on macOS.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"

show_error() {
  local message="$1"
  echo "Error: $message" >&2
  if [[ -z "${FOOTAGE_SORTER_NO_DIALOG:-}" && -x /usr/bin/osascript ]]; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display alert "Sort Footage" message (item 1 of argv) as critical buttons {"OK"} default button "OK"
end run
APPLESCRIPT
  fi
  exit 1
}

if [[ -f "$here/uninstall.sh" ]]; then
  exec bash "$here/uninstall.sh" --gui
fi
if [[ -f "$here/payload/uninstall.sh" ]]; then
  exec bash "$here/payload/uninstall.sh" --gui
fi
show_error "Could not find uninstall.sh next to this uninstaller. Unzip the official Sort Footage folder and try again."
