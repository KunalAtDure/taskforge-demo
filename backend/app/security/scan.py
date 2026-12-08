"""Deterministic checks on a change. These gate the PR; the Security agent's review is advisory."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.security.workspace import PROTECTED

SECRET_PATTERNS = {
    "AWS access key": r"AKIA[0-9A-Z]{16}",
    "GitHub token": r"gh[pousr]_[A-Za-z0-9]{30,}",
    "OpenAI/Anthropic-style key": r"\bsk-[A-Za-z0-9_-]{20,}",
    "Private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}
RISKY_PATTERNS = {
    "dangerouslySetInnerHTML": (r"dangerouslySetInnerHTML", "high"),
    "eval()": (r"\beval\s*\(", "high"),
    "new Function()": (r"new\s+Function\s*\(", "high"),
    "Direct innerHTML assignment": (r"\.innerHTML\s*=", "high"),
    "Disabled lint or type check": (r"eslint-disable|@ts-ignore|@ts-nocheck", "medium"),
    "Skipped or focused test": (r"\b(it|test|describe)\.(skip|only)\(", "high"),
}


@dataclass
class ScanFinding:
    rule: str
    severity: str
    file: str
    line: str
    blocking: bool

    def dict(self) -> dict:
        return asdict(self)


def scan_change(diff: str, changed_files: list[str], app_dir: str) -> list[ScanFinding]:
    findings: list[ScanFinding] = []
    for path in changed_files:
        if not path.startswith(f"{app_dir}/"):
            findings.append(ScanFinding("Change outside the target app", "critical", path, "", True))
            continue
        rel = path[len(app_dir) + 1 :]
        if any(rel == p.rstrip("/") or rel.startswith(p) for p in PROTECTED):
            findings.append(ScanFinding("Protected path modified", "critical", path, "", True))

    current = ""
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            current = raw[6:] if raw.startswith("+++ b/") else raw[4:]
            continue
        if not raw.startswith("+") or raw.startswith("+++"):
            continue
        line = raw[1:]
        for rule, pattern in SECRET_PATTERNS.items():
            if re.search(pattern, line):
                findings.append(ScanFinding(f"Possible secret: {rule}", "critical", current, "[redacted]", True))
        for rule, (pattern, severity) in RISKY_PATTERNS.items():
            if re.search(pattern, line):
                findings.append(ScanFinding(rule, severity, current, line.strip()[:160], severity in ("high", "critical")))
    return findings
