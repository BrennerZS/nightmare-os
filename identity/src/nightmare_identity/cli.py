"""Command line: ``nightmare`` (public information) and ``nightmare-owner`` (the Owner Console)."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from . import __version__, firstrun, i18n, rbac
from .accounts import Accounts, AccountError, Runner, default_runner
from .audit import AuditLog
from .issue import render_banner
from .modules import MODULES
from .passwords import check_password, generate_temp_password
from .ids import ID_RE, IdRegistry
from .paths import Paths
from .policy import DEFAULT_POLICY, Policy, PolicyError, load_policy
from .sessions import Sessions
from .totp import GoogleAuthFile, b32encode, otpauth_uri

EMAIL_RE = re.compile(r"^[a-z0-9._+-]{1,64}@[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+$")
MFA_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,31}$")


class Prompter:
    """Console input/output. Tests replace it with a scripted one."""

    def ask(self, prompt: str) -> str:
        return input(prompt)

    def secret(self, prompt: str) -> str:
        return getpass.getpass(prompt)


@dataclass
class Context:
    paths: Paths
    policy: Policy
    audit: AuditLog
    accounts: Accounts
    sessions: Sessions
    prompter: Prompter
    lang: str
    clock: Callable[[], float]
    out: TextIO
    runner: Runner
    euid: int
    actor: str
    actor_uid: int
    actor_role: rbac.Role | None
    env: dict[str, str] = field(default_factory=dict)

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def msg(self, key: str, **kw: object) -> str:
        return i18n.t(key, self.lang, **kw)


def write_private(path: Path, text: str, mode: int = 0o400) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def mfa_path(paths: Paths, user: str) -> Path:
    if not MFA_NAME_RE.match(user) or ".." in user:
        raise AccountError(f"invalid user name for an MFA file: {user!r}")
    return paths.mfa_dir / f"{user}.totp"


def read_loginuid() -> int | None:
    """Audit login UID of this process: set once at login by pam_loginuid and not changeable by the user."""
    try:
        value = int(Path("/proc/self/loginuid").read_text().strip())
    except (OSError, ValueError):
        return None
    return None if value in (4294967295, -1) else value


def detect_actor(paths: Paths, euid: int, uid: int, env: dict[str, str], loginuid: int | None = None) -> tuple[str, int]:
    """Who is really asking.

    The kernel's login UID wins when present: SUDO_UID is only an environment variable, and
    ``sudo env SUDO_UID=0 ...`` would forge it. It is the fallback where no login UID exists (tests, containers).
    """
    if euid == 0 and loginuid is not None:
        real = loginuid
    elif euid == 0 and env.get("SUDO_UID", "").isdigit():
        real = int(env["SUDO_UID"])
    else:
        real = uid
    if paths.passwd.is_file():
        for line in paths.passwd.read_text(encoding="utf-8").splitlines():
            parts = line.split(":")
            if len(parts) == 7 and parts[2] == str(real):
                return parts[0], real
    return ("root" if real == 0 else f"uid{real}"), real


def build_context(args: argparse.Namespace, env: dict[str, str], prompter: Prompter, clock: Callable[[], float], runner: Runner, euid: int, uid: int, out: TextIO, loginuid: int | None = None) -> Context:
    paths = Paths(Path(getattr(args, "root", "/") or "/"))
    policy = load_policy(paths.policy_file)
    accounts = Accounts(paths, runner)
    actor, actor_uid = detect_actor(paths, euid, uid, env, loginuid)
    if actor == "root":
        role: rbac.Role | None = rbac.BY_NAME["owner"]
    else:
        user = accounts.get_user(actor)
        role = rbac.role_for_groups(set(user.groups)) if user else None
    return Context(
        paths=paths,
        policy=policy,
        audit=AuditLog(paths.audit_log, clock),
        accounts=accounts,
        sessions=Sessions(paths, policy.sessions, policy.mfa.recent_seconds, clock),
        prompter=prompter,
        lang=i18n.pick_language(env),
        clock=clock,
        out=out,
        runner=runner,
        euid=euid,
        actor=actor,
        actor_uid=actor_uid,
        actor_role=role,
        env=env,
    )


# ------------------------------------------------------------------ authorization


def second_factor(ctx: Context) -> bool | None:
    """True = verified now or recently, False = failed, None = no factor enrolled."""
    if ctx.sessions.mfa_recent_ok(ctx.actor_uid):
        return True
    path = mfa_path(ctx.paths, ctx.actor)
    if not path.is_file():
        return None
    ga = GoogleAuthFile.parse(path.read_text(encoding="utf-8"))
    for _ in range(3):
        code = ctx.prompter.secret(ctx.msg("owner.mfa_prompt"))
        method = ga.verify(code, ctx.clock())
        if method:
            write_private(path, ga.render())
            ctx.sessions.mark_mfa(ctx.actor_uid, ctx.actor)
            ctx.audit.append(ctx.actor, "mfa.verify", ctx.actor, detail={"method": method})
            return True
        ctx.audit.append(ctx.actor, "mfa.verify", ctx.actor, "fail")
    return False


def authorize(ctx: Context, permission: str, target: str | None = None) -> bool:
    if ctx.euid != 0 and permission != "system.status":
        ctx.say(ctx.msg("owner.need_root"))
        return False
    if not rbac.allowed(ctx.actor_role, permission):
        ctx.say(ctx.msg("owner.denied", role=ctx.actor_role.name if ctx.actor_role else "none", perm=permission))
        ctx.audit.append(ctx.actor, permission, target, "denied", {"reason": "role"})
        return False
    if permission in ctx.policy.mfa.required_for:
        gate = second_factor(ctx)
        if gate is None:
            ctx.say(ctx.msg("owner.mfa_required"))
            ctx.audit.append(ctx.actor, permission, target, "denied", {"reason": "no-mfa-enrolled"})
            return False
        if gate is False:
            ctx.say(ctx.msg("owner.mfa_failed"))
            ctx.audit.append(ctx.actor, permission, target, "denied", {"reason": "mfa-failed"})
            return False
    return True


def confirm(ctx: Context, phrase: str, permission: str, target: str | None) -> bool:
    answer = ctx.prompter.ask(f"Type '{phrase}' to confirm: ")
    if answer.strip() != phrase:
        ctx.say(ctx.msg("owner.confirm_failed"))
        ctx.audit.append(ctx.actor, permission, target, "cancelled", {"reason": "confirmation"})
        return False
    return True


# ------------------------------------------------------------------ owner commands


def cmd_status(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "system.status"):
        return 1
    info = firstrun.load_build_info(ctx.paths)
    try:
        mfa = mfa_path(ctx.paths, ctx.actor).is_file()
    except (AccountError, OSError):
        mfa = False
    role = ctx.actor_role.name if ctx.actor_role else "none"
    ctx.say(f"user: {ctx.actor}   role: {role}   totp: {'enrolled' if mfa else 'not enrolled or not readable'}")
    ctx.say(f"edition: {info.get('edition', '?')}   version: {info.get('version', __version__)}")
    try:
        chain = ctx.audit.verify()
        ctx.say(f"audit log: {chain.count} records, chain {'ok' if chain.ok else 'BROKEN: ' + chain.reason}")
    except OSError:
        ctx.say("audit log: not readable by this user (use sudo nightmare-owner audit verify)")
    return 0


def _user_row(ctx: Context, u) -> str:
    enrolled = MFA_NAME_RE.match(u.name) and mfa_path(ctx.paths, u.name).is_file()
    nid = IdRegistry(ctx.paths).ensure(u.name)
    return f"{u.name:<20}{u.uid:<8}{u.role or '-':<10}{'yes' if u.locked else 'no':<8}{'yes' if u.password_changed else 'no':<12}{'yes' if enrolled else 'no':<6}{nid}"


def cmd_gui(ctx: Context, args: argparse.Namespace) -> int:
    """Read-only visual overview. Authorization (role + MFA) happens here, in the terminal, before the server starts."""
    for perm in ("identity.list", "audit.read"):
        if not authorize(ctx, perm):
            return 1
    from .consolegui import make_server

    srv, tok = make_server(ctx, port=args.port)
    url = f"http://127.0.0.1:{srv.server_address[1]}/{tok}/"
    ctx.audit.append(ctx.actor, "console.gui", None, "ok", {})
    ctx.say(f"Owner Console (somente leitura) em {url}\nCtrl+C encerra. Acessível apenas neste computador.")
    if not args.no_open:
        opener = shutil.which("xdg-open")
        user = ctx.env.get("SUDO_USER")
        if opener and user and ctx.euid == 0:
            subprocess.Popen(["runuser", "-u", user, "--", opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603,S607
        elif opener:
            subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_app(ctx: Context, args: argparse.Namespace) -> int:
    """The Owner Console as a desktop window. Runs as the logged-in user; data and changes go through pkexec."""
    from nightmare_app.window import open_app

    from .consolegui import make_server, pkexec_owner

    srv, tok = make_server(admin=pkexec_owner)
    return open_app(srv, tok, "Painel do Dono", [("Contas", "#goto-users"), ("Auditoria", "#goto-audit")], "preferences-system-privacy")


def cmd_overview(ctx: Context, args: argparse.Namespace) -> int:
    buf, ctx.out = ctx.out, sys.stderr  # refusals go to stderr, stdout carries only JSON
    allowed = all(authorize(ctx, perm) for perm in ("identity.list", "audit.read"))
    ctx.out = buf
    if not allowed:
        ctx.say(json.dumps({"error": "Sua conta não tem permissão para ver o painel."}, ensure_ascii=False))
        return 1
    from .consolegui import overview

    data = overview(ctx)
    data["has_owner"] = bool(ctx.accounts.owners())
    ctx.say(json.dumps(data, ensure_ascii=False))
    return 0


def cmd_claim(ctx: Context, args: argparse.Namespace) -> int:
    """Creates the first owner account of this machine. The password arrives on stdin, typed by the person;
    the image ships no owner account and no owner password."""
    def fail(message: str) -> int:
        ctx.say(json.dumps({"error": message}, ensure_ascii=False))
        return 1

    if ctx.euid != 0 or ctx.actor_role is None or not ctx.actor_role.sudo:
        return fail("Somente um administrador deste computador pode criar a conta de dono.")
    if ctx.accounts.owners():
        return fail("Este computador já tem uma conta de dono.")
    try:
        data = json.loads(args.stdin.read(2000))
        name, email, password = str(data["name"]).strip(), str(data["email"]).strip().lower(), str(data["password"])
    except (ValueError, KeyError, TypeError):
        return fail("Dados incompletos.")
    if not EMAIL_RE.match(email):
        return fail("E-mail inválido.")
    problems = check_password(password, ctx.policy.password, name)
    if problems:
        return fail(" ".join(i18n.t(f"pw.{p}", ctx.lang, n=ctx.policy.password.min_length) for p in problems))
    try:
        ctx.accounts.create_user(name, "owner", password, force_change=False)
        ctx.accounts.add_login_email(name, email)
    except AccountError as exc:
        return fail(str(exc))
    ctx.audit.append(ctx.actor, "owner.claim", name, detail={"role": "owner"})
    ctx.say(json.dumps({"ok": True, "name": name}))
    return 0


def cmd_users_list(ctx: Context, args: argparse.Namespace) -> int:
    """Paged on purpose: a long directory must not flood the terminal. Details come from `users show`."""
    if not authorize(ctx, "identity.list"):
        return 1
    users = ctx.accounts.list_users()
    limit = max(1, int(getattr(args, "limit", 20)))
    offset = max(0, int(getattr(args, "offset", 0)))
    ctx.say(f"{'USER':<20}{'UID':<8}{'ROLE':<10}{'LOCKED':<8}{'PW CHANGED':<12}{'MFA':<6}NIGHTMARE ID")
    for u in users[offset : offset + limit]:
        ctx.say(_user_row(ctx, u))
    if offset + limit < len(users):
        ctx.say(f"-- showing {offset + 1}-{offset + limit} of {len(users)}; next page: users list --offset {offset + limit}")
    return 0


def cmd_users_show(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "identity.list", args.name):
        return 1
    user = ctx.accounts.get_user(args.name)
    if user is None:
        ctx.say(f"no such user: {args.name}")
        return 1
    ctx.say(f"{'USER':<20}{'UID':<8}{'ROLE':<10}{'LOCKED':<8}{'PW CHANGED':<12}{'MFA':<6}NIGHTMARE ID")
    ctx.say(_user_row(ctx, user))
    ctx.say(f"groups: {', '.join(sorted(user.groups)) or '-'}")
    ctx.say(f"nightmare id: {IdRegistry(ctx.paths).ensure(user.name)}")
    ctx.say(f"identity address (planned, no mail service yet): {IdRegistry.address(user.name)}")
    return 0


def cmd_ids_ensure(ctx: Context, args: argparse.Namespace) -> int:
    """Boot-time helper (nightmare-ids.service): gives every human account its Nightmare ID. Creates nothing else."""
    reg = IdRegistry(ctx.paths)
    for u in ctx.accounts.list_users():
        ctx.accounts.tag_login_id(u.name, reg.ensure(u.name))
    return 0


def cmd_users_find_id(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "identity.list"):
        return 1
    if not ID_RE.match(args.nid):
        ctx.say("not a valid Nightmare ID (format NM-XXXX-XXXX-XXXX)")
        return 1
    name = IdRegistry(ctx.paths).find(args.nid)
    ctx.say(name if name else "no active account has this ID")
    return 0 if name else 1


def cmd_users_add(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "identity.manage", args.name):
        return 1
    if args.role == "owner" and not rbac.allowed(ctx.actor_role, "identity.role"):
        ctx.say(ctx.msg("owner.denied", role=ctx.actor_role.name if ctx.actor_role else "none", perm="identity.role"))
        return 1
    if not confirm(ctx, f"ADD {args.name} AS {args.role}", "identity.manage", args.name):
        return 1
    temp = generate_temp_password()
    try:
        ctx.accounts.create_user(args.name, args.role, temp, force_change=True)
    except AccountError as exc:
        ctx.say(f"error: {exc}")
        ctx.audit.append(ctx.actor, "users.add", args.name, "error", {"reason": str(exc)[:120]})
        return 1
    ctx.audit.append(ctx.actor, "users.add", args.name, detail={"role": args.role})
    ctx.say(f"created {args.name} ({args.role}). Temporary password (shown once, must be changed at first login): {temp}")
    return 0


def _simple_account_command(ctx: Context, args: argparse.Namespace, *, action: str, permission: str, phrase: str, do: Callable[[], None], detail: dict | None = None) -> int:
    if not authorize(ctx, permission, args.name):
        return 1
    if not confirm(ctx, phrase, permission, args.name):
        return 1
    try:
        do()
    except AccountError as exc:
        ctx.say(f"error: {exc}")
        ctx.audit.append(ctx.actor, action, args.name, "error", {"reason": str(exc)[:120]})
        return 1
    ctx.audit.append(ctx.actor, action, args.name, detail=detail or {})
    ctx.say(ctx.msg("owner.done"))
    return 0


def cmd_users_role(ctx: Context, args: argparse.Namespace) -> int:
    return _simple_account_command(ctx, args, action="users.role", permission="identity.role", phrase=f"ROLE {args.name} {args.role}", do=lambda: ctx.accounts.set_role(args.name, args.role), detail={"role": args.role})


def cmd_users_lock(ctx: Context, args: argparse.Namespace) -> int:
    return _simple_account_command(ctx, args, action="users.lock", permission="identity.manage", phrase=f"LOCK {args.name}", do=lambda: ctx.accounts.lock(args.name))


def cmd_users_unlock(ctx: Context, args: argparse.Namespace) -> int:
    return _simple_account_command(ctx, args, action="users.unlock", permission="identity.manage", phrase=f"UNLOCK {args.name}", do=lambda: ctx.accounts.unlock(args.name))


def cmd_users_delete(ctx: Context, args: argparse.Namespace) -> int:
    return _simple_account_command(ctx, args, action="users.delete", permission="identity.manage", phrase=f"DELETE {args.name}", do=lambda: ctx.accounts.delete_user(args.name, args.remove_home), detail={"remove_home": bool(args.remove_home)})


def cmd_mfa_status(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "mfa.self"):
        return 1
    totp_on = mfa_path(ctx.paths, ctx.actor).is_file()
    u2f_on = ctx.paths.u2f_mappings.is_file() and any(line.split(":", 1)[0] == ctx.actor for line in ctx.paths.u2f_mappings.read_text(encoding="utf-8").splitlines())
    ctx.say(f"TOTP: {'enrolled' if totp_on else 'not enrolled'}   FIDO2: {'enrolled' if u2f_on else 'not enrolled'}")
    return 0


def cmd_mfa_enroll(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "mfa.self"):
        return 1
    path = mfa_path(ctx.paths, ctx.actor)
    if path.is_file():
        ctx.say("a TOTP secret already exists for this account; ask an owner to run 'mfa reset' first")
        return 1
    ga = GoogleAuthFile.create()
    secret = ga.secret_b32
    ctx.say("Add this account to your authenticator app:")
    ctx.say(f"  secret : {secret}")
    ctx.say(f"  uri    : {otpauth_uri(secret, ctx.actor)}")
    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", otpauth_uri(secret, ctx.actor)], check=False)
    ctx.say("Recovery codes (each works once; store them offline, they are not shown again):")
    for code in ga.scratch_codes:
        ctx.say(f"  {code}")
    code = ctx.prompter.secret(ctx.msg("owner.mfa_prompt"))
    confirmed = GoogleAuthFile.parse(ga.render())
    if confirmed.verify(code, ctx.clock()) != "totp":
        ctx.say(ctx.msg("owner.mfa_failed") + "; nothing was saved")
        ctx.audit.append(ctx.actor, "mfa.enroll", ctx.actor, "fail")
        return 1
    write_private(path, confirmed.render())  # the confirmation code is recorded as used (no replay)
    ctx.audit.append(ctx.actor, "mfa.enroll", ctx.actor, detail={"method": "totp"})
    ctx.say(ctx.msg("owner.done"))
    return 0


def cmd_mfa_fido2(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "mfa.self"):
        return 1
    tool = shutil.which("pamu2fcfg")
    if tool is None and not args.tool:
        ctx.say("pamu2fcfg is not installed (package pam-u2f)")
        return 1
    mapping = ctx.paths.u2f_mappings
    lines = mapping.read_text(encoding="utf-8").splitlines() if mapping.is_file() else []
    has_line = any(line.split(":", 1)[0] == ctx.actor for line in lines)
    cmd = [args.tool or tool, "--username", ctx.actor, "--origin", "pam://nightmare", "--appid", "pam://nightmare"]
    if has_line:
        cmd.append("--nouser")
    ctx.say("Touch your security key when it blinks...")
    proc = ctx.runner(cmd, None)
    out = proc.stdout.strip()
    if proc.returncode != 0 or not out:
        ctx.say("FIDO2 enrolment failed: " + (proc.stderr.strip() or "no output"))
        ctx.audit.append(ctx.actor, "mfa.enroll", ctx.actor, "fail", {"method": "fido2"})
        return 1
    if has_line:
        lines = [line + out if line.split(":", 1)[0] == ctx.actor else line for line in lines]
    else:
        lines.append(out)
    write_private(mapping, "\n".join(lines) + "\n", 0o644)
    ctx.audit.append(ctx.actor, "mfa.enroll", ctx.actor, detail={"method": "fido2"})
    ctx.say(ctx.msg("owner.done"))
    return 0


def cmd_mfa_reset(ctx: Context, args: argparse.Namespace) -> int:
    path = mfa_path(ctx.paths, args.name)  # validates the name before anything is asked or touched
    if not authorize(ctx, "mfa.reset", args.name):
        return 1
    if not confirm(ctx, f"RESET {args.name}", "mfa.reset", args.name):
        return 1
    removed = []
    if path.is_file():
        path.unlink()
        removed.append("totp")
    mapping = ctx.paths.u2f_mappings
    if mapping.is_file():
        kept = [line for line in mapping.read_text(encoding="utf-8").splitlines() if line.split(":", 1)[0] != args.name]
        if len(kept) != len(mapping.read_text(encoding="utf-8").splitlines()):
            write_private(mapping, "\n".join(kept) + ("\n" if kept else ""), 0o644)
            removed.append("fido2")
    ctx.audit.append(ctx.actor, "mfa.reset", args.name, detail={"removed": removed})
    ctx.say(ctx.msg("owner.done") + (f" ({', '.join(removed)})" if removed else " (nothing was enrolled)"))
    return 0


def cmd_audit_show(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "audit.read"):
        return 1
    for rec in ctx.audit.read()[-args.n :]:
        ctx.say(f"{rec['seq']:>5} {rec['ts']} {rec['actor']:<12} {rec['action']:<24} {rec['target'] or '-':<14} {rec['outcome']}")
    return 0


def cmd_audit_verify(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "audit.read"):
        return 1
    anchor = AuditLog.read_anchor(ctx.paths.audit_anchor)
    result = ctx.audit.verify(expected_head=anchor)
    if result.ok:
        ctx.say(f"audit chain ok: {result.count} records" + (" (matches the anchored head)" if anchor else " (no anchor recorded)"))
        return 0
    ctx.say(f"AUDIT CHAIN BROKEN at line {result.first_bad_line}: {result.reason}")
    return 2


def cmd_audit_anchor(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "audit.read"):
        return 1
    seq, digest = ctx.audit.write_anchor(ctx.paths.audit_anchor)
    ctx.say(f"anchored head: record {seq}, hash {digest}  (copy this value somewhere else to detect tail truncation)")
    return 0


def cmd_audit_export(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "audit.export", args.file):
        return 1
    if not confirm(ctx, "EXPORT AUDIT", "audit.export", args.file):
        return 1
    fd = os.open(args.file, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)  # never follows a symlink, never overwrites
    with os.fdopen(fd, "wb") as dst, open(ctx.paths.audit_log, "rb") as src:
        shutil.copyfileobj(src, dst)
    ctx.audit.append(ctx.actor, "audit.export", args.file)
    ctx.say(ctx.msg("owner.done"))
    return 0


def cmd_policy_show(ctx: Context, args: argparse.Namespace) -> int:
    if not authorize(ctx, "policy.read"):
        return 1
    ctx.say(json.dumps(ctx.policy.to_dict(), indent=2, sort_keys=True))
    return 0


def cmd_session(ctx: Context, args: argparse.Namespace) -> int:
    if args.action == "start":
        if not authorize(ctx, "session.elevate"):
            return 1
        ctx.sessions.open(ctx.actor_uid, ctx.actor)
        ctx.sessions.mark_mfa(ctx.actor_uid, ctx.actor)
        ctx.audit.append(ctx.actor, "session.start", ctx.actor)
        ctx.say(f"elevated session open for {ctx.policy.sessions.elevated_ttl_seconds}s (idle limit {ctx.policy.sessions.idle_timeout_seconds}s)")
    elif args.action == "end":
        ctx.sessions.close(ctx.actor_uid)
        ctx.audit.append(ctx.actor, "session.end", ctx.actor)
        ctx.say(ctx.msg("owner.done"))
    else:
        s = ctx.sessions.get(ctx.actor_uid)
        ctx.say("no elevated session" if s is None else f"elevated session for {s.user}; second factor {'recent' if ctx.sessions.mfa_recent_ok(ctx.actor_uid) else 'not recent'}")
    return 0


def cmd_session_hook(ctx: Context, args: argparse.Namespace) -> int:
    """Called by PAM at session open. Never fails a login."""
    if ctx.env.get("PAM_TYPE", "open_session") != "open_session" or ctx.euid != 0:
        return 0
    user = ctx.env.get("PAM_USER")
    try:
        firstrun.activate_if_changed(ctx.paths, ctx.accounts, ctx.audit, user)
    except Exception as exc:  # noqa: BLE001 - a PAM hook must never break the login
        print(f"nightmare session hook: {exc}", file=sys.stderr)
    return 0


def cmd_setup(ctx: Context, args: argparse.Namespace) -> int:
    needed = firstrun.setup_needed(ctx.paths, ctx.accounts)
    if args.needed:
        return 0 if needed else 1
    if ctx.euid != 0:
        ctx.say(ctx.msg("owner.need_root"))
        return 1
    if not needed:
        ctx.say("first-run setup is not needed")
        return 0
    ctx.say("NIGHTMARE OS first-run setup: create the owner account.")
    ctx.say("Live boot without persistence forgets this account at reboot.")
    from .accounts import USERNAME_RE

    while True:
        name = ctx.prompter.ask("owner user name: ").strip()
        if USERNAME_RE.match(name):
            break
        ctx.say("use lowercase letters, digits, '_' and '-'")
    while True:
        first = ctx.prompter.secret("new password: ")
        problems = check_password(first, ctx.policy.password, name)
        if problems:
            ctx.say("; ".join(i18n.t(f"pw.{p}", ctx.lang, n=getattr(ctx.policy.password, "min_length", 12)) for p in problems))
            continue
        if ctx.prompter.secret("repeat password: ") != first:
            ctx.say("passwords differ")
            continue
        break
    try:
        firstrun.setup_owner(ctx.paths, ctx.accounts, ctx.audit, ctx.policy, name, first)
    except AccountError as exc:
        ctx.say(f"error: {exc}")
        return 1
    ctx.say(f"owner account '{name}' created. Log in, then run: sudo nightmare-owner mfa enroll")
    return 0


# ------------------------------------------------------------------ public commands


def cmd_banner(ctx: Context, args: argparse.Namespace) -> int:
    info = firstrun.load_build_info(ctx.paths)
    try:
        cmdline = ctx.paths.cmdline.read_text(encoding="utf-8")
    except OSError:
        cmdline = ""
    text = render_banner(info, cmdline, ctx.lang, color=not args.no_color, has_accounts=bool(ctx.accounts.list_users()))
    if args.write:
        target = Path(args.write)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
    else:
        ctx.out.write(text)
    return 0


def cmd_about(ctx: Context, args: argparse.Namespace) -> int:
    info = firstrun.load_build_info(ctx.paths)
    ctx.say(f"{info.get('product', 'NIGHTMARE OS')} {info.get('version', __version__)} ({info.get('edition', '?')} edition)")
    ctx.say("NIGHTMARE OS - BUILD FROM ZERO. ENGINEER EVERYTHING.")
    ctx.say(str(info.get("ai", "NIGHTMARE AI - PLANNED / NOT INSTALLED")).replace("\u2014", "-"))
    return 0


def cmd_modules(ctx: Context, args: argparse.Namespace) -> int:
    for m in MODULES:
        ctx.say(f"{m.name:<14}{m.status:<9}{m.note}")
    return 0


# ------------------------------------------------------------------ parsers


def owner_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="nightmare-owner", description="Nightmare OS Owner Console")
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(func=cmd_status)
    g = sub.add_parser("gui", help="visual overview (read-only, 127.0.0.1)")
    g.add_argument("--no-open", action="store_true")
    g.add_argument("--port", type=int, default=0)
    g.set_defaults(func=cmd_gui)
    sub.add_parser("app", help="abre o Painel do Dono em janela propria").set_defaults(func=cmd_app)
    sub.add_parser("overview", help="dados do painel em JSON (usado pelo app)").set_defaults(func=cmd_overview)
    sub.add_parser("claim", help="cria a primeira conta de dono (JSON pela entrada padrao)").set_defaults(func=cmd_claim, stdin=sys.stdin)
    users = sub.add_parser("users").add_subparsers(dest="sub", required=True)
    ul = users.add_parser("list")
    ul.add_argument("--limit", type=int, default=20)
    ul.add_argument("--offset", type=int, default=0)
    ul.set_defaults(func=cmd_users_list)
    us = users.add_parser("show")
    us.add_argument("name")
    us.set_defaults(func=cmd_users_show)
    sub.add_parser("ids", help="ensure Nightmare IDs exist (used at boot)").add_subparsers(dest="ids_cmd", required=True).add_parser("ensure").set_defaults(func=cmd_ids_ensure)
    fi = users.add_parser("find-id")
    fi.add_argument("nid")
    fi.set_defaults(func=cmd_users_find_id)
    a = users.add_parser("add")
    a.add_argument("name")
    a.add_argument("--role", required=True, choices=rbac.ASSIGNABLE)
    a.set_defaults(func=cmd_users_add)
    r = users.add_parser("role")
    r.add_argument("name")
    r.add_argument("role", choices=rbac.ASSIGNABLE)
    r.set_defaults(func=cmd_users_role)
    for name, fn in (("lock", cmd_users_lock), ("unlock", cmd_users_unlock)):
        s = users.add_parser(name)
        s.add_argument("name")
        s.set_defaults(func=fn)
    d = users.add_parser("delete")
    d.add_argument("name")
    d.add_argument("--remove-home", action="store_true")
    d.set_defaults(func=cmd_users_delete)
    mfa = sub.add_parser("mfa").add_subparsers(dest="sub", required=True)
    mfa.add_parser("status").set_defaults(func=cmd_mfa_status)
    mfa.add_parser("enroll").set_defaults(func=cmd_mfa_enroll)
    f = mfa.add_parser("fido2-enroll")
    f.add_argument("--tool", help=argparse.SUPPRESS)
    f.set_defaults(func=cmd_mfa_fido2)
    rs = mfa.add_parser("reset")
    rs.add_argument("name")
    rs.set_defaults(func=cmd_mfa_reset)
    audit = sub.add_parser("audit").add_subparsers(dest="sub", required=True)
    sh = audit.add_parser("show")
    sh.add_argument("-n", type=int, default=20)
    sh.set_defaults(func=cmd_audit_show)
    audit.add_parser("verify").set_defaults(func=cmd_audit_verify)
    audit.add_parser("anchor").set_defaults(func=cmd_audit_anchor)
    ex = audit.add_parser("export")
    ex.add_argument("file")
    ex.set_defaults(func=cmd_audit_export)
    sub.add_parser("policy").set_defaults(func=cmd_policy_show)
    se = sub.add_parser("session")
    se.add_argument("action", choices=("start", "end", "status"))
    se.set_defaults(func=cmd_session)
    sub.add_parser("session-hook").set_defaults(func=cmd_session_hook)
    su = sub.add_parser("setup")
    su.add_argument("--needed", action="store_true", help="exit 0 if first-run setup is needed, 1 otherwise")
    su.add_argument("--console", action="store_true")
    su.set_defaults(func=cmd_setup)
    return p


def public_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="nightmare", description="NIGHTMARE OS - BUILD FROM ZERO. ENGINEER EVERYTHING.")
    p.add_argument("--root", default="/", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("banner", help="render the login banner")
    b.add_argument("--write", help="write to this file instead of stdout")
    b.add_argument("--no-color", action="store_true")
    b.set_defaults(func=cmd_banner)
    sub.add_parser("about").set_defaults(func=cmd_about)
    sub.add_parser("modules", help="honest status of every module").set_defaults(func=cmd_modules)
    return p


def main(
    argv: list[str] | None = None,
    *,
    prog: str = "nightmare-owner",
    env: dict[str, str] | None = None,
    prompter: Prompter | None = None,
    clock: Callable[[], float] = time.time,
    runner: Runner = default_runner,
    euid: int | None = None,
    uid: int | None = None,
    out: TextIO | None = None,
    loginuid: int | None | object = None,
) -> int:
    parser = public_parser() if prog == "nightmare" else owner_parser()
    args = parser.parse_args(argv)
    env = dict(os.environ) if env is None else env
    if args.cmd == "session-hook":
        args.root = "/"  # the PAM hook never honours a caller-supplied root
    try:
        ctx = build_context(args, env, prompter or Prompter(), clock, runner, os.geteuid() if euid is None else euid, os.getuid() if uid is None else uid, out or sys.stdout, loginuid=read_loginuid() if (euid is None and loginuid is None) else loginuid)  # type: ignore[arg-type]
    except PolicyError as exc:
        print(f"policy error (refusing to run with an unreadable or weakened policy): {exc}", file=sys.stderr)
        return 2
    try:
        return int(args.func(ctx, args))
    except (AccountError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
