from clausewise.segment import segment


def test_recognises_common_heading_styles():
    text = ("TITLE\n\nPreamble text between A Inc. and B LLC.\n\n"
            "1. Definitions\nBody one.\n"
            "ARTICLE 2 - FEES\nBody two.\n"
            "Article IV: Liability\nBody three.\n"
            "Section 5. Term\nBody four.\n"
            "6. GOVERNING LAW.\nBody five.\n")
    clauses = segment(text)
    assert [c.heading for c in clauses] == ["Preamble", "Definitions", "FEES", "Liability", "Term", "GOVERNING LAW"]
    assert [c.id for c in clauses] == ["C0", "C1", "C2", "C3", "C4", "C5"]


def test_subclauses_stay_in_parent():
    clauses = segment("1. Term\n1.1 First part.\n1.2 Second part.\n2. Law\nGoverned by X.\n")
    assert len(clauses) == 2
    assert "1.2 Second part." in clauses[0].text


def test_offsets_point_into_source():
    text = "X\n\n1. Fees\nPay net 30.\n2. Law\nGoverned.\n"
    for c in segment(text):
        assert c.text in text[c.start:c.end]
