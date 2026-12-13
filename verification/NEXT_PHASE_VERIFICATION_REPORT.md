# Next-Phase Verification Report (phase 2)

**Scope.** Every claim here is about **synthetic-market simulation** over the finite runs listed. No claim is universal.
Claim statuses are kept in `project_memory/CLAIM_REGISTER.md` (P1–P22).

## 1. How independence is achieved (avoiding common-mode failure)
| Layer | Engine side | Verifier side | Shared |
|---|---|---|---|
| Policy tables | `apms/clients.py`, `apms/universe.py` (fractions, Python dicts) | `apms/policy_ref.py` (text tables, percent units, own parser) | the written spec and the same author (UNVERIFIED independence, P17) |
| Rule evaluation | `apms/compliance.py` (vectorised measures) | `apms/audit.py` (per-rule replay, imports only `policy_ref`) | market data |
| Risk model | Ledoit–Wolf, own code | sklearn `LedoitWolf` | returns |
| Ledger | engine fills, lots, dividends, splits | full replay: cash, shares, lots, dividends, approvals (hash, phase, price digest) | the log itself |

`test_auditor_imports_no_engine_policy_table` fails if the auditor references engine policy names or modules.

## 2. Test suite: `python -m pytest tests -q` → **45 passed** (≈ 3 min)

### Phase 2 (`tests/test_phase2.py`)

**Engine vs independent policy spec**

| Test | Shows |
|---|---|
| differential_engine_vs_reference_policy (Hypothesis, 2,000) | engine eligibility, floors and caps equal the independent spec for random profiles |
| trade_tables_match_reference | same, per complexity/liquidity table |
| auditor_imports_no_engine_policy_table | independence is structural |

**Prefix certificate and liveness fixes**

| Test | Shows |
|---|---|
| prefix_safe_gate_is_sound_under_partial_fills (Hypothesis) | every prefix × fill fraction × cost of an approved batch creates/worsens no breach (incl. D27 bound) |
| prefix_safe_gate_near_binding_floor + generator non-vacuity | soundness where floors bind; the generator really produces binding cases |
| prefix_check_is_not_vacuous | the certificate rejects a batch the full-batch check accepts |
| prefix_order_planner_output_is_a_safe_permutation | D28 is a proposer only; its output passes the certificate |
| prefix_nudge_unblocks_multi_breach_cure | D27 enables the F17 cure and still rejects "buy before sell" |
| floor_cure_with_vol_over_budget_is_funded_and_prefix_safe | D29 / F23b |

**Restricted liquidation (D21)**

| Test | Shows |
|---|---|
| restricted_liquidation_policy | sell-only, cure-only, scope-limited; unrelated cures are rejected |
| restricted_liquidation_end_to_end_removes_exempt_breaches | 37 accounts, 310 days |

**Approvals and ledger tampering**

| Test | Shows |
|---|---|
| approval_bound_to_phase_marks_and_cannot_be_forged + stateful machine | approval binding, replay and forgery |
| auditor_detects_approval_and_ledger_tampering | the auditor is not vacuous |

**Engine behaviour**

| Test | Shows |
|---|---|
| checkpoint_restore_equals_uninterrupted_run | pickle checkpoint/restore gives an identical ledger |
| account_isolation_metamorphic | other accounts cannot change one account's ledger |
| duplicate_events_are_idempotent | dedupe works |
| no_lookahead_next_open | no look-ahead |

**Corporate actions and tax lots**

| Test | Shows |
|---|---|
| corporate_actions_preserve_total_return_wealth | splits and dividends preserve wealth |
| closes_unchanged_for_phase1_scenarios | close hash unchanged |
| lot_replay_engine_vs_auditor | lot replay matches |
| lot_and_dividend_tampering_detected | tampering detected |

**Data and targeted rule checks**

| Test | Shows |
|---|---|
| csv_round_trip_reproduces_run | CSV pipeline reproducible |
| validator_detects_injected_defects_without_false_positives | validator works |
| adv_rule_rejects_oversized_order | ADV rule (targeted; the end-to-end check is an equivalent mutant, see §3) |

### Phase 1 (`tests/test_gate_properties.py`, `tests/test_system.py`)
All 19 phase-1 tests are unchanged and pass. Phase-1 baseline: `python run.py --seed 0` →
`4dc1450ffb60257abff9b9b627f52533ae581a0119da0c3a59b6fa18561b1ce2`, AUDIT PASSED (X0: 20/20 held-out hashes identical).

## 3. Deliberate-defect (mutation) suite: `python -m verification.mutation_suite`
**Final run: 18/18 detected.**
- Full table: `verification/mutation_results.md`.
- The previous run is preserved as `mutation_results_v1.*`.

**History (honest):**
- **First pass: 14/17.** Three defects survived. Each exposed a weak test generator, not a gate hole:
  - ADV: an equivalent mutant in base books, because other caps bind first.
  - Restricted sell-side leak: no FIN_B holders in the detector's book.
  - Prefix removal: the random generator rarely binds floors.
  - Each got a targeted test (F18/F19).
- **Second pass: 17/18, invalid.** The row-13 mutant crashed with a TypeError (stale signature), and the harness counted any exception as a detection.
  - Fixed both. The mutant now matches the real signature, and only an AssertionError counts; a crash reports as `MUTANT ERROR`.
  - Rerun gave 18/18.
- **Residual weakness.** With the certificate removed, the generic 2,000-case soundness test **still passes**. Only `test_prefix_safe_gate_near_binding_floor` catches the defect. The generic generator is weak for this property; the targeted test carries it.

**Detection paths:**

| Detection path | Rows |
|---|---|
| End-to-end auditor | 2, 6–12, 14–16 |
| Independent-spec differential test | 3–5 |
| Targeted test | 1, 13, 17, 18 |

## 4. Experiment-level verification (auditor on every run)
| Evidence | Safety (act / uns / appr / str / capv) | Liveness |
|---|---|---|
| X7 held-out, 4 arms, 1,008,000 account-days | 0 / 0 / 0 / 0 / 0 | base 10 unresolved (≤3 d); stress 0; D21 arm base 261 (F25) |
| X4 stress, 6 scenarios × 5 seeds | 0 / 0 / 0 / 0 / 0 | bear / gap / compound FAIL (F23b) |
| X6 scale, 250 accounts; 1,260 days | 0 / 0 / 0 / 0 / 0 | 48 (≤9 d); 0 |
| X1g, certificate removed | **7** / 0 / 0 / 0 / 0 | — (negative control: the auditor sees the hole) |
| X5, defective data | **27** / 0 / up to 2,072 / 0 / up to 473 | F24 |

## 5. Not verified / blocked
- **Real-market validation: BLOCKED** (no licensed data). Synthetic results are not real-market evidence.
- **Regulatory acceptance** of D8 (exempt frozen positions), D21 (restricted liquidation) and D27 (prefix nudge): UNVERIFIED. These need human compliance review.
- **Two-person independence** of the policy spec: UNVERIFIED (same author).
- **Safety on wrong market data:** FAILED (F24). It is detected only because the auditor holds the true prices.
- **Keyed (signed) approvals:** not implemented. A consistent rewrite of log and hash is caught only by the independent rule replay.
- **Auditor-side D27** is covered only end-to-end. No dedicated mutant (it needs a hand-built ledger; not faked).
- Runtime figures in X1–X5 and X7 come from 12 parallel workers. Only X6 is a contention-free measurement.
