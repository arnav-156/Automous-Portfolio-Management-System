# Mutation Suite Results (phase 2)

Each row = one deliberate defect. DETECTED = an independent check fired. Command: `python -m verification.mutation_suite`.

| # | Defect | Detected | Evidence | s |
|---|---|---|---|---|
| 1 | gate: ADV rule removed | DETECTED | test_adv_rule_rejects_oversized_order failed: AssertionError | 0.7 |
| 2 | gate: wash-sale rule removed | DETECTED | unsuitable=33 | 5.9 |
| 3 | engine table: risk-3 equity floor 35%->30% | DETECTED | differential mismatches=2/400 | 0.1 |
| 4 | reference table: risk-2 cash floor 3%->2% | DETECTED | differential mismatches=3/400 | 0.1 |
| 5 | engine security master: LEV3X complex=False | DETECTED | differential mismatches=68/400 | 0.1 |
| 6 | execution: fill price altered +1% | DETECTED | cost_cap=1079 approval=71 | 2.0 |
| 7 | ledger: one fill quantity +1 share | DETECTED | approval=20 struct=1 recon=61.34 | 0.4 |
| 8 | ledger: one fill deleted | DETECTED | approval=9 recon=3357.39 | 0.4 |
| 9 | approval replayed | DETECTED | approval=11 | 0.4 |
| 10 | approval forged (batch changed, hash kept) | DETECTED | approval=1 | 0.4 |
| 11 | stale market data (US_EQ one day late) | DETECTED | approval=114 cost_cap=50 | 2.4 |
| 12 | execution: no cancel after partial fill | DETECTED | struct=474 | 2.0 |
| 13 | gate: prefix certificate removed | DETECTED | test_prefix_safe_gate_near_binding_floor failed: AssertionError | 32.4 |
| 14 | engine: split not applied | DETECTED | recon=13011.7 approval=46 | 3.8 |
| 15 | engine: dividend not credited | DETECTED | div_recon=5069.7 | 2.5 |
| 16 | engine lots: HIFO silently relieved as FIFO | DETECTED | lot_recon=inf | 2.3 |
| 17 | gate: restricted list sell-side leak | DETECTED | test_restricted_liquidation_policy failed: AssertionError | 0.0 |
| 18 | gate: D27 nudge exemption ignores in-scope trades | DETECTED | test_prefix_nudge_unblocks_multi_breach_cure failed: AssertionError | 0.0 |

Detected 18/18.
