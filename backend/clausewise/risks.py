"""Risk rules over extracted terms and clause text.

Each rule is a small function returning a finding with the evidence that triggered it. Rules are
deliberately transparent so a reviewer can see exactly why something was flagged.
"""

from __future__ import annotations

import re
from typing import Callable, Optional

from .extract import _evidence, _of_type, _sentences
from .models import Clause, RiskFinding, Term

Rule = Callable[[list[Clause], dict[str, Term]], Optional[RiskFinding]]

MIN_RENEWAL_NOTICE_DAYS = 30
MAX_PAYMENT_DAYS = 45


def uncapped_liability(clauses, terms):
    cap = terms.get("liability_cap")
    if cap and cap.value.get("kind") == "uncapped":
        return RiskFinding(rule="UNCAPPED_LIABILITY", severity="high", title="Uncapped liability",
                           explanation="A party's liability is unlimited. Negotiate a cap, typically 12 months of fees.",
                           evidence=cap.evidence)


def short_renewal_notice(clauses, terms):
    auto, notice = terms.get("auto_renewal"), terms.get("renewal_notice_days")
    if auto and auto.value and notice and notice.value < MIN_RENEWAL_NOTICE_DAYS:
        return RiskFinding(rule="SHORT_RENEWAL_NOTICE", severity="medium", title="Short non-renewal window",
                           explanation=f"Auto-renews unless notice is given {notice.value} days ahead; "
                                       f"under {MIN_RENEWAL_NOTICE_DAYS} days is easy to miss.",
                           evidence=notice.evidence)


def long_payment_terms(clauses, terms):
    pay = terms.get("payment_net_days")
    if pay and pay.value > MAX_PAYMENT_DAYS:
        return RiskFinding(rule="LONG_PAYMENT_TERMS", severity="low", title="Long payment terms",
                           explanation=f"Invoices are due in {pay.value} days, longer than the "
                                       f"{MAX_PAYMENT_DAYS}-day policy.",
                           evidence=pay.evidence)


def one_sided_termination(clauses, terms):
    pattern = re.compile(r"may not terminate|only for cause|shall not terminate", re.I)
    for c in _of_type(clauses, "termination"):
        for s in _sentences(c.text):
            if pattern.search(s):
                return RiskFinding(rule="ONE_SIDED_TERMINATION", severity="high", title="One-sided termination rights",
                                   explanation="One party cannot exit while the other can. Ask for mutual "
                                               "termination rights or a convenience exit.",
                                   evidence=_evidence(c, s))


def broad_indemnity(clauses, terms):
    pattern = re.compile(r"any and all claims|of any nature whatsoever|all claims arising", re.I)
    for c in _of_type(clauses, "indemnification"):
        for s in _sentences(c.text):
            if pattern.search(s):
                return RiskFinding(rule="BROAD_INDEMNITY", severity="high", title="Broad indemnity",
                                   explanation="Indemnity covers any claim of any kind, not just third-party "
                                               "claims caused by the indemnifying party.",
                                   evidence=_evidence(c, s))


def counterparty_owns_ip(clauses, terms):
    pattern = re.compile(r"retains? all right, title,? and interest[^.]*(?:work product|deliverables|code)", re.I)
    for c in _of_type(clauses, "ip"):
        for s in _sentences(c.text):
            if pattern.search(s):
                return RiskFinding(rule="COUNTERPARTY_OWNS_IP", severity="medium",
                                   title="Provider keeps ownership of deliverables",
                                   explanation="Work product paid for is owned by the service provider and only "
                                               "licensed back. Ask for assignment of deliverables.",
                                   evidence=_evidence(c, s))


def missing_confidentiality(clauses, terms):
    has = terms.get("has_confidentiality")
    if has is not None and not has.value:
        return RiskFinding(rule="MISSING_CONFIDENTIALITY", severity="medium", title="No confidentiality clause",
                           explanation="Nothing protects non-public information exchanged under this agreement.")


def missing_governing_law(clauses, terms):
    if "governing_law" not in terms:
        return RiskFinding(rule="MISSING_GOVERNING_LAW", severity="low", title="No governing law",
                           explanation="Without a governing-law clause, disputes start with a fight over jurisdiction.")


RULES: list[Rule] = [uncapped_liability, one_sided_termination, broad_indemnity, short_renewal_notice,
                     counterparty_owns_ip, missing_confidentiality, long_payment_terms, missing_governing_law]


def evaluate(clauses: list[Clause], terms: dict[str, Term]) -> list[RiskFinding]:
    return [f for rule in RULES if (f := rule(clauses, terms)) is not None]
