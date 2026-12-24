# ADR 0005: Plasma desktop with a Nightmare theming layer

Status: accepted by the project owner's instruction (2026-12-23); technical validation pending. Supersedes the desktop choice in ADR 0004 (option 1). The earlier wording that excluded KDE Plasma as the default visual solution is overridden by the owner.

## Context

The owner asked for a serious desktop environment similar to KDE Plasma but modified, delivered inside the repository so the owner can compile the ISO. Plasma is free software (mostly GPL and LGPL). A source fork would mean vendoring several gigabytes of source, building Qt and KDE Frameworks in the image pipeline, and maintaining the fork. None of that can be built or tested in the authoring environment, and the 5 GB ISO limit makes a custom build of the whole stack risky.

## Decision

Use Plasma from the Arch repositories (tier `desktop-plasma`) and modify it through supported extension points only:

- a Look-and-Feel package `org.nightmare.desktop` with a default panel layout script,
- a KDE color scheme and a Konsole profile generated from the design tokens,
- a wallpaper package,
- an SDDM login theme,
- per-user defaults in `/etc/skel/.config`,
- a desktop entry that opens the Owner Console in a Nightmare-themed terminal.

No Plasma source is copied or patched. Package-owned files are never overwritten from `airootfs`, consistent with ADR 0001.

## Consequences

- License obligations: the packages keep their own licenses. Our theme files are GPL-3.0-or-later (proposal L-1, still to confirm).
- Size: the tier adds an unmeasured amount. Expect more than one gigabyte compressed. The 5 GB gate in the build still fails the build when exceeded.
- Not verified here: package names, the `defaults` syntax of the Look-and-Feel package, the layout script API usage, the SDDM `Main.qml`, KPackage metadata. No Qt or Plasma exists in the authoring environment. The first real build and boot must check each item.
- The web preview in `shell/web/desktop.html` remains a design prototype and is not shipped.
- The Owner Console in the desktop is the terminal tool `nightmare-owner`. The graphical Owner Console exists only as the HTML preview.
