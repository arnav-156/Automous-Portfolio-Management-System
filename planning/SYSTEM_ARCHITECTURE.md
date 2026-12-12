# System Architecture (candidate D — shielded multi-agent pipeline)

## 1. Components (package `apms/`)
| Module | Agent / role | Responsibility |
|---|---|---|
| universe.py | — | instrument master + firm policy tables (data only) |
| market.py | MarketDataAgent | regime-switching factor simulator; halts, crash event, firm restricted list schedule |
| clients.py | KYCAgent | 50 client profiles, cash flows, life events; compiles profile → `Mandate` |
| risk.py | RiskModelAgent, ResearchAgent | Ledoit-Wolf Σ on trailing 252d (data ≤ t only); BL-prior + shrunk momentum μ |
| portfolio.py | PortfolioManagerAgent | constrained optimiser (SLSQP) → integer orders |
| compliance.py | ComplianceAgent | violation measures, trade checks, gate, approvals |
| execution.py | ExecutionAgent | executes only approved batches; bounded slippage; account ledger |
| orchestrator.py | Orchestrator + MonitorAgent | daily loop, triggers, repair loop, metrics |
| audit.py | AuditAgent | independent replay of the ledger; separate code path; sklearn LW risk model |

## 2. Daily execution flow (day t, close snapshot)
1. MarketDataAgent publishes prices_t, halts_t, firm restricted list_t.
2. RiskModelAgent publishes Σ_t from returns ≤ t; ResearchAgent publishes μ_t (refreshed every 21 days).
3. KYCAgent applies due life events → recompiles mandates; cash flows credited.
4. MonitorAgent evaluates every account: violations, risk-budget, drift from last target, triggers.
5. For triggered accounts: PM proposes target weights → integer orders.
6. ComplianceAgent gate; on rejection the orchestrator repairs (drop failing orders → α-bisection) and re-submits.
7. ExecutionAgent fills approved batch; withdrawals paid from cash.
8. EOD snapshot recorded to ledger.
After day 503: AuditAgent replays the ledger independently.

## 3. Interfaces
- `Mandate`: allowed[N], max_w[N], groups[(name, mask, lo, hi)], cash_min, vol_cap, taxable, personal_restricted.
- `Order(idx, qty)` integer qty, sign = side. `Batch = tuple[Order]`.
- `ComplianceAgent.check(acct, batch, ctx) -> Decision(approved, reasons, per_order_fail, approval)`.
- `Approval(batch_hash, account, day)`; `ExecutionAgent.execute(acct, batch, approval)` raises if hash not registered.

## 4. Gate rule (never create, never worsen)
For every violation measure v_r (hard rules and risk budget): approve only if
`v_r(post) ≤ tol` when `v_r(pre) ≤ tol`, else `v_r(post) ≤ v_r(pre) + tol`. All trade-level rules must pass for
every order. Turnover cap applies to discretionary batches only; batches in *cure* mode (pre-state has violations or a
withdrawal is pending) must strictly reduce total hard violation or fund the withdrawal.

## 5. Soundness under slippage (derivation)
Fill cost c ∈ [0, c_max], c_max = Σ |q_i| p_i s_i (s_i = instrument max slippage). Positions are valued at close, so
post-trade value of each risky position v_i is independent of c; cash = cash_mid − c; total T = T_mid − c.
Each weight w_i = v_i / T is monotone in c; any group weight Σ_{i∈g} v_i / T is monotone; cash weight
(cash_mid − c)/(T_mid − c) is monotone (derivative sign fixed by sign of T_mid − cash_mid ≥ 0); portfolio vol
√(vᵀΣv)/T is monotone. Every violation measure is max(0, monotone) ⇒ its maximum over c is attained at c=0 or
c=c_max. Checking both extremes therefore covers every realised fill. Verified empirically by property test.

## 6. Repair & convexity
All violation measures are convex in weights (linear bands, norm-based vol). For compliant current x0 and compliant
target x1, every x_α = (1−α)x0 + αx1 is compliant; for non-compliant x0, v(x_α) ≤ (1−α)v(x0) ⇒ no worsening.
Integer rounding and costs break exact convexity — the gate re-checks every α, so repair cannot introduce a breach.

## 7. Error handling
Optimiser failure / NaN ⇒ fallback chain: (a) drop vol constraint and minimise vol, (b) remove internal buffers,
(c) hold. The gate is the last line: a bad proposal is rejected, never executed. Exceptions in a single account's
PM are caught and logged; that account holds for the day.

## 8. Monitoring & observability
Per-day per-account EOD record (value, weights, violations); per-decision log (trigger, proposal, gate verdict,
reasons, α). Ledger hash for reproducibility.

## 9. Testing boundaries
Gate & violation measures: unit + Hypothesis property tests. Auditor: shares no logic with compliance.py (only policy
data tables). End-to-end: full runs on dev seeds; final evaluation on held-out seeds + stress scenario.
