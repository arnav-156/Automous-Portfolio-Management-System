# Session Handoff

Read in order: PROJECT_STATE.md → ARCHITECTURE_DECISIONS.md → KNOWN_FAILURES.md → EXPERIMENT_HISTORY.md →
NEXT_ACTIONS.md. Full detail: planning/DECISION_LOG.md, verification/*.md, FINAL_REPORT.md.

Before changing compliance.py or audit.py: they must stay independent. Any rule change goes into BOTH, written
separately, and into tests/test_gate_properties.py semantics (frozen-locked D8, wash/floor D9). Run
`python -m pytest tests -q` and at least `python run.py --seed 0`; re-run E7 before claiming anything.

Pitfalls: on Windows, Python `open()` defaults to cp1252 — use `encoding="utf-8"` for docs with non-ASCII.
Pool workers can outlive a stopped background task — check `Get-Process python`.
Dev seeds 0–4 only for tuning; 100–109 / 200–209 are held-out.
