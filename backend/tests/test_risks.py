from clausewise.analyze import analyze


def test_one_sided_vendor_agreement_is_flagged(sample_text):
    rules = {r.rule for r in analyze(sample_text("03_vendor_services.txt")).risks}
    assert rules == {"UNCAPPED_LIABILITY", "SHORT_RENEWAL_NOTICE", "LONG_PAYMENT_TERMS", "ONE_SIDED_TERMINATION",
                     "BROAD_INDEMNITY", "COUNTERPARTY_OWNS_IP", "MISSING_CONFIDENTIALITY"}


def test_balanced_saas_agreement_is_clean(sample_text):
    assert analyze(sample_text("01_saas_subscription.txt")).risks == []


def test_findings_cite_the_triggering_sentence(sample_text):
    result = analyze(sample_text("06_equipment_lease.txt"))
    by_id = {c.id: c for c in result.clauses}
    for finding in result.risks:
        if finding.evidence:
            assert finding.evidence.quote in by_id[finding.evidence.clause_id].text
