"""Orchestrator + MonitorAgent: the deterministic daily loop wiring all agents together."""
import hashlib
import time
from dataclasses import dataclass, field

import numpy as np

from . import universe as U
from .clients import apply_event, compile_mandate, make_clients
from .compliance import TOL, ComplianceAgent, DayCtx, frozen_locked, measures
from .execution import Account, ExecutionAgent
from .market import simulate
from .portfolio import PMS, RemediationAgent
from .risk import expected_returns, official_cov


@dataclass
class Config:
    seed: int = 0
    n_accounts: int = 50
    days: int = 504
    scenario: str = "base"
    pm: str = "aware"            # aware | naive | adversarial
    gate: bool = True            # False ONLY for the E1 ablation; production default is True
    signal: str = "zero"         # zero | prior | prior_mom  (selected: zero, D15)
    drift: float = 0.04          # rebalance when max |w - last target| exceeds this
    calendar: int = 63           # periodic review (trading days)
    tau: float = 0.05            # turnover penalty in the optimiser
    buf: float = 0.005           # internal buffer inside hard limits
    anchor: bool = True          # PM objective: True = policy-anchored SAA + tilts (selected, D15); False = mean-variance


@dataclass
class RunResult:
    cfg: Config
    market: object
    clients: list
    accounts: list
    fills: list
    flows: list                  # (day, cid, kind, amount); kinds: interest, deposit, withdraw_req, withdraw_paid
    profile_log: list            # (day, cid, Profile) — profile in force from that day
    eod_value: np.ndarray        # (days, A)
    eod_cash: np.ndarray
    eod_hard: np.ndarray         # engine's own EOD hard-violation sum
    eod_risk: np.ndarray
    stats: dict = field(default_factory=dict)

    def ledger_hash(self) -> str:
        h = hashlib.sha256()
        h.update(repr([(d, c, i, q, round(px, 10)) for d, c, i, q, px in self.fills]).encode())
        h.update(np.round(self.eod_value, 6).tobytes())
        return h.hexdigest()


def _scale(batch, a):
    return tuple((i, int(np.trunc(q * a))) for i, q in batch if int(np.trunc(q * a)) != 0)


def run(cfg: Config, market=None) -> RunResult:
    t0 = time.perf_counter()
    mkt = market if market is not None else simulate(cfg.seed, cfg.days, cfg.scenario)
    clients = make_clients(cfg.seed, cfg.n_accounts)
    comp = ComplianceAgent()
    ex = ExecutionAgent(comp, cfg.seed, require_approval=cfg.gate)
    pm = PMS[cfg.pm](tau=cfg.tau, buf=cfg.buf, anchor=cfg.anchor)
    rng = np.random.default_rng(cfg.seed + 30_000)
    accts = [Account(c.profile.cid, compile_mandate(c.profile), c.initial) for c in clients]
    profiles = [c.profile for c in clients]
    profile_log = [(0, c.profile.cid, c.profile) for c in clients]
    last_target = [None] * len(accts)
    flows, A, D = [], len(accts), cfg.days
    eod_value, eod_cash, eod_hard, eod_risk = (np.zeros((D, A)) for _ in range(4))
    st = dict(withdrawal_shortfalls=0, proposals=0, approved_first=0, repaired=0, remediated=0, no_trade=0, pm_fail=0, triggers=0)
    remed = RemediationAgent(buf=cfg.buf)
    mu = None

    for t in range(D):
        row = mkt.row(t)
        cov = official_cov(mkt.returns, row)                       # RiskModelAgent
        if t % 21 == 0:
            mu = expected_returns(mkt.returns, row, cov, cfg.signal)   # ResearchAgent
        ctx = DayCtx(t, mkt.prices[row], mkt.halted[row], mkt.firm_restricted[row], cov)
        for a, (acct, cl) in enumerate(zip(accts, clients)):
            pending, changed, flow_today = 0.0, False, False
            if t > 0 and acct.cash > 0:
                i_amt = acct.cash * U.RF / 252
                acct.cash += i_amt
                flows.append((t, acct.cid, "interest", i_amt))
            if t > 0 and t % 21 == 0:
                flow_today = True
                if cl.monthly_contribution > 0:
                    acct.cash += cl.monthly_contribution
                    flows.append((t, acct.cid, "deposit", cl.monthly_contribution))
                else:
                    pending += -cl.monthly_contribution
            for d, e in cl.events:                                   # KYCAgent: life events
                if d != t:
                    continue
                changed = flow_today = True
                if e == "windfall":
                    acct.cash += 0.5 * cl.initial
                    flows.append((t, acct.cid, "deposit", 0.5 * cl.initial))
                elif e == "large_withdrawal":
                    pending += 0.2 * acct.value(ctx.prices)
                else:
                    profiles[a] = apply_event(profiles[a], e, acct.cid)
                    acct.mandate = compile_mandate(profiles[a])
                    profile_log.append((t, acct.cid, profiles[a]))
            pending = min(pending, 0.9 * acct.value(ctx.prices))
            if pending > 0:
                flows.append((t, acct.cid, "withdraw_req", pending))

            # MonitorAgent: evaluate state (with committed outflow) and decide whether the PM must act
            p = ctx.prices
            T = acct.value(p) - pending
            hard, risk = measures(acct.shares * p, acct.cash - pending, acct.mandate, cov)
            w = acct.shares * p / T if T > 0 else np.zeros(U.N)
            drift = np.abs(w - last_target[a]).max() if last_target[a] is not None else 1.0
            if (t == 0 or hard.sum() > TOL or risk > TOL or changed or flow_today or drift > cfg.drift
                    or t % cfg.calendar == 0 or cfg.pm == "adversarial"):
                st["triggers"] += 1
                _decide(acct, ctx, mu, pending, pm, remed, comp, ex, rng, cfg, st, last_target, a)

            if pending > 0:
                paid = min(pending, max(acct.cash, 0.0))
                acct.cash -= paid
                st["withdrawal_shortfalls"] += paid < pending - 1e-6
                flows.append((t, acct.cid, "withdraw_paid", paid))
            v = acct.value(p)
            acct.eod_values.append(v)
            eod_value[t, a], eod_cash[t, a] = v, acct.cash
            h, r = measures(acct.shares * p, acct.cash, acct.mandate, cov)
            eod_hard[t, a], eod_risk[t, a] = h.sum(), r

    st.update(gate_checks=comp.checks, gate_rejections=comp.rejections, runtime_s=time.perf_counter() - t0)
    return RunResult(cfg, mkt, clients, accts, ex.fills, flows, profile_log, eod_value, eod_cash, eod_hard,
                     eod_risk, st)


