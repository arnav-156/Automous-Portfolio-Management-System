# Research Knowledge (condensed; full report: research/RESEARCH_REPORT.md)

- Safety must live in the execution path, not the decision-maker (OMS pre-trade practice; shielding, arXiv:1708.08611;
  shielded execution, arXiv:2510.04952).
- LLM trading agents (TradingAgents arXiv:2412.20138; FinMem/FinAgent/FinCon via InvestorBench arXiv:2412.18174) are
  single-ticker or tiny-portfolio, non-deterministic, and offer no suitability layer → not used (D2).
- Suitability = reasonable-basis + customer-specific + quantitative (FINRA 2111; Reg BI). Quantitative → turnover cap
  using min(buys, sells)/avg equity (SEC fund-turnover convention; excludes investing new cash).
- Active vs passive breach distinction and cure windows are industry/firm practice (CSSF), not universal constants.
- Estimation error dominates mean-variance (DeMiguel et al. 2009) → shrink everything; Ledoit-Wolf covariance.
- Our own derivation: with positions marked at close, every violation measure is monotone in total fill cost ⇒
  checking zero-cost and max-cost extremes covers all fills (SYSTEM_ARCHITECTURE §5; property-tested).
- Convexity of violation measures ⇒ α-scaling toward current holdings never worsens (modulo integer/costs; gate rechecks).
- Empirical (E4): in a market with no built-in return predictability, return signals add turnover but no Sharpe;
  policy-anchored allocation matches the benchmark at the lowest turnover.
