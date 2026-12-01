# DJI Clip Organizer

DJI Clip Organizer is a macOS Finder Quick Action that organizes DJI camera clips you drop into a `dump` folder.

It reads the date, frame rate, and color profile from each clip and moves the files into folders next to `dump`. You do not need Terminal, Homebrew, or a separate ExifTool install. The installer includes ExifTool and uses the copy of Perl that already comes with macOS.

Tested with DJI Osmo Pocket 4 Pro footage. Other DJI cameras work when the needed metadata (or a DJI-style filename date) is present.

If you previously installed this tool under the name Sort Footage, this installer replaces that Quick Action automatically so Finder does not show both.

## Install

1. Download `DJIClipOrganizer-1.1.pkg` from the latest release.
2. Double-click the package and follow the prompts. The installer puts the Quick Action, the organizer, and a bundled copy of ExifTool into your home Library folder. You do not need Terminal, Homebrew, or a separate ExifTool install.
3. Enable the Quick Action:

   1. Choose Apple menu > System Settings.
   2. Click General in the sidebar, then click Login Items & Extensions. You may need to scroll down.
   3. In Extensions, click the info button next to Finder, turn on DJI Clip Organizer, then click Done.

You can also start from Finder: right-click a file, choose Quick Actions, click More, then choose Customize. That opens the same Extensions settings.

On older versions of macOS, the list may be under System Settings > Privacy & Security > Extensions > Finder.

## Use it in Finder

1. Create a folder named `dump` inside the project or library folder where you want the sorted files to land.
2. Copy or move your DJI camera files into `dump`.
3. In Finder, right-click (or Control-click) the `dump` folder and choose Quick Actions > DJI Clip Organizer.

A notification reports how many clips, sidecars, and photos were sorted. Logs are written to `dump/.dji-clip-organizer-log.txt` and to `~/Library/Logs/DJIClipOrganizer.log`.

You can also select files inside `dump` (instead of the folder itself) and run the same Quick Action.

## If DJI Clip Organizer does not appear

Follow the enable steps in the Install section above. If DJI Clip Organizer is already turned on and still missing from Finder, log out and back in, or restart the Mac, then check the Extensions list again.

## What the folders look like

Clips are moved next to the `dump` folder, not inside it:

```
Project/
  dump/
    notes.txt
  Jan/
    24p/
      D-Log 2/
        DJI_20260101123000_0001_D.MP4
        DJI_20260101123000_0001_D.LRF
        DJI_20260101123000_0001_D.SRT
        DJI_20260101123000_0001_D.WAV
    Photos/
      DJI_20260101130000_0003_D.JPG
```

Unknown files, such as `notes.txt` in the example, stay in `dump`.

## Sort rules

- Clips go to `<Month>/<fps>p/<profile>/`. Month names are short English names such as `Jan`.
- Frame rate comes from ExifTool `VideoFrameRate`. Common broadcast rates are grouped: 23.976 and 24 both become `24p`, 29.97 becomes `30p`, 59.94 becomes `60p`, and so on. If the rate is missing, the folder is `Unknown fps`.
- Color profile comes from ExifTool `Keys:DjiCameraColorGammaSxS` (or `DjiCameraColorGammaSxS`). Known values are turned into names such as `D-Log`, `D-Log 2`, and `Rec.709`. If the profile is missing, the folder is `Unknown profile`. Other values are used as-is.
- Date comes from QuickTime `CreateDate` (with ExifTool `QuickTimeUTC` enabled), then other common date tags, then a DJI filename timestamp such as `DJI_20260101123000_0001_D.MP4`, then the file's modification time. If none of those work, today's date is used and a warning is logged.
- If the destination path contains a 4-digit year (19xx or 20xx) and the clip's year is different, the month folder gets a year prefix, such as `2025-Jan`.
- Photos (JPEG, DNG, HEIC, PNG, TIFF, and common raw stills) go to `<Month>/Photos`.
- Sidecar files that share a clip's name, with extensions `.lrf`, `.srt`, or `.wav`, move with that clip. An orphan sidecar with no matching clip in the same run is left in `dump`.
- Existing files are never overwritten. If a name is already taken, a suffix is added: `file_1.MP4`, then `file_2.MP4`, and so on.
- Files are never deleted. Unknown types stay in `dump`. Subfolders inside `dump` are left alone (the organizer is not recursive).
- AppleDouble files (`._*`) and other dotfiles, including `.dji-clip-organizer-log.txt` and a leftover `.sort-log.txt`, are ignored.

