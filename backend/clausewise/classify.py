"""Rule-based clause typing. Headings decide first; body keywords break ties."""

from __future__ import annotations

import re

from .models import Clause

# Order matters: the first heading rule that matches wins ("Term and Termination" -> termination).
_HEADING_RULES: list[tuple[str, str]] = [
    ("non_solicitation", r"solicit"),
    ("termination", r"terminat"),
    ("liability", r"liabilit"),
    ("indemnification", r"indemn"),
    ("confidentiality", r"confidential|non-?disclosure"),
    ("data_protection", r"data protection|personal data|security|sub-?processor|breach notification|processing"),
    ("ip", r"intellectual property|work product|ownership"),
    ("governing_law", r"governing law|jurisdiction|^law$|applicable law"),
    ("payment", r"\bfees?\b|payment|compensation|\brent\b|pricing|invoic"),
    ("term", r"\bterm\b|renewal|duration"),
    ("remedies", r"remed|injunct"),
    ("warranty", r"warrant"),
    ("assignment", r"assign"),
    ("definitions", r"definition"),
]

_BODY_RULES: dict[str, str] = {
    "payment": r"invoice|\bfees?\b|net \d+|payable|\brent\b",
    "term": r"initial term|renew",
    "termination": r"terminate",
    "confidentiality": r"confidential",
    "data_protection": r"personal data|encrypt|breach",
    "liability": r"liab",
    "indemnification": r"indemnif",
    "ip": r"right, title|intellectual property|work product",
    "governing_law": r"governed by the laws",
}


def classify(clause: Clause) -> list[str]:
    heading = clause.heading.lower()
    types: list[str] = []
    for label, pattern in _HEADING_RULES:
        if re.search(pattern, heading):
            types.append(label)
            break
    body = clause.text.lower()
    for label, pattern in _BODY_RULES.items():
        if label not in types and len(re.findall(pattern, body)) >= 1 and (not types or label in {"term", "termination", "liability"}):
            types.append(label)
    return types or ["general"]


def classify_all(clauses: list[Clause]) -> list[Clause]:
    for c in clauses:
        c.types = ["preamble"] if c.id == "C0" else classify(c)
    return clauses
