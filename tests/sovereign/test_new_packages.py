"""Tests for nightmare_ai, nightmare_shell, nightmare_security and nightmare_dev (offline, no display, no network)."""

from __future__ import annotations

import json
import subprocess
from datetime import date

import pytest

from nightmare_ai import cli as ai_cli
from nightmare_ai.core import Audit, Executor, Memory, Registry, Tool, ToolError, default_registry, offline_intent
from nightmare_dev import envcheck
from nightmare_security import hardening, scope
from nightmare_shell import wallpaper, windows
from nightmare_shell.windows import Rect, Workspaces


# ---- AI ----------------------------------------------------------------------------------------
class FakeRun:
    def __init__(self, rc=0, out="ok", exc=None):
        self.calls, self.rc, self.out, self.exc = [], rc, out, exc

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.exc:
            raise self.exc
        return subprocess.CompletedProcess(cmd, self.rc, self.out, "err")


def executor(tmp_path, roles, confirm=lambda m: True, run=None):
    run = run or FakeRun()
    return Executor(default_registry(), Audit(tmp_path / "a.jsonl"), roles, confirm, run), run


def test_reserved_and_shell_tools_cannot_be_registered():
    for name in ("shell.run", "security.disable_firewall", "audit.clear"):
        with pytest.raises(ValueError):
            Tool(name, "x", "read", argv=("true",))
    with pytest.raises(ValueError):
        Tool("a.b", "x", "read")  # neither argv nor handler


def test_read_tool_runs_without_shell_and_is_audited(tmp_path):
    ex, run = executor(tmp_path, {"user"})
    ex.execute("system.disk")
    assert run.calls[0][0] == ["df", "-h"] and "shell" not in run.calls[0][1] and run.calls[0][1]["timeout"] == 20
    assert ex.audit.verify() and ex.audit.records()[-1]["outcome"] == "ok"


def test_parameter_validation_blocks_injection(tmp_path):
    ex, run = executor(tmp_path, {"owner"})
    for bad in ("x; rm -rf /", "-Syu", "a b", "$(id)", ""):
        with pytest.raises(ToolError):
            ex.execute("packages.query", {"name": bad})
    with pytest.raises(ToolError):
        ex.execute("packages.query", {"name": "ok", "extra": "1"})
    assert run.calls == []


def test_privileged_needs_role_and_confirmation(tmp_path):
    ex, run = executor(tmp_path, {"operator"})
    with pytest.raises(ToolError):
        ex.execute("packages.install", {"name": "htop"})
    ex, run = executor(tmp_path, {"admin"}, confirm=lambda m: False)
    with pytest.raises(ToolError):
        ex.execute("packages.install", {"name": "htop"})
    assert run.calls == []
    ex, run = executor(tmp_path, {"admin"})
    ex.execute("packages.install", {"name": "htop"})
    assert run.calls[0][0] == ["pacman", "-S", "--needed", "--noconfirm", "--", "htop"]
    outcomes = [r["outcome"] for r in ex.audit.records()]
    assert outcomes == ["denied", "denied", "ok"]


def test_timeout_and_missing_command_are_reported(tmp_path):
    ex, _ = executor(tmp_path, {"user"}, run=FakeRun(exc=subprocess.TimeoutExpired("df", 20)))
    with pytest.raises(ToolError, match="timed out"):
        ex.execute("system.disk")
    ex, _ = executor(tmp_path, {"user"}, run=FakeRun(exc=FileNotFoundError(2, "no", "pacman")))
    with pytest.raises(ToolError, match="not available"):
        ex.execute("system.disk")


def test_audit_chain_detects_tampering(tmp_path):
    ex, _ = executor(tmp_path, {"user"})
    ex.execute("system.disk"); ex.execute("services.failed")
    assert ex.audit.verify()
    p = tmp_path / "a.jsonl"
    p.write_text(p.read_text().replace("system.disk", "system.dusk"))
    assert not ex.audit.verify()
    assert oct(p.stat().st_mode & 0o777) == "0o600"


