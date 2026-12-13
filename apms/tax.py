"""Tax-lot accounting (phase 2, WS4). Engine side; the auditor replays lots with its own code.

Methods: fifo | hifo (highest basis first) | taxopt (losses first - largest loss/share, then long-term gains
smallest first, then short-term gains smallest first). Wash sales (same ticker = "substantially identical"; 21
trading days ~ 30 calendar days, both directions) defer the loss into the replacement lot's basis.
"""
from collections import defaultdict

WASH = 21
LT_DAYS = 252


class LotBook:
    def __init__(self, method="fifo"):
        self.method = method
        self.lots = defaultdict(list)          # i -> [[qty, basis_per_share, acq_day, seq]]  (seq breaks ties)
        self.seq = 0
        self.open_losses = defaultdict(list)   # i -> [[day, loss_per_share, unmatched_qty]] (for later buys)
        self.realized_st = self.realized_lt = self.disallowed = 0.0
        self.n_wash = 0

    def _key(self, lot, px, day):
        q, b, d, s = lot
        if self.method == "fifo":
            return (d, s)
        if self.method == "hifo":
            return (-b, d, s)
        g = px - b                                      # taxopt
        return ((0, g) if g < 0 else ((1 if day - d > LT_DAYS else 2), g)) + (d, s)

    def buy(self, i, q, px, day, taxable):
        basis, left = q * px, q
        if taxable:                                     # replacement purchase after a loss sale
            for rec in self.open_losses[i]:
                if day - rec[0] <= WASH and rec[2] > 0 and left > 0:
                    m = min(rec[2], left)
                    basis += m * rec[1]
                    self.disallowed += m * rec[1]
                    rec[2] -= m
                    left -= m
                    self.n_wash += 1
        self.lots[i].append([q, basis / q, day, self.seq])
        self.seq += 1

    def sell(self, i, q, px, day, taxable):
        """q > 0 shares sold. Returns realised P&L (before wash deferral) - negative = loss sale."""
        lots = self.lots[i]
        lots.sort(key=lambda lot: self._key(lot, px, day))
        left, pnl, st, lt = q, 0.0, 0.0, 0.0
        while left > 0 and lots:
            lot = lots[0]
            m = min(left, lot[0])
            g = m * (px - lot[1])
            if day - lot[2] > LT_DAYS:
                lt += g
            else:
                st += g
            pnl += g
            lot[0] -= m
            left -= m
            if lot[0] == 0:
                lots.pop(0)
        lots.sort(key=lambda lot: (lot[2], lot[3]))     # keep acquisition order between sales
        if taxable and pnl < 0:
            loss_ps = -pnl / q
            unmatched = q
            for lot in lots:                            # replacement bought in the 21 days BEFORE the loss sale
                if day - lot[2] <= WASH and unmatched > 0:
                    m = min(lot[0], unmatched)
                    lot[1] += m * loss_ps / lot[0]
                    self.disallowed += m * loss_ps
                    unmatched -= m
                    self.n_wash += 1
            allowed = loss_ps * unmatched
            share = allowed / -pnl                      # only the allowed part of the loss is realised now
            st, lt = (st if st > 0 else st * share), (lt if lt > 0 else lt * share)
            if unmatched > 0:
                self.open_losses[i].append([day, loss_ps, unmatched])
        self.realized_st += st
        self.realized_lt += lt
        return pnl

    def split(self, i, k):
        for lot in self.lots[i]:
            lot[0] *= k
            lot[1] /= k
        for rec in self.open_losses[i]:
            rec[1] /= k
            rec[2] *= k

    def qty(self, i):
        return sum(lot[0] for lot in self.lots[i])
