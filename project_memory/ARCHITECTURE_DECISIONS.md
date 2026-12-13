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

## Phase 2 (2026-12-13) — all new behaviour behind explicit `Config` fields; `Config()` defaults = phase 1, unchanged
- Independent policy spec `apms/policy_ref.py` (D16); the auditor imports only it. Differential test engine vs reference.
- `execution="next_open"` (D17): decide at close, gate re-check at open marks, release; withdrawals paid at next open.
- Partial fills (`costs="impact"` limit-capped square-root impact, `fill_fail` venue failures) ⇒ prefix certificate
  + cancel-on-partial + re-gated remainder (D18–D19, `resubmit`).
- Approval binds phase + price digest; consumed approvals logged and replayed by the auditor (D20).
- Liveness under the certificate needs D27 `prefix_nudge` (semantics extension — **default OFF, sign-off needed**),
  D28 `prefix_order` planner, D29 MRC-funded floor cures. Open: floor + vol-budget swaps (F23b).
- Options default OFF pending human decision: `restricted_liquidation` (D21), `prefix_nudge` (D27).
- Corporate actions (raw prices, D24), tax lots fifo/hifo/taxopt (D25), data validator + quarantine (D26).
- Phase-2 candidate (experimental, NOT promoted): `experiments/run_phase2.py:SEL`.
