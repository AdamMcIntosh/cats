# Desktop Cat Sanctuary (Windows Desktop Pets)

Interactive Windows desktop pet engine featuring 4 distinct animated cats rendered with true per-pixel alpha transparency (`UpdateLayeredWindow`).

## Installing on Any Windows PC (No Python Required)

Inside **`C:\projects\cats\release\`**:

1. **`DesktopCatSanctuary-Setup.exe`** *(Recommended Windows Installer)*
   - Copy this single installer file to any Windows 10/11 PC and double-click it.
   - Installs a standalone self-contained app (no Python or admin rights required), adds **Desktop** and **Start Menu** shortcuts, optionally sets **Launch on Windows Startup**, and registers an uninstaller in **Windows Settings → Installed Apps**.
2. **`DesktopCatSanctuary-Portable.exe`** *(Zero-Install Single File)*
   - A standalone single-file executable you can run directly from any folder or USB drive without installing.

To rebuild the installer and portable executable after making code or sprite changes:

```powershell
python C:\projects\cats\tools\build_release.py
```

---

## Renaming Your Cats

You can rename any of the 4 cats at any time — custom names are saved automatically to `%APPDATA%\DesktopCatSanctuary\settings.json` and persist across restarts:

1. **From the Control Panel**: Click a cat's **name** or the **`✏️`** edit button next to its name in the **Desktop Cat Sanctuary** window.
2. **Right-Click on a Cat**: Right-click directly on any cat roaming your screen and select **`Rename <Cat>...`**.
3. **From the System Tray**: Right-click the cat icon in your Windows System Tray → **`Rename Cats`** → choose the cat to rename.
4. *(Optional)* **Direct JSON Edit**: Edit `%APPDATA%\DesktopCatSanctuary\settings.json` (`"names": { "ginger": "...", "grey": "...", "white": "...", "brown": "..." }`).

---

## Sleep & Turn Rotation Modes

- **1-Cat Random Turn Mode *(Default)***: Unless you manually trigger an **All Cats** wake action (`All Walk`, `All Run`, `All Jump`, `All Stretch`, `All Play`, or `All Chase Mouse`), **only 1 randomly chosen cat is awake at a time** while the others sleep peacefully on the Windows taskbar. Cats cycle through a shuffled random turn queue (`_random_queue`): whenever the active cat goes to sleep, the next cat in the queue automatically wakes up, stretches, and takes over. Manually awakening a particular cat (via its **`☀️ Wake`** button, right-click menu, or tray **`Wake Specific Cat`** submenu) puts the currently awake cat to sleep **without modifying or resetting the random queue**. You can return from All-Cats mode anytime via **`🔄 Resume 1-Cat Turn Mode`**.
- **Timed Nap (`😴 Nap` / `😴 Sleep on Taskbar`)**: Sends the cat(s) to hop onto the Windows taskbar and sleep (at least **5 minutes** for group/solo naps, or passing the turn to the next random sleeping cat in 1-cat rotation).
- **Infinite Sleep (`🌙 ∞ Sleep` / `🌙 Infinite Sleep`)**: Separate toggle button (available per-cat, for all cats, and in right-click/system tray menus) that keeps the cat(s) sleeping indefinitely until toggled off (`☀️ Wake ∞ Sleep`) or given an active wake command.

---

## Running from Source (With Python)

Double-click **`Launch Desktop Cats.bat`** (runs without a console window), or run:

```powershell
python C:\projects\cats\main.py
```

To launch minimized directly to the Windows System Tray:

```powershell
python C:\projects\cats\main.py --minimized
```

## Project Layout

- `release/` — Standalone `DesktopCatSanctuary-Setup.exe` installer & `DesktopCatSanctuary-Portable.exe`
- `main.py` — Application entry point
- `Launch Desktop Cats.bat` — Windowless Python launcher (`pythonw.exe`)
- `src/win32_layered.py` — 64-bit Win32 `UpdateLayeredWindow` engine, DPI awareness, taskbar detector, popup menus & system tray icon
- `src/sprites.py` — Scaled RGBA/premultiplied-BGRA frame bank & floating particle stamps (`♥`, `Zzz`, `!`, `✦`)
- `src/cat_ai.py` — Cat AI state machine, 2D screen roaming, parabolic jump arcs, taskbar sleeping & cursor chasing
- `src/app.py` — Multi-cat coordinator, live cat renaming dialog & dark-mode **Desktop Cat Sanctuary** control panel
- `src/settings.py` — Persistent user preferences (`%APPDATA%\DesktopCatSanctuary\settings.json`)
- `assets/` — Cleaned 1024x1024 RGBA sprite sheets (`ginger.png`, `grey.png`, `white.png`, `brown.png`), `app_icon.ico`, `sprites_meta.json`, and `originals/` source JPG sheets
- `tools/extract_sprites.py` — Sprite sheet grid removal, flood-fill alpha matting & floor-baseline alignment script
- `tools/build_release.py` — Builds standalone PyInstaller executables and compiles the native Windows GUI Setup & Uninstaller
- `tests/test_behaviors.py` — Automated behavior & rendering test suite
