import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from nightmare_desktop import settings, webui


@pytest.fixture()
def fake_root(tmp_path: Path) -> Path:
    def w(rel: str, text: str) -> None:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    w("proc/cpuinfo", "processor : 0\nmodel name : Test CPU 9000\nprocessor : 1\nmodel name : Test CPU 9000\n")
    w("proc/meminfo", "MemTotal: 4000000 kB\nMemAvailable: 1000000 kB\nSwapTotal: 0 kB\n")
    w("proc/uptime", "123.45 99.0\n")
    w("proc/sys/kernel/osrelease", "7.3.10-arch1-1")
    w("etc/os-release", 'PRETTY_NAME="Nightmare OS"\n')
    w("etc/hostname", "nightmare")
    w("etc/passwd", "root:x:0:0::/root:/bin/bash\nSecret:x:1000:931:x:/home/Secret:/usr/bin/bash\n")
    w("etc/group", "nm-admin:x:931:Secret\nwheel:x:998:\n")
    w("etc/locale.conf", "LANG=pt_BR.UTF-8\n")
    w("etc/vconsole.conf", "KEYMAP=br-abnt2\n")
    w("sys/class/power_supply/BAT0/type", "Battery")
    w("sys/class/power_supply/BAT0/capacity", "77")
    w("sys/class/power_supply/BAT0/status", "Discharging")
    w("usr/share/zoneinfo/America/Sao_Paulo", "tz")
    return tmp_path


def no_tools(argv):  # every external tool is missing
    return None


def test_system_page_reads_real_files_and_marks_missing_as_unavailable(fake_root):
    d = settings.read_page("system", fake_root, no_tools)
    assert d["CPU"] == "Test CPU 9000" and d["Nucleos logicos"] == "2" and d["Host"] == "nightmare" and d["Sistema"] == "Nightmare OS"
    assert d["GPU"] == settings.NA and d["Virtualizacao"] == settings.NA


def test_every_page_renders_without_any_tool(fake_root):
    for name in settings.PAGES:
        assert isinstance(settings.read_page(name, fake_root, no_tools), dict), name


def test_accounts_power_and_language_pages(fake_root):
    assert "Secret (uid 1000)" in settings.read_page("accounts", fake_root, no_tools)["Usuarios locais"]
    assert settings.read_page("power", fake_root, no_tools)["Fontes de energia"]["BAT0"]["capacidade %"] == "77"
    assert settings.read_page("language", fake_root, no_tools)["Idioma"] == "pt_BR.UTF-8"


def test_apply_requires_confirmation_and_valid_values(fake_root):
    calls = []
    run = lambda a: calls.append(a) or 0  # noqa: E731
    assert settings.apply_change("timezone", "America/Sao_Paulo", False, fake_root, run) == 2
    assert settings.apply_change("timezone", "../../etc/passwd", True, fake_root, run) == 2
    assert settings.apply_change("timezone", "Mars/Base", True, fake_root, run) == 2
    assert settings.apply_change("hostname", "bad host;rm", True, fake_root, run) == 2
    assert settings.apply_change("keymap", "us intl", True, fake_root, run) == 2
    assert settings.apply_change("shadow", "x", True, fake_root, run) == 2
    assert calls == []
    assert settings.apply_change("timezone", "America/Sao_Paulo", True, fake_root, run) == 0
    assert settings.apply_change("hostname", "nightmare-01", True, fake_root, run) == 0
    assert calls[0] == ["timedatectl", "set-timezone", "America/Sao_Paulo"] and calls[1][0] == "hostnamectl"


def get(url: str, host: str | None = None):
    req = urllib.request.Request(url, headers={"Host": host} if host else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_web_view_needs_the_token_loopback_host_and_is_read_only(fake_root):
    srv, tok = webui.make_server(fake_root, 0, "tok-123", no_tools)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        code, body = get(f"{base}/tok-123/")
        assert code == 200 and b"CONFIGURACOES" in body
        code, body = get(f"{base}/tok-123/api/system")
        assert code == 200 and json.loads(body)["CPU"] == "Test CPU 9000"
        assert get(f"{base}/wrong/api/system")[0] == 404
        assert get(f"{base}/tok-123/api/passwd")[0] == 404
        assert get(f"{base}/tok-123/api/system", host="evil.example")[0] == 404
        req = urllib.request.Request(f"{base}/tok-123/api/system", data=b"x", method="POST")
        with pytest.raises(urllib.error.HTTPError) as ei:
            urllib.request.urlopen(req, timeout=5)
        assert ei.value.code in (501, 405)
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.shutdown()
