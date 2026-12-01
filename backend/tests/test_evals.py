from clausewise.evals import ROOT, evaluate_set


def test_dev_set_is_fully_correct_and_grounded():
    rep = evaluate_set("dev", ROOT)
    assert rep.field_accuracy == 1.0
    assert rep.grounding_rate == 1.0
    assert rep.risk_precision == 1.0 and rep.risk_recall == 1.0


def test_blind_set_never_invents_values():
    # Rules miss fields on unfamiliar contracts, but anything they do report must be grounded.
    assert evaluate_set("blind", ROOT / "blind").grounding_rate == 1.0
