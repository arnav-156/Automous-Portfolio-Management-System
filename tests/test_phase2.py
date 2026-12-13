"""Phase-2 tests: differential (engine vs reference policy), prefix-safe gate soundness under partial fills,
restricted liquidation, approval binding, checkpoint/restore, metamorphic relations, corporate actions, tax lots."""
import dataclasses
import pickle

import numpy as np
import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from apms import policy_ref as R
from apms import universe as U
from apms.audit import _Lots, _eligible, _rules, _scope, audit
from apms.clients import Profile, compile_mandate
from apms.compliance import SLIP, ComplianceAgent, DayCtx, hard_labels, measures
from apms.execution import Account, ExecutionAgent, UnapprovedBatch
from apms.market import simulate
from apms.orchestrator import Config, Engine, run
from apms.tax import LotBook

RNG = np.random.default_rng(0)
COV = np.cov((RNG.normal(size=(300, U.N)) * 0.01).T) * 252 + np.eye(U.N) * 1e-4
NEXT = dict(execution="next_open", costs="impact", fill_fail=0.05, lots="hifo")

profiles = st.builds(
    Profile, cid=st.just(0), age=st.integers(25, 80), risk=st.integers(1, 5), horizon=st.integers(1, 30),
    liquidity_need=st.sampled_from(["low", "medium", "high"]),
    experience=st.sampled_from(["none", "limited", "good", "extensive"]), taxable=st.booleans(),
    esg_exclusions=st.frozensets(st.sampled_from(["fossil", "weapons", "tobacco"])),
    personal_restricted=st.frozensets(st.sampled_from(["TECH_A", "TECH_B", "FIN_A"]), max_size=1))


# ---------------------------------------------------------------- WS6: engine vs independent reference policy
@settings(max_examples=2000, deadline=None, suppress_health_check=list(HealthCheck))
@given(profiles, st.lists(st.integers(0, 400), min_size=U.N, max_size=U.N),
       st.lists(st.floats(5, 500), min_size=U.N, max_size=U.N), st.floats(-2e4, 2e5))
def test_differential_engine_vs_reference_policy(prof, held, prices, cash):
    sh, px = np.array(held, float), np.array(prices)
    assume(sh @ px + cash > 0)
    m = compile_mandate(prof)
    h, r = measures(sh * px, cash, m, COV)
    eng = {lab: v for lab, v in zip(hard_labels(m), h) if v > 1e-7}
    ref, vol = _rules(prof, sh, cash, px, COV)
    assert set(eng) == set(ref), (set(eng) ^ set(ref))
    for k in eng:
        assert abs(eng[k] - ref[k]) < 1e-9
    assert abs(r - max(0.0, vol - R.RISK[prof.risk]["vol_cap"])) < 1e-9
    for k, t in enumerate(U.TICKERS):
        assert bool(m.allowed[k]) == (not _eligible(prof, t))


def test_trade_tables_match_reference():
    for k, ins in enumerate(U.UNIVERSE):
        pr = R.PRODUCTS[ins.ticker]
        assert SLIP[k] == R.COST_CAP_BPS[pr["liquidity"]] / 1e4
        assert ins.adv == pr["adv"] and ins.liquidity == pr["liquidity"] and ins.complex == pr["complex"]
    assert U.ADV_FRAC == R.ADV_PCT / 100 and U.TURNOVER_CAP == R.TURNOVER_PCT / 100
    assert U.WASH_DAYS == R.WASH_TRADING_DAYS


def test_auditor_imports_no_engine_policy_table():
    src = open("apms/audit.py", encoding="utf-8").read()
    for name in ("RISK_BANDS", "MAX_STOCK", "MAX_FUND", "CASH_MIN", "VOL_CAP", "SECTOR_CAP", "COMPLEX_CAP",
                 "ILLIQUID_CAP", "MAX_PRODUCT_RISK", "ADV_FRAC", "TURNOVER_CAP", "WASH_DAYS", "MAX_SLIP", "UNIVERSE",
                 "SECTORS", "COMPLEX_", "ILLIQUID_", "policy_weights"):
        assert f"U.{name}" not in src, name
    for mod in ("compliance", "clients", "tax", "execution", "risk", "portfolio", "orchestrator"):
        assert f"from .{mod}" not in src and f"import {mod}" not in src, mod


