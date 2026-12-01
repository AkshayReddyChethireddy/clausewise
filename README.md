# ClauseWise

Contract intelligence that shows its work. Upload a contract (.txt, .pdf, .docx) and ClauseWise
splits it into clauses, extracts the key commercial terms, flags risky language, and answers
questions, and **every value, flag and answer links to the exact sentence it came from**.

![ClauseWise screenshot](docs/screenshot.png)

## What it does

| Capability | How |
|---|---|
| Clause segmentation | Recognizes `1. Title`, `ARTICLE 3 - TITLE`, `Article IV:`, `Section 2.` and all-caps headings with trailing periods; sub-clauses stay inside their parent; the preamble is kept for parties and dates |
| Clause typing | Payment, term, termination, liability, indemnification, IP, confidentiality, data protection, governing law, non-solicitation and more |
| Key-term extraction | Parties, effective date, governing law, initial term, auto-renewal (including negations like *"does not renew automatically"*), non-renewal notice, payment terms, exit-for-convenience notice, liability cap (uncapped / fixed amount / multiple of fees) |
| Risk rules | Uncapped liability, one-sided termination, broad indemnity, short non-renewal window, provider keeping ownership of deliverables, missing confidentiality, long payment terms, missing governing law |
| Search and Q&A | BM25 over clauses with legal-vocabulary query expansion ("poach" → solicit, "subcontractor" → sub-processor); answers quote the contract and cite clause ids |
| Optional LLM | With `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` set, a model can write answers and fill fields the rules missed, under the grounding rule below |

### The grounding rule

Nothing reaches the user unless it can be traced to the text:

- Rule-based extraction stores the matching sentence as evidence. A test asserts that every evidence quote is a verbatim substring of its clause, across every sample contract.
- LLM answers must cite clause ids with verbatim quotes. Quotes that are not found in the cited clause are discarded. If nothing survives, the user gets the extractive answer instead.
- LLM-extracted fields are accepted only if the quote is verbatim in the cited clause **and** the value actually appears in the quote (numbers as digits or words, party names, the governing-law state). Tests feed the system a model that invents a $1,000,000 cap and a 24-month term; both are rejected.

## Evaluation

`python -m clausewise.evals` scores the pipeline against hand-labeled contracts in three sets,
kept separate on purpose:

- **dev (6)**: the rules were written against these.
- **tuning (3)**: written as a held-out set, but its first run exposed format gaps (trailing-period headings, ordinal dates, spelled-out numbers) that were then fixed, so it is no longer held out.
- **blind (3)**: written and labeled before the extractor ever ran on it, evaluated once, and never tuned against. **This is the honest number.**

Rules only, no LLM:

| Metric | dev (6) | tuning (3) | blind (3) |
|---|---|---|---|
| Field accuracy | 100% | 100% | **63%** |
| Grounding rate (verbatim evidence) | 100% | 100% | **100%** |
| Risk precision | 100% | 100% | 67% |
| Risk recall | 100% | 100% | 50% |
| Clause-type accuracy | 100% | 100% | 64% |
| Retrieval R@3, BM25 | 92% | 67% | 50% |
| Retrieval R@3, BM25 + expansion | 100% | 100% | 50% |

Before the fixes, the tuning set scored 70% field accuracy, 67% clause typing and 67% retrieval
R@3. Full per-field results and every miss are in [`docs/eval-report.txt`](docs/eval-report.txt).

**What the blind set shows:** the rules generalize poorly to formats they have not seen (`§ 1`
headings, numeric dates like `11/03/2026`, parties without a corporate suffix such as a credit
union or an individual, "Washington law governs"), but they **never invent a value**: grounding
stays at 100%. That is the case for the LLM fallback: the model fills gaps, and the same grounding
check keeps it honest. Run `python -m clausewise.evals --llm` with an API key to measure it.

CI runs `--gate`, which fails the build if dev accuracy drops below 95%, risk recall below 90%,
retrieval R@3 below 90%, or if any extracted value on any set is not grounded.

## Architecture

```
frontend/  React 19 + TypeScript (Vite)      upload, key terms, risk flags, clause viewer, Q&A
backend/clausewise/
  ingest.py      .txt / .pdf (pypdf) / .docx (python-docx) -> normalized text
  segment.py     clause boundaries and the preamble
  classify.py    clause types
  extract.py     key terms with evidence quotes
  risks.py       transparent risk rules
  search.py      BM25 + query expansion
  qa.py          extractive answers; optional LLM answers with citation verification
  llm_extract.py optional LLM field fill, accepted only when grounded
  evals.py       dev / tuning / blind evaluation and CI gate
  store.py       SQLite persistence
  api.py         FastAPI (also serves the built frontend)
```

## API

| Method | Path | |
|---|---|---|
| `POST` | `/api/contracts` | Upload (multipart `file`, max 5 MB). Returns clauses, terms and risks |
| `GET` | `/api/contracts` | List with parties and risk counts |
| `GET` | `/api/contracts/{id}` | Full analysis |
| `DELETE` | `/api/contracts/{id}` | |
| `POST` | `/api/contracts/{id}/search` | `{"query": "..."}` → ranked clauses with snippets |
| `POST` | `/api/contracts/{id}/ask` | `{"question": "..."}` → answer with verified citations |
| `POST` | `/api/search` | Search across all contracts |
| `GET` | `/api/health` | Reports whether an LLM is configured |

OpenAPI docs at `/docs`.

## Run it

```bash
docker build -t clausewise . && docker run -p 8000:8000 clausewise
# open http://localhost:8000 (six sample contracts are preloaded)
```

Local development:

```bash
cd backend && pip install -r requirements.txt && uvicorn clausewise.api:app --reload   # :8000
cd frontend && npm install && npm run dev                                             # :5173, proxies /api
```

Optional: `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` (and `CLAUSEWISE_MODEL`) to enable the LLM paths;
`CLAUSEWISE_DB` for a persistent SQLite file; `CLAUSEWISE_SEED=0` to start empty.

## Tests

```bash
cd backend && pytest -q && python -m clausewise.evals --gate    # 38 tests + eval gate
cd frontend && npm run lint && npm test && npm run build        # oxlint, vitest, tsc + vite
```

The sample contracts are fictional and written for this project.
