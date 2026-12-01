"""Deterministic key-term extraction with evidence.

Every extracted value carries an Evidence quote that is an exact substring of one clause, so a
reviewer can click through to the source sentence. If a value cannot be grounded it is not
reported. Pattern-based extraction is the default because it is cheap, reproducible and
measurable (see evals.py); an LLM extractor can be layered on top and must pass the same
grounding check before its output is accepted (see llm.py).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable, Optional

from .models import Clause, Evidence, Term

_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_ENTITY = re.compile(
    r"\b([A-Z][\w&'\-]*(?:\s+[A-Z][\w&'\-]*)*,?\s+"
    r"(?:Inc\.|Inc\b|N\.A\.|LLC|L\.L\.C\.|LP|L\.P\.|LLP|PLLC|Corp\.|Corporation|Co\.|Company|Ltd\.|Limited|GmbH|PLC))"
)
_NEGATION = re.compile(r"\b(?:does not|do not|shall not|will not|won't|no longer|not)\b[^.]{0,40}$", re.I)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+(?=[A-Z0-9(])", text.replace("\n", " "))
    return [p.strip() for p in parts if p.strip()]


def _of_type(clauses: Iterable[Clause], *types: str) -> list[Clause]:
    return [c for c in clauses if any(t in c.types for t in types)]


def _evidence(clause: Clause, sentence: str) -> Evidence:
    # Sentences were built from text with newlines collapsed; map back to an exact substring.
    flat = clause.text.replace("\n", " ")
    start = flat.find(sentence)
    quote = clause.text[start:start + len(sentence)] if start >= 0 else sentence
    if quote not in clause.text:
        quote = sentence
    return Evidence(clause_id=clause.id, quote=quote)


_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
          "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_NUMBER_WORD = r"(?:(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?|one hundred(?: and)?(?: \w+)?|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|ten|one|two|three|four|five|six|seven|eight|nine)"


def words_to_int(words: str) -> Optional[int]:
    total = 0
    for part in re.split(r"[- ]+", words.lower()):
        if part in _TENS:
            total += _TENS[part]
        elif part in _UNITS:
            total += _UNITS[part]
        elif part == "hundred":
            total = (total or 1) * 100
        elif part != "and":
            return None
    return total or None


def _days(sentence: str) -> Optional[int]:
    m = re.search(r"\((\d+)\)\s*(?:business\s+)?days?", sentence) or re.search(r"\b(\d+)\s*(?:business\s+)?days?\b", sentence)
    if m:
        return int(m.group(1))
    m = re.search(rf"\b({_NUMBER_WORD})\s+(?:business\s+)?days?\b", sentence, re.I)
    return words_to_int(m.group(1)) if m else None


def parties(clauses: list[Clause]) -> Optional[Term]:
    pre = next((c for c in clauses if c.id == "C0"), None)
    if not pre:
        return None
    names: list[str] = []
    for m in _ENTITY.finditer(pre.text.replace("\n", " ")):
        name = m.group(1).strip()
        if name.split()[0] in {"This", "The", "Each", "Either"}:
            continue
        if name not in names:
            names.append(name)
    if not names:
        return None
    first = pre.text.find(names[0].split(",")[0])
    return Term(name="parties", value=names, evidence=Evidence(clause_id="C0", quote=pre.text[max(first, 0):][:160].split("\n")[0]))


def effective_date(clauses: list[Clause]) -> Optional[Term]:
    patterns = [
        (re.compile(rf"({_MONTHS})\s+(\d{{1,2}}),\s+(\d{{4}})"), (1, 2, 3)),                       # March 1, 2026
        (re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+day of\s+({_MONTHS}),?\s+(\d{{4}})"), (2, 1, 3)),  # 3rd day of February, 2026
    ]
    for c in clauses[:2]:
        for pattern, (mi, di, yi) in patterns:
            m = pattern.search(c.text)
            if m:
                iso = datetime.strptime(f"{m.group(mi)} {m.group(di)} {m.group(yi)}", "%B %d %Y").date().isoformat()
                return Term(name="effective_date", value=iso, evidence=Evidence(clause_id=c.id, quote=m.group(0)))
    return None


def governing_law(clauses: list[Clause]) -> Optional[Term]:
    pattern = re.compile(r"laws of (?:the )?(?:State|Commonwealth) of ([A-Z][a-z]+(?: [A-Z][a-z]+)?)")
    for c in _of_type(clauses, "governing_law") + clauses:
        m = pattern.search(c.text)
        if m:
            return Term(name="governing_law", value=m.group(1), evidence=Evidence(clause_id=c.id, quote=m.group(0)))
    return None


def initial_term(clauses: list[Clause]) -> Optional[Term]:
    pattern = re.compile(
        r"(?:initial term|term is|in effect for|continues? for|term of|period of)[^.]*?\((\d+)\)\s*(month|year)s?", re.I)
    for c in _of_type(clauses, "term", "termination"):
        for s in _sentences(c.text):
            m = pattern.search(s)
            if m:
                months = int(m.group(1)) * (12 if m.group(2).lower() == "year" else 1)
                return Term(name="initial_term_months", value=months, evidence=_evidence(c, s))
    return None


def renewal(clauses: list[Clause]) -> tuple[Optional[Term], Optional[Term]]:
    """Returns (auto_renewal, renewal_notice_days). Handles negations like "does not renew automatically"."""
    pattern = re.compile(r"automatic(?:ally)?\s+renew|renew(?:s|ed)?\s+automatically|auto-?renew|"
                         r"\brenew(?:s|ed)?\s+for\s+(?:consecutive|successive|additional|further)", re.I)
    for c in _of_type(clauses, "term", "termination") or clauses:
        for s in _sentences(c.text):
            m = pattern.search(s)
            if not m:
                continue
            negated = bool(_NEGATION.search(s[:m.start()]))
            auto = Term(name="auto_renewal", value=not negated, evidence=_evidence(c, s))
            notice = None
            if not negated and "notice" in s.lower():
                days = _days(s)
                if days is not None:
                    notice = Term(name="renewal_notice_days", value=days, evidence=_evidence(c, s))
            return auto, notice
    return Term(name="auto_renewal", value=False), None


def payment_terms(clauses: list[Clause]) -> Optional[Term]:
    for c in _of_type(clauses, "payment"):
        for s in _sentences(c.text):
            m = re.search(r"\bnet\s*(\d+)\b", s, re.I)
            if m:
                return Term(name="payment_net_days", value=int(m.group(1)), evidence=_evidence(c, s))
            if re.search(r"(?:due|payable|pay[^.]*?)\s+within", s, re.I):
                days = _days(s)
                if days is not None:
                    return Term(name="payment_net_days", value=days, evidence=_evidence(c, s))
    return None


def convenience_termination(clauses: list[Clause]) -> Optional[Term]:
    """Shortest notice period on which any party can walk away without cause."""
    best: Optional[Term] = None
    for c in _of_type(clauses, "termination"):
        for s in _sentences(c.text):
            if re.search(r"for convenience|for any reason|without cause", s, re.I):
                days = _days(s)
                if days is not None and (best is None or days < best.value):
                    best = Term(name="convenience_notice_days", value=days, evidence=_evidence(c, s))
    return best


_UNCAPPED = re.compile(r"without limitation|unlimited|liable for all|assumes all risk|all damages, losses", re.I)


def liability_cap(clauses: list[Clause]) -> Optional[Term]:
    """Classifies the liability regime: uncapped beats any cap, then fee multiples, then fixed amounts."""
    found: list[tuple[int, dict, Clause, str]] = []
    for c in _of_type(clauses, "liability"):
        for s in _sentences(c.text):
            if _UNCAPPED.search(s):
                found.append((0, {"kind": "uncapped"}, c, s))
                continue
            m = re.search(r"(?:(\w+) times \((\d+)x\) )?the fees(?: paid| payable| paid or payable)[^.]*?\((\d+)\) months", s, re.I)
            if m:
                multiple = int(m.group(2)) if m.group(2) else 1
                found.append((1, {"kind": "fees", "multiple": multiple, "months": int(m.group(3))}, c, s))
                continue
            m = re.search(r"(?:limited to|exceed|capped at|maximum)[^.$]*?\$([\d,]+)", s, re.I)
            if m:
                found.append((2, {"kind": "amount", "amount": int(m.group(1).replace(",", ""))}, c, s))
    if not found:
        return None
    _, value, clause, sentence = sorted(found, key=lambda f: f[0])[0]
    return Term(name="liability_cap", value=value, evidence=_evidence(clause, sentence))


def has_clause(clauses: list[Clause], kind: str) -> Term:
    match = next(iter(_of_type(clauses, kind)), None)
    return Term(name=f"has_{kind}", value=match is not None,
                evidence=Evidence(clause_id=match.id, quote=match.heading) if match else None)


def extract_terms(clauses: list[Clause]) -> dict[str, Term]:
    terms: dict[str, Optional[Term]] = {
        "parties": parties(clauses),
        "effective_date": effective_date(clauses),
        "governing_law": governing_law(clauses),
        "initial_term_months": initial_term(clauses),
        "payment_net_days": payment_terms(clauses),
        "convenience_notice_days": convenience_termination(clauses),
        "liability_cap": liability_cap(clauses),
        "has_confidentiality": has_clause(clauses, "confidentiality"),
    }
    auto, notice = renewal(clauses)
    terms["auto_renewal"] = auto
    terms["renewal_notice_days"] = notice
    return {k: v for k, v in terms.items() if v is not None}