# ---------------------------------------------------------------- ARCH s.3: prefix-safe soundness under partial fills
@st.composite
def gate_case(draw):
    prof = draw(profiles)
    prices = np.array(draw(st.lists(st.floats(5, 500), min_size=U.N, max_size=U.N)))
    held = np.array(draw(st.lists(st.integers(0, 400), min_size=U.N, max_size=U.N)), dtype=float)
    held *= np.array(draw(st.lists(st.booleans(), min_size=U.N, max_size=U.N)))
    cash = draw(st.floats(0, 2e5))
    k = draw(st.integers(2, 6))
    idx = draw(st.lists(st.integers(0, U.N - 1), min_size=k, max_size=k, unique=True))
    qty = draw(st.lists(st.integers(-400, 400).filter(lambda q: q != 0), min_size=k, max_size=k))
    firm = np.zeros(U.N, dtype=bool)
    firm[U.IDX["FIN_B"]] = draw(st.booleans())
    if firm[U.IDX["FIN_B"]] and draw(st.booleans()):
        held[U.IDX["FIN_B"]] = draw(st.integers(100, 2000))      # often over its cap -> liquidation cases
    liq = draw(st.booleans())
    return prof, prices, held, cash, tuple(zip(idx, qty)), firm, liq, draw(st.integers(0, 2 ** 31 - 1)), draw(st.booleans())


def _judge(prof, prices, held, cash, batch, fills_upto, frac, costs, firm, liq_on, pre, nudge=False):
    """Auditor-code judgement of one reachable state: orders < fills_upto full, order fills_upto at frac.
    nudge (D27): a pre-existing cap/max breach whose scope this state has not traded may rise, but only by the
    cost-denominator effect (T_pre - T_post) / T_post."""
    sh, c, traded = held.copy(), cash, set()
    for k, (i, q) in enumerate(batch[:fills_upto + 1]):
        f = q if k < fills_upto else int(q * frac)
        if f:
            traded.add(U.TICKERS[i])
        px = prices[i] * (1 + costs[k] if f > 0 else 1 - costs[k])
        sh[i] += f
        c -= f * px
    post, vpost = _rules(prof, sh, c, prices, COV)
    held_set = {U.TICKERS[k] for k in range(U.N) if held[k] > 0}
    frozen = {U.TICKERS[k] for k in range(U.N) if firm[k] or U.TICKERS[k] in prof.personal_restricted}
    if liq_on:
        for r in pre:
            sc = _scope(r)
            if sc and r.partition(":")[0] in ("position_cap", "max"):
                frozen -= sc & held_set & {"FIN_B"}
    bought = {U.TICKERS[i] for i, q in batch if q > 0}
    T_pre, T_post = held @ prices + cash, sh @ prices + c
    for r, v in post.items():
        sc = _scope(r)
        if r in pre and sc and (sc & held_set) and (sc & held_set) <= frozen and not (sc & bought):
            continue
        if nudge and r in pre and sc and r.partition(":")[0] in ("position_cap", "max") and not (sc & traded):
            assert T_post <= T_pre + 1e-7 and v - pre[r] <= (T_pre - T_post) / T_post + 1e-9, (r, v, pre[r])
            continue
        assert v <= pre.get(r, 0.0) + 1e-7, (fills_upto, frac, r, v, pre.get(r))
    return vpost


@settings(max_examples=2000, deadline=None, suppress_health_check=list(HealthCheck))
@given(gate_case())
def test_prefix_safe_gate_is_sound_under_partial_fills(case):
    prof, prices, held, cash, batch, firm, liq_on, seed, nudge = case
    assume(held @ prices + cash > 0)
    acct = Account(0, compile_mandate(prof), cash, shares=held.copy())
    ctx = DayCtx(100, prices, np.zeros(U.N, bool), firm, COV, phase="open")
    d = ComplianceAgent(prefix_safe=True, restricted_liquidation=liq_on, prefix_nudge=nudge).check(acct, batch, ctx)
    if not d.approved:
        return
    pre, vpre = _rules(prof, held, cash, prices, COV)
    for i, q in batch:                                     # trade-level: firm-restricted only sold, only if liquidatable
        if firm[i]:
            assert liq_on and q < 0 and any(r in pre for r in ("position_cap:FIN_B", "max:sector:financials",
                                                               "max:equity"))
    rng = np.random.default_rng(seed)
    cap = R.RISK[prof.risk]["vol_cap"]
    for _ in range(6):
        k = int(rng.integers(len(batch)))
        frac = float(rng.choice([0.0, 1.0, rng.random()]))
        costs = rng.uniform(0, 1, len(batch)) * np.array([SLIP[i] for i, _ in batch])
        vpost = _judge(prof, prices, held, cash, batch, k, frac, costs, firm, liq_on, pre, nudge)
        assert vpost <= max(vpre, cap) + 1e-7


