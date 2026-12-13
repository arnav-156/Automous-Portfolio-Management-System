# Claim Register (phase 2, 2026-12-13)

Categories: VERIFIED / PARTIALLY VERIFIED / UNVERIFIED / BLOCKED / FAILED. "Verified" always means *in synthetic
simulation, on the finite runs listed*. Phase-1 claims C1–C14 are in verification/VERIFICATION_REPORT.md and remain
valid for `Config()` defaults (X0: 20/20 ledger hashes identical).

| # | Claim | Evidence | Status |
|---|---|---|---|
| P1 | Phase-1 behaviour preserved bit-identically by phase-2 code | X0: 20/20 E7 ledger hashes equal; `run.py --seed 0` hash 4dc1450f…1ce2 | VERIFIED |
| P2 | Independent reference policy (`apms/policy_ref.py`) agrees with the engine's tables | Hypothesis differential test (2,000 cases) + explicit tables; mutation rows 3–5 (seeded table defects found on both sides) | VERIFIED (same author — see P17) |
| P3 | Auditor imports no engine policy code | `test_auditor_imports_no_engine_policy_table` | VERIFIED |
| P4 | Next-open execution with partial fills is unsafe without a prefix certificate | X1g: 7 active breaches / 126,000 account-days | VERIFIED (negative result) |
| P5 | Prefix certificate is sound: every executed prefix of an approved batch at any fill within the cost bound creates/worsens no breach | proof ARCH §3/§9; property tests (2,000 + near-binding-floor cases, non-vacuity tests); 0 active in every X1–X7 run with the certificate on and correct marks (exceptions: X1g certificate off; X5 bad data) | VERIFIED (within model: bounded costs, correct marks) |
| P6 | Strict certificate preserves liveness | X1c–e: 24,4xx unresolved, episodes 357 d | FAILED → fixed by P7 |
| P7 | D27 + D28 + resubmit restore liveness on base books | X1f 8 unresolved (≤3 d); X1R ff 5% → 8; X7 base 10 (≤3 d), stress 0 | VERIFIED; D27 semantics need human sign-off |
| P8 | Liveness under bear / gap / compound stress | X4: 1,113 / 1,189 / 951 unresolved, episodes 70 / 168 / 137 d | FAILED (F23b open) |
| P9 | Safety under stress and compound scenarios | X4: 0 active / 0 unsuitable / 0 auditor violations, 6 scenarios × 5 seeds | VERIFIED (finite) |
| P10 | Held-out safety of SEL | X7: 0 / 0 / 0 over 1,008,000 account-days (4 arms) | VERIFIED (finite) |
| P11 | Approvals bound to state, phase and price digest; replay/forgery detected | tests + mutation rows 9–10 | VERIFIED; hash unkeyed — consistent log+hash rewrite caught only by rule replay (PARTIAL for tamper-evidence) |
| P12 | Corporate actions (splits, dividends) preserve wealth and are independently reconciled | CA identity test; X4 ca: recon 0; mutation rows 14–15 | VERIFIED |
| P13 | Tax lots replayed independently; HIFO lowers estimated tax vs FIFO | X3: 20.7 vs 28.2 bp/yr, lot recon 0; mutation row 16 | VERIFIED (illustrative flat rates) |
| P14 | Restricted liquidation (D21) removes exempt episodes without safety cost | dev X2 230 → 3 exempt days; X7 stress 268 → 9; X7 base 281 → 0 but unresolved 10 → 261 (F25); regulatory basis not found | PARTIALLY VERIFIED |
| P15 | Data-quality validator detects injected defects | 640/640; 12 FP / 100 clean markets | VERIFIED (for the injected defect classes) |
| P16 | Safety holds on defective input data | X5: 27 active (ffill and quarantine) | FAILED (F24) |
| P17 | Two-person independence of the policy spec | same author wrote both | UNVERIFIED |
| P18 | Mutation suite detects every seeded defect | 18/18 final run (verification/mutation_results.md); first pass 14/17, generators fixed; generic soundness test alone misses certificate removal | VERIFIED for the 18 seeded defects (not exhaustive) |
| P19 | Scales to 250 accounts / 1,260 days within S7 runtime | X6: 250 accts 682 s (> 600 s), 56 MB; 1,260 days 288 s; safety 0/0/0 | PARTIALLY VERIFIED (correct at scale; 250-account run over the 10-min target, no sharding) |
| P20 | Performance | X7 Sharpe gap −0.001 / +0.006 vs policy benchmark | VERIFIED benchmark-equivalent; **not alpha** |
| P21 | Real-market validation | no licensed data source | BLOCKED |
| P22 | Regulatory acceptance of breach / exemption definitions (D8, D21, D27) | — | UNVERIFIED (needs human compliance review) |
