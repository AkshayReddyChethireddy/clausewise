"""LLM fallback for fields the rules could not extract, under the same grounding rule.

The model sees the clauses and returns, for each missing field, a value plus the clause id and
a verbatim quote that supports it. A proposal is accepted only if:
  * the quote appears verbatim (whitespace-insensitive) in the cited clause, and
  * numeric values actually appear in the quote (as digits or words).
Everything else is dropped, so the model can fill gaps but cannot invent terms.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from .extract import words_to_int
from .models import Clause, Evidence, Term
from .qa import LLMClient, _norm

PROMPT = """Extract these fields from the contract clauses below. Only use what the text says.
Fields:
- parties: list of the legal names of the contracting parties
- effective_date: ISO date YYYY-MM-DD
- governing_law: the US state whose law governs (state name only)
- initial_term_months: integer months of the initial term, or null if the term is indefinite
- auto_renewal: true/false
- renewal_notice_days: integer days of notice to stop renewal, or null
- payment_net_days: integer days until invoices are due, or null
- convenience_notice_days: shortest notice in days for termination without cause, or null
- liability_cap: {"kind": "uncapped"} | {"kind": "amount", "amount": int} | {"kind": "fees", "multiple": int, "months": int} | null

Only return fields listed in MISSING. Reply with JSON:
{"fields": {"<name>": {"value": ..., "clause_id": "C3", "quote": "<verbatim sentence>"}}}
"""

NUMERIC = {"initial_term_months", "renewal_notice_days", "payment_net_days", "convenience_notice_days"}


def _number_in(quote: str, value: int) -> bool:
    if re.search(rf"\b{value}\b", quote.replace(",", "")):
        return True
    for m in re.finditer(r"[a-z]+(?:[- ][a-z]+)*", quote.lower()):
        if words_to_int(m.group(0)) == value:
            return True
    return False


def validate(name: str, proposal: dict, by_id: dict[str, Clause]) -> Optional[Term]:
    clause = by_id.get(str(proposal.get("clause_id", "")))
    quote = str(proposal.get("quote", ""))
    value = proposal.get("value")
    if value is None or not clause or len(quote) < 6 or _norm(quote) not in _norm(clause.text):
        return None
    if name in NUMERIC:
        if not isinstance(value, int) or not (_number_in(quote, value) or
                                              (name == "initial_term_months" and value % 12 == 0 and _number_in(quote, value // 12))):
            return None
    if name == "parties" and not (isinstance(value, list) and all(_norm(p) in _norm(clause.text) for p in value)):
        return None
    if name == "governing_law" and (not isinstance(value, str) or value.lower() not in quote.lower()):
        return None
    return Term(name=name, value=value, evidence=Evidence(clause_id=clause.id, quote=quote))


def fill_missing(clauses: list[Clause], terms: dict[str, Term], fields: list[str], llm: LLMClient) -> dict[str, Term]:
    missing = [f for f in fields if f not in terms or (f == "parties" and len(terms[f].value) < 2)]
    if not missing or not llm.enabled:
        return terms
    by_id = {c.id: c for c in clauses}
    context = "\n\n".join(f"[{c.id}] {c.heading}\n{c.text}" for c in clauses)
    try:
        out = llm.complete_json(PROMPT, f"MISSING: {', '.join(missing)}\n\nClauses:\n{context}")
    except Exception:
        return terms
    for name, proposal in (out.get("fields") or {}).items():
        if name in missing and isinstance(proposal, dict):
            accepted = validate(name, proposal, by_id)
            if accepted:
                terms[name] = accepted
    return terms
