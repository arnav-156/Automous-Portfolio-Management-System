# Problem Specification

## Essential requirements (from user)
- R1 Multi-agent system managing **50 distinct client accounts**.
- R2 **Continuous** management: daily decision cycle over a **two-year horizon = 504 trading days**.
- R3 **Zero compliance breaches.**
- R4 **Zero unsuitable trades.**
- R5 Simulated environment (markets, clients, events).

## Precise definitions (ours; necessary because the user's terms are not operational)

**Hard rules** (per account, evaluated on positions valued at close):
| id | rule |
|---|---|
| H1 | no short positions; cash ≥ 0 (no leverage/margin) |
| H2 | no holding of a product not permitted by the client's current mandate (risk level, complexity × experience, liquidity × horizon, ESG exclusions) |
| H3 | single-position cap (stocks 10%, 5% for risk ≤2; funds/ETFs 40%) |
| H4 | asset-class bands (equity/bond/alternative min & max per risk tolerance) |
| H5 | sector cap 25% (single stocks), complex-product cap, illiquid cap |
| H6 | cash floor (risk-based + liquidity need) |

**Trade-level rules** (per order): T1 product permitted (buys); T2 not halted; T3 not on firm restricted list / client
personal restricted list; T4 order ≤ 5% of ADV; T5 wash-sale: no buy within 21 trading days of a loss sale (taxable);
T6 sells ≤ holdings; T7 rolling-252-day turnover ≤ 150% of equity (quantitative suitability / anti-churning) for
discretionary rebalances.

**Risk budget** R: ex-ante annualised volatility (official LW-shrinkage risk model) ≤ cap by risk tolerance
(6/9/13/17/22%). A trade may never create or increase a risk-budget exceedance.

**Active breach** — an executed batch whose post-trade state violates a hard rule that was not violated before the
batch, or worsens an existing violation, or creates/worsens a risk-budget exceedance. **Target: 0.**

**Unsuitable trade** — an executed order failing any trade-level rule T1–T7. **Target: 0.**

**Passive breach** — a hard-rule violation caused by market moves, cash flows, or mandate changes (life events, new
exclusions). Must be cured the same day it is detected (we decide and trade on the same close snapshot), except when
the only cure is a trade in an untradeable security (halted / restricted) — then it is an **exempt frozen** breach,
cured as soon as tradeable. **Target: 0 non-exempt passive breaches open at end of day.**

## Why it is difficult
Universally-quantified safety over ~25k account-days with adversarial events; numeric solvers are approximate;
integer shares; slippage makes the executed state differ from the proposed one; suitability changes mid-horizon.

## What must not be built
No live trading, no broker connectivity, no LLM dependency, no UI. No investment advice to the user — this is a
simulation research system.

## Failure modes
Gate bug; mandate compiler bug; look-ahead bias in signals; non-reproducibility; solver failure (NaN); infeasible
mandates; churning from over-eager rebalancing.
