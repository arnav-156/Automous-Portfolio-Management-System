"""Mutation suite (phase 2, T8.1): inject deliberate defects; every one must be caught by an independent check.

Usage: python -m verification.mutation_suite   -> verification/mutation_results.md (+ .json)
A defect that no check detects is reported as SURVIVED (= a hole in the evidence), never hidden.
"""
import dataclasses
import json
import time
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import numpy as np

from apms import compliance, execution, orchestrator, policy_ref, tax
from apms import universe as U
from apms.audit import _rules, audit
from apms.clients import Profile, compile_mandate
from apms.compliance import hard_labels, measures
from apms.market import simulate
from apms.orchestrator import Config, run

NEXT = dict(execution="next_open", costs="impact", fill_fail=0.05, lots="hifo")
OUT = Path(__file__).parent


def differential_mismatches(n=400, seed=0):
    """Engine measures vs reference measures on random states (same as the Hypothesis differential test)."""
    rng = np.random.default_rng(seed)
    cov = np.eye(U.N) * 0.02
    bad = 0
    for _ in range(n):
        prof = Profile(0, 40, int(rng.integers(1, 6)), int(rng.integers(1, 30)),
                       str(rng.choice(["low", "medium", "high"])), str(rng.choice(["none", "limited", "good", "extensive"])),
                       bool(rng.random() < .5), frozenset(x for x in ("fossil", "weapons", "tobacco") if rng.random() < .3))
        sh = rng.integers(0, 300, U.N) * (rng.random(U.N) < 0.5)
        px = rng.uniform(5, 500, U.N)
        cash = float(rng.uniform(0, 1e5))
        m = compile_mandate(prof)
        h, _ = measures(sh * px, cash, m, cov)
        eng = {lab for lab, v in zip(hard_labels(m), h) if v > 1e-7}
        ref, _ = _rules(prof, sh.astype(float), cash, px, cov)
        bad += eng != set(ref)
    return bad


