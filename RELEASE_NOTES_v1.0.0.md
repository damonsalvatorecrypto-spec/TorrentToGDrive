# Torrent to GDrive v1.0.0

First public release of Torrent to GDrive (T2G).

## Highlights

- Add torrents through magnet links or `.torrent` files.
- Choose a local folder or Google Drive-mounted destination for downloads.
- Integrate with Rclone and show its connection state.
- Attempt to recover the Rclone mount after an unexpected disconnect.
- Preserve torrent registry and application settings between launches.
- Support seeding, system-tray operation, configurable themes and optional JARVIS sound notifications.
- Check for newer GitHub Releases and notify the user; updates are not silently installed.

## Windows installer

**Asset:** `TorrentToGDrive_Setup_v1.0.0.exe`

The installer is approximately 42.4 MiB. It is intended for 64-bit Windows and was tested on Windows 8.1 64-bit.

## Prerequisites and setup

- Install/configure Rclone with a remote named `gdrive` to use Google Drive.
- WinFsp is required for Rclone mount functionality. The installer checks for it and offers installation when missing.
- The user's Rclone configuration is not included. Never share `%APPDATA%\rclone\rclone.conf`; it contains authorization details.

## Notes

- No code-signing certificate is configured, so Windows may show an unfamiliar-app warning.
- Windows versions other than the tested Windows 8.1 environment have not been independently verified.
- Review the repository README for installation, configuration and troubleshooting details.
