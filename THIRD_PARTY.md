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
| polkit (pkexec) | LGPL-2.0-or-later | Administrator password prompt for disk operations |
| util-linux (sfdisk, wipefs, losetup, findmnt) | GPL-2.0-or-later | Partitioning and preparing USB sticks |
| exfatprogs | GPL-2.0-or-later | exFAT partition of a multiboot stick |
| dosfstools | GPL-3.0-or-later | FAT partitions of USB sticks |
| e2fsprogs (mkfs.ext4) | GPL-2.0 | Change storage file for Ubuntu and Linux Mint on a multiboot stick |
| GRUB tools of the system (grub-install, grub-mkimage, grub-mkfont) | GPL-3.0-or-later | BIOS boot menu and boot menu fonts of a multiboot stick |
| wimlib (wimtools) | GPL-3.0-or-later (LGPL-3.0-or-later library) | Adding the Prism Files starter to a copy of boot.wim on the user's stick |
| memtest86+ | GPL-2.0 | Memory test item of a multiboot stick (copied unchanged from the system package) |
| QEMU (qemu-system-x86, qemu-img) and OVMF | GPL-2.0 / BSD-2-Clause-Patent | Test run of an image or a stick in a virtual machine |
| 7-Zip (7z / 7zz), bsdtar (libarchive) | LGPL-2.1-or-later (with unRAR restriction) / BSD-2-Clause | Opening archives as folders |
| dmg2img | GPL-2.0 | Writing macOS .dmg images |
| gocryptfs | MIT | Encrypted folders (vaults) |
| ImageMagick | ImageMagick License | Batch photo processing |
| Ghostscript (gs), img2pdf, poppler (pdfunite, pdfinfo) | AGPL-3.0 / LGPL-3.0 / GPL-2.0 | PDF actions in the context menu |
| LibreOffice (soffice) | MPL-2.0 | Office document preview and conversion (optional) |
| KDE Connect (kdeconnect-cli) | GPL-2.0-or-later | Sending files to a phone |
| BlueZ (bluetoothctl) | GPL-2.0-or-later | Sending files over Bluetooth |
| xdg-utils | MIT | Opening files and setting default applications |
| curl / wget | curl License / GPL-3.0-or-later | Downloading updates and the GRUB 2.06 packages |
| libfuse2 (optional) | LGPL-2.1 | Starting AppImage files |

## Bundled binary files

| File | Project | License | Source |
|---|---|---|---|
| `prismfiles/data/winpe/wimboot` (v2.9.0, SHA-256 `5f067ccdc4d084d5bf77b6c853bd0f8402dfc2b4cd1b103d358993ae97fae8e3`) | wimboot by the iPXE project (Michael Brown) | GPL-2.0-or-later | https://github.com/ipxe/wimboot/releases/tag/v2.9.0 |

wimboot is copied unchanged onto a multiboot USB stick and used only to start the Windows setup from an ISO image. Its complete corresponding source code is published with every Prism Files release, next to the packages (`wimboot-2.9.0-source.tar.gz`, the upstream v2.9.0 tag), and is also available at the link above.

GRUB 2.06 (GNU GRUB, GPL-3.0-or-later) is not included in Prism Files. When a multiboot stick is prepared, the program downloads the official Ubuntu 22.04 packages `grub-efi-amd64-bin_2.06-2ubuntu14.8_amd64.deb` and `grub-common_2.06-2ubuntu7.2_amd64.deb` from archive.ubuntu.com, checks their SHA-256 sums, and builds the stick's UEFI boot menu loader from them. Source code: https://launchpad.net/ubuntu/+source/grub2-unsigned and https://www.gnu.org/software/grub/

Memtest86+ (GPL-2.0) is not included in Prism Files. If the system package `memtest86+` is installed, its files (`/boot/memtest86+x64.efi`, `/boot/memtest86+x64.bin`) are copied unchanged onto a multiboot stick for the “Memory test” menu item. Source code: https://www.memtest.org/ and https://launchpad.net/ubuntu/+source/memtest86+

`prismfiles/data/winpe/prismmount64.exe` and `prismmount32.exe` are part of Prism Files: they are built from `tools/winpe/prismmount.c` with `tools/winpe/build.sh`.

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

Ubuntu is a trademark of Canonical Ltd. Linux Mint is a trademark of the Linux Mint project. Google Drive is a trademark of Google LLC. Yandex Disk is a trademark of Yandex LLC. OneDrive and Windows are trademarks of Microsoft Corporation. Dropbox is a trademark of Dropbox, Inc. MEGA is a trademark of Mega Limited. macOS and APFS are trademarks of Apple Inc. Nextcloud is a trademark of Nextcloud GmbH. Total Commander is a trademark of Ghisler Software GmbH. Telegram is a trademark of Telegram FZ-LLC. The Bluetooth word mark is owned by Bluetooth SIG, Inc. Wi-Fi is a trademark of Wi-Fi Alliance. Android is a trademark of Google LLC. Word, Excel, Visual Studio Code and Windows PE are trademarks of Microsoft Corporation. Synology is a trademark of Synology Inc. QNAP is a trademark of QNAP Systems, Inc. GNOME is a trademark of the GNOME Foundation. KDE is a trademark of KDE e.V. Qt is a trademark of The Qt Company Ltd. LibreOffice is a trademark of The Document Foundation. Lenovo and IdeaPad are trademarks of Lenovo. These names are used only to describe compatibility; Prism Files is not affiliated with or endorsed by these companies.


## Images of third parties on a multiboot stick

Prism Files does not include, download or distribute operating system images or WinPE builds (for example Windows ISO images or “WinPE Sergei Strelec”). It only copies the image files that the user already has onto the user's own USB stick. To start Windows setup or a WinPE build from the stick, the program adds its own starter (`prismmb.cmd`, `prismmount*.exe`, both part of Prism Files) to a *copy* of the boot.wim file on that stick; the original ISO files are never changed. Using these images, including their licences (for example the Windows licence), is the user's responsibility.
