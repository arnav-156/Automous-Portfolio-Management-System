"""Component, integration and mutation tests."""
import dataclasses

import numpy as np
import pytest
from sklearn.covariance import LedoitWolf

from apms import universe as U
from apms.audit import audit
from apms.clients import Profile, compile_mandate
from apms.compliance import ComplianceAgent, DayCtx, measures
from apms.execution import Account, ExecutionAgent, UnapprovedBatch
from apms.market import simulate
from apms.orchestrator import Config, run
from apms.portfolio import AwarePM, RemediationAgent
from apms.risk import ledoit_wolf

SMALL = dict(n_accounts=8, days=80)


@pytest.fixture(scope="module")
def small_run():
    return run(Config(seed=3, **SMALL))


def test_default_config_has_gate_on():
    assert Config().gate is True and Config().n_accounts == 50 and Config().days == 504


def test_ledoit_wolf_matches_sklearn():
    X = np.random.default_rng(1).standard_t(5, size=(252, U.N)) * 0.01
    assert np.allclose(ledoit_wolf(X), LedoitWolf().fit(X).covariance_, atol=1e-12)


def test_reproducible(small_run):
    assert run(Config(seed=3, **SMALL)).ledger_hash() == small_run.ledger_hash()


def test_no_lookahead():
    """Altering prices after day 40 must not change any decision on days <= 40."""
    base = simulate(5, SMALL["days"])
    alt = dataclasses.replace(base, prices=base.prices.copy(), returns=base.returns.copy())
    r = base.row(41)
    alt.returns[r:] = np.random.default_rng(9).normal(0, 0.03, alt.returns[r:].shape)
    alt.prices[r:] = alt.prices[r - 1] * np.cumprod(1 + alt.returns[r:], axis=0)
    a, b = run(Config(seed=5, **SMALL), market=base), run(Config(seed=5, **SMALL), market=alt)
    fa = [f for f in a.fills if f[0] <= 40]
    fb = [f for f in b.fills if f[0] <= 40]
    assert fa == fb and len(fa) > 0


def test_small_run_audits_clean(small_run):
    s = audit(small_run).summary()
    assert s["active_breaches"] == 0 and s["unsuitable_trades"] == 0 and s["passive_open_nonexempt"] == 0
    assert s["reconciliation_max_abs_diff"] < 1e-6


def _ctx(day=10):
    return DayCtx(day, np.full(U.N, 100.0), np.zeros(U.N, bool), np.zeros(U.N, bool), np.eye(U.N) * 0.01)


def _profile(**kw):
    base = dict(cid=0, age=40, risk=3, horizon=10, liquidity_need="low", experience="good", taxable=True)
    return Profile(**{**base, **kw})


def test_execution_refuses_unapproved_tampered_and_reused():
    comp = ComplianceAgent()
    ex = ExecutionAgent(comp, 0)
    acct = Account(0, compile_mandate(_profile()), 1e6)
    ctx = _ctx()
    batch = ((U.IDX["US_EQ"], 100),)
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, batch, None, ctx)
    d = comp.check(acct, batch, ctx)
    assert d.approved
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, ((U.IDX["US_EQ"], 5000),), d.approval, ctx)      # tampered quantity
    ex.execute(acct, batch, d.approval, ctx)
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, batch, d.approval, ctx)                          # approval is single-use


def test_stale_approval_rejected_after_state_change():
    comp = ComplianceAgent()
    ex = ExecutionAgent(comp, 0)
    acct = Account(0, compile_mandate(_profile()), 1e6)
    ctx = _ctx()
    b1, b2 = ((U.IDX["US_EQ"], 100),), ((U.IDX["AGG"], 100),)
    d1, d2 = comp.check(acct, b1, ctx), comp.check(acct, b2, ctx)
    ex.execute(acct, b1, d1.approval, ctx)
    with pytest.raises(UnapprovedBatch):                                   # d2 was checked against old state
        ex.execute(acct, b2, d2.approval, ctx)


@pytest.mark.parametrize("ticker,prof_kw,why", [
    ("CRYPTO", dict(risk=3), "product not suitable"),               # complex product, risk 3
    ("ENGY_A", dict(esg_exclusions=frozenset({"fossil"})), "product not suitable"),
    ("PRIV_CR", dict(liquidity_need="high"), "product not suitable"),   # illiquid vs liquidity need
    ("TECH_B", dict(personal_restricted=frozenset({"TECH_B"})), "halted or restricted"),
])
def test_gate_blocks_unsuitable_buys(ticker, prof_kw, why):
    acct = Account(0, compile_mandate(_profile(**prof_kw)), 1e6)
    d = ComplianceAgent().check(acct, ((U.IDX[ticker], 10),), _ctx())
    assert not d.approved and any(why in r for r in d.reasons)


