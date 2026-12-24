# Plasma desktop layer

Status: PARTIAL. Written, checked as text, not booted.

## What is themed

| Item | Source in repository | Installed to |
| --- | --- | --- |
| Look-and-Feel package | `desktop/airootfs/usr/share/plasma/look-and-feel/org.nightmare.desktop` | same path |
| Panel layout (kickoff, pager, task manager, tray, clock) | `contents/layouts/org.kde.plasma.desktop-layout.js` | same |
| Color scheme | `branding/src/plasma.py` | `/usr/share/color-schemes/Nightmare.colors` |
| Konsole profile and scheme | `branding/src/plasma.py` | `/usr/share/konsole/` |
| Wallpaper | `branding/src/plasma.py` | `/usr/share/wallpapers/Nightmare` |
| Login screen | `desktop/airootfs/usr/share/sddm/themes/nightmare` | same |
| SDDM selection, no autologin | `desktop/airootfs/etc/sddm.conf.d/10-nightmare.conf` | same |
| New-user defaults | `desktop/airootfs/etc/skel/.config/` | same |
| Owner Console launcher | `desktop/airootfs/usr/share/applications/nightmare-owner.desktop` | same |

Defaults go in `/etc/skel` because files under `/etc/xdg` may be owned by packages.

## Dev edition login notice

In the dev edition only, the assembler writes `theme.conf.user` with a notice about the public first-access credentials. It states that they are public, must be changed before receiving administrative privileges, and must never be used for remote access. Production images do not get this file. A test checks both cases.

## Owner Console

The panel has a launcher that opens Konsole with the Nightmare profile and runs `nightmare-owner status`, then leaves a shell open. MFA and confirmations are enforced by the `nightmare-owner` tool, not by the launcher.

## Known limits

- Package names in `packages/tiers/desktop-plasma.txt` come from memory. Run `scripts/verify-packages.sh` in the Arch build container first.
- QML, layout script and KPackage files were never loaded by Plasma.
- ISO size with this tier is not measured.
- Wayland session and SDDM startup are untested. If SDDM fails, the image still boots to a console, and `systemctl disable sddm` restores the text target.
- Resource use (RAM at idle) is not measured.
