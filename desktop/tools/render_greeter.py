#!/usr/bin/env python3
"""Loads the real SDDM theme with a stand-in `sddm`/`userModel`, takes a screenshot and drives a login.

Needs PySide6. This runs the theme's QML, not SDDM itself: PAM and the session are not exercised.
Usage: render_greeter.py OUT.png TYPED_LOGIN
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtCore import Property, QObject, Qt, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication, QStandardItem, QStandardItemModel  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView  # noqa: E402

THEME = Path(__file__).resolve().parents[1] / "airootfs/usr/share/sddm/themes/nightmare"
ASSETS = Path(__file__).resolve().parents[2] / "branding/dist/airootfs/usr/share/sddm/themes/nightmare"


class Sddm(QObject):
    loginFailed = Signal()

    def __init__(self):
        super().__init__()
        self.calls = []

    @Slot(str, str, int)
    def login(self, user, password, session):
        self.calls.append((user, password, session))


class Users(QStandardItemModel):
    def __init__(self, users):
        super().__init__()
        self.setItemRoleNames({Qt.UserRole + 1: b"name", Qt.UserRole + 2: b"realName"})
        for name, real in users:
            it = QStandardItem()
            it.setData(name, Qt.UserRole + 1)
            it.setData(real, Qt.UserRole + 2)
            self.appendRow(it)

    @Property(str, constant=True)
    def lastUser(self):
        return ""


class Sessions(QStandardItemModel):
    def __init__(self):
        super().__init__()
        self.setItemRoleNames({Qt.UserRole + 1: b"name"})
        it = QStandardItem()
        it.setData("Plasma (Wayland)", Qt.UserRole + 1)
        self.appendRow(it)

    @Property(int, constant=True)
    def lastIndex(self):
        return 0


def resolve(typed_list, users, out: str | None = None):
    import shutil
    import tempfile

    app = QGuiApplication.instance() or QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        for f in [*ASSETS.iterdir(), *THEME.iterdir()]:
            shutil.copy(f, tmp)
        sddm, um, sm = Sddm(), Users(users), Sessions()
        view = QQuickView()
        warnings: list[str] = []
        view.engine().warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
        ctx = view.rootContext()
        ctx.setContextProperty("sddm", sddm)
        ctx.setContextProperty("userModel", um)
        ctx.setContextProperty("sessionModel", sm)
        ctx.setContextProperty("config", {"notice": ""})
        view.setResizeMode(QQuickView.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(Path(tmp) / "Main.qml")))
        view.resize(1280, 720)
        view.show()
        root: QQuickItem = view.rootObject()
        if root is None:
            raise RuntimeError("\n".join(e.toString() for e in view.errors()))
        wait = lambda ms: (QTimer.singleShot(ms, app.quit), app.exec())
        wait(2600)
        from PySide6.QtQml import QQmlExpression

        results = [QQmlExpression(view.rootContext(), root, f"resolveLogin({t!r})").evaluate()[0] for t in typed_list]
        if out:
            view.grabWindow().save(out)
        view.close()
        return results, warnings


if __name__ == "__main__":
    res, warn = resolve([sys.argv[2]], [("Secret", "Secret NM-AAAA-BBBB-CCCC")], sys.argv[1])
    print(res, *warn, sep="\n")