@settings(max_examples=1000, deadline=None, suppress_health_check=list(HealthCheck))
@given(gate_case())
def test_prefix_order_planner_output_is_a_safe_permutation(case):
    """The planner is untrusted, but when it returns an order it must be the same orders and pass every prefix."""
    prof, prices, held, cash, batch, firm, liq_on, seed, nudge = case
    assume(held @ prices + cash > 0)
    acct = Account(0, compile_mandate(prof), cash, shares=held.copy())
    ctx = DayCtx(100, prices, np.zeros(U.N, bool), firm, COV, phase="open")
    comp = ComplianceAgent(prefix_safe=True, restricted_liquidation=liq_on, prefix_nudge=nudge)
    g = comp.prefix_order(acct, batch, ctx)
    if g is not None:
        assert sorted(g) == sorted(batch)
        assert not [r for r in comp.check(acct, g, ctx).reasons if r.startswith("prefix")]


def test_prefix_nudge_unblocks_multi_breach_cure():
    """Two tradeable over-cap stocks + cost > 0: every sequential order nudges the not-yet-sold one up, so the strict
    prefix gate rejects both orders; with the D27 exemption the cure is approved (full batch still strict)."""
    prof = Profile(0, 40, 3, 10, "low", "good", False)
    acct = Account(0, compile_mandate(prof), 10000.0)
    for t, n in (("TECH_A", 120), ("FIN_A", 120), ("US_EQ", 200), ("AGG", 200), ("ST_TSY", 200)):
        acct.shares[U.IDX[t]] = n                       # TECH_A, FIN_A 12% > 10% single-stock cap
    ctx = _ctx("open")
    batch = ((U.IDX["TECH_A"], -30), (U.IDX["FIN_A"], -30))
    for b in (batch, batch[::-1]):
        assert not ComplianceAgent(prefix_safe=True).check(acct, b, ctx).approved
        assert ComplianceAgent(prefix_safe=True, prefix_nudge=True).check(acct, b, ctx).approved
    assert ComplianceAgent().check(acct, batch, ctx).approved                      # atomic (phase-1) view
    # the exemption is for UNTRADED scope only: buying into a breached group before selling out of it stays rejected
    acct = Account(0, compile_mandate(prof), 5000.0)
    for t, n in (("US_EQ", 300), ("INTL_EQ", 300), ("TECH_A", 90), ("AGG", 150), ("ST_TSY", 155)):
        acct.shares[U.IDX[t]] = n                       # equity 66% > 65% max
    assert "max:equity" in _rules(prof, acct.shares, acct.cash, ctx.prices, ctx.cov)[0]
    swap = ((U.IDX["US_EQ"], 20), (U.IDX["TECH_A"], -40))
    assert ComplianceAgent().check(acct, swap, ctx).approved                       # full batch cures
    d = ComplianceAgent(prefix_safe=True, prefix_nudge=True).check(acct, swap, ctx)
    assert not d.approved and any(r.startswith("prefix 1") and "max:equity" in r for r in d.reasons)


