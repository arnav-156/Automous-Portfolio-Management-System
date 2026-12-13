# Next-Phase Adversarial Review (phase 2)

Stance: assume phase 2 made the system worse or its evidence weaker, and find out how. Ranked by severity ×
likelihood. Every number cites a result file in `experiments/results/phase2/` or a test in `tests/test_phase2.py`.

## 1. Did phase 2 weaken a safety property?

| Question | Finding | Evidence |
|---|---|---|
| Is the phase-1 baseline still reproducible? | Yes, bit-identical. All 20 phase-1 held-out ledgers (E7) re-run with the phase-2 code have the same hashes; the new independent auditor reproduces 0 active / 0 unsuitable / 0 non-exempt / 537 exempt, even with its stricter "all held positions frozen" exemption (D22) | `X0_legacy_reaudit.json`; `python run.py --seed 0` → `4dc1450f…1ce2` |
| Is the next-open + partial-fill path actually safe, or just untested? | Without the prefix certificate it is **not** safe: 7 active breaches in 126,000 account-days (X1g) — partial fills of multi-order rebalances leave `min:equity` / `cash_min` breaches no approved full batch would create | X1 row g; ARCH §3 proof; `test_prefix_safe_gate_is_sound_under_partial_fills` (2,000 cases), `test_prefix_safe_gate_near_binding_floor` |
| D27 (`prefix_nudge`) relaxes no-worsening. Is it a hole? | It is a **semantics extension**, opt-in, default OFF, and needs human compliance sign-off. Scope: intermediate prefixes only; position-cap / max-group breaches that already exist and whose scope the prefix does not trade; increase bounded by (T_pre−T_post)/T_post, i.e. by the cost cap. A too-wide version (ignoring in-scope trades) is caught by a test (mutation row 18). The auditor applies it only to batches that actually stopped early and counts every use | ARCH §9; `test_prefix_nudge_unblocks_multi_breach_cure`; `prefix_nudge_exempt` column |
| Could the planner (D28) or funded remediation (D29) introduce unsafe trades? | No by construction: both are proposers. Their output goes through the full gate. Planner output is property-tested to be a permutation that passes every prefix | `test_prefix_order_planner_output_is_a_safe_permutation` |
| Restricted-liquidation option: can it leak? | Implemented sell-only, cure-mode-only, scope-limited. First mutation-suite pass **missed** a sell-side leak (detector book lacked the FIN_B holders); fixed with a targeted unrelated-breach case. **Regulatory basis unverified** — no primary source found that a firm-restricted security may be sold to cure a mandate breach; default OFF | mutation row 17; `test_restricted_liquidation_policy`; D21 |
| Approval forgery | The hash is a public recipe (sha256), not a keyed MAC. A forged approval cannot execute (it is not in the gate's issued set). But an attacker who can rewrite the *log* consistently (batch + hash together) would pass the auditor's hash check; only the auditor's independent rule replay would still catch an unsafe trade. Use a signature with a key the engine never holds | `test_approval_bound_to_phase_marks_and_cannot_be_forged`; mutation rows 9–10 |

## 2. Weaknesses found in phase 2 (and status)

| Sev | Finding | Status |
|---|---|---|
| **High (liveness)** | Strict prefix certificate + positive costs make sequential cures of ≥2 breaches impossible: 19% of account-days left a curable breach unresolved, episodes to 357 days (F17) | FIXED for base/ca/illiquid books by D27 + D28 + resubmit (X1f/X1R: 8 unresolved, ≤3 days) — **D27 requires sign-off** |
| **High (liveness, open)** | Floor + vol-budget conflict: when the asset class with the breached floor also carries the portfolio's risk, a within-group rotation is the only cure and **no** sequential order passes per-measure no-worsening (F23b). Seen in the gap / bear / compound stress scenarios | PARTIAL (D29 MRC-funded floor cure); general case OPEN — needs atomic basket execution or a policy tolerance for transient vol-budget increases (human decision). See X4 final |
| **High (safety, conditional)** | Bad market data breaks the guarantee: decisions on defective marks gave 27 active breaches judged against true prices (F24). The gate is only as right as its marks | OPEN — detected (auditor: approval-digest mismatches) only because the auditor holds the true prices. Real use needs an independent second price source + pre-trade price tolerance check |
| Medium | Gap scenario realism: jumps hit bonds like equities (AGG σ ≈ 26%), exaggerating F23b | OPEN — scenario design; reported, not tuned away |
| Medium | Auditor-side D27 rule is covered only by end-to-end runs (the planned "exemption on completed batches" mutant could not be written without a hand-built ledger and was dropped rather than faked) | OPEN — gap in mutation coverage |
| Medium | Same author for engine, reference spec and auditor (Knight & Leveson 1986: independently written versions still fail together). Representation differs (text tables, percent units), and differential tests found 3/3 seeded table defects, but this is not two-person independence | OPEN — inherent; recommend a second human author for `policy_ref.py` |
| Medium | Mutation survivors on first pass (3/17) exposed weak test generators, not gate holes; one (ADV) is an equivalent mutant in base books because other caps bind first (max fill 4.9% of ADV with the rule removed) | FIXED (targeted tests); lesson recorded (F18/F19) |
| **High (evidence)** | The mutation harness counted *any* exception as a detection; the row-13 mutant crashed (stale signature) and was reported DETECTED. With the certificate genuinely removed, the generic 2,000-case soundness test still passes; only the near-floor test catches it | FIXED (harness counts only AssertionError, crashes → MUTANT ERROR; rerun 18/18). Generic generator weakness OPEN |
| Medium (held-out) | D21 restricted liquidation on held-out base: unresolved 10 → 261, 21-day episode, one account (F25). Exempt days fell 281 → 0, so this is reclassification, but the non-exempt metric got worse | OPEN — not tuned on held-out; D21 stays OFF |
| Medium | Scale: 250 accounts = 11.4 min single-process, above the 10-min target | OPEN — shard per account |
| Low | Validator: 12 false positives in ~2.1M clean instrument-days (genuine reversals in LEV3X/CRYPTO); stale runs < 4 days and spikes below max(20%, 10σ) are undetected | ACCEPTED (documented threshold) |
| Low | Runtime figures in X1–X5 were measured with 12 parallel workers (contention); only X6 is a clean runtime/memory measurement | Documented |

## 3. Are the performance claims honest?

- All results are **synthetic-market** simulations. No real-market validation exists (licensed data BLOCKED).
- Sharpe gap vs the policy benchmark is ≈ 0 (benchmark-equivalent), **not alpha**. 1/N and buy-and-hold benchmarks are
  reported alongside.
- Tax numbers (HIFO 20.7 vs FIFO 28.2 bp/yr estimated tax) use flat 37%/20% rates on net positive gains and simulated
  prices; illustrative only.
- "Zero breaches" means zero in the finite set of runs reported, under the stated definitions. It is not a universal
  guarantee; the proofs (ARCH §3, §9) cover the gate's logic under stated assumptions (bounded costs, correct marks,
  quasi-convex measures), not the implementation of every module.

## 4. Root-cause summary
Phase 2's liveness failures (F17, F23, F23b) share one cause: phase 1's atomic same-close execution hid the fact that
some cures are *swaps*, and swaps are not sequentially safe under strict per-measure rules. Safety tests could not see
this; only liveness metrics measured in the same experiment as safety (unresolved-after-window, episode length) could.
