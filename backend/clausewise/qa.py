"""Question answering over one contract, always with citations.

Default mode is extractive: retrieve clauses with BM25 and return the best-matching sentences
verbatim. If an LLM is configured, the model may write the answer, but it must cite clause ids
with verbatim quotes. Any quote that is not found in the cited clause is discarded; if nothing
survives the check, the extractive answer is returned instead. The model never gets the last word
on what the contract says.
"""

from __future__ import annotations

import json
import os
import re
from typing import Optional

import httpx

from .models import Answer, Clause, Evidence
from .search import ClauseIndex, best_sentence, tokenize

SYSTEM_PROMPT = (
    "You answer questions about a contract using only the clauses provided. "
    "Reply with JSON: {\"answer\": string, \"citations\": [{\"clause_id\": string, \"quote\": string}]}. "
    "Every quote must be copied verbatim from the cited clause. If the clauses do not answer the "
    "question, say so and return no citations."
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_citations(citations: list[dict], clauses: dict[str, Clause]) -> list[Evidence]:
    """Keep only citations whose quote really appears in the cited clause."""
    kept = []
    for c in citations:
        clause = clauses.get(str(c.get("clause_id", "")))
        quote = str(c.get("quote", ""))
        if clause and len(quote) >= 8 and _norm(quote) in _norm(clause.text):
            kept.append(Evidence(clause_id=clause.id, quote=quote))
    return kept


def extractive_answer(question: str, clauses: list[Clause], k: int = 2) -> Answer:
    index = ClauseIndex(clauses)
    hits = index.search(question, k=k)
    if not hits:
        return Answer(answer="No clause in this contract addresses that.", citations=[], mode="extractive", grounded=True)
    by_id = {c.id: c for c in clauses}
    q_terms = index._query_terms(question, expand=True)
    cites = [Evidence(clause_id=h.clause_id, quote=best_sentence(by_id[h.clause_id].text, q_terms)) for h in hits]
    return Answer(answer=cites[0].quote, citations=cites, mode="extractive", grounded=True)


class LLMClient:
    """Minimal OpenAI / Anthropic chat client. Configured only through environment variables."""

    def __init__(self, http: Optional[httpx.Client] = None):
        self.http = http or httpx.Client(timeout=30)
        self.openai_key = os.getenv("OPENAI_API_KEY")
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        self.model = os.getenv("CLAUSEWISE_MODEL")

    @property
    def enabled(self) -> bool:
        return bool(self.openai_key or self.anthropic_key)

    def complete_json(self, system: str, user: str) -> dict:
        if self.openai_key:
            r = self.http.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.openai_key}"},
                json={"model": self.model or "gpt-4o-mini", "temperature": 0,
                      "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            )
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        r = self.http.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.anthropic_key, "anthropic-version": "2023-06-01"},
            json={"model": self.model or "claude-haiku-4-5", "max_tokens": 800, "system": system,
                  "messages": [{"role": "user", "content": user}]},
        )
        r.raise_for_status()
        text = r.json()["content"][0]["text"]
        return json.loads(text[text.find("{"): text.rfind("}") + 1])


def answer(question: str, clauses: list[Clause], llm: Optional[LLMClient] = None) -> Answer:
    fallback = extractive_answer(question, clauses)
    llm = llm or LLMClient()
    if not llm.enabled:
        return fallback

    hits = ClauseIndex(clauses).search(question, k=4)
    by_id = {c.id: c for c in clauses}
    context = "\n\n".join(f"[{h.clause_id}] {by_id[h.clause_id].heading}\n{by_id[h.clause_id].text}" for h in hits)
    try:
        out = llm.complete_json(SYSTEM_PROMPT, f"Clauses:\n{context}\n\nQuestion: {question}")
    except (httpx.HTTPError, ValueError, KeyError, json.JSONDecodeError):
        return fallback

    cites = verify_citations(out.get("citations") or [], by_id)
    if not cites:
        return fallback.model_copy(update={"grounded": True})
    return Answer(answer=str(out.get("answer", "")).strip(), citations=cites, mode="llm", grounded=True)
