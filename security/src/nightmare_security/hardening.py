"""Read-only hardening checks of configuration files under a root directory. It changes nothing."""

from __future__ import annotations

import re
from pathlib import Path

SYSCTL_WANTED = {"kernel.kptr_restrict": "2", "kernel.dmesg_restrict": "1", "net.ipv4.conf.all.rp_filter": "1", "net.ipv4.tcp_syncookies": "1"}


def _sshd(root: Path) -> dict[str, str]:
    conf = root / "etc/ssh/sshd_config"
    out: dict[str, str] = {}
    if conf.is_file():
        for line in conf.read_text().splitlines():
            m = re.match(r"\s*(\w+)\s+(.+?)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                out.setdefault(m.group(1).lower(), m.group(2).lower())  # sshd uses the first value
    return out


def _sysctl(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in sorted((root / "etc/sysctl.d").glob("*.conf")) if (root / "etc/sysctl.d").is_dir() else []:
        for line in f.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith(("#", ";")):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def check(root: Path) -> list[dict]:
    results = []
    ssh, sysctl = _sshd(root), _sysctl(root)
    sshd_present = (root / "etc/ssh/sshd_config").is_file()
    for key, bad_values, advice in (("permitrootlogin", {"yes"}, "set PermitRootLogin no"), ("passwordauthentication", {"yes"}, "prefer keys; set PasswordAuthentication no"), ("permitemptypasswords", {"yes"}, "set PermitEmptyPasswords no")):
        if not sshd_present:
            results.append({"check": f"sshd {key}", "status": "not-applicable", "detail": "no sshd_config"})
        else:
            v = ssh.get(key)
            results.append({"check": f"sshd {key}", "status": "fail" if v in bad_values else "pass" if v else "default", "detail": advice if v in bad_values else f"value: {v or 'compiled default'}"})
    for k, want in SYSCTL_WANTED.items():
        v = sysctl.get(k)
        results.append({"check": f"sysctl {k}", "status": "pass" if v == want else "fail" if v else "unset", "detail": f"configured {v}, wanted {want}" if v else f"not configured, wanted {want}"})
    shadow = root / "etc/shadow"
    if shadow.is_file():
        mode = shadow.stat().st_mode & 0o777
        results.append({"check": "/etc/shadow mode", "status": "pass" if mode & 0o077 == 0 else "fail", "detail": oct(mode)})
    return results
