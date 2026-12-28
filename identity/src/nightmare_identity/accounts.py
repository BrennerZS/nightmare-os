"""Account management on top of the shadow-utils commands (useradd, usermod, chpasswd, ...).

Reads /etc/passwd, /etc/shadow and /etc/group below ``Paths.root`` directly and changes them
only through the standard tools (with ``--root`` when the root is not ``/``). Roles are
represented by the nm-* groups (see rbac.py).
"""

from __future__ import annotations

import hmac
import re
import secrets
import string
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import rbac
from .ids import IdRegistry
from .paths import Paths

USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_SALT_CHARS = string.ascii_letters + string.digits + "./"
_HASH_RE = re.compile(r"^\$6\$([A-Za-z0-9./]{1,16})\$[A-Za-z0-9./]{86}$")
MIN_UID, MAX_UID = 1000, 59999
NOLOGIN_SHELLS = ("nologin", "false")

Runner = Callable[[list[str], str | None], "subprocess.CompletedProcess[str]"]


class AccountError(Exception):
    pass


def default_runner(cmd: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, input=stdin, capture_output=True, text=True, check=False)


def hash_password(password: str, salt: str | None = None, runner: Runner = default_runner) -> str:
    """SHA-512 crypt via 'openssl passwd -6 -stdin' (the password never appears in argv)."""
    salt = salt or "".join(secrets.choice(_SALT_CHARS) for _ in range(16))
    if not re.fullmatch(r"[A-Za-z0-9./]{1,16}", salt) or "\n" in password or "\x00" in password:
        raise AccountError("invalid salt or password")
    proc = runner(["openssl", "passwd", "-6", "-salt", salt, "-stdin"], password + "\n")
    out = proc.stdout.strip()
    if proc.returncode != 0 or not _HASH_RE.match(out):
        raise AccountError("could not hash the password (is openssl installed?)")
    return out


def verify_hash(password: str, hashed: str, runner: Runner = default_runner) -> bool:
    match = _HASH_RE.match(hashed)
    if not match:
        return False
    return hmac.compare_digest(hash_password(password, match.group(1), runner), hashed)


@dataclass(frozen=True)
class UserInfo:
    name: str
    uid: int
    gid: int
    home: str
    shell: str
    groups: tuple[str, ...]
    role: str | None
    locked: bool
    password_changed: bool


