"""Security policy (/etc/nightmare/policy.json). A policy file may only TIGHTEN the defaults."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SENSITIVE_BASELINE = frozenset(
    {"identity.manage", "identity.role", "mfa.reset", "audit.export", "policy.change", "session.elevate"}
)


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class PasswordPolicy:
    min_length: int = 12
    min_classes: int = 3
    max_repeat: int = 3
    difok: int = 5
    max_age_days: int = 180
    badwords: tuple[str, ...] = ("legion", "nightmare", "secret")


@dataclass(frozen=True)
class LockoutPolicy:
    deny: int = 3
    unlock_seconds: int = 600


@dataclass(frozen=True)
class MfaPolicy:
    totp_window: int = 1
    recent_seconds: int = 300
    required_for: frozenset[str] = SENSITIVE_BASELINE


@dataclass(frozen=True)
class SessionPolicy:
    elevated_ttl_seconds: int = 600
    idle_timeout_seconds: int = 900


@dataclass(frozen=True)
class Policy:
    password: PasswordPolicy = field(default_factory=PasswordPolicy)
    lockout: LockoutPolicy = field(default_factory=LockoutPolicy)
    mfa: MfaPolicy = field(default_factory=MfaPolicy)
    sessions: SessionPolicy = field(default_factory=SessionPolicy)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["mfa"]["required_for"] = sorted(self.mfa.required_for)
        data["password"]["badwords"] = list(self.password.badwords)
        return {"schema": 1, **data}


DEFAULT_POLICY = Policy()


def _section(data: dict, name: str, known: set[str]) -> dict:
    section = data.get(name, {})
    if not isinstance(section, dict):
        raise PolicyError(f"{name} must be an object")
    unknown = set(section) - known
    if unknown:
        raise PolicyError(f"unknown key(s) in {name}: {', '.join(sorted(unknown))}")
    return section


def _int(section: dict, key: str, default: int, low: int | None = None, high: int | None = None) -> int:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise PolicyError(f"{key} must be an integer")
    if low is not None and value < low:
        raise PolicyError(f"{key}={value} is weaker than the allowed floor {low}")
    if high is not None and value > high:
        raise PolicyError(f"{key}={value} is weaker than the allowed ceiling {high}")
    return value


def policy_from_dict(data: dict) -> Policy:
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise PolicyError("policy must be an object with schema=1")
    unknown = set(data) - {"schema", "password", "lockout", "mfa", "sessions"}
    if unknown:
        raise PolicyError(f"unknown top-level key(s): {', '.join(sorted(unknown))}")
    d = DEFAULT_POLICY
    pw = _section(data, "password", {"min_length", "min_classes", "max_repeat", "difok", "max_age_days", "badwords"})
    badwords = pw.get("badwords", list(d.password.badwords))
    if not isinstance(badwords, list) or not all(isinstance(w, str) and w for w in badwords):
        raise PolicyError("badwords must be a list of non-empty strings")
    words = tuple(sorted({w.lower() for w in badwords} | set(d.password.badwords)))
    lo = _section(data, "lockout", {"deny", "unlock_seconds"})
    mf = _section(data, "mfa", {"totp_window", "recent_seconds", "required_for"})
    se = _section(data, "sessions", {"elevated_ttl_seconds", "idle_timeout_seconds"})
    required = mf.get("required_for", sorted(SENSITIVE_BASELINE))
    if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
        raise PolicyError("required_for must be a list of strings")
    missing = SENSITIVE_BASELINE - set(required)
    if missing:
        raise PolicyError(f"required_for may not drop baseline operations: {', '.join(sorted(missing))}")
    return Policy(
        PasswordPolicy(
            _int(pw, "min_length", d.password.min_length, low=d.password.min_length),
            _int(pw, "min_classes", d.password.min_classes, low=d.password.min_classes, high=4),
            _int(pw, "max_repeat", d.password.max_repeat, low=1, high=d.password.max_repeat),
            _int(pw, "difok", d.password.difok, low=d.password.difok),
            _int(pw, "max_age_days", d.password.max_age_days, low=1, high=d.password.max_age_days),
            words,
        ),
        LockoutPolicy(
            _int(lo, "deny", d.lockout.deny, low=1, high=d.lockout.deny),
            _int(lo, "unlock_seconds", d.lockout.unlock_seconds, low=d.lockout.unlock_seconds),
        ),
        MfaPolicy(
            _int(mf, "totp_window", d.mfa.totp_window, low=0, high=d.mfa.totp_window),
            _int(mf, "recent_seconds", d.mfa.recent_seconds, low=1, high=d.mfa.recent_seconds),
            frozenset(required),
        ),
        SessionPolicy(
            _int(se, "elevated_ttl_seconds", d.sessions.elevated_ttl_seconds, low=1, high=d.sessions.elevated_ttl_seconds),
            _int(se, "idle_timeout_seconds", d.sessions.idle_timeout_seconds, low=1, high=d.sessions.idle_timeout_seconds),
        ),
    )


def load_policy(path: Path) -> Policy:
    """Missing file -> defaults. Present but invalid -> PolicyError (never silently weaker)."""
    path = Path(path)
    if not path.is_file():
        return DEFAULT_POLICY
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise PolicyError(f"{path}: not valid JSON: {exc}") from exc
    return policy_from_dict(data)
