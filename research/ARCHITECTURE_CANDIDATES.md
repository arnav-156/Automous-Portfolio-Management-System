# Architecture Candidates

## A. Monolithic constrained optimiser ("trust the optimiser")
- **Flow:** market data → per-account optimiser with all mandate constraints → orders → execution.
- **Components:** risk model, optimiser, order generator, executor.
- **Failure scenarios:** solver tolerance (SLSQP returns slightly infeasible points), integer-share rounding, rules the
  optimiser does not model (halts, ADV, wash sale, restricted list changes), stale mandate after a life event.
- **Testing:** must test the optimiser on every rule — the safety surface is the whole optimiser.

## B. Rule-based robo (model portfolio per risk band + drift rebalancing)
- **Flow:** risk band → static model portfolio (ETFs) → rebalance on drift.
- **Failure scenarios:** per-client exclusions / frozen positions break the model; no risk-model awareness;
  still needs execution-path checks.

## C. LLM multi-agent (TradingAgents-style) with rules in prompts
- **Flow:** analyst agents → debate → trader → LLM risk manager → execution.
- **Infrastructure:** LLM API; 50 accounts × 504 days × ≥5 calls ≈ 125k+ calls.
- **Failure scenarios:** hallucinated tickers/quantities, ignored constraints, non-reproducible runs, cost.
- **Testing:** statistical only; cannot support a universally-quantified "zero".

## D. Shielded multi-agent pipeline (selected for experimentation)
```
 MarketDataAgent ──► RiskModelAgent (LW-shrinkage Σ, published daily)
        │                    │
        ▼                    ▼
 ResearchAgent (BL prior + shrunk momentum views μ)
        │
 KYCAgent: client profile + firm policy ──► compiled Mandate (single source of truth)
        │
 MonitorAgent (daily, every account) ──► triggers: breach / drift / cash flow / mandate change / calendar
        │
 PortfolioManagerAgent (per account): constrained optimiser → integer orders
        │  proposal
        ▼
 ComplianceAgent (deterministic gate): trade-level rules + post-trade state at both cost extremes,
        never-create-or-worsen rule; returns Approval bound to the batch hash; repair = drop failing orders,
        α-bisection toward current holdings
        │  approved batch + approval
        ▼
 ExecutionAgent: refuses any batch whose hash is not approved; fills with bounded random slippage
        │
 Ledger ──► AuditAgent (independent code, sklearn risk model, replays every fill)
```
- **Key property:** safety depends only on the gate (+ execution refusing unapproved batches). The PM can be replaced
  by anything — including an adversarial random proposer — without risking a breach.
- **Failure scenarios:** gate bug (mitigated by property tests + independent auditor), mandate compile bug (auditor
  re-derives product eligibility from raw profile), infeasible mandates (vol cap vs equity minimum in stress).

## Hybrid considered: D with an LLM ResearchAgent
Architecturally free (views flow through the gate), but no evidence it improves risk-adjusted returns and it adds
cost & non-determinism. Deferred.

## Challenge assumptions
- *Can the problem be simplified?* Yes: the safety requirement is separable from performance. That is the core
  insight of D.
- *Unnecessary components?* An LLM, message bus, async runtime — none needed for 50 accounts; agents are objects with
  explicit message types called by a deterministic orchestrator (reproducible).
- *Combine components?* Risk model + market data could merge; kept separate because the auditor must recompute
  the risk model independently.

## Decision matrix

Weights reflect the stated priority: zero breaches ≫ everything else.

| Criterion (weight) | A optimiser | B robo | C LLM | D shielded |
|---|---|---|---|---|
| Safety guarantee strength (0.35) | 2 — depends on solver + full rule coverage | 3 — simple but no in-path check | 1 — probabilistic | 5 — reduced to one verifiable gate |
| Verifiability / testability (0.15) | 2 | 3 | 1 | 5 — gate is small, property-testable |
| Expected risk-adjusted perf. (0.15) | 4 | 3 | ? (unverified claims) 2 | 4 (same optimiser as A) |
| Handles events (life events, halts, restrictions) (0.10) | 3 | 2 | 3 | 5 — cure mode + frozen positions |
| Reproducibility (0.10) | 5 | 5 | 1 | 5 |
| Cost / latency (0.05) | 5 | 5 | 1 | 4 |
| Implementation complexity (0.10, higher=simpler) | 4 | 5 | 2 | 3 |
| **Weighted** | **2.95** | **3.30** | **1.40** | **4.65** |

Score basis: safety scored by "what must be correct for zero breaches to hold" (fewer/smaller components = higher).
Performance scored on DeMiguel et al. evidence that estimation-error-heavy methods rarely beat simple ones; D and A
share the optimiser. Scores are judgments; the experiments in experiments/ test the safety and performance claims.

Experiments to discriminate (see planning/EXPERIMENT_BACKLOG.md): A ≈ "constraint-aware PM, no gate";
gate-only-with-naive-PM; D full; D with adversarial PM.