def _attempt(acct, ctx, batch, pending, comp):
    """Gate the batch; on rejection repair it (drop failing orders, then bisection toward no-trade)."""
    if not batch:
        return None, None
    d = comp.check(acct, batch, ctx, pending)
    if d.approved:
        return batch, d
    if d.failed:                                   # repair 1: drop orders failing trade-level rules
        batch = tuple(o for k, o in enumerate(batch) if k not in d.failed)
        if not batch:
            return None, d
        d = comp.check(acct, batch, ctx, pending)
        if d.approved:
            return batch, d
    lo, hi, best = 0.0, 1.0, None                  # repair 2: largest approved alpha (convexity, ARCH s.6)
    for _ in range(8):
        mid = (lo + hi) / 2
        b = _scale(batch, mid)
        if b and comp.check(acct, b, ctx, pending).approved:
            lo, best = mid, b
        else:
            hi = mid
    return (best, comp.check(acct, best, ctx, pending)) if best else (None, d)


def _open_violation(acct, ctx, pending):
    """Hard violations that a trade could still cure (frozen-locked ones excluded)."""
    h, _ = measures(acct.shares * ctx.prices, acct.cash - pending, acct.mandate, ctx.cov)
    return np.where(frozen_locked(acct, ctx, np.zeros(U.N)), 0.0, h).sum() > TOL


def _decide(acct, ctx, mu, pending, pm, remed, comp, ex, rng, cfg, st, last_target, a):
    try:
        x, batch = pm.propose(acct, ctx, mu, pending, rng)
    except Exception:            # a PM failure must never stop the book; the account holds for the day
        x, batch = None, ()
    if x is None and cfg.pm != "adversarial":
        st["pm_fail"] += 1
    if x is not None:
        last_target[a] = x
    if batch:
        st["proposals"] += 1
        if not cfg.gate:
            ex.execute(acct, batch, None, ctx)
            return
        b, d = _attempt(acct, ctx, batch, pending, comp)
        if b is not None:
            st["approved_first" if b == batch else "repaired"] += 1
            ex.execute(acct, b, d.approval, ctx)
        else:
            st["no_trade"] += 1
    if not cfg.gate:
        return
    for _ in range(2):           # post-trade monitor: anything still curable today goes to the RemediationAgent
        if not _open_violation(acct, ctx, pending):
            break
        _, rb = remed.propose(acct, ctx, mu, pending)
        b, d = _attempt(acct, ctx, rb, pending, comp)
        if b is None:
            break
        st["remediated"] += 1
        ex.execute(acct, b, d.approval, ctx)
