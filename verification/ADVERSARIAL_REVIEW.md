# Adversarial Review

Stance: assume the project is flawed; find out why. Findings ranked by severity × likelihood.

## 1. Challenges to the architecture
| Question | Answer / evidence |
|---|---|
| Is the shielded pipeline actually the right solution, or just the easiest? | The "zero" requirement is universally quantified; only architectures whose safety does not depend on the decision-maker can support it. E3 (adversarial PM) is the direct test. A monolithic optimiser (E1 ≈ "no gate") produced breaches on every dev seed. |
| Simpler alternative? | A static model-portfolio robo (our benchmark) is simpler and performs equally (E4/E5) — but it cannot by itself handle exclusions, frozen positions, life events, withdrawals and still needs an execution-path check. The PM we selected *is* essentially "policy portfolio under constraints"; the extra machinery is the compliance shell, which is the point. |
| Are components solving unnecessary problems? | The ResearchAgent's signals are not used in the selected config (D15). Kept only as an option; documented as unvalidated. Not removed because the gate's PM-agnosticism is a design claim tested with other PMs. |
| Hidden bottleneck? | Gate-rejection bisection costs up to 9 checks per rejected batch; matters only for misbehaving PMs (E2/E3 runtime). |
| Untested assumptions? | (a) same-bar execution at close (decide and fill at the same close); (b) synthetic market; (c) average-cost basis for wash-sale detection; (d) slippage bounded by a known per-liquidity maximum — if real slippage can exceed the bound, the two-extreme proof no longer covers it. |

## 2. Weaknesses found (and status)
| Sev | Finding | Status |
|---|---|---|
| Critical (if exploited) | Approval not bound to account state → stale approval replay | FIXED (D13), regression test |
| High (liveness) | Strict no-worsening deadlocks cures when a frozen position is over its cap (cost denominator) | FIXED (D8), gate + auditor, property test semantics |
| High (liveness) | Tax rule (wash sale) blocked mandatory floor cures | FIXED (D9) |
| High (liveness) | Turnover cap blocked mandated de-risking | FIXED (D12) |
| Medium | Remediation could not fund all-cash accounts / preferred complex products | FIXED (F10/F11) |
| Medium | Objective ignored cash return | FIXED (D10) |
| Medium | Definitions are ours: "exempt" passive breaches (frozen positions) could be seen as breaches by a stricter reviewer | OPEN — reported separately in every table, never hidden |
| Medium | Auditor and gate share the policy *tables* and the spec (by design). A wrong table entry would be invisible to both | OPEN — mitigated by unit tests on specific rules; inherent to any spec |
| Medium | Same-bar decision/execution (close prices known when deciding) slightly optimistic for performance; does not affect safety because the gate checks at the execution snapshot | OPEN (documented limitation) |
| Low | Gate strict-improvement check in cure mode evaluated at two cost extremes; the *sum* of mixed-monotone measures can peak inside the interval. This is a liveness/quantitative-suitability criterion, not the safety property (per-measure no-worsening is exact) | ACCEPTED |
| Low | Withdrawal capped at 90% of account value per day; a client asking for 100% would be partially served | ACCEPTED (counted as `withdrawal_shortfalls`) |

## 3. Root-cause analysis summary
Every liveness failure (F1–F12, project_memory/KNOWN_FAILURES.md) was a rule *interaction* that a per-rule test
could not catch; all were found by full-system runs on dev seeds and then pinned by a regression test or by the
property test's semantics. Why existing tests missed them: they were per-rule; the property test checks safety, not
liveness. Response: E7 evaluates liveness (open non-exempt passive breaches) on held-out seeds and a stress scenario
that were never used during development.

## 4. Remaining risks
See verification/VERIFICATION_REPORT.md §Blocked/Not verified.
