# Architecture Decisions (pointer + one-line rationale; full table in planning/DECISION_LOG.md)

- Architecture D: shielded multi-agent pipeline. PM proposes, ComplianceAgent disposes, ExecutionAgent refuses anything
  without a state-bound single-use approval, AuditAgent re-verifies independently. Safety ⟂ PM quality.
- Gate rule: never create or worsen any violation measure at either cost extreme; mandated corrections (cure mode)
  must strictly improve and are exempt from the turnover cap.
- Exemptions with exact definitions: frozen-locked violations (D8); wash-sale yields to breached floors (D9);
  de-risking exempt from turnover (D12).
- Liveness layer: monitor → PM → repair (drop failing orders, α-bisection) → post-trade RemediationAgent (D11).
- Selected PM: policy-anchored, no return signal (D15); risk aversion by risk band; ADV-aware bounds (D14).
- Deterministic, seeded, single-process agents (D3); synthetic market (D1); no LLM (D2).
