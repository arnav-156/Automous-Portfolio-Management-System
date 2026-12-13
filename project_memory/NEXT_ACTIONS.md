# Next Actions (priority × dependency order)

## After phase 2 (2026-12-13) — supersedes items 2–4 and 7 below (done in phase 2; see PHASE2_REPORT.md)
1. **Human decisions:**
   - D27 nudge semantics.
   - D21 restricted liquidation.
   - F23b policy: a tolerance for transient vol-budget increases, or atomic basket execution.
   - Promote SEL or not.
2. **F23b, floor + vol swap liveness:** prototype atomic basket execution (all-or-none at the venue). Evaluate on stress seeds 300–304 only. Needs NEW held-out seeds (X7 seeds are now spent for this question).
3. **F24, data quality:**
   - Add a second independent price source.
   - Add a pre-trade price-tolerance check in the gate (reject when sources disagree).
   - Re-run X5.
4. **F25:** investigate D21's slow cures on dev / stress seeds (seed 101 is held-out; do not tune on it).
5. **Keyed approval signatures** (HMAC with a key the engine never holds).
6. **Shard accounts across processes** (X6: 250 accounts = 11.4 min).
7. **Real-data validation:** still BLOCKED.
8. **Second human author** for `apms/policy_ref.py` (two-person rule).

## Phase-1 list (historical)

1. **Real-data validation** (BLOCKED offline): plug a daily total-return price file (ETF/stock CSV) into a
   `Market` built from data; keep synthetic events (halts/restricted lists). Re-run E7 protocol.
2. **Restricted-list liquidation exception**: today a frozen ineligible position (e.g. FIN_B while firm-restricted)
   waits until release (exempt breach). Real compliance can approve an unsolicited liquidation — model a
   compliance-approved "sell-only" exception and measure exempt breach-days → 0.
3. **Execution realism**: decide at close t, execute at open t+1 with gate re-check at execution snapshot; gap risk
   between decision and fill. Safety unaffected by design (gate checks at execution); liveness/perf may change.
4. **Tax-lot accounting** (FIFO/specific-ID) instead of average cost; harvest losses deliberately.
5. **LLM or RL PM behind the gate** — E3 says safety holds; measure liveness & performance.
6. Second, independently-written policy table (two-person rule) to remove the common-mode spec risk (C14).
7. Scale test: 5,000 accounts (gate is per-account; PM optimisation dominates runtime).
