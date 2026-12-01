from clausewise.analyze import analyze


def test_llm_fills_only_grounded_fields(sample_text, fake_llm):
    # "§" headings are not segmented by the rules, so this contract is one clause (C0); the LLM
    # fallback still recovers grounded fields from it.
    llm = fake_llm({"fields": {
        "governing_law": {"value": "Washington", "clause_id": "C0", "quote": "Washington law governs this Agreement."},
        "payment_net_days": {"value": 60, "clause_id": "C0",
                             "quote": "Licensee shall pay the license fee within sixty (60) calendar days of delivery."},
        # Fabricated: no such sentence in the contract.
        "liability_cap": {"value": {"kind": "amount", "amount": 1000000}, "clause_id": "C0",
                          "quote": "Licensor's liability shall not exceed $1,000,000."},
        # Number does not appear in the quote.
        "initial_term_months": {"value": 24, "clause_id": "C0",
                                "quote": "This Agreement continues until terminated under"},
    }})
    terms = analyze(sample_text("blind/b1_license.txt"), llm=llm).terms
    assert terms["governing_law"].value == "Washington"
    assert terms["payment_net_days"].value == 60
    assert "liability_cap" not in terms or terms["liability_cap"].value != {"kind": "amount", "amount": 1000000}
    assert "initial_term_months" not in terms


def test_llm_disabled_by_default(sample_text):
    # No API keys in the test environment: rules only, nothing invented.
    terms = analyze(sample_text("blind/b1_license.txt")).terms
    assert "governing_law" not in terms
