$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$proj = Resolve-Path (Join-Path $root "..")
Set-Location $proj

if (!(Test-Path ".venv")) {
  py -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install -U pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Generate app icon if it doesn't exist
if (!(Test-Path "app.ico")) {
  Write-Host "Generating app icon..."
  & .\.venv\Scripts\python.exe scripts\create_icon.py
}

$exeName = "HEIC to JPEG Converter"

# Build executable with PyInstaller (include icon and assets)
& .\.venv\Scripts\python.exe -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "$exeName" `
  --icon "app.ico" `
  --add-data "checkmark.svg;." `
  main.py

Write-Host "Built: dist\$exeName\$exeName.exe"

# Build installer with Inno Setup (if available)
$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
  Write-Host "Building installer with Inno Setup..."
  & $iscc "installer\installer.iss"
  Write-Host "Installer created: installer_out\HEIC-to-JPEG-Setup.exe"
} else {
  Write-Host "Inno Setup not found at: $iscc"
  Write-Host "To build the installer, install Inno Setup 6 from: https://jrsoftware.org/isinfo.php"
  Write-Host "Then run: & '$iscc' 'installer\installer.iss'"
}
