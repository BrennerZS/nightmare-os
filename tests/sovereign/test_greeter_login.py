import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
USERS = [("Secret", "Secret NM-AAAA-BBBB-CCCC"), ("ana", "Ana Souza NM-1111-2222-3333")]


def test_greeter_resolves_user_email_and_id():
    pytest.importorskip("PySide6")
    sys.path.insert(0, str(ROOT / "desktop/tools"))
    from render_greeter import resolve

    got, _ = resolve(["ana", "ana@nightmare.local", " nm-1111-2222-3333 ", "NM-AAAA-BBBB-CCCC", "NM-9999-9999-9999"], USERS)
    assert got == ["ana", "ana", "ana", "Secret", "NM-9999-9999-9999"]


def test_greeter_button_and_enter_use_the_resolver():
    qml = (ROOT / "desktop/airootfs/usr/share/sddm/themes/nightmare/Main.qml").read_text()
    assert qml.count("root.authenticate()") == 2 and "sddm.login(user.text" not in qml
