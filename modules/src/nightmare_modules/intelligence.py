"""Open-source investigation notebook with mandatory human review.

By design it has no kinds for tracking a person, recognizing faces or other biometrics, discovering a
private address, or concluding guilt. Findings are observations about public records, events, documents
and organizations, each with a source and a confidence. Nothing can be exported before a second person
(different from the author) has reviewed it."""

from __future__ import annotations

import re
from pathlib import Path

from .common import read_json, write_json

KINDS = ("event", "document", "organization-public-record", "observation")
CONFIDENCE = ("low", "medium", "high")
CASE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
REFUSED = ("biometric", "face", "facial", "fingerprint", "home address", "residence", "geolocate a person", "track a person", "is guilty", "culprit")


class CaseError(ValueError):
    pass


class Case:
    def __init__(self, base: Path, case_id: str):
        if not CASE_ID.match(case_id):
            raise CaseError("case id must be lowercase letters, digits and '-'")
        self.file = base / f"{case_id}.json"
        self.id = case_id

    def data(self) -> dict:
        return read_json(self.file, {"id": self.id, "findings": []})  # type: ignore[return-value]

    def add(self, author: str, kind: str, text: str, source: str, confidence: str) -> int:
        if kind not in KINDS:
            raise CaseError(f"kind must be one of {', '.join(KINDS)}; attribution, biometrics and tracking people are out of scope")
        if confidence not in CONFIDENCE:
            raise CaseError("confidence must be low, medium or high")
        if not source.strip():
            raise CaseError("a source (public URL, document reference or source id) is required")
        low = text.lower()
        for word in REFUSED:
            if word in low:
                raise CaseError(f"refused: text mentions '{word}'. This tool does not track people, use biometrics, find private addresses or assign guilt")
        d = self.data()
        d["findings"].append({"n": len(d["findings"]) + 1, "author": author, "kind": kind, "text": text.strip(), "source": source.strip(), "confidence": confidence, "reviewed_by": None})
        write_json(self.file, d)
        return d["findings"][-1]["n"]

    def review(self, reviewer: str, n: int, approve: bool = True) -> None:
        d = self.data()
        f = next((x for x in d["findings"] if x["n"] == n), None)
        if f is None:
            raise CaseError(f"no finding {n}")
        if reviewer == f["author"]:
            raise CaseError("the author cannot review their own finding")
        f["reviewed_by"] = reviewer if approve else None
        write_json(self.file, d)

    def export(self) -> str:
        d = self.data()
        pending = [f["n"] for f in d["findings"] if not f["reviewed_by"]]
        if pending:
            raise CaseError(f"findings {pending} lack human review; export refused")
        lines = [f"# Case {self.id}", "", "Observations from public sources. Reviewed by a human. Hypotheses are not conclusions.", ""]
        for f in d["findings"]:
            lines.append(f"{f['n']}. [{f['kind']}, confidence {f['confidence']}] {f['text']} (source: {f['source']}; author {f['author']}, reviewed by {f['reviewed_by']})")
        return "\n".join(lines) + "\n"
