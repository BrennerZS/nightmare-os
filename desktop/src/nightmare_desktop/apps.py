"""Index the installed applications (XDG desktop entries) for the Nightmare launcher."""

from __future__ import annotations

import json
import locale
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z0-9._+-]{1,128}\.desktop$")
FIELD_CODE_RE = re.compile(r"%[a-zA-Z%]")

# Display group -> desktop-entry categories that map to it. First match wins, in this order.
GROUPS: tuple[tuple[str, frozenset[str]], ...] = (
    ("Nightmare", frozenset({"X-Nightmare"})),
    ("Seguranca", frozenset({"Security", "Network", "Monitor"})),
    ("Desenvolvimento", frozenset({"Development", "IDE", "TextEditor"})),
    ("Internet", frozenset({"WebBrowser", "Email", "InstantMessaging", "FileTransfer"})),
    ("Midia", frozenset({"AudioVideo", "Audio", "Video", "Graphics", "Photography", "Viewer"})),
    ("Escritorio", frozenset({"Office", "Viewer", "Archiving"})),
    ("Sistema", frozenset({"System", "Settings", "TerminalEmulator", "FileManager", "Utility"})),
)
OTHER = "Outros"
GROUP_NAMES = [g for g, _ in GROUPS] + [OTHER]


@dataclass(frozen=True)
class App:
    id: str
    name: str
    comment: str
    icon: str
    group: str
    terminal: bool