def test_memory_is_user_controlled_and_private(tmp_path):
    m = Memory(tmp_path / "m.json")
    assert m.list() == []
    m.add("prefers dark theme"); m.add("second")
    m.forget(1)
    assert m.list() == ["second"] and oct((tmp_path / "m.json").stat().st_mode & 0o777) == "0o600"


def test_offline_intent_and_cli(tmp_path, capsys):
    assert offline_intent("show the failed services") == "services.failed" and offline_intent("write me a poem") is None
    assert ai_cli.main(["--state", str(tmp_path), "ask", "write me a poem"], roles={"user"}) == 0
    assert "No model provider is configured" in capsys.readouterr().out
    assert ai_cli.main(["--state", str(tmp_path), "run", "shell.run"], roles={"owner"}) == 2
    assert ai_cli.main(["--state", str(tmp_path), "audit-verify"], roles={"user"}) == 0


# ---- shell -------------------------------------------------------------------------------------
AREA = Rect(0, 0, 1000, 600)


def test_snap_geometry_covers_area_without_overlap():
    l, r = windows.snap(AREA, "left"), windows.snap(AREA, "right")
    assert l.w + r.w == 1000 and l.x + l.w == r.x
    quarters = [windows.snap(AREA, q) for q in ("top-left", "top-right", "bottom-left", "bottom-right")]
    assert sum(q.w * q.h for q in quarters) == 1000 * 600
    with pytest.raises(ValueError):
        windows.snap(AREA, "diagonal")


def test_snap_zone_and_resize_minimum():
    assert windows.snap_zone(AREA, 3, 300) == "left" and windows.snap_zone(AREA, 999, 2) == "top-right" and windows.snap_zone(AREA, 500, 1) == "maximize"
    assert windows.snap_zone(AREA, 500, 300) is None
    assert windows.resize(Rect(0, 0, 300, 200), -500, -500) == Rect(0, 0, 200, 120)


def test_workspaces_focus_minimize_group():
    ws = Workspaces()
    a, b, c = (ws.open(t, Rect(0, 0, 300, 200)) for t in "abc")
    assert ws.focused() == c.wid
    ws.minimize(c.wid)
    assert ws.focused() == b.wid
    ws.focus(a.wid); assert ws.focused() == a.wid
    ws.move(a.wid, 2); assert ws.focused() == b.wid and a.wid not in ws.visible()
    ws.switch(2); assert ws.focused() == a.wid
    ws.group([a.wid, b.wid], "dev"); assert sorted(ws.in_group("dev")) == [a.wid, b.wid]
    ws.restore(c.wid); ws.close(c.wid); assert c.wid not in ws.windows
    with pytest.raises(ValueError):
        ws.switch(9)


def test_wallpaper_effects_respect_reduced_motion_and_profile():
    off = wallpaper.Effects(False, False, 0, False, 0)
    assert wallpaper.effective_effects("high-performance", 3, True) == off
    assert wallpaper.effective_effects("low-resource", 3, False) == off
    assert wallpaper.effective_effects("standard", 0, False) == off
    hp = wallpaper.effective_effects("high-performance", 3, False)
    assert hp.animated and hp.rain and hp.particles > wallpaper.effective_effects("standard", 3, False).particles
    with pytest.raises(ValueError):
        wallpaper.effective_effects("ultra", 1, False)


def test_wallpaper_import_checks_content(tmp_path):
    png = tmp_path / "a.jpg"; png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    assert wallpaper.check_import(png) == "png"  # extension is ignored
    bad = tmp_path / "b.png"; bad.write_bytes(b"MZ\x90\x00" + b"0" * 20)
    with pytest.raises(ValueError):
        wallpaper.check_import(bad)
    web = tmp_path / "c.webp"; web.write_bytes(b"RIFF\x00\x00\x00\x00WEBPxxxx")
    assert wallpaper.check_import(web) == "webp"
    avi = tmp_path / "d.avi"; avi.write_bytes(b"RIFF\x00\x00\x00\x00AVI xxxx")
    with pytest.raises(ValueError):
        wallpaper.check_import(avi)


