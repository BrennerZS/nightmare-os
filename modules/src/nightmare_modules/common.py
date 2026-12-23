"""Shared helpers: injectable command runner, a tiny chain-of-custody log, JSON files with safe writes."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


Runner = Callable[[Sequence[str]], Result]


def default_runner(cmd: Sequence[str]) -> Result:
    try:
        p = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return Result(127, "", f"{cmd[0]}: not found")
    return Result(p.returncode, p.stdout, p.stderr)


def write_json(path: Path, data: object, mode: int = 0o640) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path: Path, default: object) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