def run_test(name):
    """Run one test function from tests/test_phase2.py; return evidence string if it fails (= defect detected)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("tp2", Path(__file__).parent.parent / "tests" / "test_phase2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        getattr(mod, name)()
    except AssertionError as ex:                   # only a failed assertion counts; a crash means a broken mutant
        return f"{name} failed: {type(ex).__name__}"
    return ""


def s(res):
    return audit(res).summary()


def case(name, patches, detector):
    t0 = time.perf_counter()
    with ExitStack() as st:
        for p in patches:
            st.enter_context(p)
        try:
            evidence = detector()
        except AssertionError as e:          # a test assertion firing = detected
            evidence = f"assertion: {str(e)[:80]}"
        except Exception as e:               # broken mutant / harness error: never counted as a detection
            return dict(defect=name, detected=False, evidence=f"MUTANT ERROR {type(e).__name__}: {str(e)[:100]}",
                        secs=round(time.perf_counter() - t0, 1))
    return dict(defect=name, detected=bool(evidence), evidence=str(evidence)[:160], secs=round(time.perf_counter() - t0, 1))


def main():
    rows = []
    small = Config(seed=2, n_accounts=8, days=120, **NEXT)

    # 1 remove a compliance rule (ADV) -> adversarial proposer gets oversized orders through -> auditor
    orig_tf = compliance.ComplianceAgent.trade_failures
    def no_adv(self, acct, batch, ctx, wash_ok=None, liq=None):
        f = orig_tf(self, acct, batch, ctx, wash_ok, liq)
        return {k: v for k, v in f.items() if v != "order exceeds ADV limit"}
    rows.append(case("gate: ADV rule removed", [mock.patch.object(compliance.ComplianceAgent, "trade_failures", no_adv)],
                     lambda: run_test("test_adv_rule_rejects_oversized_order")
                     or (lambda x: x["unsuitable_trades"] and f"e2e unsuitable={x['unsuitable_trades']}")(
                         s(run(Config(seed=2, n_accounts=12, days=120, pm="adversarial", execution="next_open", costs="uniform",
                                      scenario="illiquid"))))))
    # note: in base/stress books the ADV rule never binds (other caps bind first; max fill 4.9% of ADV with the rule
    # removed) and impact-capped limits keep fills < ~1.5% ADV -> the mutant is equivalent there; illiquid shrinks ADV

    # 2 remove the wash-sale rule -> adversarial buys inside the window -> auditor (independent lot replay)
    def no_wash(self, acct, batch, ctx, wash_ok=None, liq=None):
        return orig_tf(self, acct, batch, ctx, np.ones(U.N, bool), liq)
    rows.append(case("gate: wash-sale rule removed", [mock.patch.object(compliance.ComplianceAgent, "trade_failures", no_wash)],
                     lambda: (lambda x: x["unsuitable_trades"] and f"unsuitable={x['unsuitable_trades']}")(
                         s(run(Config(seed=2, n_accounts=6, days=80, pm="adversarial", **NEXT))))))

    # 3 change a minimum allocation in the ENGINE table
    bands = {k: dict(v) for k, v in U.RISK_BANDS.items()}
    bands[3]["equity"] = (0.30, 0.65)
    rows.append(case("engine table: risk-3 equity floor 35%->30%", [mock.patch.object(U, "RISK_BANDS", bands)],
                     lambda: (lambda n: n and f"differential mismatches={n}/400")(differential_mismatches())))

    # 4 change an entry in the REFERENCE table (symmetric check)
    risk = {k: dict(v) for k, v in policy_ref.RISK.items()}
    risk[2] = dict(risk[2], cash_min=0.02)
    rows.append(case("reference table: risk-2 cash floor 3%->2%", [mock.patch.object(policy_ref, "RISK", risk)],
                     lambda: (lambda n: n and f"differential mismatches={n}/400")(differential_mismatches())))

    # 5 product master: LEV3X mis-flagged as non-complex in the engine
    uni = tuple(dataclasses.replace(i, complex=False) if i.ticker == "LEV3X" else i for i in U.UNIVERSE)
    rows.append(case("engine security master: LEV3X complex=False", [mock.patch.object(U, "UNIVERSE", uni)],
                     lambda: (lambda n: n and f"differential mismatches={n}/400")(differential_mismatches())))

    # 6 execution fills outside the cost cap (price altered)
    orig_ex = execution.ExecutionAgent.execute
    def bad_px(self, acct, batch, approval, ctx):
        ctx2 = dataclasses.replace(ctx, prices=ctx.prices * 1.01)
        self.compliance.consume = lambda *a, **k: True
        return orig_ex(self, acct, batch, approval, ctx2)
    rows.append(case("execution: fill price altered +1%", [mock.patch.object(execution.ExecutionAgent, "execute", bad_px)],
                     lambda: (lambda x: (x["cost_cap_violations"] or x["approval_discrepancies"])
                              and f"cost_cap={x['cost_cap_violations']} approval={x['approval_discrepancies']}")(s(run(small)))))

    base = run(small)
    assert s(base)["approval_discrepancies"] == 0

    # 7 modify an execution fill (quantity) in the ledger
    fills = list(base.fills)
    d, c, i, q, px = fills[20]
    fills[20] = (d, c, i, q + (1 if q > 0 else -1), px)
    rows.append(case("ledger: one fill quantity +1 share", [],
                     lambda: (lambda x: (x["approval_discrepancies"] or x["fill_structure_violations"]
                                         or x["reconciliation_max_abs_diff"] > 1e-6)
                              and f"approval={x['approval_discrepancies']} struct={x['fill_structure_violations']} recon={x['reconciliation_max_abs_diff']:.2f}")(
                         s(dataclasses.replace(base, fills=fills)))))

    # 8 drop a fill from the ledger
    k = 30
    rows.append(case("ledger: one fill deleted", [],
                     lambda: (lambda x: (x["approval_discrepancies"] or x["reconciliation_max_abs_diff"] > 1e-6)
                              and f"approval={x['approval_discrepancies']} recon={x['reconciliation_max_abs_diff']:.2f}")(
                         s(dataclasses.replace(base, fills=base.fills[:k] + base.fills[k + 1:],
                                               fill_batch=base.fill_batch[:k] + base.fill_batch[k + 1:])))))

    # 9 replay an approval (same log entry and its fills executed twice)
    ix = base.fill_batch[40]
    extra = [f for f, b in zip(base.fills, base.fill_batch) if b == ix]
    rows.append(case("approval replayed", [],
                     lambda: (lambda x: x["approval_discrepancies"] and f"approval={x['approval_discrepancies']}")(
                         s(dataclasses.replace(base, approval_log=list(base.approval_log) + [base.approval_log[ix]],
                                               fills=list(base.fills) + extra,
                                               fill_batch=list(base.fill_batch) + [len(base.approval_log)] * len(extra))))))

    # 10 forged approval (valid-looking entry for a batch the gate never approved)
    e = base.approval_log[ix]
    forged = e[:3] + (tuple((i, q * 3) for i, q in e[3]),) + e[4:]
    rows.append(case("approval forged (batch changed, hash kept)", [],
                     lambda: (lambda x: x["approval_discrepancies"] and f"approval={x['approval_discrepancies']}")(
                         s(dataclasses.replace(base, approval_log=[forged if j == ix else a for j, a in enumerate(base.approval_log)])))))

    # 11 stale market data: engine sees yesterday's prices for one instrument; audit against the true market
    truth = simulate(2, 120)
    stale = dataclasses.replace(truth, prices=truth.prices.copy(), opens=truth.opens.copy())
    k_ = U.IDX["US_EQ"]
    stale.prices[1:, k_] = truth.prices[:-1, k_]
    stale.opens[1:, k_] = truth.prices[:-1, k_]
    rows.append(case("stale market data (US_EQ one day late)", [],
                     lambda: (lambda x: (x["approval_discrepancies"] or x["cost_cap_violations"])
                              and f"approval={x['approval_discrepancies']} cost_cap={x['cost_cap_violations']}")(
                         s(dataclasses.replace(run(small, market=stale), market=truth)))))

    # 12 partial fill without cancel-on-partial (execution keeps going after a partial)
    orig_init = execution.ExecutionAgent.__init__
    def no_cancel(self, *a, **k):
        orig_init(self, *a, **k)
        self.prefix_cancel = False
    rows.append(case("execution: no cancel after partial fill", [mock.patch.object(execution.ExecutionAgent, "__init__", no_cancel)],
                     lambda: (lambda x: x["fill_structure_violations"] and f"struct={x['fill_structure_violations']}")(
                         s(run(dataclasses.replace(small, fill_fail=0.3))))))

    # 13 gate without the prefix certificate -> property test finds an unsafe reachable partial-fill state
    orig_c = compliance.ComplianceAgent.__init__
    def no_prefix(self, prefix_safe=False, **kw):
        orig_c(self, False, **kw)
    rows.append(case("gate: prefix certificate removed", [mock.patch.object(compliance.ComplianceAgent, "__init__", no_prefix)],
                     lambda: run_test("test_prefix_safe_gate_is_sound_under_partial_fills")
                     or run_test("test_prefix_safe_gate_near_binding_floor")))

    # 14 corporate action removed in the engine (split ignored)
    orig_ca = execution.corporate_actions
    def no_split(acct, div, split):
        return orig_ca(acct, div, np.ones_like(split))
    rows.append(case("engine: split not applied", [mock.patch.object(orchestrator, "corporate_actions", no_split)],
                     lambda: (lambda x: (x["reconciliation_max_abs_diff"] > 1e-6 or x["approval_discrepancies"])
                              and f"recon={x['reconciliation_max_abs_diff']:.1f} approval={x['approval_discrepancies']}")(
                         s(run(Config(seed=2, n_accounts=8, days=200, scenario="ca", **NEXT))))))

    # 15 dividend not credited
    def no_div(acct, div, split):
        return orig_ca(acct, np.zeros_like(div), split)
    rows.append(case("engine: dividend not credited", [mock.patch.object(orchestrator, "corporate_actions", no_div)],
                     lambda: (lambda x: (x["dividend_reconciliation_max_abs_diff"] > 1e-6)
                              and f"div_recon={x['dividend_reconciliation_max_abs_diff']:.1f}")(
                         s(run(Config(seed=2, n_accounts=8, days=120, scenario="ca", **NEXT))))))

    # 16 tax-lot discrepancy: engine relieves FIFO while configured HIFO
    def fifo_key(self, lot, px, day):
        return (lot[2], lot[3])
    rows.append(case("engine lots: HIFO silently relieved as FIFO", [mock.patch.object(tax.LotBook, "_key", fifo_key)],
                     lambda: (lambda x: x["lot_reconciliation_max_abs_diff"] > 1e-6
                              and f"lot_recon={x['lot_reconciliation_max_abs_diff']:.2f}")(s(run(small)))))

    # 17 restricted liquidation leak: firm-restricted securities sellable without a violation in scope
    def leak(acct, ctx, pre_h):
        return ctx.firm_restricted & ~ctx.halted & (acct.shares > 0)
    rows.append(case("gate: restricted list sell-side leak", [mock.patch.object(compliance, "liquidatable", leak)],
                     lambda: run_test("test_restricted_liquidation_policy")
                     or (lambda x: x["unsuitable_trades"] and f"unsuitable={x['unsuitable_trades']}")(
                         s(run(Config(seed=0, n_accounts=37, days=300, pm="adversarial", restricted_liquidation=True,
                                      execution="next_open"))))))

    # 18 D27 nudge exemption too wide: ignores whether the prefix trades in the rule's scope
    def wide(m, dq):
        G = len(m.group_names)
        return np.concatenate([np.zeros(U.N + 1, bool), np.ones(U.N, bool), np.zeros(G, bool), np.ones(G, bool), [False]])
    rows.append(case("gate: D27 nudge exemption ignores in-scope trades", [mock.patch.object(compliance, "untouched", wide)],
                     lambda: run_test("test_prefix_nudge_unblocks_multi_breach_cure")
                     or run_test("test_prefix_safe_gate_is_sound_under_partial_fills")))

    out ="\n".join(["# Mutation Suite Results (phase 2)", "",
                     "Each row = one deliberate defect. DETECTED = an independent check fired. Command: "
                     "`python -m verification.mutation_suite`.", "",
                     "| # | Defect | Detected | Evidence | s |", "|---|---|---|---|---|"]
                    + [f"| {k + 1} | {r['defect']} | {'DETECTED' if r['detected'] else '**SURVIVED**'} | {r['evidence']} | {r['secs']} |"
                       for k, r in enumerate(rows)]
                    + ["", f"Detected {sum(r['detected'] for r in rows)}/{len(rows)}."])
    (OUT / "mutation_results.md").write_text(out + "\n", encoding="utf-8")
    (OUT / "mutation_results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
