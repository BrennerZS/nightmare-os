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

## Visual layer (0.6.0)

The tier also carries Spectacle, Ark and System Monitor. Kate, Gwenview, Okular, KDE Plasma addons, Kvantum and vulkan-swrast were removed on 2026-12-26 so that the ISO stays below 2 GiB and can be published as a single release file (the owner's request); they are ordinary Arch packages and can be installed on demand. The desktop follows the **Command Seal** design: an institutional, government-grade look. The wallpaper is a graphite gradient with a faint engineering grid, a concentric seal with radial ticks and a five-point star, and a thin dark-red service band, in three resolutions (1920x1080, 2560x1440, 3840x2160). The login screen is a strict access card ("IDENTIFICAÇÃO DE OPERADOR") over a blurred version of the seal, with a red rule and no playful colors. The panel is fixed (not floating) and KWin keeps blur and contrast while playful effects (magic lamp, sliding popups, squash) are disabled. UI accents are red, gray and white only: the palette's orange hues are reserved for terminal colors and the dev-edition notice, not for interface chrome. All of it uses palette hues only. Generated art is simple and flat, not photographic. Not yet seen on a real screen: only the 1920x1080 wallpaper was inspected as an image.

## Dev edition login notice

In the dev edition only, the assembler writes `theme.conf.user` with a notice about the public first-access credentials. It states that they are public, a change is recommended but not mandatory (owner decision, 2026-12-25). Production images do not get this file. A test checks both cases.

## Owner Console

The panel has a launcher that opens Konsole with the Nightmare profile and runs `nightmare-owner status`, then leaves a shell open. MFA and confirmations are enforced by the `nightmare-owner` tool, not by the launcher.

## Known limits

- Package names in `packages/tiers/desktop-plasma.txt` come from memory. Run `scripts/verify-packages.sh` in the Arch build container first.
- QML, layout script and KPackage files were never loaded by Plasma.
- ISO size with this tier is not measured.
- Wayland session and SDDM startup are untested. If SDDM fails, the image still boots to a console, and `systemctl disable sddm` restores the text target.
- Resource use (RAM at idle) is not measured.

## Boot test findings (2026-12-25)

- Run on the CI QEMU boot test: kernel, archiso and systemd reach the login prompt. SDDM started but its
  X11 greeter exited with status 127 (`sddm-helper exited with 127`), which leaves a black screen.
- Attempted fix: Xorg, Mesa, Qt 6 runtime and VM guest packages are now explicit in the `desktop-plasma`
  tier, and SDDM runs its greeter on KWin (Wayland). **Not yet confirmed by a boot test** at the time of
  writing; the boot-test workflow prints the greeter's missing shared libraries to help find the cause.
- Recovery: boot menu entry "Graficos seguros" (nomodeset) and the text console entry still work as fallbacks.
- Root cause found by the second boot test: `/usr/bin/sddm-greeter` needs `libQt5Quick.so.5`, which is not
  installed (the desktop is Qt 6), so the greeter never started. Fix: image-finalize points
  `/usr/bin/sddm-greeter` at `sddm-greeter-qt6`. Not yet confirmed by a boot test.
- Third boot test: the Qt 6 greeter started on KWin, but the theme fell back to SDDM's embedded one:
  `Main.qml:72: Cannot assign to non-existent property "currentIndex"`. Cause: `import SddmComponents`
  shadowed the QtQuick.Controls ComboBox. The import was unused and is removed (regression test added).
  The rebuilt image has not been boot-tested yet.
