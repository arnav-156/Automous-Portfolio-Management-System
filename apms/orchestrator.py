"""Orchestrator + MonitorAgent: the deterministic daily loop wiring all agents together.

Phase 2: `Engine.step(t)` (checkpointable with pickle) replaces the monolithic loop. execution="close" reproduces
phase 1 bit-for-bit; execution="next_open" decides at close t and releases at open t+1 with a gate re-check at the
open marks (planning/NEXT_PHASE_ARCHITECTURE.md section 2).
"""
import hashlib
import time
from dataclasses import dataclass, field

import numpy as np

from . import universe as U
from .clients import apply_event, compile_mandate, make_clients
from .compliance import TOL, ComplianceAgent, DayCtx, measures
from .execution import Account, ExecutionAgent, corporate_actions
from .market import simulate
from .portfolio import PMS, RemediationAgent
from .risk import expected_returns, official_cov
from .tax import LotBook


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
    # ---- phase 2 (defaults reproduce phase 1)
    execution: str = "close"     # close | next_open
    costs: str = "uniform"       # uniform | impact (square-root impact behind a limit at the cost cap)
    fill_fail: float = 0.0       # per-order probability of a random venue partial fill
    prefix_safe: bool = True     # gate certifies prefixes + execution cancels after a partial (only when fills can be partial)
    restricted_liquidation: bool = False   # policy option, default OFF pending compliance sign-off (ARCH s.7)
    lots: str = "avg"            # avg | fifo | hifo | taxopt
    wave: bool = False           # stress: book-wide deposit wave (day 100) and withdrawal wave (day 300)
    dup_events: bool = False     # fault injection: every life event delivered twice
    prefix_nudge: bool = False   # D27 option, default OFF: at an INTERMEDIATE prefix, a pre-existing cap/max breach whose
                                 # scope the prefix does not trade may move by the cost denominator (cf. D8)
    prefix_order: bool = False   # planner: also try a greedy prefix-safe order of the batch (gate re-checks it)
    resubmit: int = 1            # after a partial fill, re-gate the unfilled remainder from the new state (same window)

    @property
    def partial_fills(self):
        return self.costs == "impact" or self.fill_fail > 0

    @property
    def legacy(self):
        return self.execution == "close" and self.costs == "uniform" and self.fill_fail == 0.0


@dataclass
class RunResult:
    cfg: Config
    market: object
    clients: list
    accounts: list
    fills: list
    flows: list                  # (day, cid, kind, amount); kinds: interest, deposit, dividend, withdraw_req, withdraw_paid
    profile_log: list            # (time, cid, Profile) - in force from that time (day, or day+0.5 = close in next_open)
    eod_value: np.ndarray        # (days, A)
    eod_cash: np.ndarray
    eod_hard: np.ndarray         # engine's own EOD hard-violation sum
    eod_risk: np.ndarray
    stats: dict = field(default_factory=dict)
    approval_log: list = field(default_factory=list)
    fill_batch: list = field(default_factory=list)

    def ledger_hash(self) -> str:
        h = hashlib.sha256()
        h.update(repr([(d, c, i, q, round(px, 10)) for d, c, i, q, px in self.fills]).encode())
        h.update(np.round(self.eod_value, 6).tobytes())
        return h.hexdigest()


def _scale(batch, a):
    return tuple((i, int(np.trunc(q * a))) for i, q in batch if int(np.trunc(q * a)) != 0)


def _ordered(batch, first):
    sells, buys = [o for o in batch if o[1] < 0], [o for o in batch if o[1] > 0]
    return tuple(sells + buys) if first == "sell" else tuple(buys + sells)