# ---- security ----------------------------------------------------------------------------------
def write_scope(tmp_path, **over):
    d = {"name": "lab", "authorized_by": "Ana, CTO", "reference": "SOW-12", "valid_until": "2027-01-31", "networks": ["10.20.0.0/24"]}
    d.update(over)
    p = tmp_path / "s.json"; p.write_text(json.dumps(d)); return p


def test_scope_allows_only_listed_targets_before_expiry(tmp_path):
    s = scope.Scope.load(write_scope(tmp_path))
    s.check("10.20.0.7", date(2026, 12, 23))
    for bad in ("10.20.1.7", "8.8.8.8", "example.com"):
        with pytest.raises(scope.ScopeError):
            s.check(bad, date(2026, 12, 23))
    with pytest.raises(scope.ScopeError, match="expired"):
        s.check("10.20.0.7", date(2027, 2, 1))


def test_scope_requires_authorization_record_and_rejects_huge_ranges(tmp_path):
    with pytest.raises(scope.ScopeError):
        scope.Scope.load(write_scope(tmp_path, authorized_by=""))
    for net in ("0.0.0.0/0", "10.0.0.0/8", "::/0"):
        with pytest.raises(scope.ScopeError):
            scope.Scope.load(write_scope(tmp_path, networks=[net]))


def test_hardening_reports_real_file_contents(tmp_path):
    (tmp_path / "etc/ssh").mkdir(parents=True); (tmp_path / "etc/sysctl.d").mkdir(); 
    (tmp_path / "etc/ssh/sshd_config").write_text("# PermitRootLogin yes\nPermitRootLogin yes\nPermitRootLogin no\nPasswordAuthentication no\n")
    (tmp_path / "etc/sysctl.d/99.conf").write_text("kernel.kptr_restrict = 2\nkernel.dmesg_restrict=0\n")
    r = {x["check"]: x["status"] for x in hardening.check(tmp_path)}
    assert r["sshd permitrootlogin"] == "fail"  # first effective value wins, as in sshd
    assert r["sshd passwordauthentication"] == "pass" and r["sshd permitemptypasswords"] == "default"
    assert r["sysctl kernel.kptr_restrict"] == "pass" and r["sysctl kernel.dmesg_restrict"] == "fail" and r["sysctl net.ipv4.tcp_syncookies"] == "unset"
    empty = {x["status"] for x in hardening.check(tmp_path / "nothing") if x["check"].startswith("sshd")}
    assert empty == {"not-applicable"}


# ---- development -------------------------------------------------------------------------------
def test_envcheck_uses_observed_commands():
    r = envcheck.check("c-cpp", which=lambda c: "/usr/bin/" + c if c in ("gcc", "make") else None)
    assert r["present"] == ["gcc", "make"] and r["install_packages"] == ["cmake", "gdb"]
    with pytest.raises(ValueError):
        envcheck.check("cobol")


def test_assembler_ships_all_packages_and_launchers(tmp_path, repo):
    from nightmare_build import profile

    profile.install_python_packages(repo, tmp_path)
    base = tmp_path / profile.PYTHON_PACKAGE_DEST
    for pkg in ("nightmare_identity", "nightmare_modules", "nightmare_ai", "nightmare_shell", "nightmare_security", "nightmare_dev"):
        assert (base / pkg / "__init__.py").is_file(), pkg
    assert "/usr/bin/nightmare-ai 0:0:755" in (repo / "ai-future/airootfs/permissions.txt").read_text()
    assert (repo / "ai-future/airootfs/usr/bin/nightmare-ai").read_text().startswith("#!/usr/bin/python3 -I")
