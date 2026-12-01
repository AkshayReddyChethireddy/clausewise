from __future__ import annotations

from typing import Optional

from .classify import classify_all
from .extract import extract_terms
from .models import ContractAnalysis
from .qa import LLMClient
from .risks import evaluate
from .segment import contract_title, segment

LLM_FIELDS = ["parties", "effective_date", "governing_law", "initial_term_months", "renewal_notice_days",
              "payment_net_days", "convenience_notice_days", "liability_cap"]


def analyze(text: str, llm: Optional[LLMClient] = None) -> ContractAnalysis:
    """Rules first; if an LLM is configured, it may fill fields the rules missed (grounded only)."""
    clauses = classify_all(segment(text))
    terms = extract_terms(clauses)
    if llm is not None and llm.enabled:
        from .llm_extract import fill_missing

        terms = fill_missing(clauses, terms, LLM_FIELDS, llm)
    return ContractAnalysis(title=contract_title(text), clauses=clauses, terms=terms, risks=evaluate(clauses, terms))
