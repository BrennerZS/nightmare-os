"""Password quality checks. Approximates the pam_pwquality settings in the image."""

from __future__ import annotations

from .policy import PasswordPolicy

PUBLIC_PASSWORDS = frozenset({"legion"})


def character_classes(password: str) -> int:
    return sum(
        (
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        )
    )


def longest_run(password: str) -> int:
    best = run = 0
    prev = ""
    for char in password:
        run = run + 1 if char == prev else 1
        prev = char
        best = max(best, run)
    return best


def check_password(password: str, policy: PasswordPolicy, username: str | None = None, old: str | None = None) -> list[str]:
    """Return violation codes (empty list = acceptable)."""
    problems: list[str] = []
    lowered = password.lower()
    if any(ord(c) < 32 or ord(c) == 127 for c in password):
        problems.append("control-chars")
    if len(password) < policy.min_length:
        problems.append("too-short")
    if character_classes(password) < policy.min_classes:
        problems.append("too-few-classes")
    if longest_run(password) > policy.max_repeat:
        problems.append("too-many-repeats")
    if username and len(username) >= 3 and username.lower() in lowered:
        problems.append("contains-username")
    if lowered in PUBLIC_PASSWORDS:
        problems.append("public-password")
    elif any(word in lowered for word in policy.badwords):
        problems.append("contains-badword")
    if old is not None:
        new_chars = {c for c in password if c not in old}
        if len(new_chars) < policy.difok:
            problems.append("too-similar-to-old")
    return problems


def generate_temp_password(length: int = 20) -> str:
    """Random temporary password: all four character classes, no look-alike characters."""
    import secrets
    import string

    if length < 16:
        raise ValueError("temporary passwords must be at least 16 characters")
    classes = [
        string.ascii_lowercase.replace("l", ""),
        string.ascii_uppercase.replace("I", "").replace("O", ""),
        "23456789",
        "-_=+",
    ]
    pool = "".join(classes)
    chars = [secrets.choice(c) for c in classes] + [secrets.choice(pool) for _ in range(length - len(classes))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)