def _near_floor_case(risk, slack, size, sells_first):
    """Compliant account with equity `slack` above its floor; an equity-for-equity swap of `size` x INTL_EQ."""
    bands = R.RISK[risk]["bands"]
    prof = Profile(0, 40, risk, 10, "low", "good", False)
    T, px, held = 1e6, np.full(U.N, 100.0), np.zeros(U.N)
    eq = bands["equity"][0] + slack
    held[U.IDX["US_EQ"]] = held[U.IDX["INTL_EQ"]] = round(eq * T / 200)
    bonds = min(bands["bond"][1] - 0.02, 1 - eq - R.RISK[risk]["cash_min"] - 0.02)
    for t in ("TBILL", "ST_TSY", "AGG", "TIPS"):
        held[U.IDX[t]] = round(bonds * T / 400)
    cash = T - held @ px
    k = max(1, int(held[U.IDX["INTL_EQ"]] * size))
    batch = ((U.IDX["INTL_EQ"], -k), (U.IDX["US_EQ"], k))
    return prof, px, held, cash, (batch if sells_first else batch[::-1])


COV_LO = np.eye(U.N) * 4e-4          # 2% vol: keeps the vol budget out of the way of the floor under test


@settings(max_examples=400, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.integers(2, 5), st.floats(0.0005, 0.03), st.floats(0.05, 1.0), st.booleans(), st.integers(0, 2 ** 31 - 1))
def test_prefix_safe_gate_near_binding_floor(risk, slack, size, sells_first, seed):
    """Targeted generator (the random one rarely sits next to a binding floor - mutation suite row 13 survived it):
    every reachable partial state of an approved swap must not breach the equity floor."""
    prof, px, held, cash, batch = _near_floor_case(risk, slack, size, sells_first)
    firm = np.zeros(U.N, bool)
    acct = Account(0, compile_mandate(prof), cash, shares=held.copy())
    ctx = DayCtx(100, px, np.zeros(U.N, bool), firm, COV_LO, phase="open")
    if not ComplianceAgent(prefix_safe=True).check(acct, batch, ctx).approved:
        return
    pre, _ = _rules(prof, held, cash, px, COV_LO)
    assert not pre
    rng = np.random.default_rng(seed)
    for j in range(2):
        for frac in (0.0, float(rng.random()), 1.0):
            costs = rng.uniform(0, 1, 2) * np.array([SLIP[i] for i, _ in batch])
            sh, c = held.copy(), cash
            for m, (i, q) in enumerate(batch[:j + 1]):
                f = q if m < j else int(q * frac)
                sh[i] += f
                c -= f * px[i] * (1 + costs[m] if f > 0 else 1 - costs[m])
            post, _ = _rules(prof, sh, c, px, COV_LO)
            assert not post, (j, frac, post)


def test_near_floor_generator_is_not_vacuous():
    """The fixture is compliant, the phase-1 gate approves the sells-first swap, the prefix gate does not."""
    n_old = n_new = 0
    for risk in (2, 3, 4, 5):
        prof, px, held, cash, batch = _near_floor_case(risk, 0.002, 0.25, True)
        assert not _rules(prof, held, cash, px, COV_LO)[0]
        acct = Account(0, compile_mandate(prof), cash, shares=held.copy())
        ctx = DayCtx(100, px, np.zeros(U.N, bool), np.zeros(U.N, bool), COV_LO, phase="open")
        n_old += ComplianceAgent().check(acct, batch, ctx).approved
        n_new += ComplianceAgent(prefix_safe=True).check(acct, batch, ctx).approved
    assert n_old == 4 and n_new == 0


def test_prefix_check_is_not_vacuous():
    """Swap at a binding equity floor: full batch is fine, but 'sell filled, buy failed' breaches the floor.
    The phase-1 gate approves it; the prefix-safe gate must not (in sells-first order)."""
    prof = Profile(0, 40, 3, 10, "low", "good", False)
    acct = Account(0, compile_mandate(prof), 6000.0)
    for t, n in (("US_EQ", 200), ("INTL_EQ", 160), ("AGG", 280), ("ST_TSY", 300)):
        acct.shares[U.IDX[t]] = n                       # equity 36% (floor 35%), bonds 58%
    ctx = DayCtx(10, np.full(U.N, 100.0), np.zeros(U.N, bool), np.zeros(U.N, bool), np.eye(U.N) * 0.01)
    batch = ((U.IDX["INTL_EQ"], -30), (U.IDX["US_EQ"], 30))
    assert ComplianceAgent().check(acct, batch, ctx).approved
    d = ComplianceAgent(prefix_safe=True).check(acct, batch, ctx)
    assert not d.approved and any(r.startswith("prefix 1") and "min:equity" in r for r in d.reasons)
    assert ComplianceAgent(prefix_safe=True).check(acct, batch[::-1], ctx).approved   # buys-first is safe


