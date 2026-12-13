# Mutation Suite Results (phase 2)

Each row = one deliberate defect. DETECTED = an independent check fired. Command: `python -m verification.mutation_suite`.

| # | Defect | Detected | Evidence | s |
|---|---|---|---|---|
| 1 | gate: ADV rule removed | **SURVIVED** | 0 | 17.9 |
| 2 | gate: wash-sale rule removed | DETECTED | unsuitable=33 | 9.6 |
| 3 | engine table: risk-3 equity floor 35%->30% | DETECTED | differential mismatches=2/400 | 0.2 |
| 4 | reference table: risk-2 cash floor 3%->2% | DETECTED | differential mismatches=3/400 | 0.2 |
| 5 | engine security master: LEV3X complex=False | DETECTED | differential mismatches=68/400 | 0.2 |
| 6 | execution: fill price altered +1% | DETECTED | cost_cap=1079 approval=71 | 3.4 |
| 7 | ledger: one fill quantity +1 share | DETECTED | approval=20 struct=1 recon=61.34 | 0.6 |
| 8 | ledger: one fill deleted | DETECTED | approval=9 recon=3357.39 | 0.6 |
| 9 | approval replayed | DETECTED | approval=11 | 0.7 |
| 10 | approval forged (batch changed, hash kept) | DETECTED | approval=1 | 0.7 |
| 11 | stale market data (US_EQ one day late) | DETECTED | approval=114 cost_cap=50 | 4.0 |
| 12 | execution: no cancel after partial fill | DETECTED | struct=474 | 2.8 |
| 13 | gate: prefix certificate removed | DETECTED | test_prefix_safe_gate_is_sound_under_partial_fills failed: TypeError | 16.7 |
| 14 | engine: split not applied | DETECTED | recon=13011.7 approval=46 | 5.9 |
| 15 | engine: dividend not credited | DETECTED | div_recon=5069.7 | 3.9 |
| 16 | engine lots: HIFO silently relieved as FIFO | DETECTED | lot_recon=inf | 3.9 |
| 17 | gate: restricted list sell-side leak | DETECTED | test_restricted_liquidation_policy failed: AssertionError | 0.0 |
| 18 | gate: D27 nudge exemption ignores in-scope trades | DETECTED | test_prefix_nudge_unblocks_multi_breach_cure failed: AssertionError | 29783.4 |

Detected 17/18.