def data_dirs(env: dict[str, str] | None = None) -> list[Path]:
    env = os.environ if env is None else env
    home = Path(env.get("XDG_DATA_HOME") or Path(env.get("HOME", "/root")) / ".local/share")
    system = [Path(p) for p in (env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if p]
    return [home / "applications", *[d / "applications" for d in system]]


def parse_entry(text: str, lang: str = "") -> dict[str, str]:
    """Return the [Desktop Entry] keys. Localised keys (Name[pt_BR]) win over plain ones for the given language."""
    out: dict[str, str] = {}
    section = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line == "[Desktop Entry]"
            continue
        if not section or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        m = re.fullmatch(r"(\w+)\[([^\]]+)\]", key)
        if m:
            base, loc = m.groups()
            if lang and (loc == lang or loc == lang.split("_")[0]):
                out[base] = value
            continue
        out.setdefault(key, value)
    return out


def classify(categories: str, nightmare: bool = False) -> str:
    cats = {c for c in categories.split(";") if c}
    if nightmare or "X-Nightmare" in cats:
        return "Nightmare"
    for group, wanted in GROUPS:
        if cats & wanted:
            return group
    return OTHER


def visible(entry: dict[str, str], desktops: set[str]) -> bool:
    if entry.get("Type") != "Application" or not entry.get("Name") or not entry.get("Exec"):
        return False
    if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
        return False
    if entry.get("TryExec") and not shutil.which(entry["TryExec"]):
        return False  # the tool behind this entry is not installed in this image
    only = {d for d in entry.get("OnlyShowIn", "").split(";") if d}
    not_in = {d for d in entry.get("NotShowIn", "").split(";") if d}
    if only and not (only & desktops):
        return False
    return not (not_in & desktops)


def load_apps(dirs: list[Path] | None = None, lang: str | None = None, desktops: set[str] | None = None) -> list[App]:
    dirs = dirs if dirs is not None else data_dirs()
    lang = (lang if lang is not None else (locale.getlocale()[0] or "")).replace("-", "_")
    desktops = desktops if desktops is not None else {"KDE"}
    seen: dict[str, App] = {}
    for base in dirs:  # earlier directories override later ones, like XDG does
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.desktop")):
            app_id = "-".join(path.relative_to(base).parts)
            if app_id in seen or not ID_RE.match(app_id):
                continue
            try:
                entry = parse_entry(path.read_text(encoding="utf-8", errors="replace"), lang)
            except OSError:
                continue
            seen[app_id] = None  # type: ignore[assignment]  # remember hidden ones too, so a later dir cannot resurrect them
            if not visible(entry, desktops):
                continue
            seen[app_id] = App(
                id=app_id,
                name=entry["Name"],
                comment=entry.get("Comment", ""),
                icon=entry.get("Icon", "application-x-executable"),
                group=classify(entry.get("Categories", ""), app_id.startswith("nightmare-")),
                terminal=entry.get("Terminal", "").lower() == "true",
            )
    return sorted((a for a in seen.values() if a), key=lambda a: a.name.casefold())


def search(apps: list[App], query: str) -> list[App]:
    q = query.strip().casefold()
    if not q:
        return apps
    scored = []
    for a in apps:
        name, comment = a.name.casefold(), a.comment.casefold()
        if name.startswith(q):
            scored.append((0, a))
        elif q in name:
            scored.append((1, a))
        elif q in comment or q in a.id.casefold():
            scored.append((2, a))
    return [a for _, a in sorted(scored, key=lambda t: (t[0], t[1].name.casefold()))]


def exec_argv(command: str) -> list[str]:
    """Split an Exec= line into argv without a shell, drop %f/%u style field codes and turn %% into %."""
    marker = "\0pct\0"
    argv = []
    for part in shlex.split(command.replace("%%", marker)):
        part = FIELD_CODE_RE.sub("", part).replace(marker, "%")
        if part:
            argv.append(part)
    return argv


def find_entry(app_id: str, dirs: list[Path] | None = None) -> Path | None:
    if not ID_RE.match(app_id):
        return None
    for base in dirs if dirs is not None else data_dirs():
        candidate = base / app_id
        if candidate.is_file():
            return candidate
        # ids of nested entries use "-" for "/"
        for path in base.rglob("*.desktop") if base.is_dir() else []:
            if "-".join(path.relative_to(base).parts) == app_id:
                return path
    return None


def launch(app_id: str, dirs: list[Path] | None = None, popen=subprocess.Popen) -> int:
    path = find_entry(app_id, dirs)
    if path is None:
        print(f"unknown application: {app_id!r}", file=sys.stderr)
        return 1
    entry = parse_entry(path.read_text(encoding="utf-8", errors="replace"))
    if not visible(entry, {"KDE"}):
        print(f"application is not launchable: {app_id!r}", file=sys.stderr)
        return 1
    argv = exec_argv(entry["Exec"])
    if not argv:
        return 1
    if entry.get("Terminal", "").lower() == "true":
        argv = ["konsole", "--profile", "Nightmare", "-e", *argv]
    cwd = entry.get("Path") or None
    popen(argv, cwd=cwd if cwd and Path(cwd).is_dir() else None, start_new_session=True,
          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def to_json(apps: list[App]) -> str:
    return json.dumps({"groups": GROUP_NAMES, "apps": [asdict(a) for a in apps]}, ensure_ascii=False)


NM_ID_RE = re.compile(r"^NM-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")


ID_REGISTRY = Path("/var/lib/nightmare/account-ids.json")


def whoami(home: Path | None = None, user: str | None = None, registry: Path | None = None) -> dict[str, str]:
    """Login name and Nightmare ID for the menu's user area. The ID is read from ~/.config/nightmare/id and shown
    only if it has the NM-XXXX-XXXX-XXXX shape; nothing writes that file yet, so it is usually empty."""
    import getpass

    try:
        name = user if user is not None else getpass.getuser()
    except (KeyError, OSError):
        name = ""
    nm_id = ""
    try:  # the identity layer keeps one Nightmare ID per account in a world-readable registry
        rec = json.loads((registry or ID_REGISTRY).read_text(encoding="utf-8")).get("accounts", {}).get(name, {})
        if NM_ID_RE.match(str(rec.get("id", ""))):
            nm_id = rec["id"]
    except (OSError, ValueError, AttributeError):
        pass
    try:
        if nm_id:
            raise OSError
        text = ((home or Path.home()) / ".config/nightmare/id").read_text(encoding="utf-8").strip()
        if NM_ID_RE.match(text):
            nm_id = text
    except (OSError, RuntimeError, UnicodeDecodeError):
        pass
    return {"user": name, "nightmare_id": nm_id}


def whoami_json() -> str:
    return json.dumps(whoami(), ensure_ascii=False)
