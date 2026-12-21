"""First access: temporary credentials, forced change, role activation, first-run setup."""

from __future__ import annotations

import json

from . import rbac
from .accounts import Accounts, AccountError, verify_hash
from .audit import AuditLog
from .passwords import check_password
from .paths import Paths
from .policy import Policy


def load_first_access(paths: Paths) -> dict | None:
    try:
        data = json.loads(paths.first_access.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("user") and data.get("password_hash") else None


def load_build_info(paths: Paths) -> dict:
    try:
        return json.loads(paths.build_info.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def still_temporary(paths: Paths, accounts: Accounts, info: dict) -> bool:
    """True while the account still has the password it was shipped with."""
    entry = accounts.shadow_entry(info["user"])
    if entry is None:
        return False
    current, lastchg = entry
    if lastchg == "0" or current == info["password_hash"]:
        return True
    public = info.get("public_password")  # only dev images carry it; production code never names it
    if public and verify_hash(public, current, accounts.run):
        return True  # re-set to the public password with a fresh salt
    return False


def activate_if_changed(paths: Paths, accounts: Accounts, audit: AuditLog, user: str | None = None) -> bool:
    """Grant the owner role once the temporary password has really been replaced.

    Fail-safe: any doubt (no record, locked account, still the shipped password) leaves the
    account without administrative rights.
    """
    info = load_first_access(paths)
    if info is None or (user is not None and user != info["user"]):
        return False
    account = accounts.get_user(info["user"])
    if account is None or account.locked or "nm-pending" not in account.groups:
        return False
    if still_temporary(paths, accounts, info):
        return False
    accounts.promote_pending(info["user"], "owner")
    audit.append(info["user"], "first-access.activated", info["user"], detail={"role": "owner"})
    return True


def setup_needed(paths: Paths, accounts: Accounts) -> bool:
    """The production wizard runs only when the image asks for it and no human account exists."""
    kind = load_build_info(paths).get("first_access", {}).get("kind")
    return kind == "first-run-wizard" and not accounts.list_users()


def setup_owner(paths: Paths, accounts: Accounts, audit: AuditLog, policy: Policy, username: str, password: str) -> None:
    if accounts.list_users():
        raise AccountError("an account already exists; first-run setup is closed")
    problems = check_password(password, policy.password, username)
    if problems:
        raise AccountError("password rejected: " + ", ".join(problems))
    accounts.create_user(username, "owner", password, force_change=False)
    audit.append("setup", "setup.owner-created", username, detail={"role": "owner"})
    assert rbac.BY_NAME["owner"].group in accounts.get_user(username).groups  # type: ignore[union-attr]
