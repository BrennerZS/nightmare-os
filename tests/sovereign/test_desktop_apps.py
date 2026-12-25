"""nightmare-apps: desktop-entry index, search, safe launch and fixed session actions."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from nightmare_desktop import apps, cli, session

ENTRY = """[Desktop Entry]
Type=Application
Name=Nmap Lab
Name[pt_BR]=Laboratorio Nmap
Comment=Scan your own lab
Exec=konsole -e nmap %U --script "a b"
Icon=utilities-terminal
Categories=Network;Security;
"""


def write(base: Path, name: str, text: str) -> None:
    (base / name).parent.mkdir(parents=True, exist_ok=True)
    (base / name).write_text(text, encoding="utf-8")


@pytest.fixture()
def dirs(tmp_path):
    user, system = tmp_path / "user", tmp_path / "system"
    write(system, "nmap.desktop", ENTRY)
    write(system, "hidden.desktop", ENTRY.replace("Name=Nmap Lab", "Name=Hidden") + "NoDisplay=true\n")
    write(system, "gnome-only.desktop", ENTRY.replace("Name=Nmap Lab", "Name=Gnome") + "OnlyShowIn=GNOME;\n")
    write(system, "nightmare-owner.desktop", "[Desktop Entry]\nType=Application\nName=Owner Console\nExec=nightmare-owner status\nCategories=System;\n")
    write(system, "editor.desktop", "[Desktop Entry]\nType=Application\nName=Kate\nExec=kate %F\nCategories=Development;TextEditor;\nTerminal=false\n")
    write(system, "org.kde/files.desktop", "[Desktop Entry]\nType=Application\nName=Files\nExec=dolphin %u\nCategories=System;FileManager;\n")
    # a user entry overrides the system one with the same id, and an empty NoDisplay one hides it for good
    write(user, "editor.desktop", "[Desktop Entry]\nType=Application\nName=Kate User\nExec=kate\nCategories=Development;\n")
    return [user / "." , system]


def test_visibility_groups_and_overrides(dirs):
    found = {a.id: a for a in apps.load_apps(dirs, lang="en_US")}
    assert "hidden.desktop" not in found and "gnome-only.desktop" not in found
    assert found["nmap.desktop"].group == "Seguranca"
    assert found["nightmare-owner.desktop"].group == "Nightmare"
    assert found["editor.desktop"].name == "Kate User"
    assert found["org.kde-files.desktop"].group == "Sistema"


def test_localised_name(dirs):
    found = {a.id: a for a in apps.load_apps(dirs, lang="pt_BR")}
    assert found["nmap.desktop"].name == "Laboratorio Nmap"


def test_search_ranks_prefix_before_substring_before_comment(dirs):
    items = apps.load_apps(dirs, lang="en_US")
    assert [a.name for a in apps.search(items, "kate")][0] == "Kate User"
    assert apps.search(items, "own lab")[0].id == "nmap.desktop"
    assert apps.search(items, "zzzz") == []
    assert len(apps.search(items, "  ")) == len(items)


def test_exec_argv_drops_field_codes_and_never_uses_a_shell():
    assert apps.exec_argv('konsole -e nmap %U --script "a b"') == ["konsole", "-e", "nmap", "--script", "a b"]
    assert apps.exec_argv("sh -c 'echo 100%%'") == ["sh", "-c", "echo 100%"]


def test_launch_runs_argv_without_shell_and_rejects_bad_ids(dirs):
    calls = []
    assert apps.launch("nmap.desktop", dirs, popen=lambda argv, **kw: calls.append((argv, kw))) == 0
    argv, kw = calls[0]
    assert argv[:2] == ["konsole", "-e"] and kw["start_new_session"] is True and "shell" not in kw
    for bad in ("../etc/passwd", "a b.desktop", "x;rm -rf.desktop", "nmap", "$(id).desktop", "'.desktop"):
        assert apps.launch(bad, dirs, popen=lambda *a, **k: calls.append("BAD")) == 1
    assert apps.launch("hidden.desktop", dirs, popen=lambda *a, **k: calls.append("BAD")) == 1
    assert "BAD" not in calls


def test_terminal_apps_open_in_the_nightmare_konsole_profile(tmp_path):
    write(tmp_path, "t.desktop", "[Desktop Entry]\nType=Application\nName=T\nExec=htop\nTerminal=true\n")
    calls = []
    apps.launch("t.desktop", [tmp_path], popen=lambda argv, **kw: calls.append(argv))
    assert calls[0] == ["konsole", "--profile", "Nightmare", "-e", "htop"]


def test_json_shape_matches_what_the_qml_reads(dirs, capsys):
    data = json.loads(apps.to_json(apps.load_apps(dirs, lang="en_US")))
    assert data["groups"][0] == "Nightmare" and data["groups"][-1] == "Outros"
    for a in data["apps"]:
        assert set(a) == {"id", "name", "comment", "icon", "group", "terminal"}
        assert a["group"] in data["groups"]


def test_session_actions_are_a_fixed_set():
    seen = []
    for action in session.ACTIONS:
        session.run(action, runner=lambda argv, check: seen.append(argv) or type("R", (), {"returncode": 0})())
    assert {tuple(a) for a in seen} == set(session.ACTIONS.values())
    assert session.run("rm -rf /", runner=lambda *a, **k: pytest.fail("must not run")) == 2


def test_cli_rejects_unknown_session_action():
    with pytest.raises(SystemExit):
        cli.main(["session", "format-disk"])


ROOT = Path(__file__).resolve().parents[2]
PLASMOID = ROOT / "desktop/airootfs/usr/share/plasma/plasmoids/org.nightmare.launcher"


def test_plasmoid_package_files_and_palette():
    meta = json.loads((PLASMOID / "metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "org.nightmare.launcher" and meta["KPackageStructure"] == "Plasma/Applet"
    qml = (PLASMOID / "contents/ui/main.qml").read_text()
    palette = {"#050505", "#101010", "#F5F5F5", "#A6A6A6", "#E32636", "#9F1423", "#FF781F", "#D95716"}
    assert {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", qml)} <= palette


def test_plasmoid_only_runs_the_nightmare_apps_command():
    qml = (PLASMOID / "contents/ui/main.qml").read_text()
    commands = re.findall(r'connectSource\(("[^"]*"[^)]*)\)', qml)
    assert commands and all("nightmare-apps" in c for c in commands)
    assert "/^[A-Za-z0-9._+-]+\\.desktop$/.test(appId)" in qml  # the id is validated before it reaches a command


def test_layout_uses_the_nightmare_launcher_not_kickoff():
    layout = (ROOT / "desktop/airootfs/usr/share/plasma/look-and-feel/org.nightmare.desktop/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
    assert "org.nightmare.launcher" in layout and "kickoff" not in layout


def test_launcher_is_executable_and_listed_in_permissions():
    perms = (ROOT / "desktop/airootfs/permissions.txt").read_text()
    for tool in ("nightmare-apps", "nightmare-desktop-safe"):
        assert f"/usr/bin/{tool} 0:0:755" in perms
        assert (ROOT / "desktop/airootfs/usr/bin" / tool).stat().st_mode & 0o111


def test_safe_reset_script_is_valid_bash():
    import subprocess

    subprocess.run(["bash", "-n", str(ROOT / "desktop/airootfs/usr/bin/nightmare-desktop-safe")], check=True)