## Advanced

### Zip installer

If you prefer the zip instead of the package:

1. Download `DJIClipOrganizer-1.1.zip` from the latest release and unzip it.
2. Open the `DJIClipOrganizer-1.1` folder and double-click `Install DJI Clip Organizer`.
3. If macOS blocks it, right-click (or Control-click) `Install DJI Clip Organizer`, choose Open, then click Open. Or try to open it once, then choose Apple menu > System Settings, click Privacy & Security in the sidebar, scroll down to Security, and click Open Anyway. Apple makes this button available for about an hour after you try to open the installer. Enter your password if asked. The warning may appear again; click Open.

4. When installation finishes, a dialog confirms that DJI Clip Organizer is ready. You can close the Terminal window if one opened.

The zip installer copies the organizer, a bundled copy of ExifTool, and the Finder Quick Action into your Library folder. It only removes the quarantine flag from the files it installs. A previous Sort Footage install is removed at the same time.

### Terminal install

If you prefer to install from a clone of this repository:

```
./install.sh
```

The same script is also in the release zip, next to the double-click installer. It is safe to run more than once. Uninstall with:

```
./uninstall.sh
```

### ExifTool

A portable copy of ExifTool 13.64 is bundled and installed next to the organizer script. macOS already includes `/usr/bin/perl`, so Homebrew is not required.

If you already have ExifTool on your system, you can still use it. The organizer looks for ExifTool in this order:

1. The `DJI_CLIP_ORGANIZER_EXIFTOOL` environment variable, if it points at a working `exiftool`.
2. The older `FOOTAGE_SORTER_EXIFTOOL` environment variable, if it is still set.
3. The bundled copy next to the installed script.
4. The path written by the installer in `~/Library/Scripts/DJIClipOrganizer/exiftool.path`.
5. The legacy path `~/Library/Scripts/FootageSorter/exiftool.path`, if it is still present.
6. `exiftool` on your `PATH`.
7. `/opt/homebrew/bin/exiftool`, then `/usr/local/bin/exiftool`.

To install a Homebrew copy for other tools, or as a fallback:

```
brew install exiftool
```

### Requirements

- macOS, with `/usr/bin/python3` available (this is the same interpreter the original Quick Action uses).
- Perl at `/usr/bin/perl` or on your `PATH` (shipped with macOS) if you use the bundled ExifTool.

## Uninstall

If you installed from the zip, double-click `Uninstall DJI Clip Organizer` in that folder. You can also run `./uninstall.sh` from a clone of this repository. That works for a package install too.

That removes the Quick Action from `~/Library/Services/` and the organizer plus bundled ExifTool from `~/Library/Scripts/DJIClipOrganizer/`. A leftover Sort Footage install at `~/Library/Services/Sort Footage.workflow` and `~/Library/Scripts/FootageSorter/` is removed as well. Log files are left in place so you can keep a history of past sorts. You can delete `~/Library/Logs/DJIClipOrganizer.log`, a leftover `~/Library/Logs/FootageSorter.log`, and any `dump/.dji-clip-organizer-log.txt` or `dump/.sort-log.txt` files yourself if you want them gone.

## Credits

DJI Clip Organizer uses [ExifTool](https://exiftool.org/) by Phil Harvey (bundled version 13.64). ExifTool is free software, available under the same terms as Perl itself: the Perl Artistic License or the GNU GPL. See `vendor/exiftool/NOTICE` and `vendor/exiftool/README`.

## License

DJI Clip Organizer is released under the MIT License. See `LICENSE`. Copyright 2026 Erik Sutton.