class Engine:
    def __init__(self, cfg: Config, market=None):
        self.t0 = time.perf_counter()
        self.cfg = cfg
        self.mkt = market if market is not None else simulate(cfg.seed, cfg.days, cfg.scenario)
        self.clients = make_clients(cfg.seed, cfg.n_accounts)
        self.comp = ComplianceAgent(prefix_safe=cfg.prefix_safe and cfg.partial_fills,
                                    restricted_liquidation=cfg.restricted_liquidation, prefix_nudge=cfg.prefix_nudge)
        self.ex = ExecutionAgent(self.comp, cfg.seed, require_approval=cfg.gate, costs=cfg.costs,
                                 fill_fail=cfg.fill_fail, prefix_cancel=cfg.prefix_safe, per_account_rng=not cfg.legacy)
        self.pm = PMS[cfg.pm](tau=cfg.tau, buf=cfg.buf, anchor=cfg.anchor)
        self.rng = np.random.default_rng(cfg.seed + 30_000)
        self.accts = [Account(c.profile.cid, compile_mandate(c.profile), c.initial,
                              lots=None if cfg.lots == "avg" else LotBook(cfg.lots)) for c in self.clients]
        self.profiles = [c.profile for c in self.clients]
        self.profile_log = [(0, c.profile.cid, c.profile) for c in self.clients]
        A, D = len(self.accts), cfg.days
        self.last_target = [None] * A
        self.queued = [()] * A            # next_open: batch decided at the close, released at the next open
        self.pending = [0.0] * A          # next_open: withdrawal requested at the close, paid at the next open
        self.flows = []
        self.eod_value, self.eod_cash, self.eod_hard, self.eod_risk = (np.zeros((D, A)) for _ in range(4))
        self.st = dict(withdrawal_shortfalls=0, proposals=0, approved_first=0, repaired=0, remediated=0, no_trade=0,
                       pm_fail=0, triggers=0, open_unresolved=0, resubmitted=0)
        self.remed = RemediationAgent(buf=cfg.buf, fund_floor_buys=cfg.partial_fills)
        self.mu = None
        self.cov = None
        self.t = 0

    # ------------------------------------------------------------------ one trading day
    def step(self, t):
        cfg, mkt = self.cfg, self.mkt
        row = mkt.row(t)
        adv = None if mkt.adv is None else mkt.adv[row]
        if mkt.split is not None:                                            # pre-open corporate actions
            for acct in self.accts:
                d = corporate_actions(acct, mkt.div[row], mkt.split[row])
                if d:
                    self.flows.append((t, acct.cid, "dividend", d))
        if cfg.execution == "next_open" and t > 0:
            self._open_phase(t, row, adv)
        cov = official_cov(mkt.returns, row)                                 # RiskModelAgent
        self.cov = cov
        if t % 21 == 0:
            self.mu = expected_returns(mkt.returns, row, cov, cfg.signal)    # ResearchAgent
        ctx = DayCtx(t, mkt.prices[row], mkt.halted[row], mkt.firm_restricted[row], cov, adv, "close")
        stamp = t if cfg.execution == "close" else t + 0.5
        for a, (acct, cl) in enumerate(zip(self.accts, self.clients)):
            pending, changed, flow_today = 0.0, False, False
            if t > 0 and acct.cash > 0:
                i_amt = acct.cash * U.RF / 252
                acct.cash += i_amt
                self.flows.append((t, acct.cid, "interest", i_amt))
            if t > 0 and t % 21 == 0:
                flow_today = True
                if cl.monthly_contribution > 0:
                    acct.cash += cl.monthly_contribution
                    self.flows.append((t, acct.cid, "deposit", cl.monthly_contribution))
                else:
                    pending += -cl.monthly_contribution
            if cfg.wave and t in (100, 300):                                 # book-wide stress flows
                flow_today = True
                if t == 100:
                    amt = 0.3 * acct.value(ctx.prices)
                    acct.cash += amt
                    self.flows.append((t, acct.cid, "deposit", amt))
                else:
                    pending += 0.4 * acct.value(ctx.prices)
            events = cl.events + cl.events if cfg.dup_events else cl.events
            for d, e in dict.fromkeys(events):                               # KYCAgent; duplicates are ignored
                if d != t:
                    continue
                changed = flow_today = True
                if e == "windfall":
                    acct.cash += 0.5 * cl.initial
                    self.flows.append((t, acct.cid, "deposit", 0.5 * cl.initial))
                elif e == "large_withdrawal":
                    pending += 0.2 * acct.value(ctx.prices)
                else:
                    self.profiles[a] = apply_event(self.profiles[a], e, acct.cid)
                    acct.mandate = compile_mandate(self.profiles[a])
                    self.profile_log.append((stamp, acct.cid, self.profiles[a]))
            if cfg.execution == "next_open":
                pending = min(self.pending[a] + pending, 0.9 * acct.value(ctx.prices)) - self.pending[a]
                self.pending[a] += pending
            else:
                pending = min(pending, 0.9 * acct.value(ctx.prices))
            if pending > 0:
                self.flows.append((t, acct.cid, "withdraw_req", pending))
            out = self.pending[a] if cfg.execution == "next_open" else pending

            # MonitorAgent: evaluate state (with committed outflow) and decide whether the PM must act
            p = ctx.prices
            T = acct.value(p) - out
            hard, risk = measures(acct.shares * p, acct.cash - out, acct.mandate, cov)
            w = acct.shares * p / T if T > 0 else np.zeros(U.N)
            drift = np.abs(w - self.last_target[a]).max() if self.last_target[a] is not None else 1.0
            if (t == 0 or hard.sum() > TOL or risk > TOL or changed or flow_today or drift > cfg.drift
                    or t % cfg.calendar == 0 or cfg.pm == "adversarial"):
                self.st["triggers"] += 1
                if cfg.execution == "close":
                    self._decide(acct, ctx, out, a)
                else:
                    self.queued[a] = self._propose(acct, ctx, out, a)

            if cfg.execution == "close" and pending > 0:
                self._pay(acct, t, pending)
            v = acct.value(p)
            acct.eod_values.append(v)
            self.eod_value[t, a], self.eod_cash[t, a] = v, acct.cash
            h, r = measures(acct.shares * p, acct.cash, acct.mandate, cov)
            self.eod_hard[t, a], self.eod_risk[t, a] = h.sum(), r
        self.t = t + 1

    def _open_phase(self, t, row, adv):
        mkt = self.mkt
        ctx = DayCtx(t, mkt.opens[row], mkt.halted[row], mkt.firm_restricted[row], self.cov, adv, "open")
        for a, acct in enumerate(self.accts):
            batch, out = self.queued[a], self.pending[a]
            self.queued[a] = ()
            if batch:
                self.st["proposals"] += 1
                self._release(acct, ctx, batch, out)
            if self.cfg.gate:
                self._remediate(acct, ctx, out)
                self.st["open_unresolved"] += self.comp.open_violation(acct, ctx, acct.cash - out)
            if out > 0:
                self._pay(acct, t, out)
                self.pending[a] = 0.0

    def _pay(self, acct, t, pending):
        paid = min(pending, max(acct.cash, 0.0))
        acct.cash -= paid
        self.st["withdrawal_shortfalls"] += paid < pending - 1e-6
        self.flows.append((t, acct.cid, "withdraw_paid", paid))

    # ------------------------------------------------------------------ decision / release
    def _attempt(self, acct, ctx, batch, pending):
        """Gate the batch; on rejection repair it (drop failing orders, then bisection toward no-trade)."""
        comp = self.comp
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

    def _gate_execute(self, acct, ctx, batch, pending, depth=0):
        """Phase 1: PM order as given. Partial-fill modes: sells-first, then buys-first (prefix certificate);
        an unfilled remainder is a NEW batch, gated again from the new state."""
        orders = (batch,) if self.cfg.legacy else (_ordered(batch, "sell"), _ordered(batch, "buy"))
        if self.cfg.prefix_order and self.comp.prefix_safe and len(batch) > 1:
            g = self.comp.prefix_order(acct, batch, ctx, pending)
            orders = orders + ((g,) if g and g not in orders else ())
        for o in orders:
            b, d = self._attempt(acct, ctx, o, pending)
            if b is not None:
                rem = self.ex.execute(acct, b, d.approval, ctx)
                if rem and depth < self.cfg.resubmit:
                    self.st["resubmitted"] += 1
                    self._gate_execute(acct, ctx, rem, pending, depth + 1)
                return b, o
        return None, orders[0]

    def _release(self, acct, ctx, batch, pending):
        if not self.cfg.gate:
            self.ex.execute(acct, batch, None, ctx)
            return
        b, o = self._gate_execute(acct, ctx, batch, pending)
        if b is None:
            self.st["no_trade"] += 1
        else:
            self.st["approved_first" if b == o else "repaired"] += 1

    def _remediate(self, acct, ctx, pending):
        for _ in range(2):           # post-trade monitor: anything still curable goes to the RemediationAgent
            if not self.comp.open_violation(acct, ctx, acct.cash - pending):
                break
            sell_ok = self.comp.sell_ok(acct, ctx, acct.cash - pending)
            _, rb = self.remed.propose(acct, ctx, self.mu, pending, sell_ok=sell_ok)
            b, _ = self._gate_execute(acct, ctx, rb, pending) if rb else (None, None)
            if b is None:
                break
            self.st["remediated"] += 1

    def _pm(self, acct, ctx, pending, a):
        try:
            x, batch = self.pm.propose(acct, ctx, self.mu, pending, self.ex._rng(acct.cid) if not self.cfg.legacy
                                       else self.rng)
        except Exception:            # a PM failure must never stop the book; the account holds for the day
            x, batch = None, ()
        if x is None and self.cfg.pm != "adversarial":
            self.st["pm_fail"] += 1
        if x is not None:
            self.last_target[a] = x
        return batch

    def _propose(self, acct, ctx, pending, a):
        return self._pm(acct, ctx, pending, a)

    def _decide(self, acct, ctx, pending, a):
        batch = self._pm(acct, ctx, pending, a)
        if batch:
            self.st["proposals"] += 1
            self._release(acct, ctx, batch, pending)
        if self.cfg.gate:
            self._remediate(acct, ctx, pending)

    # ------------------------------------------------------------------ result
    def result(self) -> RunResult:
        st = dict(self.st, gate_checks=self.comp.checks, gate_rejections=self.comp.rejections,
                  runtime_s=time.perf_counter() - self.t0, **{f"exec_{k}": v for k, v in self.ex.stats.items()})
        return RunResult(self.cfg, self.mkt, self.clients, self.accts, self.ex.fills, self.flows, self.profile_log,
                         self.eod_value, self.eod_cash, self.eod_hard, self.eod_risk, st, self.comp.log,
                         self.ex.fill_batch)


def run(cfg: Config, market=None) -> RunResult:
    e = Engine(cfg, market)
    for t in range(cfg.days):
        e.step(t)
    return e.result()