# ---------------------------------------------------------------- restricted liquidation (ARCH s.7)
def _restricted_acct():
    prof = Profile(0, 40, 3, 10, "low", "good", False)
    acct = Account(0, compile_mandate(prof), 10000.0)
    acct.cash = 15000.0
    for t, n in (("FIN_B", 150), ("US_EQ", 350), ("AGG", 350)):
        acct.shares[U.IDX[t]] = n                       # FIN_B 15% > 10% stock cap
    firm = np.zeros(U.N, bool)
    firm[U.IDX["FIN_B"]] = True
    ctx = DayCtx(10, np.full(U.N, 100.0), np.zeros(U.N, bool), firm, np.eye(U.N) * 0.01)
    return acct, ctx


def acct_prof(acct):
    return Profile(0, 40, 3, 10, "low", "good", False)          # the profile _restricted_acct() uses


def test_restricted_liquidation_policy():
    acct, ctx = _restricted_acct()
    sell, buy = ((U.IDX["FIN_B"], -60),), ((U.IDX["FIN_B"], 1),)
    assert "halted or restricted" in ComplianceAgent().check(acct, sell, ctx).reasons            # default OFF
    on = ComplianceAgent(restricted_liquidation=True)
    assert on.check(acct, sell, ctx).approved                                                     # cure by sale
    assert not on.check(acct, buy, ctx).approved                                                  # never buy
    acct.shares[U.IDX["FIN_B"]] = 50                                                              # no violation
    assert not on.check(acct, ((U.IDX["FIN_B"], -10),), ctx).approved
    # cure mode for an UNRELATED breach (cash floor): selling the restricted holding would cure it, but its scope is
    # not the restricted security's -> must stay frozen (mutation suite row 17)
    acct.cash = 500.0
    for t, n in (("US_EQ", 350), ("AGG", 250), ("ST_TSY", 250)):
        acct.shares[U.IDX[t]] = n
    assert "cash_min" in _rules(acct_prof(acct), acct.shares, acct.cash, ctx.prices, ctx.cov)[0]
    assert not on.check(acct, ((U.IDX["FIN_B"], -30),), ctx).approved


def test_restricted_liquidation_end_to_end_removes_exempt_breaches():
    """Seed 0 (dev): accounts 24 and 36 hold FIN_B over its cap while it is firm-restricted (days 196-299)."""
    off = audit(run(Config(seed=0, n_accounts=37, days=310))).summary()
    on = audit(run(Config(seed=0, n_accounts=37, days=310, restricted_liquidation=True))).summary()
    assert off["passive_open_exempt"] > 0
    assert on["passive_open_exempt"] < off["passive_open_exempt"]
    for s in (off, on):
        assert s["active_breaches"] == 0 and s["unsuitable_trades"] == 0 and s["passive_open_nonexempt"] == 0


# ---------------------------------------------------------------- approval binding / single use (ARCH s.5)
def _ctx(phase="close", px=100.0):
    return DayCtx(10, np.full(U.N, px), np.zeros(U.N, bool), np.zeros(U.N, bool), np.eye(U.N) * 0.01, phase=phase)


def test_approval_bound_to_phase_marks_and_cannot_be_forged():
    from apms.compliance import batch_hash
    comp = ComplianceAgent()
    ex = ExecutionAgent(comp, 0)
    acct = Account(0, compile_mandate(Profile(0, 40, 3, 10, "low", "good", True)), 1e6)
    batch = ((U.IDX["US_EQ"], 100),)
    d = comp.check(acct, batch, _ctx("close"))
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, batch, d.approval, _ctx("open"))                  # approved at close, released at open
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, batch, d.approval, _ctx("close", px=101.0))       # marks moved
    forged = batch_hash(acct, _ctx("close"), ((U.IDX["US_EQ"], 5000),))    # attacker knows the public recipe
    with pytest.raises(UnapprovedBatch):
        ex.execute(acct, ((U.IDX["US_EQ"], 5000),), forged, _ctx("close"))
    ex.execute(acct, batch, d.approval, _ctx("close"))
    assert len(comp.log) == 1


