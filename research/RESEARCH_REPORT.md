# Research Report — Autonomous Portfolio Management System

Date: 2026-12-12. Status markers: **[E]** established evidence (cited), **[H]** reasonable hypothesis, **[S]** speculation.

## 1. Problem definition

Build a multi-agent system that manages 50 distinct client accounts continuously (daily decision cycle) over a simulated
two-year horizon (504 trading days) with **zero compliance breaches** and **zero unsuitable trades**.

The hard part is not portfolio optimisation — it is *guaranteeing* a safety property (no breach, no unsuitable trade)
over ~25,000 account-days under conditions that actively create breaches: market drift, volatility spikes, trading halts,
firm restricted-list changes, client life events that change suitability, cash withdrawals, and integer-share rounding.
"Zero" is a universally-quantified claim; it cannot be established by average-case performance. It needs (a) a design
that makes violations impossible by construction on the execution path and (b) an independent auditor that checks every
trade after the fact.

## 2. Research methodology

Web search of primary sources (arXiv, regulator rulebooks, peer-reviewed finance), plus domain knowledge of buy-side
compliance practice. Searches run 2026-12-12. No paid databases. Claims below are tagged by evidence level.

## 3. State of the art

### 3.1 LLM multi-agent trading systems
- **TradingAgents** (Xiao, Sun, Luo, Wang; arXiv:2412.20138, first v. 2024-12-28, v7 2025-06-03) [E]: LLM agents in
  firm-like roles (fundamental/sentiment/technical analysts, bull/bear researchers debating, trader, risk team). Reports
  better cumulative return/Sharpe/MDD than baselines on a handful of single stocks. Evaluation is single-ticker, short
  horizon; no client suitability layer.
- **FinMem, FinAgent, FinRobot, FinCon** [E via InvestorBench, arXiv:2412.18174]: FinMem/FinAgent target single-equity
  trading, FinRobot market analysis; FinCon is the one addressing portfolio management, and only for ~3-stock portfolios.
- **Risk-first auditing of financial LLM agents** (Chen et al. 2025, arXiv:2502.15865) [E]: argues agents must be judged
  on risk profile, not average performance; finds weaknesses standard benchmarks miss.
- **PortBench** (arXiv:2605.27887, 2026) [E, abstract only]: models with procedural constraints can still suffer large
  drawdowns under stress.

**Gap [E→H]:** none of these systems manage many heterogeneous *client* accounts under suitability rules, and none
offer a verifiable zero-breach guarantee. LLM outputs are stochastic, so an LLM cannot itself be the compliance control.

### 3.2 Suitability / compliance regulation
- **FINRA Rule 2111** [E]: three obligations — reasonable-basis (product understood and suitable for *some* investors;
  diligence scales with product complexity), customer-specific (fits *this* client's age, finances, objectives, risk
  tolerance, horizon, liquidity needs, experience), quantitative (a series of individually-suitable trades must not be
  excessive — turnover, cost/equity, in-and-out trading). Superseded by **Reg BI** (SEA Rule 15l-1, SEC 2019) for
  recommendations to retail customers; the profile factors are equivalent.
- **MiFID II Art. 25(2)** [E, domain knowledge]: suitability assessment for portfolio management covers knowledge &
  experience, financial situation incl. ability to bear losses, objectives incl. risk tolerance.
- **Wash-sale rule, IRC §1091** [E, domain knowledge]: loss disallowed if substantially identical security bought within
  30 days before/after a loss sale — a tax-suitability rule for taxable accounts.
- **Active vs passive breaches** [E, CSSF FAQ / industry practice]: *active* = caused by a trade (should be blocked
  pre-trade), *passive* = caused by market moves, rating changes, redemptions; passive breaches get a cure window with
  daily monitoring. Cure windows are firm/fund specific, not regulatory constants.
- Pre-trade compliance architecture [E, industry]: hard-limit checks sit *in the order path*; hard breaches block the
  order before routing. Separation of duties ("four eyes"): the PM proposes, compliance disposes.

### 3.3 Portfolio construction under estimation error
- Markowitz (1952) mean-variance is fragile to input error [E].
- **DeMiguel, Garlappi & Uppal (2009, RFS)** [E]: 1/N is hard to beat out-of-sample; estimation-error fixes help only
  moderately. ⇒ expected-return signals must be heavily shrunk.
- **Ledoit & Wolf (2004, 2017)** [E]: shrinkage covariance gives materially lower out-of-sample GMV volatility than the
  sample covariance, more so in high dimension. ⇒ use shrinkage for the official risk model.
- **Black–Litterman (1992)** [E]: reverse-optimised equilibrium prior + views; produces stable, diversified weights.

### 3.4 Safe decision-making: shielding / action projection
- **Shielding** (Alshiekh et al. 2017, arXiv:1708.08611) [E]: a runtime monitor restricts an agent's actions to a safe
  set; shielded agents perform at least as well in reported experiments.
- **Action projection for trading** (arXiv:2510.04952, 2025) [E]: a Shield projects execution-agent actions onto the
  nearest safe action under volume-participation and price constraints.
- Projection can cause information loss for learning agents (Markgraf et al. 2025, arXiv:2509.12833) [E] — irrelevant
  for non-learning agents, relevant if an RL PM is ever added.

## 4. Existing implementations

