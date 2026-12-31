# Torrent to GDrive (T2G)

A Windows desktop torrent downloader that can save downloads to a local folder or to Google Drive through Rclone.

## Version

**v1.0.0** — first public release preparation.

The Windows installer is named `TorrentToGDrive_Setup_v1.0.0.exe`. It will be attached to the GitHub Release once the release is published.

## Features

- Add torrents using magnet links or `.torrent` files.
- Download to a local folder or the configured Google Drive mount.
- Uses Rclone to mount Google Drive as drive `R:\`.
- Shows Rclone connection status and attempts to recover the mount if it disconnects.
- Keeps torrent registry and application settings in the current Windows user's AppData folder.
- Supports seeding, tray operation, configurable themes and optional JARVIS sound notifications.
- Includes a notification-only update check; updates are not silently downloaded or installed.

## System requirements

- 64-bit Windows. The v1.0.0 installer was tested on Windows 8.1 64-bit.
- WinFsp for Rclone's mounted-drive functionality. The installer checks for WinFsp and offers to install it if it is missing.
- A Google Drive remote configured in Rclone and named **`gdrive`** if you want to use Google Drive downloads.
- Internet access for torrent activity and Google Drive synchronization.

Windows versions other than the tested Windows 8.1 environment have not been independently verified for this release.

## Installation

1. Download `TorrentToGDrive_Setup_v1.0.0.exe` from the **Assets** section of the v1.0.0 GitHub Release.
2. Run the installer and follow the prompts. Administrator permission is required for installation and prerequisite setup.
3. Launch **Torrent to GDrive** from the Start Menu or desktop shortcut.
4. To use Google Drive, configure Rclone with a remote named `gdrive`. T2G does not include or supply Google account credentials.

## Configure Rclone

T2G expects the Rclone configuration file at:

```text
%APPDATA%\rclone\rclone.conf
```

The configured remote must be named `gdrive`. The application uses the `R:\` mount and stores its Rclone cache under:

```text
%APPDATA%\TorrentToGDrive\rclone-cache
```

**Important:** Your personal `rclone.conf` contains account authorization details. Never upload or share it. It is not included in this repository or installer.

## Download destinations

The app can save torrent data to a selected local folder or to the Google Drive mount. Google Drive downloads first use the Rclone-mounted drive; Rclone then synchronizes data to Google Drive according to its configuration and cache behaviour.

## Data and uninstall

T2G stores its torrent registry, settings and log under:

```text
%APPDATA%\TorrentToGDrive
```

Uninstalling the application does not intentionally remove this user data or the user's Rclone configuration.

## Troubleshooting

- **Rclone is disconnected:** Check that WinFsp is installed, the `gdrive` remote is configured, and drive `R:\` is available.
- **Google Drive remote is missing:** Run the Rclone configuration wizard and create a remote named `gdrive`.
- **Downloads are not appearing in Google Drive immediately:** Check Rclone's mount and synchronization state; cloud synchronization can take time.
- **Windows displays an unfamiliar-app warning:** The v1.0.0 installer is not code-signed.

## Build information

The distribution build uses Python 3.8 (64-bit), PySide2, libtorrent and PyInstaller. Build dependency versions are pinned in the distribution build requirements. The installer is produced with Inno Setup.

The source/build project and required third-party notices are still being prepared for publication. This repository page documents the v1.0.0 application; do not treat it as a complete source-build guide until the remaining source and notice files are published.

## Privacy and security

- No Rclone configuration, Google credentials, access tokens, torrent registry or personal download data is included in this repository.
- Configure only Google Drive accounts and torrent content you are authorized to use.
- The application does not silently install application updates. Update notifications direct the user to the GitHub release page.
