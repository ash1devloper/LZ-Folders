# JarvisFolders — Phone-Style Desktop Folders for Windows

Phone-like folder tiles on your Windows desktop: a glass tile shows a 2x2
preview of the apps inside, click it and a folder popup opens with the full
app grid. Drag folders anywhere, drag apps between folders, rename, recolour
theme — everything is saved and restored on restart.

Built to sit next to a live HUD/system-monitor wallpaper: tiles live in a
column (or wherever you drop them) and the centre of the desktop stays clean.

![license](https://img.shields.io/badge/license-MIT-teal)
![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-teal)
![python](https://img.shields.io/badge/python-3.11%2B-teal)

## Features

- **Phone-style folder tiles** — rounded glass tile with 2x2 live icon
  preview, hover glow/lift, press bounce + ripple, staggered cascade on start.
- **Folder popup** — anchored to the tile, scale/fade open animation,
  auto-fit height, editable folder name, app count, close by Esc / outside
  click / ✕. Click an app to launch it.
- **Draggable folders** — grab any tile and drop it in any corner of the
  desktop. Positions persist in the config. Tray → *Reset Tile Positions*
  restores the default column.
- **App Picker** — *Add App* opens a searchable, multi-select list of
  **every installed app on the PC** (Start Menu shortcuts, Desktop shortcuts
  and registry Uninstall entries, deduplicated). Apps already in the folder
  are shown checked and disabled.
- **Drag & drop everywhere** — drop `.lnk`/`.exe` files from Explorer onto a
  tile or into an open folder; drag apps between folders to move them;
  drag inside a folder to reorder.
- **Edit mode** — long-press a tile (or use the menu): tiles jiggle, red
  minus badges remove apps, a `+ Add App` tile opens the picker.
- **Context menus** — Open, Rename, Add App, Edit Mode, Delete Folder.
- **System tray** — Show/Hide Tiles, New Folder, Reset Tile Positions,
  **Start with Windows**, Exit. Double-click tray icon toggles tiles.
- **Survives Win+D** — a desktop watcher restores tiles after
  "Show Desktop" buries them under the shell layer.
- **Silent** — no sounds, no popups, no ads. Single teal theme colour
  (`#2dd4bf`) that blends with HUD-style wallpapers.
- **Portable exe** — `dist\JarvisFolders.exe` (PyInstaller, no Python needed).

## Quick start

1. Run `dist\JarvisFolders.exe` (or `run.bat` from source).
2. First launch scans your Desktop shortcuts and creates folders for you:
   *AI & Coding*, *Games*, *Tools & Files*, *Daily Use*.
3. For the clean look, hide the native desktop icons:
   right-click desktop → **View → Show desktop icons** (off).
   The app never changes this setting itself.

Config lives at `%LOCALAPPDATA%\JarvisFolders\config.json`
(folders, apps, tile positions). Errors, if any, go to `error.log` there.

Auto-start: tray → **Start with Windows** (adds a shortcut to your
Startup folder), or copy a shortcut of the exe into `shell:startup`.

## Run from source

```powershell
pip install -r requirements.txt
python main.py        # or run.bat (pythonw, no console)
```

## Build the exe

```powershell
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name JarvisFolders main.py
```

## How it works

Each folder is a frameless, translucent top-level window pinned to the
desktop layer; clicking opens a popup window anchored to the tile.
Folder/app data is plain JSON in `%LOCALAPPDATA%`. Icons are extracted
through the Windows shell (`QFileIconProvider`). The App Picker enumerates
Start Menu + Desktop shortcuts and the `Uninstall` registry hives
(`DisplayName` / `DisplayIcon` / `InstallLocation`), deduplicated by path
and by name+exe.

## Known limits

- Tiles are normal desktop windows, so a maximized app covers them until
  you return to the desktop (same as desktop icons).
- The folder popup closes on Win+D, like a phone returning home.
- App tiles launch shortcuts/exes; there is no Explorer context menu on them.

## License

MIT — see [LICENSE](LICENSE). Contributions welcome.
