# Known Failures and Lessons (preserved, including fixed ones)

| # | Failure | Found by | Root cause | Fix | Regression test |
|---|---|---|---|---|---|
| F1 | Aware PM batches rejected ("creates/worsens min:equity") | smoke run | PM ignored wash-sale blocks; repair dropped the blocked buys, leaving unbalanced sells | wash-blocked instruments get `hi = x0` in optimiser | system runs |
| F2 | Small accounts: cure batches failed / floors open | full run seed 0, acct 22 ($41k) | integer-share rounding of many sub-share corrections; tiny-trade skipping | nearest rounding, no min-trade skip; RemediationAgent | test_remediation_cures_small_account_equity_shortfall |
| F3 | Floor rounding sold 1 share of everything | debug acct 22 | `floor()` turned -0.3 share sells into -1 | round to nearest | — |
| F4 | Projection remediation spread $130 over 10 funds → 0 shares | debug acct 22 | L2 projection spreads; integer shares | greedy whole-share remediation | same |
| F5 | Objective treated cash as 0% return | code review | used total μ instead of μ − RF | excess returns (D10) | — |
| F6 | 38-day deadlock: no cure possible while FIN_B restricted | E4 seed 3 acct 24 | costs nudge frozen weights up; strict no-worsening rejects everything | frozen-locked exemption (D8) in gate + auditor | property test (frozen semantics) |
| F7 | Bond floor open 14 days | E4 seed 2 acct 4 | wash sale blocked every bond fund | D9 precedence | test_wash_sale_yields_to_breached_asset_class_floor |
| F8 | Floor open 2 days on $3M account | E4 seed 2 | ADV clip on illiquid target | ADV bounds in optimiser (D14) | — |
| F9 | Partial cure / PM infeasible left breaches open | E4 seed 2 acct 36 | remediation only after gate rejection | post-trade remediation loop (D11) | test_pm_failure_does_not_stop_the_book |
| F10 | Remediation could not fund all-cash account | test_pm_failure (new) | first fix > any single fund's 40% cap → no candidate | buy up to instrument + group headroom | same |
| F11 | Remediation bought LEV3X (complex) first | same | candidate ranking ignored complexity/group caps | rank plain liquid funds first, cap by group headroom | same |
| F12 | Vol above cap 439 days (momentum config) | E4 | de-risking counted as discretionary → turnover cap | D12 | — |
| F13 | Stale approval replay possible | adversarial self-review | approval not bound to account state | D13 | test_stale_approval_rejected_after_state_change |
| F14 | Test fixtures sat exactly on a 40% cap → cost creep rejected | tests | gate correct; fixture wrong | fixture fixed | — |

Lessons: (1) every liveness failure was a *rule-interaction* (costs × frozen positions, tax × floors, liquidity × floors,
turnover × de-risking) — safety never failed once the gate existed; (2) small accounts + integer shares are where
continuous-weight optimisers break; (3) an always-on post-trade monitor is cheaper than making the PM perfect.