def _compliant_acct():
    acct = Account(0, compile_mandate(_profile()), 5000.0)          # risk 3: 50% equity, 45% bonds, 5% cash
    for t, n in (("US_EQ", 300), ("INTL_EQ", 200), ("AGG", 300), ("ST_TSY", 150)):
        acct.shares[U.IDX[t]] = n
    return acct


def test_gate_blocks_wash_sale_and_short_and_halt():
    acct = _compliant_acct()
    acct.last_loss_sale[U.IDX["AGG"]] = 5
    ctx = _ctx(day=10)
    comp = ComplianceAgent()
    assert "wash-sale window" in comp.check(acct, ((U.IDX["AGG"], 10),), ctx).reasons
    assert "sell exceeds holding (short)" in comp.check(acct, ((U.IDX["US_EQ"], -301),), ctx).reasons
    halted = np.zeros(U.N, bool)
    halted[U.IDX["US_EQ"]] = True
    ctx2 = DayCtx(10, ctx.prices, halted, ctx.firm_restricted, ctx.cov)
    assert "halted or restricted" in comp.check(acct, ((U.IDX["US_EQ"], -1),), ctx2).reasons


def test_wash_sale_yields_to_breached_asset_class_floor():
    """D9: when the bond floor is breached, buying a bond fund inside the wash window is allowed."""
    acct = _compliant_acct()
    acct.shares[U.IDX["AGG"]] = 0                 # bonds now 15% < 20% floor
    acct.cash = 35000.0
    acct.last_loss_sale[U.IDX["AGG"]] = 5
    assert ComplianceAgent().check(acct, ((U.IDX["AGG"], 100),), _ctx(day=10)).approved
    assert not ComplianceAgent().check(acct, ((U.IDX["US_EQ"], 10),), _ctx(day=10)).approved   # not a cure


def test_gate_allows_cure_but_not_worsening():
    """Over-cap position: selling it is approved (cure), buying more is not."""
    acct = Account(0, compile_mandate(_profile()), 0.0)
    acct.shares[U.IDX["HLTH_A"]] = 150          # total 100k at price 100 -> HLTH_A 15% > 10% cap
    acct.shares[U.IDX["US_EQ"]] = 350
    acct.shares[U.IDX["AGG"]] = 350
    acct.cash = 15000.0
    ctx = _ctx()
    comp = ComplianceAgent()
    h, _ = measures(acct.shares * 100.0, acct.cash, acct.mandate, ctx.cov)
    assert h.sum() > 0
    assert comp.check(acct, ((U.IDX["HLTH_A"], -60),), ctx).approved
    assert not comp.check(acct, ((U.IDX["HLTH_A"], 5),), ctx).approved


def test_remediation_cures_small_account_equity_shortfall():
    prof = _profile(risk=5, taxable=False)
    acct = Account(0, compile_mandate(prof), 0.0)
    acct.shares[U.IDX["US_EQ"]] = 238            # 59.5% equity < 60% min
    acct.shares[U.IDX["AGG"]] = 110
    acct.cash = 5200.0
    ctx = _ctx()
    _, batch = RemediationAgent().propose(acct, ctx)
    d = ComplianceAgent().check(acct, batch, ctx)
    assert batch and d.approved
    dq = np.zeros(U.N)
    for i, q in batch:
        dq[i] = q
    h, _ = measures((acct.shares + dq) * 100.0, acct.cash - dq @ ctx.prices, acct.mandate, ctx.cov)
    assert h.sum() == 0


def test_pm_failure_does_not_stop_the_book(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("solver exploded")
    monkeypatch.setattr(AwarePM, "propose", boom)
    res = run(Config(seed=1, n_accounts=3, days=60))
    s = audit(res).summary()
    assert res.stats["pm_fail"] > 0 and res.stats["remediated"] > 0     # remediation keeps the book compliant
    assert s["active_breaches"] == 0 and s["unsuitable_trades"] == 0 and s["passive_open_nonexempt"] == 0


def test_auditor_detects_injected_violations(small_run):
    """Mutation test: the auditor must not be vacuous."""
    res = dataclasses.replace(small_run, fills=list(small_run.fills))
    d, c = 50, small_run.clients[0].profile.cid
    bad_ticker = next(t for t in ("CRYPTO", "LEV3X") if not compile_mandate(small_run.clients[0].profile).allowed[U.IDX[t]])
    res.fills.append((d, c, U.IDX[bad_ticker], 1, 100.0))
    res.fills.append((d, c, U.IDX["TECH_C" if small_run.clients[0].profile.risk == 5 else "US_EQ"], 10 ** 6, 1.0))
    s = audit(res).summary()
    assert s["unsuitable_trades"] >= 1 and s["active_breaches"] >= 1 and s["reconciliation_max_abs_diff"] > 1
