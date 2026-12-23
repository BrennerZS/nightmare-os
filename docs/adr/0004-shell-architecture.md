# ADR 0004: Nightmare Shell architecture

Status: proposed. Date: 2026-12-23.

## Context

The brief asks for an original desktop (panel, launcher, windows, workspaces, wallpapers, notifications) with the interaction depth of a mature desktop environment, without copying KDE Plasma, GNOME or Windows, and without writing a compositor from scratch. The project is Arch-based and the ISO has a 5 GB hard limit.

## Options

1. Wayland compositor from an existing project (labwc or sway class) plus our own panel, launcher and settings written as a shell layer. Real native applications run. Costs: a layer-shell toolkit and packaging work.
2. Kiosk compositor (cage class) running one browser window that draws the whole shell in HTML. Fast to build and already prototyped in `shell/web/desktop.html`. Costs: native applications cannot be placed in the web windows, and a browser runtime in RAM (an unmeasured cost, expected to be hundreds of MB).
3. Qt or GTK shell from scratch. Most control, slowest to reach a usable result.

## Decision

Keep the web preview as the design and interaction prototype. For the real system, choose option 1 as the target: an existing Wayland compositor for window management and native applications, with the Nightmare Shell panel, launcher, notification centre and settings as separate small processes. The tested logic in `shell/src/nightmare_shell` (snap geometry, workspaces, motion rules) stays the single specification; the web preview mirrors it and tests compare both. Option 2 is the fallback if option 1 cannot be made to work in time.

## Consequences

Nothing in this ADR is built yet except the preview and the logic package. No compositor has been chosen after measurement; the choice must be confirmed by booting candidates and recording RAM at idle. The preview is not shipped in the ISO.
