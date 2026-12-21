"""Honest status of every planned module. A test keeps the module README files in step."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    name: str
    status: str  # PARTIAL | PLANNED
    note: str


MODULES: tuple[Module, ...] = (
    Module("shell", "PARTIAL", "text-mode environment (login banner, prompt, Owner Console); graphical Nightmare Shell is PLANNED"),
    Module("security", "PARTIAL", "tier security-core is in the ISO; heavy tools are installed on demand"),
    Module("development", "PARTIAL", "tier development-core is in the ISO; extended toolchains on demand"),
    Module("government", "PLANNED", "public sources only, each with provenance, date and terms"),
    Module("intelligence", "PLANNED", "human review required; no tracking of people, no automatic attribution"),
    Module("forensics", "PLANNED", "read-only evidence handling"),
    Module("industrial", "PLANNED", "passive or simulated only; never writes to real controllers"),
    Module("labs", "PLANNED", "isolated labs, malware analysis without external network by default"),
    Module("gnss", "PLANNED", "receive and analyse only; no jamming, no spoofing"),
    Module("soc", "PLANNED", "real data only, no fictional events"),
    Module("gaming", "PLANNED", "no universal-compatibility promise; no commercial games without a licence"),
    Module("store", "PLANNED", "no fictitious catalogue"),
    Module("ai-future", "PLANNED", "NIGHTMARE AI is PLANNED / NOT INSTALLED in version 1"),
)