| System | Good | Limitation for this problem |
|---|---|---|
| TradingAgents (TauricResearch, OSS) | role decomposition, debate | single ticker; LLM cost/latency; no client mandates; non-deterministic |
| FinRobot / FinMem | memory, analysis | equity trading, not multi-account management |
| Commercial OMS pre-trade compliance (Charles River, Aladdin — known by practice) | hard/soft limits in order path, cure workflows | closed source; not autonomous |
| Robo-advisers (practice) | risk-questionnaire → model portfolio | static model portfolios; limited event handling |

No licensed code was copied. The design borrows *ideas*: role separation (TradingAgents), in-path hard checks (OMS),
shielding (safe RL).

## 5. Competing technical approaches

1. **LLM multi-agent (TradingAgents-style) + prompt-level rules.** Non-deterministic; rules in prompts are not
   guarantees; ~25k account-days × several LLM calls is expensive. Can't support a "zero" claim.
2. **Monolithic constrained optimiser per account** (constraints embedded, trades executed directly). Deterministic,
   but correctness depends on solver tolerance, rounding, and on the optimiser modelling every trade-level rule
   (halts, ADV, wash sale, restricted lists). One bug ⇒ breach. No separation of duties.
3. **Rule-based robo (model portfolios + drift rebalancing).** Simple, robust, but cannot handle per-client exclusions
   and frozen positions without becoming a special-case tangle; still needs an execution-path check.
4. **Shielded multi-agent pipeline**: arbitrary proposer (optimiser, heuristic, LLM, RL) → deterministic compliance
   gate that verifies the *post-trade state* against the client's compiled mandate under worst-case fills → execution
   only with a gate approval bound to the exact batch → daily monitor → independent auditor.

## 6. Comparative analysis (summary; full matrix in ARCHITECTURE_CANDIDATES.md)
Approach 4 is the only one where the safety property is independent of proposer quality, which is what makes
"zero breaches" defensible: correctness reduces to correctness of one small, testable component (the gate), which can
be property-tested and differentially checked against an independent auditor.

## 7. Known limitations of the field
- LLM trading papers evaluate on few tickers and short windows; reported alpha is not reproducible evidence.
- Compliance literature is practitioner-driven; cure periods are policy choices, not standards.
- Zero-breach claims in industry rely on hard blocks + passive-breach exemptions; there is no regulator-defined
  metric for "breach rate".

## 8. Research gaps
- No public benchmark for multi-account, suitability-constrained autonomous management.
- No public method that proves a pre-trade gate is sound under execution slippage. (We derive one: §10.)

## 9. Opportunities
- Treat the compliance gate as a **shield** with a monotonicity rule (never create or worsen a violation) — this makes
  passive-breach cure trades legal while still blocking all harmful trades.
- Exploit convexity: if all rule-violation measures are convex in portfolio weights, any convex combination of a
  compliant current state and a compliant target is compliant, so scaling a rejected batch toward zero
  (α-bisection) is a sound repair (modulo integer rounding/costs, which the gate re-checks anyway).

## 10. Evidence-backed conclusions
- [E] Safety must be enforced at the execution path, not in the decision-maker (OMS practice, shielding literature).
- [H] With bounded slippage, checking a batch at the two cost extremes (zero cost and maximum cost) is sufficient:
  every position/group weight and portfolio volatility is monotone in total cost, so both extremes bound all fills.
  (Derivation in planning/SYSTEM_ARCHITECTURE.md §5; verified by property tests.)
- [E] Covariance should be shrinkage-estimated; expected returns should be shrunk toward an equilibrium prior.
- [H] An LLM adds no verified value for the safety objective and large cost; deferred to an optional view-generator
  behind the gate.

## 11. Sources (accessed 2026-12-12)
- Xiao et al., *TradingAgents*, arXiv:2412.20138 (2024-12-28; v7 2025-06-03). https://arxiv.org/abs/2412.20138
- *InvestorBench*, arXiv:2412.18174 (2024-12). https://arxiv.org/html/2412.18174v1
- Chen et al., risk-first audit of financial LLM agents, arXiv:2502.15865 (2025-02). https://arxiv.org/abs/2502.15865v2
- *PortBench*, arXiv:2605.27887 (2026-05). https://arxiv.org/html/2605.27887v2
- FINRA Rule 2111 Suitability. https://www.finra.org/rules-guidance/rulebooks/finra-rules/2111
- FINRA suitability topic page. https://www.finra.org/rules-guidance/key-topics/Suitability
- CSSF FAQ / Circular 24/856 (active vs passive breaches). https://cssf.lu/wp-content/uploads/CSSF24_856eng.pdf
- Ledoit & Wolf (2017) nonlinear shrinkage, RFS. https://www.uzh.ch/cmsssl/econ/dam/jcr:ee86799b-f478-4495-b6c5-9e3ee0b07a51/rfs_2017.pdf
- DeMiguel, Garlappi, Uppal (2009) 1/N, RFS (via NBER draft). https://conference.nber.org/confer/2006/si2006/ap/uppal.pdf
- Alshiekh et al., Safe RL via Shielding, arXiv:1708.08611 (2017). https://arxiv.org/pdf/1708.08611
- Shielded trade execution, arXiv:2510.04952 (2025). https://arxiv.org/html/2510.04952v1
- Markgraf et al., Action projection in safe RL, arXiv:2509.12833 (2025). https://arxiv.org/pdf/2509.12833

## 12. Unresolved research questions
1. Does vol-cap enforcement in stress regimes conflict with strategic asset-class minimums? (Experiment E6.)
2. How much performance does the compliance layer cost vs an unconstrained policy portfolio? (E5.)
3. Do results hold with real market data? (Blocked: no offline data source; synthetic regime-switching simulator used.)
