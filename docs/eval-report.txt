| Metric | dev (6) | tuning (3) | blind (3) |
|---|---|---|---|
| Field accuracy | 100% | 100% | 63% |
| Grounding rate (verbatim evidence) | 100% | 100% | 100% |
| Risk precision | 100% | 100% | 67% |
| Risk recall | 100% | 100% | 50% |
| Clause-type accuracy | 100% | 100% | 64% |
| Retrieval R@1, BM25 | 83% | 67% | 33% |
| Retrieval R@3, BM25 | 92% | 67% | 50% |
| Retrieval R@1, BM25 + expansion | 100% | 100% | 33% |
| Retrieval R@3, BM25 + expansion | 100% | 100% | 50% |

Per-field accuracy:
  parties                   dev (6): 100%  tuning (3): 100%  blind (3): 33%
  effective_date            dev (6): 100%  tuning (3): 100%  blind (3): 67%
  governing_law             dev (6): 100%  tuning (3): 100%  blind (3): 67%
  initial_term_months       dev (6): 100%  tuning (3): 100%  blind (3): 33%
  auto_renewal              dev (6): 100%  tuning (3): 100%  blind (3): 67%
  renewal_notice_days       dev (6): 100%  tuning (3): 100%  blind (3): 67%
  payment_net_days          dev (6): 100%  tuning (3): 100%  blind (3): 67%
  convenience_notice_days   dev (6): 100%  tuning (3): 100%  blind (3): 100%
  liability_cap             dev (6): 100%  tuning (3): 100%  blind (3): 67%

Misses (blind (3)):
  - b1_license.txt: parties = ['Meridian Data Tools, Inc.'], expected ['Meridian Data Tools, Inc.', 'Oakridge County Credit Union']
  - b1_license.txt: governing_law = None, expected 'Washington'
  - b1_license.txt: payment_net_days = None, expected 60
  - b1_license.txt: liability_cap = None, expected {'kind': 'amount', 'amount': 50000}
  - b1_license.txt: risk LONG_PAYMENT_TERMS missed
  - b1_license.txt: risk MISSING_GOVERNING_LAW flagged but not expected
  - b1_license.txt: clause 'Fees' typed None, expected 'payment'
  - b1_license.txt: clause 'Term' typed None, expected 'term'
  - b1_license.txt: clause 'Termination' typed None, expected 'termination'
  - b1_license.txt: clause 'Liability' typed None, expected 'liability'
  - b1_license.txt: clause 'Governing Law' typed None, expected 'governing_law'
  - b2_staffing_sow.txt: effective_date = None, expected '2026-11-03'
  - b2_staffing_sow.txt: initial_term_months = None, expected 9
  - b2_staffing_sow.txt: auto_renewal = False, expected True
  - b2_staffing_sow.txt: renewal_notice_days = None, expected 7
  - b2_staffing_sow.txt: risk SHORT_RENEWAL_NOTICE missed
  - b3_one_way_nda.txt: parties = ['Halcyon Therapeutics, Inc.'], expected ['Halcyon Therapeutics, Inc.', 'Dr. Priya Raman']
  - b3_one_way_nda.txt: initial_term_months = None, expected 60
