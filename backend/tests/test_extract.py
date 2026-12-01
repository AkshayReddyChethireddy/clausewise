import json
from pathlib import Path

import pytest

from clausewise.analyze import analyze
from clausewise.extract import words_to_int

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
ALL = sorted(SAMPLES.glob("*.txt")) + sorted((SAMPLES / "tuning").glob("*.txt")) + sorted((SAMPLES / "blind").glob("*.txt"))


@pytest.mark.parametrize("path", ALL, ids=lambda p: p.name)
def test_every_extracted_value_is_quoted_verbatim(path):
    result = analyze(path.read_text())
    by_id = {c.id: c for c in result.clauses}
    for term in result.terms.values():
        if term.evidence and term.name != "has_confidentiality":
            assert term.evidence.quote in by_id[term.evidence.clause_id].text, term.name


def test_negated_renewal_is_not_auto_renewal(sample_text):
    terms = analyze(sample_text("05_consulting.txt")).terms
    assert terms["auto_renewal"].value is False
    assert "renewal_notice_days" not in terms


def test_uncapped_beats_a_small_cap(sample_text):
    # Vendor capped at $5,000 but client liable "without limitation": the regime is uncapped.
    assert analyze(sample_text("03_vendor_services.txt")).terms["liability_cap"].value == {"kind": "uncapped"}


def test_fee_multiple_cap(sample_text):
    assert analyze(sample_text("04_data_processing.txt")).terms["liability_cap"].value == {"kind": "fees", "multiple": 2, "months": 12}


def test_spelled_out_numbers():
    assert words_to_int("forty-five") == 45
    assert words_to_int("ninety") == 90
    assert words_to_int("one hundred") == 100
    assert words_to_int("banana") is None


def test_dev_set_matches_gold():
    gold = json.loads((SAMPLES / "gold.json").read_text())
    for name, g in gold.items():
        terms = analyze((SAMPLES / name).read_text()).terms
        for field in ["parties", "effective_date", "governing_law", "initial_term_months", "payment_net_days"]:
            assert (terms[field].value if field in terms else None) == g[field], (name, field)