def test_auditor_detects_approval_and_ledger_tampering():
    base = run(Config(seed=2, n_accounts=5, days=60, **NEXT))
    assert audit(base).summary()["approval_discrepancies"] == 0
    log = list(base.approval_log)
    e = log[3]
    log[3] = e[:3] + (tuple((i, q * 2) for i, q in e[3]),) + e[4:]       # tamper a logged batch
    assert audit(dataclasses.replace(base, approval_log=log)).summary()["approval_discrepancies"] >= 1
    log = list(base.approval_log) + [base.approval_log[3]]                # replay an approval
    fb = list(base.fill_batch) + [len(log) - 1]
    f = base.fills[[k for k, ix in enumerate(base.fill_batch) if ix == 3][0]]
    s = audit(dataclasses.replace(base, approval_log=log, fills=list(base.fills) + [f], fill_batch=fb)).summary()
    assert s["approval_discrepancies"] >= 1
    fills = list(base.fills)
    d, c, i, q, px = fills[10]
    fills[10] = (d, c, i, q, px * 1.02)                                    # fill outside the cost cap
    assert audit(dataclasses.replace(base, fills=fills)).summary()["cost_cap_violations"] >= 1


# ---------------------------------------------------------------- engine: restart, isolation, dup events, look-ahead
def test_checkpoint_restore_equals_uninterrupted_run():
    cfg = Config(seed=4, n_accounts=6, days=90, scenario="ca", **NEXT)
    full = run(cfg).ledger_hash()
    e = Engine(cfg)
    for t in range(45):
        e.step(t)
    e2 = pickle.loads(pickle.dumps(e))                     # simulated crash + restart from the checkpoint
    for t in range(45, 90):
        e2.step(t)
    assert e2.result().ledger_hash() == full


def test_account_isolation_metamorphic():
    """With per-account execution streams, removing accounts from the book does not change the others."""
    big = run(Config(seed=6, n_accounts=8, days=80, **NEXT))
    small = run(Config(seed=6, n_accounts=4, days=80, **NEXT))
    keep = {c.profile.cid for c in small.clients}
    assert [f for f in big.fills if f[1] in keep] == small.fills


def test_duplicate_events_are_idempotent():
    a = run(Config(seed=1, n_accounts=8, days=140, **NEXT))
    b = run(Config(seed=1, n_accounts=8, days=140, dup_events=True, **NEXT))
    assert a.ledger_hash() == b.ledger_hash()


def test_no_lookahead_next_open():
    base = simulate(5, 80)
    alt = dataclasses.replace(base, prices=base.prices.copy(), returns=base.returns.copy(), opens=base.opens.copy())
    r = base.row(41)
    alt.returns[r:] = np.random.default_rng(9).normal(0, 0.03, alt.returns[r:].shape)
    alt.prices[r:] = alt.prices[r - 1] * np.cumprod(1 + alt.returns[r:], axis=0)
    alt.opens[r:] = np.vstack([alt.prices[r - 1:-1]]) * (1 + 0.3 * alt.returns[r:])
    cfg = Config(seed=5, n_accounts=8, days=80, **NEXT)
    a, b = run(cfg, market=base), run(cfg, market=alt)
    fa, fb = [f for f in a.fills if f[0] <= 40], [f for f in b.fills if f[0] <= 40]
    assert fa == fb and len(fa) > 0


# ---------------------------------------------------------------- corporate actions, lots
def test_corporate_actions_preserve_total_return_wealth():
    m = simulate(0, scenario="ca")
    assert (m.split != 1).sum() >= 3 and (m.div > 0).sum() > 100
    for t in ("TECH_A", "AGG", "PRIV_CR"):
        k, sh = U.IDX[t], 1.0
        for row in range(253, m.prices.shape[0]):
            pre = sh
            sh = sh * m.split[row, k] + pre * m.div[row, k] / m.prices[row, k]     # reinvest dividends at close
        assert abs(sh * m.prices[-1, k] - m.prices[252, k] * np.prod(1 + m.returns[253:, k])) < 1e-6


def test_closes_unchanged_for_phase1_scenarios():
    import hashlib
    assert hashlib.sha256(simulate(0).prices.tobytes()).hexdigest()[:16] == "171926a18ad06e6f"


