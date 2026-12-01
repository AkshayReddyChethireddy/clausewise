"""Evaluation harness.

    python -m clausewise.evals                 # dev + held-out report
    python -m clausewise.evals --gate          # fail (exit 1) if dev metrics regress

Two labeled sets:
  samples/gold.json          dev set: the rules were developed against these contracts
  samples/tuning/gold.json   first held-out set; its misses drove fixes, so it is now tuning data
  samples/blind/gold.json    blind set: written and labeled before the extractor ever ran on it,
                             evaluated once, never tuned against. This is the honest number.

Metrics:
  field accuracy       exact match per extracted field (parties, dates, term, renewal, payment, cap...)
  grounding rate       share of extracted values whose evidence quote is verbatim in the cited clause
  risk precision/recall  flagged risks vs. labeled risks
  clause-type accuracy primary type of labeled clauses
  retrieval R@1 / R@3  labeled question -> expected clause, BM25 with and without query expansion
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .analyze import analyze
from .search import ClauseIndex

FIELDS = ["parties", "effective_date", "governing_law", "initial_term_months", "auto_renewal",
          "renewal_notice_days", "payment_net_days", "convenience_notice_days", "liability_cap"]
ROOT = Path(__file__).resolve().parent.parent / "samples"


@dataclass
class Report:
    name: str
    field_hits: dict[str, list[bool]] = field(default_factory=lambda: {f: [] for f in FIELDS})
    grounded: list[bool] = field(default_factory=list)
    risk_tp: int = 0
    risk_fp: int = 0
    risk_fn: int = 0
    type_hits: list[bool] = field(default_factory=list)
    retrieval: dict[str, list[int | None]] = field(default_factory=lambda: {"bm25": [], "bm25+expansion": []})
    misses: list[str] = field(default_factory=list)

    @staticmethod
    def _rate(xs: list[bool]) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    @property
    def field_accuracy(self) -> float:
        return self._rate([h for hits in self.field_hits.values() for h in hits])

    @property
    def grounding_rate(self) -> float:
        return self._rate(self.grounded)

    @property
    def risk_precision(self) -> float:
        return self.risk_tp / (self.risk_tp + self.risk_fp) if self.risk_tp + self.risk_fp else 1.0

    @property
    def risk_recall(self) -> float:
        return self.risk_tp / (self.risk_tp + self.risk_fn) if self.risk_tp + self.risk_fn else 1.0

    @property
    def type_accuracy(self) -> float:
        return self._rate(self.type_hits)

    def recall_at(self, mode: str, k: int) -> float:
        ranks = self.retrieval[mode]
        return sum(1 for r in ranks if r is not None and r <= k) / len(ranks) if ranks else 0.0


def evaluate_set(name: str, directory: Path, llm=None) -> Report:
    gold = json.loads((directory / "gold.json").read_text())
    rep = Report(name)
    for filename, g in gold.items():
        result = analyze((directory / filename).read_text(), llm=llm)
        by_id = {c.id: c for c in result.clauses}

        for f in FIELDS:
            got = result.terms[f].value if f in result.terms else None
            ok = got == g[f]
            rep.field_hits[f].append(ok)
            if not ok:
                rep.misses.append(f"{filename}: {f} = {got!r}, expected {g[f]!r}")

        for t in result.terms.values():
            if t.evidence and t.name != "has_confidentiality":
                rep.grounded.append(t.evidence.quote in by_id[t.evidence.clause_id].text)

        got_risks, want_risks = {r.rule for r in result.risks}, set(g["risks"])
        rep.risk_tp += len(got_risks & want_risks)
        rep.risk_fp += len(got_risks - want_risks)
        rep.risk_fn += len(want_risks - got_risks)
        for r in sorted(got_risks ^ want_risks):
            rep.misses.append(f"{filename}: risk {r} {'flagged but not expected' if r in got_risks else 'missed'}")

        types = {c.heading: c.types[0] for c in result.clauses}
        for heading, expected in g["clause_types"].items():
            ok = types.get(heading) == expected
            rep.type_hits.append(ok)
            if not ok:
                rep.misses.append(f"{filename}: clause '{heading}' typed {types.get(heading)!r}, expected {expected!r}")

        index = ClauseIndex(result.clauses)
        for q in g["questions"]:
            for mode, expand in (("bm25", False), ("bm25+expansion", True)):
                headings = [h.heading for h in index.search(q["q"], k=5, expand=expand)]
                rep.retrieval[mode].append(headings.index(q["heading"]) + 1 if q["heading"] in headings else None)
    return rep


def render(reports: list[Report]) -> str:
    rows = [
        ("Field accuracy", lambda r: r.field_accuracy),
        ("Grounding rate (verbatim evidence)", lambda r: r.grounding_rate),
        ("Risk precision", lambda r: r.risk_precision),
        ("Risk recall", lambda r: r.risk_recall),
        ("Clause-type accuracy", lambda r: r.type_accuracy),
        ("Retrieval R@1, BM25", lambda r: r.recall_at("bm25", 1)),
        ("Retrieval R@3, BM25", lambda r: r.recall_at("bm25", 3)),
        ("Retrieval R@1, BM25 + expansion", lambda r: r.recall_at("bm25+expansion", 1)),
        ("Retrieval R@3, BM25 + expansion", lambda r: r.recall_at("bm25+expansion", 3)),
    ]
    out = ["| Metric | " + " | ".join(r.name for r in reports) + " |",
           "|---|" + "---|" * len(reports)]
    for label, fn in rows:
        out.append(f"| {label} | " + " | ".join(f"{fn(r):.0%}" for r in reports) + " |")
    out.append("")
    out.append("Per-field accuracy:")
    for f in FIELDS:
        out.append(f"  {f:<26}" + "  ".join(f"{r.name}: {Report._rate(r.field_hits[f]):.0%}" for r in reports))
    for r in reports:
        if r.misses:
            out.append(f"\nMisses ({r.name}):")
            out += [f"  - {m}" for m in r.misses]
    return "\n".join(out)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gate", action="store_true", help="exit 1 if dev-set metrics fall below thresholds")
    p.add_argument("--llm", action="store_true", help="also let the configured LLM fill fields the rules missed")
    args = p.parse_args()

    llm = None
    if args.llm:
        from .qa import LLMClient

        llm = LLMClient()
        if not llm.enabled:
            sys.exit("--llm needs OPENAI_API_KEY or ANTHROPIC_API_KEY")
    dev = evaluate_set("dev (6)", ROOT, llm)
    tuning = evaluate_set("tuning (3)", ROOT / "tuning", llm)
    held = evaluate_set("blind (3)", ROOT / "blind", llm)
    print(render([dev, tuning, held]))

    if args.gate:
        failures = []
        if dev.field_accuracy < 0.95:
            failures.append(f"dev field accuracy {dev.field_accuracy:.0%} < 95%")
        if min(dev.grounding_rate, tuning.grounding_rate, held.grounding_rate) < 1.0:
            failures.append("an extracted value was not grounded in a verbatim quote")
        if dev.risk_recall < 0.9:
            failures.append(f"dev risk recall {dev.risk_recall:.0%} < 90%")
        if dev.recall_at("bm25+expansion", 3) < 0.9:
            failures.append("dev retrieval R@3 < 90%")
        if failures:
            print("\nGATE FAILED:\n  " + "\n  ".join(failures))
            sys.exit(1)
        print("\nGate passed.")


if __name__ == "__main__":
    main()
