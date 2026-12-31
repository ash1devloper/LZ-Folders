# Changelog

## 2.0.0

- Sound effects completely removed.
- Single theme colour (`#2dd4bf`, sampled from the HUD wallpaper) replaces
  per-folder accent colours. Existing configs are migrated automatically.
- Folders are now freely draggable anywhere on the desktop; drop positions
  persist across restarts. Tray menu gains **Reset Tile Positions**.
- **App Picker**: adding apps now opens a searchable list of every installed
  app on the PC (Start Menu shortcuts, Desktop shortcuts and registry
  Uninstall entries — 173 apps on the dev machine). Multi-select with
  checkboxes; apps already in the folder are shown checked and disabled.
- Tray gains **Start with Windows** (creates/removes the Startup shortcut).
- Popup opens anchored to wherever the tile actually sits, and its height
  auto-fits the number of app rows.
- App version (`__version__`) shown in the tray tooltip.

## 1.0.0

- Initial release: phone-style desktop folder tiles with 2x2 icon previews,
  folder popups, drag-and-drop app management, long-press edit mode with
  jiggle animation, synthesized sound effects, system tray controls.