@settings(max_examples=300, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.sampled_from(["fifo", "hifo", "taxopt"]),
       st.lists(st.tuples(st.integers(-60, 60), st.floats(50, 150), st.integers(0, 3)), min_size=1, max_size=40))
def test_lot_replay_engine_vs_auditor(method, ops):
    eng, aud, held, day = LotBook(method), _Lots(method), 0, 0
    for q, px, dt in ops:
        day += dt
        if q > 0:
            eng.buy(0, q, px, day, True)
            aud.buy(0, q, px, day, True)
            held += q
        elif q < 0 and held > 0:
            n = min(-q, held)
            assert (eng.sell(0, n, px, day, True) < 0) == (aud.sell(0, n, px, day, True) < 0)
            held -= n
    a = sorted((L["q"], round(L["b"], 9)) for L in aud.book[0])
    b = sorted((lot[0], round(lot[1], 9)) for lot in eng.lots[0] if lot[0] > 0)
    assert a == b and sum(q for q, _ in a) == held
    assert abs(aud.real - eng.realized_st - eng.realized_lt) < 1e-6 and abs(aud.dis - eng.disallowed) < 1e-6


def test_lot_and_dividend_tampering_detected():
    res = run(Config(seed=2, n_accounts=5, days=120, scenario="ca", **NEXT))
    s = audit(res).summary()
    assert s["lot_reconciliation_max_abs_diff"] < 1e-6 and s["dividend_reconciliation_max_abs_diff"] < 1e-6
    lot = next(l for a in res.accounts for i in range(U.N) for l in a.lots.lots[i] if l[0] > 0)
    lot[1] *= 1.01                                                          # corrupt one lot's basis
    assert audit(res).summary()["lot_reconciliation_max_abs_diff"] > 1e-6
    flows = [(d, c, k, a * 1.5) if k == "dividend" else (d, c, k, a) for d, c, k, a in res.flows]
    assert audit(dataclasses.replace(res, flows=flows)).summary()["dividend_reconciliation_max_abs_diff"] > 1e-6


# ---------------------------------------------------------------- data provider / validator
def test_csv_round_trip_reproduces_run(tmp_path):
    from apms.data import load_csv, save_csv
    m = simulate(1, 60, "ca")
    save_csv(m, tmp_path / "m.csv")
    cfg = Config(seed=1, n_accounts=4, days=60, scenario="ca", **NEXT)
    assert run(cfg, market=m).ledger_hash() == run(cfg, market=load_csv(tmp_path / "m.csv")).ledger_hash()


def test_validator_detects_injected_defects_without_false_positives():
    from apms.data import DataQualityError, clean, inject_defects, validate
    for sc in ("base", "gap", "compound"):     # real jumps/halts/crashes: at most a rare genuine reversal is flagged
        assert len(validate(simulate(7, scenario=sc))[1]) <= 2      # (measured: 12 flags / 2.1M instrument-days)
    bad, truth = inject_defects(simulate(7), 7)
    flags, _ = validate(bad)
    assert all(flags[r, k] for _, r, k in truth)
    with pytest.raises(DataQualityError):
        clean(bad, "reject")
    q, _ = clean(bad, "quarantine")
    assert np.isfinite(q.prices).all() and all(q.halted[r, k] for _, r, k in truth)


# ---------------------------------------------------------------- stateful approval lifecycle
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule  # noqa: E402