class Accounts:
    def __init__(self, paths: Paths, runner: Runner = default_runner) -> None:
        self.paths = paths
        self.run = runner

    # ---- reading ------------------------------------------------------------------------
    def _groups(self) -> dict[str, tuple[int, set[str]]]:
        groups: dict[str, tuple[int, set[str]]] = {}
        if self.paths.group.is_file():
            for line in self.paths.group.read_text(encoding="utf-8").splitlines():
                parts = line.split(":")
                if len(parts) >= 4 and parts[2].isdigit():
                    groups[parts[0]] = (int(parts[2]), {m for m in parts[3].split(",") if m})
        return groups

    def group_exists(self, name: str) -> bool:
        return name in self._groups()

    def _shadow(self) -> dict[str, tuple[str, str]]:
        result: dict[str, tuple[str, str]] = {}
        if self.paths.shadow.is_file():
            for line in self.paths.shadow.read_text(encoding="utf-8").splitlines():
                parts = line.split(":")
                if len(parts) >= 3:
                    result[parts[0]] = (parts[1], parts[2])
        return result

    def shadow_entry(self, name: str) -> tuple[str, str] | None:
        """(password field, lastchg) of an account."""
        return self._shadow().get(name)

    def user_groups(self, name: str, primary_gid: int | None = None) -> tuple[str, ...]:
        found = [g for g, (gid, members) in self._groups().items() if name in members or gid == primary_gid]
        return tuple(sorted(found))

    def all_users(self) -> list[UserInfo]:
        users: list[UserInfo] = []
        shadow = self._shadow()
        if not self.paths.passwd.is_file():
            return users
        for line in self.paths.passwd.read_text(encoding="utf-8").splitlines():
            parts = line.split(":")
            if len(parts) != 7 or not parts[2].isdigit() or not parts[3].isdigit():
                continue
            name, uid, gid = parts[0], int(parts[2]), int(parts[3])
            groups = self.user_groups(name, gid)
            pw, lastchg = shadow.get(name, ("!", "0"))
            role = rbac.role_for_groups(set(groups))
            users.append(
                UserInfo(name, uid, gid, parts[5], parts[6], groups, role.name if role else None, pw.startswith("!"), lastchg not in ("0", ""))
            )
        return users

    def list_users(self) -> list[UserInfo]:
        return [
            u
            for u in self.all_users()
            if MIN_UID <= u.uid <= MAX_UID and not u.shell.endswith(NOLOGIN_SHELLS)
        ]

    def get_user(self, name: str) -> UserInfo | None:
        return next((u for u in self.all_users() if u.name == name), None)

    def owners(self) -> list[UserInfo]:
        return [u for u in self.list_users() if u.role == "owner" and not u.locked]

    # ---- writing ------------------------------------------------------------------------
    def _root(self) -> list[str]:
        return [] if self.paths.root == Path("/") else ["--root", str(self.paths.root)]

    def _do(self, cmd: list[str], stdin: str | None = None) -> None:
        proc = self.run(cmd, stdin)
        if proc.returncode != 0:
            raise AccountError(f"{cmd[0]} failed: {proc.stderr.strip() or proc.stdout.strip() or proc.returncode}")

    def _require(self, name: str) -> UserInfo:
        user = self.get_user(name)
        if user is None:
            raise AccountError(f"no such user: {name}")
        return user

    def _guard_last_owner(self, user: UserInfo, action: str) -> None:
        if user.role == "owner" and not user.locked and len(self.owners()) <= 1:
            raise AccountError(f"refusing to {action} the last active owner")

    def _extra_groups(self, role: rbac.Role) -> list[str]:
        return [g for g in role.extra_groups if self.group_exists(g)]

    def create_user(self, name: str, role: str, temp_password: str, *, force_change: bool = True) -> None:
        if not USERNAME_RE.match(name):
            raise AccountError("user names are lowercase letters, digits, '_' and '-' (max 32, not starting with a digit)")
        if role not in rbac.ASSIGNABLE:
            raise AccountError(f"role must be one of: {', '.join(rbac.ASSIGNABLE)}")
        if self.get_user(name) or any(u.name == name for u in self.all_users()):
            raise AccountError(f"user already exists: {name}")
        spec = rbac.BY_NAME[role]
        groups = ",".join([spec.group, *self._extra_groups(spec)])
        self._do(["useradd", *self._root(), "--create-home", "--user-group", "--shell", "/usr/bin/bash", "--groups", groups, name])
        self._do(["chpasswd", *self._root(), "--encrypted"], f"{name}:{hash_password(temp_password, runner=self.run)}\n")
        if force_change:
            self._do(["chage", *self._root(), "--lastday", "0", name])
        self.tag_login_id(name, IdRegistry(self.paths).ensure(name))

    def tag_login_id(self, name: str, nid: str) -> bool:
        """Puts the Nightmare ID in the full-name field, which the login screen reads to accept the ID as user name.
        Returns False when it is already there. The field grants nothing: the password is still the account's."""
        current = ""
        if self.paths.passwd.is_file():
            for line in self.paths.passwd.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = line.split(":")
                if len(parts) == 7 and parts[0] == name:
                    current = parts[4]
        full, sep, rest = current.partition(",")
        words = [w for w in full.split() if not w.startswith("NM-")]
        new = " ".join(words or [name]) + " " + nid + sep + rest
        if new == current:
            return False
        self._do(["usermod", *self._root(), "--comment", new, name])
        return True

    def add_login_email(self, name: str, email: str) -> None:
        """Keeps the e-mail in the full-name field so the login screen accepts it as user name."""
        current = ""
        if self.paths.passwd.is_file():
            for line in self.paths.passwd.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = line.split(":")
                if len(parts) == 7 and parts[0] == name:
                    current = parts[4]
        if email not in current.split():
            self._do(["usermod", *self._root(), "--comment", f"{current} {email}".strip(), name])

    def set_password(self, name: str, password: str, *, force_change: bool = False) -> None:
        self._require(name)
        self._do(["chpasswd", *self._root(), "--encrypted"], f"{name}:{hash_password(password, runner=self.run)}\n")
        if force_change:
            self._do(["chage", *self._root(), "--lastday", "0", name])

    def set_role(self, name: str, role: str) -> None:
        if role not in rbac.ASSIGNABLE:
            raise AccountError(f"role must be one of: {', '.join(rbac.ASSIGNABLE)}")
        user = self._require(name)
        if user.role == "owner" and role != "owner":
            self._guard_last_owner(user, "demote")
        managed = {r.group for r in rbac.ROLES} | {g for r in rbac.ROLES for g in r.extra_groups}
        spec = rbac.BY_NAME[role]
        primary_group = next((g for g, (gid, _) in self._groups().items() if gid == user.gid), None)
        keep = [g for g in user.groups if g not in managed and g != primary_group]
        supplementary = [*keep, spec.group, *self._extra_groups(spec)]
        if primary_group in {r.group for r in rbac.ROLES}:
            self._do(["usermod", *self._root(), "--gid", spec.group, name])
            supplementary = [g for g in supplementary if g != spec.group]
        self._do(["usermod", *self._root(), "--groups", ",".join(supplementary), name])

    def lock(self, name: str) -> None:
        user = self._require(name)
        self._guard_last_owner(user, "lock")
        self._do(["usermod", *self._root(), "--lock", name])

    def unlock(self, name: str) -> None:
        self._require(name)
        self._do(["usermod", *self._root(), "--unlock", name])

    def delete_user(self, name: str, remove_home: bool = False) -> None:
        user = self._require(name)
        self._guard_last_owner(user, "delete")
        self._do(["userdel", *self._root(), *(["--remove"] if remove_home else []), name])
        IdRegistry(self.paths).retire(name)

    def promote_pending(self, name: str, role: str = "owner") -> None:
        """Move a first-access account out of nm-pending (used after the temporary password changed)."""
        user = self._require(name)
        if self.paths.group.is_file() is False or "nm-pending" not in user.groups:
            raise AccountError(f"{name} is not a pending first-access account")
        self.set_role(name, role)
        # Files the account created while pending belonged to the nm-pending group. The numeric GID is
        # used because chgrp resolves names with the host database, not with --root.
        self._do(["chgrp", "--recursive", "--no-dereference", str(rbac.BY_NAME[role].gid), str(self.paths.root / user.home.lstrip("/"))])
