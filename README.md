# HEIC to JPEG Converter

GUI app for Windows and Linux. Drag folders or HEIC files into the window. It converts to JPEG without modifying originals.

## Download & Install (Windows)

**[Download the latest installer here](https://github.com/KelpME/HEIC2JPG/releases/latest/download/HEIC-to-JPEG-Setup.exe)**

> If the link above doesn't work, go to the [Releases page](https://github.com/KelpME/HEIC2JPG/releases) and download `HEIC-to-JPEG-Setup.exe`.

Just download `HEIC-to-JPEG-Setup.exe`, double-click it, and follow the prompts. The installer will:
- Install the application (no admin rights needed)
- Create a desktop shortcut
- Add to Start Menu
- Optionally launch the app when done

## Behavior
- Accepts a folder drop, file drop, or multiple items.
- Recursively finds .heic and .heif.
- Outputs JPEGs into one folder: `JPEG FILES` under a computed base root for that drop action.
- Mirrors the original subfolder structure under `JPEG FILES`.
- Does not overwrite. Adds `_converted`, `_converted_2`, etc.
- Skips anything already inside `JPEG FILES`.

## Run (dev)
### Windows
1) Install Python 3.11+.
2) In PowerShell:

py -m venv .venv
..venv\Scripts\activate
py -m pip install -U pip
py -m pip install -r requirements.txt
py main.py


### Linux (Arch)
Use a venv:

python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r requirements.txt
python main.py


## Build Windows EXE + Installer

### Prerequisites
1. Python 3.11+
2. [Inno Setup 6](https://jrsoftware.org/isinfo.php) (for creating the installer)

### Build Steps
Run in PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

This script will:
1. Create a virtual environment and install dependencies
2. Generate an app icon (`app.ico`)
3. Build the standalone EXE with PyInstaller
4. Compile the installer with Inno Setup (if installed)

### Output
- **Standalone EXE**: `dist\HEIC to JPEG Converter\HEIC to JPEG Converter.exe`
- **Installer**: `installer_out\HEIC-to-JPEG-Setup.exe`

### Installer Features
- Installs to user's local AppData (no admin required)
- Creates desktop shortcut (optional)
- Creates Start Menu shortcuts
- Includes uninstaller
- Option to launch app after installation

---

## For Developers: Creating a New Release

### Automated Builds (GitHub Actions)
Every push to `main` automatically builds the `.exe` and uploads it as an artifact (available in the Actions tab for 90 days).

### Publishing a New Release
To create a public release that updates the download link:

```bash
# Make your changes and commit
git add -A
git commit -m "Your change description"
git push

# Create and push a version tag
git tag v1.0.1
git push --tags
```

This triggers GitHub Actions to:
1. Build the Windows installer with your changes
2. Create a new release (e.g., v1.0.1)
3. Upload `HEIC-to-JPEG-Setup.exe` to the release
4. Update the "latest" release link automatically

**Version naming**: Use semantic versioning (v1.0.0, v1.0.1, v1.1.0, v2.0.0, etc.) 