class ApprovalMachine(RuleBasedStateMachine):
    """Random interleavings of check / execute / replay / forge / state change. Invariant: every executed batch was
    approved by the gate for exactly the state, day, phase and marks it executed against, and only once."""

    def __init__(self):
        super().__init__()
        self.comp = ComplianceAgent(prefix_safe=True)
        self.ex = ExecutionAgent(self.comp, 0, costs="impact", fill_fail=0.3, per_account_rng=True)
        self.acct = Account(0, compile_mandate(Profile(0, 40, 4, 10, "low", "good", False)), 1e6)
        self.day, self.issued, self.executed = 10, [], 0

    def ctx(self, phase="open"):
        return DayCtx(self.day, np.full(U.N, 100.0), np.zeros(U.N, bool), np.zeros(U.N, bool),
                      np.eye(U.N) * 0.01, phase=phase)

    @rule(i=st.sampled_from(["US_EQ", "AGG", "INTL_EQ", "TBILL"]), q=st.integers(-50, 300))
    def check(self, i, q):
        if q:
            b = ((U.IDX[i], q),)
            d = self.comp.check(self.acct, b, self.ctx())
            if d.approved:
                self.issued.append((b, d.approval, self.day))

    @rule(k=st.integers(0, 5), phase=st.sampled_from(["open", "close"]))
    def execute(self, k, phase):
        if not self.issued:
            return
        b, appr, day = self.issued[min(k, len(self.issued) - 1)]
        fresh = appr in self.comp._approvals and day == self.day and phase == "open"
        try:
            self.ex.execute(self.acct, b, appr, self.ctx(phase))
            self.executed += 1
            assert fresh
        except UnapprovedBatch:
            pass

    @rule(q=st.integers(1, 1000))
    def forge(self, q):
        from apms.compliance import batch_hash
        b = ((U.IDX["US_EQ"], q),)
        with pytest.raises(UnapprovedBatch):
            self.ex.execute(self.acct, b, batch_hash(self.acct, self.ctx(), b) + "x", self.ctx())

    @rule()
    def next_day(self):
        self.day += 1

    @invariant()
    def log_matches_executions(self):
        assert len(self.comp.log) == self.executed == len(self.acct.trades)
        assert len({e[-1] for e in self.comp.log}) == len(self.comp.log)          # single use


ApprovalMachine.TestCase.settings = settings(max_examples=150, stateful_step_count=30, deadline=None)
test_approval_lifecycle = ApprovalMachine.TestCase


def test_adv_rule_rejects_oversized_order():
    """Targeted (the rule rarely binds in simulated books - mutation row 1 is otherwise an equivalent mutant)."""
    prof = Profile(0, 40, 4, 20, "low", "extensive", False)
    acct = Account(0, compile_mandate(prof), 1e7)
    ctx = _ctx("open")
    k, adv = U.IDX["PRIV_CR"], R.PRODUCTS["PRIV_CR"]["adv"]
    big, small = int(0.08 * adv / 100), int(0.02 * adv / 100)        # 8% and 2% of ADV at $100
    assert "order exceeds ADV limit" in ComplianceAgent().check(acct, ((k, big),), ctx).reasons
    assert ComplianceAgent().check(acct, ((k, small),), ctx).approved


def test_floor_cure_with_vol_over_budget_is_funded_and_prefix_safe():
    """F23: bond floor breached AND vol over budget. Buying bonds with cash raises vol (rejected); a within-bond swap
    has no prefix-safe order. With fund_floor_buys the RemediationAgent pairs the buy with an equity sale."""
    from apms.orchestrator import _ordered
    from apms.portfolio import RemediationAgent
    prof = Profile(0, 40, 3, 10, "low", "good", False)
    acct = Account(0, compile_mandate(prof), 17000.0)
    for t, n in (("US_EQ", 320), ("INTL_EQ", 320), ("AGG", 190)):
        acct.shares[U.IDX[t]] = n                       # equity 64%, bonds 19% < 20% floor, cash 17%
    cov = np.eye(U.N) * 4e-4
    for t in ("US_EQ", "INTL_EQ"):
        cov[U.IDX[t], U.IDX[t]] = 0.09                  # vol ~13.6% > 13% cap
    ctx = DayCtx(10, np.full(U.N, 100.0), np.zeros(U.N, bool), np.zeros(U.N, bool), cov, phase="open")
    pre, vol = _rules(prof, acct.shares, acct.cash, ctx.prices, cov)
    assert "min:bond" in pre and vol > R.RISK[3]["vol_cap"]
    comp = ComplianceAgent(prefix_safe=True, prefix_nudge=True)
    _, plain = RemediationAgent().propose(acct, ctx)
    assert all(q > 0 for _, q in plain) and not comp.check(acct, plain, ctx).approved
    _, funded = RemediationAgent(fund_floor_buys=True).propose(acct, ctx)
    assert any(q < 0 and U.UNIVERSE[i].asset_class == "equity" for i, q in funded)
    assert comp.check(acct, _ordered(funded, "sell"), ctx).approved
