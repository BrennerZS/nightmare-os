// NIGHTMARE OS "glass" layout. Applied by Plasma only when the user has no existing layout (first login).
//
// Two floating, translucent panels (the glass itself comes from the Plasma style NightmareGlass):
//   1) a centered island at the bottom: Nightmare menu + task manager with pinned apps.
//   2) a small island at the bottom right: system tray + clock.
// To put the taskbar at the top, right-click the panel > Enter Edit Mode > Screen Edge, or change
// `location` below to "top" for both panels.
//
// Property names (location, height, floating, alignment, lengthMode, opacity, hiding) were checked against
// plasma-workspace shell/scripting/panel.cpp; lengthMode accepts "fill" | "fit" | "custom", alignment accepts
// "left" | "center" | "right", opacity accepts "adaptive" | "opaque" | "translucent".
// Not loaded in a real Plasma session by this project's tests.

var panelHeight = 2 * Math.floor(gridUnit * 3 / 2);

// --- 1) centered island: launcher + tasks ---------------------------------------------------------
var dock = new Panel();
dock.location = "bottom";
dock.height = panelHeight;
dock.floating = true;
dock.alignment = "center";
dock.lengthMode = "fit";
dock.opacity = "translucent";
dock.hiding = "none";

dock.addWidget("org.nightmare.launcher");

var tasks = dock.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", [
    "applications:org.kde.konsole.desktop",
    "applications:org.kde.dolphin.desktop",
    "applications:nightmare-store.desktop",
    "applications:firefox.desktop",
    "applications:org.kde.falkon.desktop",
    "applications:nightmare-owner.desktop"
].join(","));

// --- 2) bottom-right island: tray + clock ---------------------------------------------------------
var tray = new Panel();
tray.location = "bottom";
tray.height = panelHeight;
tray.floating = true;
tray.alignment = "right";
tray.lengthMode = "fit";
tray.opacity = "translucent";
tray.hiding = "none";

tray.addWidget("org.kde.plasma.systemtray");
tray.addWidget("org.kde.plasma.digitalclock");

// --- wallpaper ---------------------------------------------------------------------------------------
var allDesktops = desktops();
for (var i = 0; i < allDesktops.length; i++) {
    var d = allDesktops[i];
    d.wallpaperPlugin = "org.kde.slideshow";
    d.currentConfigGroup = ["Wallpaper", "org.kde.slideshow", "General"];
    d.writeConfig("SlidePaths", [
        "/usr/share/wallpapers/NightmareRonin",
        "/usr/share/wallpapers/NightmareTrinity",
        "/usr/share/wallpapers/NightmareWolf"
    ].join(","));
    d.writeConfig("SlideInterval", 300);
}
