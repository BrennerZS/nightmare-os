"""A Nightmare page as a desktop app: own window, native menu, ``nightmare://`` scheme instead of localhost."""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .bridge import handle

SCHEME = b"nightmare"

STYLE = """
QMainWindow, QMenuBar, QMenu { background: #101010; color: #F5F5F5; }
QMenuBar { border-bottom: 1px solid #2a2a2a; padding: 2px 6px; }
QMenuBar::item:selected, QMenu::item:selected { background: #9F1423; }
QMenu { border: 1px solid #2a2a2a; }
"""


def run(handler_cls, token: str, title: str, menu: list[tuple[str, str]] | None = None, icon: str = "", screenshot: str = "") -> int:
    """``menu`` entries are (label, CSS selector of the page button the entry presses)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, QUrl, Signal
    from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    F = QWebEngineUrlScheme.Flag
    scheme.setFlags(F.SecureScheme | F.LocalAccessAllowed | F.CorsEnabled | F.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName(title)
    app.setStyleSheet(STYLE)

    class Handler(QWebEngineUrlSchemeHandler):
        done = Signal(int, object)

        def __init__(self, parent: QObject):
            super().__init__(parent)
            self.pool, self.pending, self.seq = ThreadPoolExecutor(4), {}, 0
            self.done.connect(self._reply)

        def requestStarted(self, job):  # noqa: N802
            url = job.requestUrl()
            if url.host() != "app":
                return job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            body = b""
            dev = job.requestBody()
            if dev is not None:
                if not dev.isOpen():
                    dev.open(QIODevice.OpenModeFlag.ReadOnly)
                body = bytes(dev.readAll())
            headers = {bytes(k).decode("latin-1"): bytes(v).decode("latin-1") for k, v in job.requestHeaders().items()}
            target = url.path(QUrl.ComponentFormattingOption.FullyEncoded)
            if url.hasQuery():
                target += "?" + url.query(QUrl.ComponentFormattingOption.FullyEncoded)
            method = bytes(job.requestMethod()).decode("ascii")
            self.seq += 1
            key = self.seq
            self.pending[key] = job
            job.destroyed.connect(lambda *_: self.pending.pop(key, None))

            def work():  # off the UI thread: some routes wait for the password dialog or the network
                try:
                    result = handle(handler_cls, method, target, headers, body)
                except Exception as exc:  # noqa: BLE001 - the page shows the message instead of hanging
                    result = (500, {"Content-Type": "application/json"}, json.dumps({"error": str(exc)}).encode())
                self.done.emit(key, result)

            self.pool.submit(work)

        def _reply(self, key, result):
            job = self.pending.pop(key, None)
            if job is None:
                return
            _status, hdr, payload = result
            if "Content-Security-Policy" in hdr and hasattr(job, "setAdditionalResponseHeaders"):
                job.setAdditionalResponseHeaders({QByteArray(b"Content-Security-Policy"): [QByteArray(hdr["Content-Security-Policy"].encode())]})
            buf = QBuffer(job)
            buf.setData(QByteArray(payload))
            buf.open(QIODevice.OpenModeFlag.ReadOnly)
            job.reply(QByteArray(hdr.get("Content-Type", "text/plain").split(";")[0].encode()), buf)

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main_frame):  # noqa: N802
            if url.scheme() == "nightmare":
                return True
            if url.scheme() in ("http", "https"):
                QDesktopServices.openUrl(url)  # external pages open in the real browser
            return False

    win = QMainWindow()
    win.setWindowTitle(title)
    if icon:
        win.setWindowIcon(QIcon.fromTheme(icon))
    view = QWebEngineView(win)
    page = Page(view)
    view.setPage(page)
    page.newWindowRequested.connect(lambda req: page.acceptNavigationRequest(req.requestedUrl(), None, True))
    handler = Handler(win)
    page.profile().installUrlSchemeHandler(SCHEME, handler)
    win.setCentralWidget(view)

    def action(menu_, label, fn, shortcut=None):
        a = QAction(label, win)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(lambda _=False: fn())
        menu_.addAction(a)

    bar = win.menuBar()
    first = bar.addMenu("&Arquivo")
    action(first, "Recarregar", view.reload, "F5")
    action(first, "Sair", win.close, "Ctrl+Q")
    if menu:
        go = bar.addMenu("&Ir para")
        for i, (label, selector) in enumerate(menu, 1):
            action(go, label, lambda s=selector: page.runJavaScript(f"document.querySelector({json.dumps(s)})?.click()"), f"Ctrl+{i}")
    action(bar.addMenu("A&juda"), "Sobre", lambda: QMessageBox.about(win, title, f"{title}\nNIGHTMARE OS — BUILD FROM ZERO. ENGINEER EVERYTHING."))

    win.resize(1180, 760)
    view.load(QUrl(f"nightmare://app/{token}/"))
    win.show()
    if screenshot:
        QTimer.singleShot(4000, lambda: (win.grab().save(screenshot), app.quit()))
    return app.exec()


def open_app(server, token: str, title: str, menu=None, icon: str = "") -> int:
    """Takes the (not yet serving) server built by a ``make_server`` and shows it as a window instead."""
    handler_cls = server.RequestHandlerClass
    server.server_close()
    try:
        return run(handler_cls, token, title, menu, icon)
    except ImportError as exc:
        print(f"a janela precisa do pacote pyside6 (e qt6-webengine): {exc}", file=sys.stderr)
        return 1
