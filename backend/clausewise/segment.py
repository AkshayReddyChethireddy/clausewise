"""Split a contract into top-level clauses.

Recognises the heading styles real agreements use:
  "1. Definitions", "ARTICLE 3 - TERM", "Article IV: Fees", "Section 2. Fees", "SECTION 4.".
Numbered sub-clauses ("4.2 This Agreement ...") stay inside their parent clause. Everything before
the first heading becomes the preamble (clause C0), which is where parties and dates live.
"""

from __future__ import annotations

import re

from .models import Clause

_HEADING_PATTERNS = [
    re.compile(r"^(?:ARTICLE|Article)\s+(?P<num>\d+|[IVXLC]+)\s*[-–:.]?\s*(?P<title>.*)$"),
    re.compile(r"^(?:SECTION|Section)\s+(?P<num>\d+)\s*[.:\-–]?\s*(?P<title>.*)$"),
    re.compile(r"^(?P<num>\d+)\.\s+(?P<title>[A-Z][^.]{0,70})\.?$"),
]


def _match_heading(line: str):
    stripped = line.strip()
    if not stripped or len(stripped) > 90:
        return None
    for pattern in _HEADING_PATTERNS:
        m = pattern.match(stripped)
        if m:
            title = m.group("title").strip().rstrip(".") or f"Section {m.group('num')}"
            return m.group("num"), title
    return None


def contract_title(text: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s:
            return s if len(s) <= 120 else s[:117] + "..."
    return "Untitled contract"


def segment(text: str) -> list[Clause]:
    headings: list[tuple[int, int, str, str]] = []  # (line_start, body_start, num, title)
    offset = 0
    for line in text.splitlines(keepends=True):
        found = _match_heading(line)
        if found:
            headings.append((offset, offset + len(line), found[0], found[1]))
        offset += len(line)

    clauses: list[Clause] = []
    first = headings[0][0] if headings else len(text)
    preamble = text[:first]
    if preamble.strip():
        clauses.append(Clause(id="C0", heading="Preamble", text=preamble.strip(), start=0, end=first))

    for i, (h_start, body_start, num, title) in enumerate(headings, start=1):
        end = headings[i][0] if i < len(headings) else len(text)
        body = text[body_start:end].strip()
        clauses.append(Clause(id=f"C{i}", number=num, heading=title, text=body or title, start=h_start, end=end))
    return clauses
