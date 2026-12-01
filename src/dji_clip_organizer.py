#!/usr/bin/python3
"""Organize dumped DJI camera clips into <Month>/<fps>p/<profile>/ folders.

Finder Quick Action helper for DJI footage. Requires ExifTool. No other
third-party deps.
Version: 1.1
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from collections import defaultdict
from pathlib import Path

VERSION = "1.1"

APP_NAME = "DJI Clip Organizer"

# Last-resort fixed locations after env, bundled copy, and PATH.
EXIFTOOL_FALLBACKS = [
    "/opt/homebrew/bin/exiftool",
    "/usr/local/bin/exiftool",
]

HOME_LOG = Path.home() / "Library" / "Logs" / "DJIClipOrganizer.log"

VIDEO_EXT = {
    ".mp4",
    ".mov",
    ".m4v",
    ".mkv",
    ".avi",
    ".mts",
    ".m2ts",
    ".mxf",
    ".braw",
    ".r3d",
    ".insv",
    ".lrv",
}

PHOTO_EXT = {
    ".jpg",
    ".jpeg",
    ".dng",
    ".png",
    ".heic",
    ".heif",
    ".tif",
    ".tiff",
    ".cr2",
    ".cr3",
    ".arw",
    ".nef",
    ".raf",
    ".orf",
    ".rw2",
    ".srw",
    ".gpr",
}

SIDECAR_EXT = {".lrf", ".srt", ".wav"}

SKIP_NAMES = {".ds_store", ".sort-log.txt", ".dji-clip-organizer-log.txt"}

DJI_NAME_RE = re.compile(
    r"DJI_(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})",
    re.IGNORECASE,
)

# Check NTSC rates before their integer neighbours (23.976 before 24, etc.).
FPS_TARGETS = [
    (23.976, "24p"),
    (24.0, "24p"),
    (25.0, "25p"),
    (29.97, "30p"),
    (30.0, "30p"),
    (47.952, "48p"),
    (48.0, "48p"),
    (50.0, "50p"),
    (59.94, "60p"),
    (60.0, "60p"),
    (100.0, "100p"),
    (119.88, "120p"),
    (120.0, "120p"),
    (200.0, "200p"),
    (239.76, "240p"),
    (240.0, "240p"),
]

PROFILE_MAP = {
    "dlog2": "D-Log 2",
    "dlogm": "D-Log M",
    "dlog": "D-Log",
    "rec.709": "Rec.709",
    "rec709": "Rec.709",
    "normal": "Normal",
    "hlg": "HLG",
    "pq": "PQ",
    "dcinelike": "D-Cinelike",
    "cinelike": "D-Cinelike",
}


def _is_executable(path):
    if not path:
        return False
    return os.path.isfile(path) and os.access(path, os.X_OK)


def _script_dir():
    return Path(__file__).resolve().parent


def _read_exiftool_config(script_dir=None):
    config = (script_dir or _script_dir()) / "exiftool.path"
    try:
        text = config.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        return os.path.expanduser(line)
    return None


def bundled_exiftool_paths(script_dir=None):
    base = script_dir or _script_dir()
    return [
        base / "exiftool" / "exiftool",
        base / "vendor" / "exiftool" / "exiftool",
        base / "exiftool",
    ]


def find_exiftool(script_dir=None):
    """Locate exiftool.

    Search order:
    1. DJI_CLIP_ORGANIZER_EXIFTOOL, then FOOTAGE_SORTER_EXIFTOOL
    2. Bundled copy next to this script
    3. Installer-written exiftool.path next to this script
    4. Legacy Sort Footage exiftool.path, if it is still present
    5. PATH
    6. /opt/homebrew/bin and /usr/local/bin
    """
    base = script_dir or _script_dir()
    for key in ("DJI_CLIP_ORGANIZER_EXIFTOOL", "FOOTAGE_SORTER_EXIFTOOL"):
        env = os.environ.get(key)
        if env:
            env = os.path.expanduser(env)
            if _is_executable(env):
                return env
    for candidate in bundled_exiftool_paths(base):
        if _is_executable(candidate):
            return str(candidate)
    configured = _read_exiftool_config(base)
    if _is_executable(configured):
        return configured
    legacy = Path.home() / "Library" / "Scripts" / "FootageSorter" / "exiftool.path"
    if legacy.resolve() != (base / "exiftool.path").resolve():
        configured = _read_exiftool_config(legacy.parent)
        if _is_executable(configured):
            return configured
    which = shutil.which("exiftool")
    if _is_executable(which):
        return which
    for candidate in EXIFTOOL_FALLBACKS:
        if _is_executable(candidate):
            return candidate
    return None


def applescript_escape(text):
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def notify(title, message, error=False):
    title_e = applescript_escape(title)
    message_e = applescript_escape(message)
    if error:
        script = (
            f'display alert "{title_e}" message "{message_e}" '
            f'as critical buttons {{"OK"}} default button "OK"'
        )
    else:
        script = f'display notification "{message_e}" with title "{title_e}"'
    subprocess.run(["/usr/bin/osascript", "-e", script], check=False)


class Logger:
    def __init__(self):
        self.lines = []
        self.dump_logs = set()

    def add_dump_log(self, path: Path):
        self.dump_logs.add(path)

    def log(self, message=""):
        self.lines.append(message)

    def flush(self):
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z").strip()
        body = "\n".join(self.lines)
        if not body.endswith("\n"):
            body += "\n"
        block = f"===== {APP_NAME} {VERSION}  {stamp} =====\n{body}\n"
        targets = [HOME_LOG]
        targets.extend(sorted(self.dump_logs))
        for target in targets:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("a", encoding="utf-8") as fh:
                    fh.write(block)
            except OSError as exc:
                sys.stderr.write(f"Could not write log {target}: {exc}\n")


def library_year(dest_root: Path):
    """Last 4-digit year path component (19xx/20xx) in dest_root, else None."""
    year = None
    try:
        parts = dest_root.resolve().parts
    except OSError:
        parts = dest_root.parts
    for part in parts:
        if re.fullmatch(r"(?:19|20)\d{2}", part):
            year = int(part)
    return year


def month_folder(year: int, month: int, lib_year):
    name = calendar.month_abbr[month]
    if lib_year is not None and year != lib_year:
        return f"{year}-{name}"
    return name


def fps_folder(fps):
    if fps is None:
        return "Unknown fps"
    try:
        value = float(fps)
    except (TypeError, ValueError):
        return "Unknown fps"
    if value <= 0:
        return "Unknown fps"
    for target, name in FPS_TARGETS:
        if abs(value - target) < 0.05:
            return name
    if abs(value - round(value)) < 0.05:
        return f"{int(round(value))}p"
    return f"{value:.3g}p"


def profile_folder(gamma):
    if gamma is None:
        return "Unknown profile"
    text = str(gamma).strip()
    if not text or text in {"-", "Unknown", "unknown", "null", "None"}:
        return "Unknown profile"
    compact = text.lower().replace(" ", "").replace("_", "")
    collapsed = compact.replace("-", "")
    if compact in PROFILE_MAP:
        return PROFILE_MAP[compact]
    if collapsed in PROFILE_MAP:
        return PROFILE_MAP[collapsed]
    return text


def parse_exif_datetime(value):
    """Parse an exiftool date into naive local wall time."""
    if value is None or value == "-" or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return dt.datetime.fromtimestamp(float(value))
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    match = re.match(
        r"^(\d{4})[:\-/](\d{2})[:\-/](\d{2})[ T](\d{2}):(\d{2}):(\d{2})"
        r"(?:\.\d+)?([+-]\d{2}:?\d{2}|Z)?",
        text,
    )
    if not match:
        return None
    year, month, day, hour, minute, second, tz = match.groups()
    try:
        naive = dt.datetime(
            int(year), int(month), int(day), int(hour), int(minute), int(second)
        )
    except ValueError:
        return None
    if not tz:
        return naive
    if tz == "Z":
        aware = naive.replace(tzinfo=dt.timezone.utc)
    else:
        packed = tz.replace(":", "")
        sign = 1 if packed[0] == "+" else -1
        off_h = int(packed[1:3])
        off_m = int(packed[3:5]) if len(packed) >= 5 else 0
        aware = naive.replace(
            tzinfo=dt.timezone(sign * dt.timedelta(hours=off_h, minutes=off_m))
        )
    return aware.astimezone().replace(tzinfo=None)


def date_from_filename(name):
    match = DJI_NAME_RE.search(name)
    if not match:
        return None
    year, month, day, hour, minute, second = (int(g) for g in match.groups())
    try:
        return dt.datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def date_from_mtime(path: Path):
    try:
        return dt.datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return None


def meta_first(meta, *names):
    if not meta:
        return None
    lower = {str(key).lower(): value for key, value in meta.items()}
    for name in names:
        needle = name.lower()
        if needle in lower:
            value = lower[needle]
            if value not in (None, "", "-"):
                return value
        for key, value in lower.items():
            if key.endswith(":" + needle) and value not in (None, "", "-"):
                return value
    return None


def choose_date(path: Path, meta, log: Logger):
    if meta:
        for key in (
            "QuickTime:CreateDate",
            "CreateDate",
            "DateTimeOriginal",
            "MediaCreateDate",
        ):
            parsed = parse_exif_datetime(meta_first(meta, key))
            if parsed:
                return parsed, key
    from_name = date_from_filename(path.name)
    if from_name:
        return from_name, "filename"
    from_mtime = date_from_mtime(path)
    if from_mtime:
        return from_mtime, "mtime"
    log.log(f"WARNING: no date for {path.name}; using today")
    return dt.datetime.now(), "today"


def unique_path(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    index = 1
    while True:
        candidate = dest.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def is_dump_dir(path: Path) -> bool:
    return path.is_dir() and path.name.lower() == "dump"


def iter_dump_files(dump: Path):
    skipped_dirs = []
    try:
        entries = list(dump.iterdir())
    except OSError as exc:
        raise RuntimeError(f"Could not read {dump}: {exc}") from exc
    files = []
    for item in entries:
        if item.is_dir():
            skipped_dirs.append(item)
            continue
        if not item.is_file():
            continue
        if item.name.startswith("._") or item.name.startswith("."):
            continue
        if item.name.lower() in SKIP_NAMES:
            continue
        files.append(item)
    return files, skipped_dirs


def collect_jobs(argv):
    jobs = defaultdict(lambda: {"files": set(), "dumps": set(), "skipped_dirs": []})
    missing = []
    for raw in argv:
        path = Path(raw).expanduser()
        try:
            path = path.resolve()
        except OSError:
            missing.append(raw)
            continue
        if not path.exists():
            missing.append(raw)
            continue
        if path.is_dir():
            if is_dump_dir(path):
                dest = path.parent
                jobs[dest]["dumps"].add(path)
                files, skipped = iter_dump_files(path)
                jobs[dest]["files"].update(files)
                jobs[dest]["skipped_dirs"].extend(skipped)
        elif path.is_file():
            parent = path.parent
            if parent.name.lower() == "dump":
                dest = parent.parent
                jobs[dest]["dumps"].add(parent)
            else:
                dest = parent
            jobs[dest]["files"].add(path)
    return jobs, missing


def classify(path: Path):
    ext = path.suffix.lower()
    if ext in SIDECAR_EXT:
        return "sidecar"
    if ext in VIDEO_EXT:
        return "video"
    if ext in PHOTO_EXT:
        return "photo"
    return "unknown"


def run_exiftool(exiftool, paths):
    result = {}
    if not paths:
        return result
    cmd_prefix = [
        exiftool,
        "-api",
        "QuickTimeUTC=1",
        "-api",
        "LargeFileSupport=1",
        "-G1",
        "-j",
        "-QuickTime:CreateDate",
        "-CreateDate",
        "-DateTimeOriginal",
        "-MediaCreateDate",
        "-VideoFrameRate",
        "-Keys:DjiCameraColorGammaSxS",
        "-DjiCameraColorGammaSxS",
        "-FileModifyDate",
        "-MIMEType",
        "-FileType",
        "--",
    ]
    chunk_size = 80
    paths = list(paths)
    for start in range(0, len(paths), chunk_size):
        chunk = paths[start : start + chunk_size]
        proc = subprocess.run(
            cmd_prefix + [str(p) for p in chunk],
            capture_output=True,
            check=False,
        )
        stdout = proc.stdout.decode("utf-8", "replace").strip()
        if not stdout:
            continue
        try:
            items = json.loads(stdout)
        except json.JSONDecodeError:
            continue
        for item in items:
            source = item.get("SourceFile")
            if not source:
                continue
            try:
                result[str(Path(source).resolve())] = item
            except OSError:
                result[source] = item
    return result


def move_file(src: Path, dest: Path, log: Logger):
    dest.parent.mkdir(parents=True, exist_ok=True)
    final = unique_path(dest)
    renamed = final != dest
    if src.resolve() == final.resolve():
        log.log(f"SKIP already in place: {src}")
        return final, False
    shutil.move(str(src), str(final))
    note = f"MOVED  {src.name}  ->  {final}"
    if renamed:
        note += f"  (renamed, {dest.name} already existed)"
    log.log(note)
    return final, renamed


def process_job(dest_root, files, dumps, skipped_dirs, exiftool, log: Logger):
    counts = {
        "clips": 0,
        "sidecars": 0,
        "photos": 0,
        "unknown": 0,
        "renamed": 0,
        "errors": 0,
    }
    lib_year = library_year(dest_root)
    log.log(f"Destination: {dest_root}")
    log.log(f"Library year from path: {lib_year if lib_year is not None else '(none, month names only)'}")
    if dumps:
        log.log("Dump folders: " + ", ".join(str(d) for d in sorted(dumps)))
    if skipped_dirs:
        for folder in skipped_dirs:
            log.log(f"SKIPPED folder inside dump (not recursive): {folder}")

    videos = []
    photos = []
    sidecars_by_stem = defaultdict(list)
    unknowns = []

    for path in sorted(files, key=lambda p: p.name.lower()):
        kind = classify(path)
        if kind == "video":
            videos.append(path)
        elif kind == "photo":
            photos.append(path)
        elif kind == "sidecar":
            sidecars_by_stem[path.stem.lower()].append(path)
        else:
            unknowns.append(path)

    meta_targets = videos + photos
    metadata = run_exiftool(exiftool, meta_targets)

    used_sidecar_ids = set()

    for path in videos:
        try:
            meta = metadata.get(str(path.resolve()), {})
            when, date_src = choose_date(path, meta, log)
            fps_raw = meta_first(meta, "VideoFrameRate")
            gamma = meta_first(
                meta, "Keys:DjiCameraColorGammaSxS", "DjiCameraColorGammaSxS"
            )
            fps_name = fps_folder(fps_raw)
            prof_name = profile_folder(gamma)
            mon_name = month_folder(when.year, when.month, lib_year)
            dest_dir = dest_root / mon_name / fps_name / prof_name
            dest = dest_dir / path.name
            log.log(
                f"CLIP   {path.name}  date={when.strftime('%Y-%m-%d %H:%M:%S')} ({date_src})  "
                f"fps={fps_raw if fps_raw is not None else '-'}->{fps_name}  "
                f"profile={gamma if gamma is not None else '-'}->{prof_name}"
            )
            final, renamed = move_file(path, dest, log)
            counts["clips"] += 1
            if renamed:
                counts["renamed"] += 1
            # Sidecars keep the same stem change (file.MP4 -> file_1.MP4 => file.LRF -> file_1.LRF)
            suffix_offset = final.stem[len(path.stem) :]  # "" or "_1"
            for sidecar in sidecars_by_stem.get(path.stem.lower(), []):
                side_dest = dest_dir / f"{sidecar.stem}{suffix_offset}{sidecar.suffix}"
                _, side_renamed = move_file(sidecar, side_dest, log)
                counts["sidecars"] += 1
                if side_renamed and not renamed:
                    counts["renamed"] += 1
                used_sidecar_ids.add(id(sidecar))
        except Exception as exc:
            counts["errors"] += 1
            log.log(f"ERROR  {path}: {exc}")
            log.log(traceback.format_exc())

    for path in photos:
        try:
            meta = metadata.get(str(path.resolve()), {})
            when, date_src = choose_date(path, meta, log)
            mon_name = month_folder(when.year, when.month, lib_year)
            dest_dir = dest_root / mon_name / "Photos"
            dest = dest_dir / path.name
            log.log(
                f"PHOTO  {path.name}  date={when.strftime('%Y-%m-%d %H:%M:%S')} ({date_src})"
            )
            _, renamed = move_file(path, dest, log)
            counts["photos"] += 1
            if renamed:
                counts["renamed"] += 1
        except Exception as exc:
            counts["errors"] += 1
            log.log(f"ERROR  {path}: {exc}")
            log.log(traceback.format_exc())

    for stem, sides in sidecars_by_stem.items():
        for sidecar in sides:
            if id(sidecar) in used_sidecar_ids:
                continue
            if sidecar.exists():
                unknowns.append(sidecar)
                log.log(f"UNKNOWN sidecar with no matching clip in this batch: {sidecar.name}")

    for path in unknowns:
        if path.exists():
            counts["unknown"] += 1
            log.log(f"LEFT IN PLACE  {path}")

    return counts


def format_summary(counts, unknown_names=None):
    parts = []
    clips = counts["clips"]
    sides = counts["sidecars"]
    photos = counts["photos"]
    unknown = counts["unknown"]
    renamed = counts["renamed"]
    errors = counts["errors"]
    moved = clips + sides + photos
    parts.append(f"Sorted {moved} file" + ("" if moved == 1 else "s"))
    details = []
    if clips:
        details.append(f"{clips} clip" + ("" if clips == 1 else "s"))
    if sides:
        details.append(f"{sides} sidecar" + ("" if sides == 1 else "s"))
    if photos:
        details.append(f"{photos} photo" + ("" if photos == 1 else "s"))
    if details:
        parts[-1] += " (" + ", ".join(details) + ")"
    if renamed:
        parts.append(f"{renamed} renamed to avoid overwrite")
    if unknown:
        parts.append(f"{unknown} left in dump")
    if errors:
        parts.append(f"{errors} error" + ("" if errors == 1 else "s"))
    if moved == 0 and unknown == 0 and errors == 0:
        return "Nothing to sort."
    return ". ".join(parts) + "."


def main(argv):
    log = Logger()
    if not argv:
        message = f"Select a dump folder, or files inside one, then run {APP_NAME} again."
        log.log(message)
        log.flush()
        notify(APP_NAME, message)
        return 0

    exiftool = find_exiftool()
    if not exiftool:
        message = (
            f"ExifTool was not found. Reinstall {APP_NAME} (it includes "
            "ExifTool), or install ExifTool yourself and try again."
        )
        log.log(message)
        log.flush()
        notify(APP_NAME, message, error=True)
        return 1

    log.log(f"exiftool: {exiftool}")
    log.log("Arguments: " + " ".join(argv))

    try:
        jobs, missing = collect_jobs(argv)
    except Exception as exc:
        log.log(f"ERROR collecting files: {exc}")
        log.log(traceback.format_exc())
        log.flush()
        notify(APP_NAME, str(exc), error=True)
        return 1

    for raw in missing:
        log.log(f"WARNING: path not found: {raw}")

    if not jobs:
        message = "No dump folder or files to sort."
        log.log(message)
        log.flush()
        notify(APP_NAME, message)
        return 0

    totals = {
        "clips": 0,
        "sidecars": 0,
        "photos": 0,
        "unknown": 0,
        "renamed": 0,
        "errors": 0,
    }

    try:
        for dest_root, job in jobs.items():
            for dump in job["dumps"]:
                log.add_dump_log(dump / ".dji-clip-organizer-log.txt")
            if not job["dumps"]:
                log.add_dump_log(dest_root / ".dji-clip-organizer-log.txt")
            counts = process_job(
                dest_root,
                job["files"],
                job["dumps"],
                job["skipped_dirs"],
                exiftool,
                log,
            )
            for key in totals:
                totals[key] += counts[key]
    except Exception as exc:
        log.log(f"ERROR: {exc}")
        log.log(traceback.format_exc())
        log.flush()
        notify(APP_NAME, f"Sorting failed: {exc}", error=True)
        return 1

    summary = format_summary(totals)
    log.log("RESULT  " + summary)
    log.flush()
    if totals["errors"]:
        notify(APP_NAME, summary, error=True)
        return 1
    notify(APP_NAME, summary)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:
        # Last-resort alert so a crash is still visible from a Quick Action.
        try:
            notify(APP_NAME, f"Sorting failed: {exc}", error=True)
        except Exception:
            pass
        raise
