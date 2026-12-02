# Cyrrus Windows Desktop App & Installer

This directory contains the PyInstaller spec and Inno Setup script for the
windowed `Cyrrus.exe` desktop app shell and its per-user Windows installer
(`Cyrrus-Setup-<version>-x64.exe`).

## Prerequisites

- **Python 3.13** (with `pyinstaller` installed in a virtual environment)
- **Inno Setup 6** (`iscc.exe`):
  - `winget install --id JRSoftware.InnoSetup`
  - or `choco install innosetup -y`

## Building Locally

Run from the `cyrrus/` directory:

```powershell
# 1. Build the windowed onedir bundle (dist-app/Cyrrus/Cyrrus.exe)
$env:CYRRUS_VERSION = "0.3.0"
python -m PyInstaller packaging/windows/cyrrus_app.spec --noconfirm `
  --distpath dist-app --workpath build-app

# 2. Smoke-test Cyrrus.exe
.\dist-app\Cyrrus\Cyrrus.exe --smoke

# 3. Build the Inno Setup installer (release-assets/Cyrrus-Setup-0.3.0-x64.exe)
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  /DAppVersion=0.3.0 `
  /DSourceDir="$PWD\dist-app\Cyrrus" `
  /DOutputDir="$PWD\release-assets" `
  packaging/windows/cyrrus.iss
```

## Verifying Silent Install & Uninstall

```powershell
$installDir = "$env:TEMP\cyrrus-smoke-install"
.\release-assets\Cyrrus-Setup-0.3.0-x64.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART "/DIR=$installDir"
& "$installDir\Cyrrus.exe" --smoke
& "$installDir\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

## Regenerating the Icon

`cyrrus.ico` (16x16, 32x32, 48x48, 256x256) is generated from the
`cyrrus/web/assets/favicon.svg` design using Pillow (build-only dependency):

```powershell
python packaging/windows/make_icon.py
```

## Code Signing (Future Placeholder)

Code signing is not yet enabled (no signing certificate or SignPath token is
configured). When ready, add a guarded signing step in
`.github/workflows/binaries.yml` (`build-windows-installer`) before checksum
generation:

- **Option A — `signtool.exe` with a GitHub secret certificate:**

  ```yaml
  - name: Sign Cyrrus.exe and installer
    if: ${{ secrets.WINDOWS_SIGNING_CERT_B64 != '' }}
    shell: pwsh
    env:
      CERT_B64: ${{ secrets.WINDOWS_SIGNING_CERT_B64 }}
      CERT_PASSWORD: ${{ secrets.WINDOWS_SIGNING_CERT_PASSWORD }}
    run: |
      $pfx = "$env:RUNNER_TEMP\codesign.pfx"
      [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:CERT_B64))
      signtool sign /f $pfx /p $env:CERT_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 dist-app\Cyrrus\Cyrrus.exe
      # Rebuild installer with signed Cyrrus.exe, then sign the installer executable too:
      signtool sign /f $pfx /p $env:CERT_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 "release-assets\Cyrrus-Setup-$($env:CYRRUS_VERSION.TrimStart('v'))-x64.exe"
      Remove-Item -Force $pfx
  ```

- **Option B — SignPath (OSS):** submit `Cyrrus.exe` and the compiled
  `Cyrrus-Setup-<version>-x64.exe` via `signpath/github-action-submit-signing-request`
  guarded by `if: ${{ secrets.SIGNPATH_API_TOKEN != '' }}`.
