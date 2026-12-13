"""Property tests for the compliance gate, checked with the AUDITOR's independent rule code (not compliance.measures).

Claim under test: if the gate approves a batch, then for EVERY admissible fill (slippage anywhere in [0, max]) the
post-trade state creates no new hard violation, worsens none, and no order breaks a trade-level rule.
"""
import numpy as np
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from apms import policy_ref as R
from apms import universe as U
from apms.audit import _eligible, _rules, _scope
from apms.clients import Profile, compile_mandate
from apms.compliance import SLIP, ComplianceAgent, DayCtx
from apms.execution import Account

RNG = np.random.default_rng(0)
_X = RNG.normal(size=(300, U.N)) * 0.01
COV = np.cov(_X.T) * 252 + np.eye(U.N) * 1e-4

profiles = st.builds(
    Profile, cid=st.just(0), age=st.integers(25, 80), risk=st.integers(1, 5), horizon=st.integers(1, 30),
    liquidity_need=st.sampled_from(["low", "medium", "high"]),
    experience=st.sampled_from(["none", "limited", "good", "extensive"]), taxable=st.booleans(),
    esg_exclusions=st.frozensets(st.sampled_from(["fossil", "weapons", "tobacco"])),
    personal_restricted=st.frozensets(st.sampled_from(["TECH_A", "TECH_B", "FIN_A"]), max_size=1))


@st.composite
def scenario(draw):
    prof = draw(profiles)
    prices = np.array(draw(st.lists(st.floats(5, 500), min_size=U.N, max_size=U.N)))
    held = np.array(draw(st.lists(st.integers(0, 400), min_size=U.N, max_size=U.N)), dtype=float)
    held *= np.array(draw(st.lists(st.booleans(), min_size=U.N, max_size=U.N)))
    cash = draw(st.floats(0, 2e5))
    k = draw(st.integers(1, 6))
    idx = draw(st.lists(st.integers(0, U.N - 1), min_size=k, max_size=k))
    qty = draw(st.lists(st.integers(-500, 500).filter(lambda q: q != 0), min_size=k, max_size=k))
    halted = np.array(draw(st.lists(st.booleans(), min_size=U.N, max_size=U.N))) & (RNG.random(U.N) < 0.1)
    firm = np.zeros(U.N, dtype=bool)
    firm[U.IDX["FIN_B"]] = draw(st.booleans())
    pending = draw(st.sampled_from([0.0, 0.0, 5000.0]))
    loss_day = draw(st.sampled_from([-10 ** 6, 95, 50]))
    return prof, prices, held, cash, tuple(zip(idx, qty)), halted, firm, pending, loss_day


def _acct(prof, held, cash, loss_day):
    a = Account(0, compile_mandate(prof), cash, shares=held.copy())
    a.last_loss_sale[:] = loss_day
    return a


@settings(max_examples=3000, deadline=None, suppress_health_check=list(HealthCheck))
@given(scenario(), st.integers(0, 2 ** 31 - 1))
def test_approved_batches_are_safe_for_every_fill(sc, fill_seed):
    prof, prices, held, cash, batch, halted, firm, pending, loss_day = sc
    assume(held @ prices + cash - pending > 0)    # reachable states only (withdrawals are capped at 90% of value)
    acct = _acct(prof, held, cash, loss_day)
    ctx = DayCtx(100, prices, halted, firm, COV)
    d = ComplianceAgent().check(acct, batch, ctx, pending)
    if not d.approved:
        return
    pre, vpre = _rules(prof, held, cash - pending, prices, COV)
    held_arr = held
    rng = np.random.default_rng(fill_seed)
    for mode in ("zero", "max", "random", "random"):
        sh, c = held.copy(), cash - pending
        for i, q in batch:
            s = {"zero": 0.0, "max": SLIP[i]}.get(mode, rng.uniform(0, SLIP[i]))
            px = prices[i] * (1 + s if q > 0 else 1 - s)
            # independent trade-level checks
            assert not halted[i] and not firm[i] and U.TICKERS[i] not in prof.personal_restricted
            assert q < 0 or not _eligible(prof, U.TICKERS[i])
            assert q > 0 or -q <= sh[i]
            assert abs(q) * px <= R.ADV_PCT / 100 * R.PRODUCTS[U.TICKERS[i]]["adv"]
            floor_cure = f"min:{R.PRODUCTS[U.TICKERS[i]]['asset_class']}" in pre        # D9
            assert not (q > 0 and prof.taxable and 100 - loss_day <= R.WASH_TRADING_DAYS and not floor_cure)
            sh[i] += q
            c -= q * px
        post, vpost = _rules(prof, sh, c, prices, COV)
        frozen = {U.TICKERS[k] for k in range(U.N) if halted[k] or firm[k] or U.TICKERS[k] in prof.personal_restricted}
        held_set = {U.TICKERS[k] for k in range(U.N) if held_arr[k] > 0}
        bought = {U.TICKERS[i] for i, q in batch if q > 0}
        for r, v in post.items():
            sc = _scope(r)
            if r in pre and sc and (sc & held_set) and (sc & held_set) <= frozen and not (sc & bought):
                continue   # frozen-locked (DECISION_LOG D8)
            assert v <= pre.get(r, 0.0) + 1e-7, (mode, r, v, pre.get(r))
        assert vpost <= max(vpre, R.RISK[prof.risk]["vol_cap"]) + 1e-7


@settings(max_examples=300, deadline=None, suppress_health_check=list(HealthCheck))
@given(profiles)
def test_mandate_matches_independent_eligibility(prof):
    m = compile_mandate(prof)
    for k, t in enumerate(U.TICKERS):
        assert bool(m.allowed[k]) == (not _eligible(prof, t))
