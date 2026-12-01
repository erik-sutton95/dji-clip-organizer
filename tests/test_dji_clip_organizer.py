#!/usr/bin/env python3
"""Unit tests for DJI Clip Organizer helpers that do not need ExifTool."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dji_clip_organizer as sf  # noqa: E402


class FpsFolderTests(unittest.TestCase):
    def test_ntsc_and_integer_neighbors_map_to_same_label(self):
        self.assertEqual(sf.fps_folder(23.976), "24p")
        self.assertEqual(sf.fps_folder(24.0), "24p")
        self.assertEqual(sf.fps_folder(29.97), "30p")
        self.assertEqual(sf.fps_folder(30), "30p")
        self.assertEqual(sf.fps_folder(59.94), "60p")
        self.assertEqual(sf.fps_folder(60), "60p")
        self.assertEqual(sf.fps_folder(119.88), "120p")
        self.assertEqual(sf.fps_folder(120), "120p")

    def test_other_common_rates(self):
        self.assertEqual(sf.fps_folder(25), "25p")
        self.assertEqual(sf.fps_folder(50), "50p")
        self.assertEqual(sf.fps_folder(48), "48p")

    def test_close_to_23_976_still_maps(self):
        self.assertEqual(sf.fps_folder(23.98), "24p")

    def test_unknown_and_invalid(self):
        self.assertEqual(sf.fps_folder(None), "Unknown fps")
        self.assertEqual(sf.fps_folder(0), "Unknown fps")
        self.assertEqual(sf.fps_folder(-24), "Unknown fps")
        self.assertEqual(sf.fps_folder("not-a-rate"), "Unknown fps")

    def test_unlisted_integer_and_fractional_rates(self):
        self.assertEqual(sf.fps_folder(26), "26p")
        self.assertEqual(sf.fps_folder(23.5), "23.5p")


class FilenameDateTests(unittest.TestCase):
    def test_dji_filename_timestamp(self):
        when = sf.date_from_filename("DJI_20260101123000_0001_D.MP4")
        self.assertIsNotNone(when)
        self.assertEqual(when.year, 2026)
        self.assertEqual(when.month, 1)
        self.assertEqual(when.day, 1)
        self.assertEqual(when.hour, 12)
        self.assertEqual(when.minute, 30)
        self.assertEqual(when.second, 0)

    def test_case_insensitive_prefix(self):
        when = sf.date_from_filename("dji_20261231235959_0099_d.mov")
        self.assertEqual(when.isoformat(), "2026-12-31T23:59:59")

    def test_non_dji_or_invalid(self):
        self.assertIsNone(sf.date_from_filename("CLIP_0001.MP4"))
        self.assertIsNone(sf.date_from_filename("DJI_20261301000000_0001_D.MP4"))
        self.assertIsNone(sf.date_from_filename("DJI_short.MP4"))


class CollisionNamingTests(unittest.TestCase):
    def test_unused_name_is_kept(self):
        with tempfile.TemporaryDirectory() as raw:
            dest = Path(raw) / "DJI_20260101123000_0001_D.MP4"
            self.assertEqual(sf.unique_path(dest), dest)

    def test_suffix_increments(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            dest = folder / "clip.MP4"
            dest.write_bytes(b"a")
            first = sf.unique_path(dest)
            self.assertEqual(first.name, "clip_1.MP4")
            first.write_bytes(b"b")
            second = sf.unique_path(dest)
            self.assertEqual(second.name, "clip_2.MP4")


class ProfileAndMonthTests(unittest.TestCase):
    def test_known_profiles(self):
        self.assertEqual(sf.profile_folder("dlog2"), "D-Log 2")
        self.assertEqual(sf.profile_folder("D-Log 2"), "D-Log 2")
        self.assertEqual(sf.profile_folder("DLog"), "D-Log")
        self.assertEqual(sf.profile_folder("rec.709"), "Rec.709")
        self.assertEqual(sf.profile_folder("Rec.709"), "Rec.709")

    def test_unknown_and_passthrough(self):
        self.assertEqual(sf.profile_folder(None), "Unknown profile")
        self.assertEqual(sf.profile_folder("-"), "Unknown profile")
        self.assertEqual(sf.profile_folder("Unknown"), "Unknown profile")
        self.assertEqual(sf.profile_folder("CustomGamma"), "CustomGamma")

    def test_year_prefix_only_when_library_year_differs(self):
        self.assertEqual(sf.month_folder(2026, 1, 2026), "Jan")
        self.assertEqual(sf.month_folder(2025, 1, 2026), "2025-Jan")
        self.assertEqual(sf.month_folder(2026, 1, None), "Jan")

    def test_library_year_uses_last_19xx_or_20xx_component(self):
        self.assertEqual(sf.library_year(Path("/media/2024/Project/dump").parent), 2024)
        self.assertEqual(
            sf.library_year(Path("/media/2024/sub/2026/Project")),
            2026,
        )
        self.assertIsNone(sf.library_year(Path("/media/Project")))


class ClassifyTests(unittest.TestCase):
    def test_extensions(self):
        self.assertEqual(sf.classify(Path("clip.MP4")), "video")
        self.assertEqual(sf.classify(Path("clip.LRF")), "sidecar")
        self.assertEqual(sf.classify(Path("still.JPG")), "photo")
        self.assertEqual(sf.classify(Path("notes.txt")), "unknown")


class ExiftoolLookupTests(unittest.TestCase):
    def _clear_exiftool_env(self):
        saved = {
            key: sf.os.environ.pop(key, None)
            for key in ("DJI_CLIP_ORGANIZER_EXIFTOOL", "FOOTAGE_SORTER_EXIFTOOL")
        }
        return saved

    def _restore_exiftool_env(self, saved):
        for key, value in saved.items():
            if value is None:
                sf.os.environ.pop(key, None)
            else:
                sf.os.environ[key] = value

    def test_env_var_wins_over_bundled_copy(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            bundled = base / "exiftool" / "exiftool"
            bundled.parent.mkdir()
            bundled.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            bundled.chmod(0o755)
            other = base / "custom-exiftool"
            other.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            other.chmod(0o755)
            saved = self._clear_exiftool_env()
            try:
                sf.os.environ["DJI_CLIP_ORGANIZER_EXIFTOOL"] = str(other)
                self.assertEqual(sf.find_exiftool(script_dir=base), str(other))
            finally:
                self._restore_exiftool_env(saved)

    def test_legacy_env_var_is_still_honored(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            bundled = base / "exiftool" / "exiftool"
            bundled.parent.mkdir()
            bundled.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            bundled.chmod(0o755)
            other = base / "custom-exiftool"
            other.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            other.chmod(0o755)
            saved = self._clear_exiftool_env()
            try:
                sf.os.environ["FOOTAGE_SORTER_EXIFTOOL"] = str(other)
                self.assertEqual(sf.find_exiftool(script_dir=base), str(other))
            finally:
                self._restore_exiftool_env(saved)

    def test_bundled_copy_is_found_next_to_script(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            bundled = base / "exiftool" / "exiftool"
            bundled.parent.mkdir()
            bundled.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            bundled.chmod(0o755)
            saved = self._clear_exiftool_env()
            try:
                self.assertEqual(sf.find_exiftool(script_dir=base), str(bundled))
            finally:
                self._restore_exiftool_env(saved)


if __name__ == "__main__":
    unittest.main()
