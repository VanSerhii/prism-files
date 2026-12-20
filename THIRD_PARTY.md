# Third-party components and notices

Prism Files is licensed under the GNU GPL version 3 or later (see `LICENSE` and `NOTICE`).
This file lists what the program uses but does not include in its source.

## Libraries installed by `install.sh`

| Component | License | How it is used |
|---|---|---|
| PySide6 / Qt 6 (Qt for Python) | LGPL-3.0 | Installed from PyPI into a separate virtual environment; not modified, not bundled in this repository. |

## Programs started as separate processes

These are not part of Prism Files. They are installed from the user's distribution (or, for rclone, optionally downloaded by the user from rclone.org) and are only executed as external commands.

| Program | License | Purpose |
|---|---|---|
| rclone | MIT | Cloud and server connections (Google Drive, Yandex Disk, OneDrive, Dropbox, MEGA, FTP, SFTP, SMB, WebDAV) |
| udisks2 / udisksctl | GPL-2.0-or-later | Mounting and unmounting drives |
| GIO / GVFS | LGPL-2.0-or-later | Local network shares, trash, file types |
| avahi-utils | LGPL-2.1-or-later | Local network discovery |
| smbclient (Samba) | GPL-3.0-or-later | Listing Windows shares |
| ntfs-3g | GPL-2.0-or-later | NTFS partitions |
| apfs-dkms (linux-apfs-rw) | GPL-2.0 | APFS partitions (optional) |
| poppler-utils | GPL-2.0 / GPL-3.0 | PDF thumbnails |
| ffmpegthumbnailer / ffmpeg | GPL-2.0-or-later / LGPL | Video thumbnails |
| libsecret-tools (secret-tool) | LGPL-2.1-or-later | Saving network passwords in the system keyring |
| lsblk (util-linux) | GPL-2.0-or-later | Drive information |

## Color palettes

Some color themes reproduce published color values of these palettes. Their authors and licenses:

| Palette | Author | License |
|---|---|---|
| Catppuccin (Latte, Mocha) | Catppuccin Org | MIT |
| Rosé Pine (Dawn) | Rosé Pine | MIT |
| Nord | Arctic Ice Studio / Sven Greb | MIT |
| Dracula | Dracula Theme | MIT |
| Tokyo Night | enkia | MIT |
| Gruvbox | Pavel Pertsev (morhetz) | MIT/X11 |

The "Yaru" and "Mint-Y" themes only imitate the colors of the Ubuntu and Linux Mint desktop themes so the program looks native there; no files from those projects are included.

## Icons and artwork

All icons in this program — the app logo, line icons, drive icons, service badges and help infographics — were drawn for Prism Files as SVG code. They do not contain logos of other companies: cloud services are shown as a colored circle with a letter.

## Trademarks

Ubuntu is a trademark of Canonical Ltd. Linux Mint is a trademark of the Linux Mint project. Google Drive is a trademark of Google LLC. Yandex Disk is a trademark of Yandex LLC. OneDrive and Windows are trademarks of Microsoft Corporation. Dropbox is a trademark of Dropbox, Inc. MEGA is a trademark of Mega Limited. macOS and APFS are trademarks of Apple Inc. Nextcloud is a trademark of Nextcloud GmbH. Total Commander is a trademark of Ghisler Software GmbH. These names are used only to describe compatibility; Prism Files is not affiliated with or endorsed by these companies.
