# Next Actions (priority × dependency order)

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
