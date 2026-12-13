"""Market-data provider + data-quality validator (phase 2, WS1-offline).

CSV round trip (the shape a licensed vendor file would be mapped into), defect injection for experiments, and three
handling policies: reject (raise), quarantine (instrument-day becomes untradeable, marks carried like a halt),
ffill (naive: fill NaN forward, no other checks). Real-data validation itself is BLOCKED (no licensed data).
"""
import csv
import dataclasses

import numpy as np

from . import universe as U
from .market import WARMUP, Market

FIELDS = ("row", "ticker", "open", "close", "tr_return", "halted", "firm_restricted", "adv", "div", "split")


class DataQualityError(Exception):
    pass


def save_csv(m: Market, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(FIELDS + ("regime",))
        for r in range(m.prices.shape[0]):
            for k, t in enumerate(U.TICKERS):
                w.writerow((r, t, repr(float(m.opens[r, k])), repr(float(m.prices[r, k])), repr(float(m.returns[r, k])),
                            int(m.halted[r, k]), int(m.firm_restricted[r, k]),
                            "" if m.adv is None else repr(float(m.adv[r, k])),
                            "" if m.div is None else repr(float(m.div[r, k])),
                            "" if m.split is None else repr(float(m.split[r, k])), int(m.regime[r])))


def load_csv(path, scenario="csv") -> Market:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    L = max(int(r["row"]) for r in rows) + 1
    a = {f: np.full((L, U.N), np.nan) for f in ("open", "close", "tr_return", "adv", "div", "split")}
    b = {f: np.zeros((L, U.N), bool) for f in ("halted", "firm_restricted")}
    regime = np.zeros(L, int)
    for r in rows:
        i, k = int(r["row"]), U.IDX[r["ticker"]]
        for f in a:
            a[f][i, k] = float(r[f]) if r[f] not in ("", "nan") else np.nan
        for f in b:
            b[f][i, k] = r[f] == "1"
        regime[i] = int(r["regime"])
    has = lambda f: not np.isnan(a[f]).all()
    return Market(a["close"], a["tr_return"], b["halted"], b["firm_restricted"], regime, L - WARMUP, a["open"],
                  a["adv"] if has("adv") else None, a["div"] if has("div") else None,
                  a["split"] if has("split") else None, scenario)


def inject_defects(m: Market, seed: int, n_spike=12, n_stale=8, n_nan=12):
    """Vendor-style errors in the simulation window: one-day price spikes, stale (frozen) prints, missing values."""
    rng = np.random.default_rng(seed + 50_000)
    c = dataclasses.replace(m, prices=m.prices.copy(), opens=m.opens.copy(), returns=m.returns.copy())
    L, truth = m.prices.shape[0], []
    pick = lambda: (int(rng.integers(WARMUP + 5, L - 10)), int(rng.integers(U.N)))
    for _ in range(n_spike):
        r, k = pick()
        f = float(rng.choice([0.6, 1.5]))
        c.prices[r, k] *= f
        c.opens[r, k] *= f
        truth.append(("spike", r, k))
    for _ in range(n_stale):
        r, k = pick()
        n = int(rng.integers(5, 9))
        c.prices[r:r + n, k] = c.prices[r - 1, k]
        c.opens[r:r + n, k] = c.prices[r - 1, k]
        truth.append(("stale", r, k))
    for _ in range(n_nan):
        r, k = pick()
        c.prices[r, k] = np.nan
        c.opens[r, k] = np.nan
        truth.append(("nan", r, k))
    c.returns[1:] = _tr_returns(c)
    return c, truth


def _tr_returns(m):
    """Close-to-close total returns implied by the (possibly corrupted) prices and corporate actions."""
    P = m.prices
    k = 1.0 if m.split is None else m.split[1:]
    d = 0.0 if m.div is None else m.div[1:]
    with np.errstate(invalid="ignore", divide="ignore"):
        return (P[1:] * k + d) / P[:-1] - 1


def validate(m: Market):
    """Flag suspicious instrument-days. Returns (bool[L, N], list of (kind, row, k))."""
    P, L = m.prices, m.prices.shape[0]
    flags, issues = np.zeros(P.shape, bool), []
    bad = ~np.isfinite(P) | (P <= 0) | ~np.isfinite(m.opens) | (m.opens <= 0)
    for r, k in zip(*np.nonzero(bad)):
        issues.append(("missing/non-positive", int(r), int(k)))
    R = _tr_returns(m)
    for k in range(U.N):
        for r in range(1, L - 1):
            a, b = R[r - 1, k], R[r, k]            # into day r, out of day r
            if np.isfinite(a) and np.isfinite(b) and abs(a) > 0.2 and abs(b) > 0.15 and a * b < 0 \
                    and abs((1 + a) * (1 + b) - 1) < 0.5 * abs(a):
                issues.append(("spike", r, k))     # large move fully reversed next day: bad print, not news
        run = 0
        for r in range(1, L):
            run = run + 1 if P[r, k] == P[r - 1, k] and not m.halted[r, k] else 0
            if run == 4:
                issues.append(("stale", r - 3, k))
            if run >= 4:
                flags[r - 4:r + 1, k] = True
    for kind, r, k in issues:
        flags[r, k] = True
    return flags, issues


def clean(m: Market, policy="quarantine"):
    """Apply a data-quality policy. Returns (market, flags)."""
    flags, issues = validate(m)
    if policy == "reject" and issues:
        raise DataQualityError(f"{len(issues)} data-quality issues, first: {issues[0]}")
    c = dataclasses.replace(m, prices=m.prices.copy(), opens=m.opens.copy(), returns=m.returns.copy(),
                            halted=m.halted.copy())
    for k in range(U.N):                           # carry the last good mark (both policies need finite marks)
        for r in range(1, c.prices.shape[0]):
            fix = (policy == "quarantine" and flags[r, k]) or not np.isfinite(c.prices[r, k])
            if fix:
                c.prices[r, k] = c.prices[r - 1, k]
                c.opens[r, k] = c.prices[r - 1, k]
            elif not np.isfinite(c.opens[r, k]):
                c.opens[r, k] = c.prices[r - 1, k]
    if policy == "quarantine":
        c.halted |= flags                          # untradeable while suspect, like a halt
    c.returns[1:] = np.nan_to_num(_tr_returns(c))
    return c, flags
