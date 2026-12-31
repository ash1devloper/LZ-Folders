# Jarvis Phone-Folders — Complete A-Z Plan

Goal: Windows desktop pe bilkul phone jaisa folder system.
Tile = gol glass tile, andar 2x2 app-icon preview, click = popup khulta hai,
andar apps grid, drag-drop se app andar/bahar, naam change, sab kuch save.

## A. Final Layout (HUD ke hisaab se)
- Tiles: left side vertical column (phone home-screen jaisi ek column), x=14.
- Center me Telemetry HUD pura dikhega, tiles sirf left edge lenge.
- Har tile: 88x72 glass rounded tile + neeche folder naam.
- Last me "+ Folder" tile — naya folder banane ke liye.

## B. Tech Stack
- Python 3.13 + PyQt6 (installed hai) — transparent frameless windows, animations.
- PyInstaller — single .exe, bina Python ke chalege.
- Sounds: Python se generated .wav (click/pop/launch/delete), winsound se play.
- Data: %LOCALAPPDATA%\JarvisFolders\config.json — sab folders/apps save.

## C. Tile (band folder)
1. 2x2 mini icons preview (shortcut/exe se asli icon nikalta hai).
2. Glass panel + folder accent color ki soft glow border.
3. Hover: tile bada + glow tez. Press: dab ke bounce back (spring).
4. Startup pe tiles ek-ek karke cascade animation se aate hai.
5. Right-click menu: Open / Rename / Add App / Accent color / Delete Folder.
6. Explorer se app file (.lnk/.exe) drag karke tile pe drop = app folder me add + bounce + success sound.

## D. Folder Popup (khula folder)
1. Tile ke right side glass panel popup, scale + fade animation se khulta hai.
2. Upar folder naam (click karke rename), apps count, close (X) button.
3. Andar 4-column grid: har app icon + naam, hover pe uth ke glow.
4. App click = app launch + launch sound + popup band.
5. Esc / bahar click / X = popup band (reverse animation).
6. Drag: popup ke andar app ko ghaseet ke order change; popup se dusre tile pe drop = app us folder me move. Explorer se file drop bhi chalega.

## E. Edit Mode (phone wala jiggle)
- Tile ko long-press (600ms) ya right-click -> Edit dabane se saare tiles jiggle karte hai.
- Popup me edit mode me: har app pe laal minus badge (click = app folder se hatao),
  aur "+ Add App" tile (file picker khulta hai), "Done" button edit band karta hai.

## F. Default Folders (tere desktop se auto)
Pehli baar app tere desktop ke shortcuts scan karke khud folder banayega:
- AI & Coding: Claude, ChatGPT, Gemini, OpenCode, Antigravity, VS Code, Notion...
- Daily Use: Brave, YouTube, Spotify, WhatsApp, Discord, File Explorer, Settings...
- Games: Steam, Hollow Knight, Blasphemous, Roblox...
- Tools: LocalSend, WizTree aur bache hue apps...

## G. SFX (halki, professional)
- Hover/click pop, folder khulta (pop), band (swoosh down), app launch (whoosh),
  add app (ding), delete (soft thud). Tray menu se mute on/off, preference save.

## H. FX / Polish
- Spring bounce press, staggered startup cascade, popup scale+fade,
  hover glow, press ripple, jiggle edit mode, accent colors per folder
  (cyan/blue/violet/amber/green), keyboard Esc band.

## I. Tray
- System tray icon: Tiles dikhao/chhupao, Naya Folder, Sound on/off, Exit.

## J. HUD ke saath rule
- Tiles windows "desktop pe sabse neeche" layer pe rahenge — app kholo to
  tiles uske peeche chale jayenge, desktop dikhega to tiles dikhenge.
- Best look ke liye native desktop icons hide karna padega
  (Desktop right-click > View > Show desktop icons OFF) — app usko khud nahi badlega.

## K. Testing
1. App chala ke screenshot verify (tile preview, popup, animation).
2. Click, drag-drop, rename, add, delete, restart pe data save — manual test list.
3. PyInstaller .exe bana ke test.

## L. Phase 2 (baad me, agar chahiye to)
- Neeche dock row mode, touch/long-press rename, folder icon custom image,
  backup/export config, auto-start with Windows toggle in tray.
