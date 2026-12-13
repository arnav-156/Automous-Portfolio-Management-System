# Session Handoff

Read in order: CURRENT_STATE.md → CLAIM_REGISTER.md → PROJECT_STATE.md → ARCHITECTURE_DECISIONS.md → KNOWN_FAILURES.md → EXPERIMENT_HISTORY.md →
NEXT_ACTIONS.md. Full detail: planning/DECISION_LOG.md, verification/*.md, FINAL_REPORT.md.

Before changing compliance.py or audit.py: they must stay independent. Any rule change goes into BOTH, written
separately, and into tests/test_gate_properties.py semantics (frozen-locked D8, wash/floor D9). Run
`python -m pytest tests -q` and at least `python run.py --seed 0`; re-run E7 before claiming anything.

Pitfalls: on Windows, Python `open()` defaults to cp1252 — use `encoding="utf-8"` for docs with non-ASCII.
Pool workers can outlive a stopped background task — check `Get-Process python`.
Dev seeds 0–4 only for tuning; 100–109 / 200–209 are held-out.

Phase 2 (2026-12-13):
- Read `PHASE2_REPORT.md`, `planning/NEXT_PHASE_ARCHITECTURE.md` §3 and §9 (prefix certificate and liveness), and `experiments/NEXT_PHASE_EXPERIMENT_REPORT.md`.
- The auditor must import only `apms/policy_ref.py`. Never engine policy code (test enforces it).
- New gate semantics go behind a `Config` flag, default OFF, in BOTH gate and auditor, and get a mutation row in `verification/mutation_suite.py`.
- The mutation harness counts only AssertionError as a detection: a crashing mutant is reported as MUTANT ERROR.
- Seed use:
  - 300–304 are dev stress seeds.
  - X7 held-out seeds 100–109 / 200–209 are now spent for F23b / F25 questions; use fresh seeds (e.g. 500+) for the next held-out run.
- Re-run all experiments: `python -m experiments.run_phase2 X0_legacy_reaudit X1_execution X1R_resubmit X2_restricted X3_lots X4_stress X5_data_quality X6_scale X7_heldout` (≈ 4–5 h on 12 cores).
