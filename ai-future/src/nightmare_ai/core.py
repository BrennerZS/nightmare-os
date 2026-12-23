from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

RISKS = ("read", "change", "privileged")
FORBIDDEN_PREFIXES = ("security.disable", "audit.disable", "audit.clear", "policy.weaken", "shell.")
PARAM_RE = {"name": re.compile(r"^[a-z0-9@._+-]{1,64}$"), "text": re.compile(r"^[^\x00-\x1f]{1,200}$")}
GENESIS = "0" * 64


class ToolError(Exception):
    pass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    risk: str
    params: dict[str, str] = field(default_factory=dict)  # param -> kind in PARAM_RE
    argv: tuple[str, ...] = ()  # command template with {param} placeholders; never run through a shell
    handler: Callable[[dict], str] | None = None
    timeout: int = 20

    def __post_init__(self):
        if self.risk not in RISKS:
            raise ValueError(f"risk must be one of {RISKS}")
        if self.name.startswith(FORBIDDEN_PREFIXES):
            raise ValueError(f"tool name {self.name!r} is reserved: the assistant cannot disable security or run shells")
        if bool(self.argv) == bool(self.handler):
            raise ValueError("a tool needs exactly one of argv or handler")


class Audit:
    """Append-only hash-chained JSONL log (mode 0600)."""

    def __init__(self, path: Path):
        self.path = path

    def records(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text().splitlines() if x] if self.path.is_file() else []

    def append(self, **fields) -> dict:
        prev = self.records()
        rec = {"seq": len(prev) + 1, "ts": datetime.now(timezone.utc).isoformat(), **fields, "prev": prev[-1]["hash"] if prev else GENESIS}
        rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        return rec

    def verify(self) -> bool:
        prev = GENESIS
        for r in self.records():
            body = {k: v for k, v in r.items() if k != "hash"}
            if r["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != r["hash"]:
                return False
            prev = r["hash"]
        return True


class Registry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"duplicate tool {tool.name}")
        self.tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        if name not in self.tools:
            raise ToolError(f"unknown tool {name!r}")
        return self.tools[name]


class Executor:
    """Validates, authorizes, runs with a timeout, audits. `confirm` is a callable asking a human."""

    def __init__(self, registry: Registry, audit: Audit, actor_roles: set[str], confirm: Callable[[str], bool], run=subprocess.run):
        self.registry, self.audit, self.roles, self.confirm, self.run = registry, audit, actor_roles, confirm, run

    def _deny(self, tool: str, params: dict, why: str):
        self.audit.append(tool=tool, params=params, outcome="denied", reason=why)
        raise ToolError(why)

    def execute(self, name: str, params: dict | None = None) -> str:
        params = params or {}
        tool = self.registry.get(name)
        if set(params) != set(tool.params):
            self._deny(name, params, f"parameters must be exactly {sorted(tool.params)}")
        for k, kind in tool.params.items():
            if not isinstance(params[k], str) or not PARAM_RE[kind].match(params[k]) or params[k].startswith("-"):
                self._deny(name, params, f"invalid value for {k}")
        if tool.risk == "privileged" and not self.roles & {"owner", "admin"}:
            self._deny(name, params, "privileged tools need the owner or admin role")
        if tool.risk in ("change", "privileged") and not self.confirm(f"{tool.name} {params}: {tool.description}"):
            self._deny(name, params, "human confirmation refused")
        try:
            if tool.handler:
                out = tool.handler(params)
            else:
                cmd = [a.format(**params) for a in tool.argv]
                p = self.run(cmd, capture_output=True, text=True, timeout=tool.timeout, check=False)
                out = p.stdout if p.returncode == 0 else f"exit {p.returncode}: {p.stderr.strip()}"
        except subprocess.TimeoutExpired:
            self.audit.append(tool=name, params=params, outcome="timeout")
            raise ToolError(f"{name} timed out after {tool.timeout}s")
        except FileNotFoundError as e:
            self.audit.append(tool=name, params=params, outcome="missing-command")
            raise ToolError(f"command not available: {e.filename}")
        self.audit.append(tool=name, params=params, outcome="ok")
        return out


def default_registry() -> Registry:
    r = Registry()
    r.register(Tool("services.failed", "list failed systemd units", "read", argv=("systemctl", "--failed", "--no-legend", "--plain")))
    r.register(Tool("system.disk", "show disk usage", "read", argv=("df", "-h")))
    r.register(Tool("packages.query", "show an installed package", "read", {"name": "name"}, argv=("pacman", "-Qi", "--", "{name}")))
    r.register(Tool("packages.install", "install a package with pacman", "privileged", {"name": "name"}, argv=("pacman", "-S", "--needed", "--noconfirm", "--", "{name}"), timeout=900))
    return r


class Provider:
    def complete(self, messages: list[dict]) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class NullProvider(Provider):
    def complete(self, messages: list[dict]) -> str:
        return "No model provider is configured. Offline commands only: " + ", ".join(sorted(OFFLINE_INTENTS))


OFFLINE_INTENTS = {"failed services": "services.failed", "disk": "system.disk"}


def offline_intent(text: str) -> str | None:
    t = text.lower()
    return next((tool for phrase, tool in OFFLINE_INTENTS.items() if phrase in t), None)


class Memory:
    """User-controlled memory: nothing is stored unless the user asks; the user can list and forget."""

    def __init__(self, path: Path):
        self.path = path

    def _all(self) -> list[str]:
        return json.loads(self.path.read_text()) if self.path.is_file() else []

    def add(self, text: str) -> int:
        items = self._all() + [text.strip()]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(items, fh)
        return len(items)

    def list(self) -> list[str]:
        return self._all()

    def forget(self, index: int) -> None:
        items = self._all()
        del items[index - 1]
        self.path.write_text(json.dumps(items))
