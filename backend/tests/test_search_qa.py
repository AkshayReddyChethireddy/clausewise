from clausewise.analyze import analyze
from clausewise.qa import answer, extractive_answer
from clausewise.search import ClauseIndex


def test_query_expansion_bridges_vocabulary(sample_text):
    clauses = analyze(sample_text("05_consulting.txt")).clauses
    index = ClauseIndex(clauses)
    assert index.search("Can the consultant poach our employees?", k=1)[0].heading == "Non-Solicitation"
    assert index.search("Who owns the deliverables?", k=1)[0].heading == "Ownership of Work Product"


def test_extractive_answer_quotes_the_contract(sample_text):
    clauses = analyze(sample_text("04_data_processing.txt")).clauses
    ans = extractive_answer("How quickly must a data breach be reported?", clauses)
    assert "seventy-two (72) hours" in ans.answer
    assert ans.citations[0].clause_id == "C5"


def test_llm_answer_with_fabricated_quote_falls_back(sample_text, fake_llm):
    clauses = analyze(sample_text("04_data_processing.txt")).clauses
    llm = fake_llm({"answer": "Within 24 hours.",
                    "citations": [{"clause_id": "C5", "quote": "Processor shall notify Controller within 24 hours"}]})
    ans = answer("How quickly must a data breach be reported?", clauses, llm)
    assert ans.mode == "extractive"
    assert "72" in ans.answer


def test_llm_answer_with_real_quote_is_kept(sample_text, fake_llm):
    clauses = analyze(sample_text("04_data_processing.txt")).clauses
    quote = "in any event within seventy-two (72) hours of becoming aware of it"
    llm = fake_llm({"answer": "Within 72 hours.", "citations": [{"clause_id": "C5", "quote": quote}]})
    ans = answer("How quickly must a data breach be reported?", clauses, llm)
    assert ans.mode == "llm" and ans.answer == "Within 72 hours."
    assert ans.citations[0].quote == quote


def test_llm_failure_falls_back(sample_text, fake_llm):
    clauses = analyze(sample_text("02_mutual_nda.txt")).clauses
    ans = answer("Can the disclosing party get an injunction?", clauses, fake_llm(ValueError("bad json")))
    assert ans.mode == "extractive"
