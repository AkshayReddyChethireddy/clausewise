"""BM25 search over clauses, with optional legal-vocabulary query expansion.

Expansion maps everyday words to the terms contracts actually use ("poach" -> "solicit",
"subcontractor" -> "sub-processor"). The eval reports retrieval with and without it, so the gain
is measured rather than assumed.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from .models import Clause, SearchHit

_STOP = set("""a an and are as at be by can do does for from has have how if in into is it its may must of on or
our shall should so than that the their them then there these this those to under until upon was we what
when where which who whom why will with would any each other such""".split())

SYNONYMS: dict[str, list[str]] = {
    "poach": ["solicit", "hire"], "hire": ["solicit"], "recruit": ["solicit"],
    "subcontractor": ["sub", "processor", "subcontract"], "vendor": ["supplier", "provider"],
    "repair": ["maintain", "maintenance"], "fix": ["maintain"],
    "deliverable": ["work", "product"], "code": ["work", "product", "deliverable"],
    "own": ["ownership", "title", "interest"], "injunction": ["injunctive", "relief"],
    "cancel": ["terminate"], "quit": ["terminate"], "end": ["terminate", "expiration"],
    "pay": ["payment", "invoice", "fee"], "price": ["fee", "rent"], "cost": ["fee"],
    "leak": ["breach", "disclose"], "hack": ["breach", "security"],
    "secret": ["confidential"], "private": ["confidential"], "sue": ["claim", "liability"],
    "renew": ["renewal"], "law": ["governed"], "insurance": ["liability"],
}


def _stem(tok: str) -> str:
    for suffix in ("ations", "ation", "ings", "ing", "ies", "ers", "ed", "es", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            return tok[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return tok


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP]


# Synonym keys go through the same stemmer as queries, so "deliverables" finds "deliverable".
_STEMMED_SYNONYMS: dict[str, list[str]] = {}


def _build_synonyms() -> None:
    for key, values in SYNONYMS.items():
        _STEMMED_SYNONYMS.setdefault(_stem(key), []).extend(values)


class ClauseIndex:
    def __init__(self, clauses: list[Clause], k1: float = 1.4, b: float = 0.75):
        self.clauses = [c for c in clauses if c.id != "C0"] or clauses
        # Headings are short and highly informative, so they count twice.
        self.docs = [tokenize(f"{c.heading} {c.heading} {c.text}") for c in self.clauses]
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def _query_terms(self, query: str, expand: bool) -> list[str]:
        terms = tokenize(query)
        if expand:
            extra = []
            for t in terms:
                for syn in _STEMMED_SYNONYMS.get(t, []) or _STEMMED_SYNONYMS.get(t.rstrip("s"), []):
                    extra.extend(tokenize(syn))
            terms += extra
        return terms

    def search(self, query: str, k: int = 5, expand: bool = True) -> list[SearchHit]:
        q = self._query_terms(query, expand)
        scored = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i])
            score = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    score += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            if score > 0:
                scored.append((score, i))
        scored.sort(reverse=True)
        return [SearchHit(clause_id=self.clauses[i].id, heading=self.clauses[i].heading, score=round(s, 4),
                          snippet=best_sentence(self.clauses[i].text, q)) for s, i in scored[:k]]


_build_synonyms()


def best_sentence(text: str, query_terms: list[str]) -> str:
    sentences = re.split(r"(?<=[.;])\s+", text.replace("\n", " "))
    qs = set(query_terms)
    best = max(sentences, key=lambda s: len(qs & set(tokenize(s))), default=text)
    return best.strip()[:400]
