# Torrent to GDrive (T2G) — source and build project

T2G is a Windows desktop application that uses Rclone and libtorrent to manage torrent downloads to a local folder or a configured Google Drive remote.

## Current project status

This is the v1.0.0 source/build candidate. The application has been packaged and tested on the author's Windows 8.1 64-bit machine. Compatibility on other Windows versions and clean machines should be tested independently.

**Public binary redistribution is not cleared yet.** The third-party licence and notice review is still pending. See `THIRD_PARTY_NOTICES_PENDING.txt`. Do not treat this repository as a completed third-party notices bundle.

The project's own source-code licence has not yet been selected. Until a `LICENSE` file is added, no additional permission to reuse, modify, or redistribute this project's original code is granted by this repository.

## Project structure

- `src/main.py` — T2G application.
- `src/updater.py` — notification-only GitHub Releases checker.
- `assets/` — application icon and audio assets.
- `build/` — pinned Python requirements and PyInstaller build script.
- `installer/` — Inno Setup installer definition and build helper.
- `third_party/rclone/README.txt` — notes about the upstream Rclone build dependency.

## Build

The known-good build environment is 64-bit Python 3.8 on Windows.

1. Install 64-bit Python 3.8.
2. Run `build\\build_onedir.bat`.
3. The script installs the pinned requirements, downloads the official Rclone v1.63.1 Windows AMD64 archive if `third_party\\rclone\\rclone.exe` is absent, then creates a PyInstaller one-folder build under `dist\\TorrentToGDrive`.
4. Install Inno Setup on the build machine.
5. Run `installer\\build_installer.bat` to create the installer under `release\\`.

Keep the entire `dist\\TorrentToGDrive` directory when testing or distributing a build; the executable depends on its `_internal` directory.

## Rclone and user configuration

The build script downloads Rclone v1.63.1 from the official upstream distribution URL and bundles the executable into the application build. Each end user must configure their own Rclone remote named `gdrive`.

T2G reads the user's Rclone configuration from `%APPDATA%\\rclone\\rclone.conf`. That file, OAuth tokens, client secrets, and credentials are user-owned and must never be committed to this repository or included in a public package.

Rclone mount requires WinFsp. The Inno Setup installer checks for WinFsp and, with the user's consent, downloads and installs the pinned WinFsp 2.2 MSI from its official release URL. Verify WinFsp's platform compatibility and licensing terms for the intended target systems before publishing a binary.

## Updates

The application checks the repository's GitHub Releases endpoint and can notify the user when a newer non-draft, non-prerelease version is available. It does not silently download or install updates. Update `APP_VERSION` in `src/updater.py` before building a later release.

## Before publishing

- Complete the actual third-party licence and redistribution review; see `THIRD_PARTY_NOTICES_PENDING.txt`.
- Add the project's chosen source-code `LICENSE`.
- Ensure the final binary distribution includes all required licence texts, notices, and any required corresponding-source or relinking materials.
- Test installation, upgrade, uninstall, torrent persistence, seeding, local-folder downloads, Google Drive downloads, Rclone recovery, tray behaviour, sounds, and update notification on supported Windows versions.
- Do not upload `dist/`, `build/work/`, `release/`, Rclone executables, credentials, or personal configuration files to the source repository.
