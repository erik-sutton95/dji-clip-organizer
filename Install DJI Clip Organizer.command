#!/bin/bash
# Double-click installer for DJI Clip Organizer. Opens in Terminal on macOS.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"

show_error() {
  local message="$1"
  echo "Error: $message" >&2
  if [[ -z "${DJI_CLIP_ORGANIZER_NO_DIALOG:-${FOOTAGE_SORTER_NO_DIALOG:-}}" && -x /usr/bin/osascript ]]; then
    /usr/bin/osascript - "$message" <<'APPLESCRIPT' >/dev/null || true
on run argv
  display alert "DJI Clip Organizer" message (item 1 of argv) as critical buttons {"OK"} default button "OK"
end run
APPLESCRIPT
  fi
  exit 1
}

if [[ -f "$here/install.sh" ]]; then
  exec bash "$here/install.sh" --gui
fi
if [[ -f "$here/payload/install.sh" ]]; then
  exec bash "$here/payload/install.sh" --gui
fi
show_error "Could not find install.sh next to this installer. Unzip the official DJI Clip Organizer folder and try again."
