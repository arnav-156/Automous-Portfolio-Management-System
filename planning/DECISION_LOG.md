# Decision Log

| # | Date | Decision | Rationale | Evidence |
|---|---|---|---|---|
| D1 | 2026-12-12 | Synthetic regime-switching market instead of real data | offline reproducibility; real data needs network + licensing; events (halts, restricted lists, life events) must be injected anyway | RISK K5 |
| D2 | 2026-12-12 | No LLM agents | non-deterministic, costly, unverifiable for a "zero" claim; gate makes PM choice irrelevant to safety | RESEARCH §3.1, §10 |
| D3 | 2026-12-12 | Agents are deterministic objects driven by an orchestrator, not an async bus | reproducibility; 50 accounts need no concurrency | — |
| D4 | 2026-12-12 | Vol cap is a risk-budget rule (never create/worsen) rather than an absolute hard limit | can be mathematically infeasible with asset-class minimums in stress | ARCH §4, K3 |
| D5 | 2026-12-12 | Trade at close snapshot with bounded slippage; gate checks both cost extremes | sound under slippage (ARCH §5) | property test E8 |
| D6 | 2026-12-12 | Firm/personal restricted ⇒ no trading either side, position frozen (not a violation) | mirrors restricted-list practice | — |
| D7 | 2026-12-12 | Wash-sale enforced on buy side only (21 trading days after a loss sale) | sell-side variant would block breach cures | ponytail: simplification |
| D8 | 2026-12-12 | "Frozen-locked" violations (every held instrument in the rule's scope is untradeable and the batch buys none of them) are exempt from the no-worsening check, in gate and auditor | transaction costs of trades in *other* securities shrink total value and nudge a frozen weight up by ~1e-5; strict no-worsening deadlocked all cures for 38 days (seed 3, acct 24) | E4 rerun: 0 non-exempt open |
| D9 | 2026-12-12 | Wash-sale block yields when buying into an asset class whose floor is breached | wash sale is legal (loss deferral), mandate floors are not optional; all bond funds in wash window blocked bond-floor cure (seed 2, acct 4) | property test updated; test_wash_sale_yields_to_breached_asset_class_floor |
| D10 | 2026-12-12 | PM objective = excess return over cash; option `anchor` = track policy portfolio (SAA) + tilts | bug: total-return objective treated cash as 0% return | E4 |
| D11 | 2026-12-12 | Post-trade monitor runs RemediationAgent (greedy whole-share cure) whenever a curable violation remains after the PM step | PM partial cures / PM failure left floor breaches open (seed 2, acct 36) | test_pm_failure_does_not_stop_the_book |
| D12 | 2026-12-12 | Vol-cap de-risking is a mandated correction: exempt from turnover cap, must reduce excess | turnover cap blocked de-risking for 439 days in momentum config | E4 |
| D13 | 2026-12-12 | Approvals bound to account-state fingerprint, single use | stale approval could be replayed after a same-day state change | test_stale_approval_rejected_after_state_change |
| D14 | 2026-12-12 | PM optimiser bounds include one-day ADV reachability | illiquid target clipped by ADV left a floor breach for 2 days | E4 |
| D15 | 2026-12-12 | Selected PM: policy-anchored, no return signal (signal=zero) | E4: momentum -0.28 Sharpe vs benchmark & 1.37 turnover; BL prior +0.016 Sharpe (noise) at 2x turnover and higher vol; anchor+zero +0.002 Sharpe, 0.21 turnover, 5bp cost | E4_signal.json |
