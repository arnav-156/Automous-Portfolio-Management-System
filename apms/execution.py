"""ExecutionAgent and the account book. Executes only batches carrying a valid, unused compliance approval."""
from dataclasses import dataclass, field

import numpy as np

from . import universe as U
from .compliance import SLIP


@dataclass
class Account:
    cid: int
    mandate: object
    cash: float
    shares: np.ndarray = field(default_factory=lambda: np.zeros(U.N))
    avg_cost: np.ndarray = field(default_factory=lambda: np.zeros(U.N))
    last_loss_sale: np.ndarray = field(default_factory=lambda: np.full(U.N, -10 ** 6))
    trades: list = field(default_factory=list)     # (day, buy_value, sell_value)
    eod_values: list = field(default_factory=list)

    def value(self, prices):
        return float(self.shares @ prices + self.cash)

    def rolling_flows(self, day, window=252):
        b = sum(x for d, x, _ in self.trades if d > day - window)
        s = sum(y for d, _, y in self.trades if d > day - window)
        recent = self.eod_values[-window:]
        return b, s, (float(np.mean(recent)) if recent else 0.0)


class UnapprovedBatch(Exception):
    pass


class ExecutionAgent:
    def __init__(self, compliance, seed: int, require_approval: bool = True):
        self.compliance = compliance
        self.rng = np.random.default_rng(seed + 20_000)
        self.require_approval = require_approval   # False only for the E1 "no gate" ablation experiment
        self.fills = []

    def execute(self, acct: Account, batch, approval, ctx):
        if self.require_approval and not self.compliance.consume(approval, acct, ctx.day, batch):
            raise UnapprovedBatch(f"account {acct.cid} day {ctx.day}: batch not approved by compliance")
        bought = sold = 0.0
        for i, q in batch:
            slip = self.rng.uniform(0, SLIP[i])
            px = ctx.prices[i] * (1 + slip if q > 0 else 1 - slip)
            if q > 0:
                acct.avg_cost[i] = (acct.shares[i] * acct.avg_cost[i] + q * px) / (acct.shares[i] + q)
                bought += q * px
            else:
                if px < acct.avg_cost[i]:
                    acct.last_loss_sale[i] = ctx.day
                sold += -q * px
            acct.shares[i] += q
            if acct.shares[i] == 0:
                acct.avg_cost[i] = 0.0
            acct.cash -= q * px
            self.fills.append((ctx.day, acct.cid, i, q, px))
        acct.trades.append((ctx.day, bought, sold))
