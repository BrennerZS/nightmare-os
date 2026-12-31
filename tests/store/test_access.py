import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "store/src"))
from nightmare_store import access  # noqa: E402

NID = "NM-AAAA-BBBB-CCCC"


def issue(keys: Path, nid: str, until: str) -> str:
    return subprocess.run([sys.executable, str(ROOT / "scripts/access_codes.py"), "issue", str(keys), nid, until],
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def gate(tmp_path, monkeypatch):
    subprocess.run([sys.executable, str(ROOT / "scripts/access_codes.py"), "keygen", str(tmp_path / "k")], check=True, capture_output=True)
    cfg = tmp_path / "access.json"
    cfg.write_text(json.dumps({"security_tools": "on-request", "whatsapp": "+55 (11) 99999-0000"}))
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps({"accounts": {"ana": {"id": NID}}}))
    for name, value in (("CONFIG", cfg), ("PUBKEY", tmp_path / "k/access.pub"), ("GRANT", tmp_path / "grant"), ("IDS", ids)):
        monkeypatch.setattr(access, name, value)
    return tmp_path / "k"


def test_locked_until_a_valid_code_for_a_local_id(gate):
    assert access.locked(["blackarch"]) and not access.locked(["arch-official"])
    later = str(dt.date.today() + dt.timedelta(days=30))
    with pytest.raises(ValueError, match="outro Nightmare ID"):
        access.unlock(issue(gate, "NM-9999-9999-9999", later))
    with pytest.raises(ValueError, match="vencido"):
        access.unlock(issue(gate, NID, "2020-01-01"))
    good = issue(gate, NID, later)
    body, sig = good.split(".")
    with pytest.raises(ValueError):
        access.unlock(body + "." + ("A" if sig[0] != "A" else "B") + sig[1:])
    assert access.unlock(good) == NID and not access.locked(["blackarch"])


def test_whatsapp_link_and_missing_number():
    assert access.whatsapp_url({"whatsapp": "+55 (11) 99999-0000"}, NID).startswith("https://wa.me/5511999990000?text=")
    assert access.whatsapp_url({"whatsapp": ""}, NID) == ""


def test_no_config_means_no_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(access, "CONFIG", tmp_path / "absent")
    assert not access.locked(["blackarch"])


def test_planner_skips_locked_tools(gate):
    from nightmare_store.catalog import Catalog, Entry
    from nightmare_store.plan import make_plan

    cat = Catalog.__new__(Catalog)
    cat.by_name = {"nmap": Entry(name="nmap", sources=["blackarch"], status="ok", installable=True, **_rest()),
                   "vim": Entry(name="vim", sources=["arch-official"], status="ok", installable=True, **_rest())}
    plan = make_plan(cat, ["nmap", "vim"])
    assert plan.install == ["vim"] and plan.skipped[0][0] == "nmap"


def _rest():
    import dataclasses
    from nightmare_store.catalog import Entry

    out = {}
    for f in dataclasses.fields(Entry):
        if f.name not in ("name", "sources", "status", "installable") and f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            out[f.name] = ""
    return out


def test_reveal_menu_adds_each_security_entry_once(tmp_path):
    hidden, apps = tmp_path / "hidden", tmp_path / "apps"
    hidden.mkdir()
    apps.mkdir()
    (hidden / "nightmare-tool-nmap.desktop").write_text("[Desktop Entry]\n")
    assert access.reveal_menu(hidden, apps) == 1
    assert (apps / "nightmare-tool-nmap.desktop").read_text() == "[Desktop Entry]\n"
    assert access.reveal_menu(hidden, apps) == 0


def test_general_nightmare_apps_are_never_hidden_with_the_arsenal(repo):
    """The store and the owner panel are pinned to the dock; hiding them left two blank icons."""
    script = (repo / "core/airootfs/usr/lib/nightmare/image-finalize").read_text(encoding="utf-8")
    assert "nightmare-access.desktop | nightmare-store.desktop | nightmare-owner.desktop) continue" in script
