"""MarketDataAgent: regime-switching fat-tailed factor market with halts, a fraud crash and a firm restricted list."""
from dataclasses import dataclass

import numpy as np

from .universe import FACTORS, IDX, N, RF, UNIVERSE

WARMUP = 252  # pre-simulation history available to the risk model (day index -252..-1)

#                 eq     rates credit gold  crypto tech  hlth  fin   engy  cons  intl  em    reit
_MU = {"calm":   [0.08, 0.01, 0.02, 0.02, 0.25, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00],
       "stress": [-0.35, 0.04, -0.15, 0.05, -0.60, -0.10, 0.00, -0.05, 0.00, 0.00, 0.00, -0.10, -0.10]}
_VOL = {"calm":  [0.13, 0.045, 0.04, 0.14, 0.60, 0.10, 0.10, 0.10, 0.10, 0.10, 0.08, 0.12, 0.12],
        "stress": [0.35, 0.07, 0.10, 0.22, 1.00, 0.18, 0.18, 0.18, 0.18, 0.18, 0.12, 0.20, 0.20]}
_CORR = {"calm": {("eq", "rates"): 0.0, ("eq", "credit"): 0.5, ("eq", "crypto"): 0.3},
         "stress": {("eq", "rates"): -0.4, ("eq", "credit"): 0.7, ("eq", "crypto"): 0.5}}

SCENARIOS = {
    "base": dict(p_stay_calm=0.995, p_stay_stress=0.96, halt_p=0.002),
    "stress": dict(p_stay_calm=0.985, p_stay_stress=0.98, halt_p=0.005),
    # phase 2 scenarios (closes for base/stress are unchanged: every phase-2 component uses a separate RNG stream)
    "ca": dict(p_stay_calm=0.995, p_stay_stress=0.96, halt_p=0.002, corp_actions=True),
    "bear": dict(p_stay_calm=0.985, p_stay_stress=0.995, halt_p=0.005, start_stress=True, adv_dynamic=True),
    "gap": dict(p_stay_calm=0.995, p_stay_stress=0.96, halt_p=0.002, gap_noise=0.01, jump_p=0.003),
    "illiquid": dict(p_stay_calm=0.985, p_stay_stress=0.98, halt_p=0.005, adv_dynamic=True, adv_mult=0.1),
    "compound": dict(p_stay_calm=0.985, p_stay_stress=0.99, halt_p=0.01, start_stress=True, gap_noise=0.01,
                     jump_p=0.003, adv_dynamic=True, adv_mult=0.2, corp_actions=True),
}
# corporate-action schedule (data generation): annual cash yield, payments per year
_DIV = {"stock": (0.02, 4), "etf_equity": (0.015, 4), "etf_bond": (0.03, 12), "etf_alternative": (0.02, 4),
        "interval_fund": (0.05, 4)}
_SPLITS = {"TECH_A": (1 / 3, 2), "TECH_C": (2 / 3, 3), "HLTH_A": (0.55, 2)}   # (fraction of horizon, ratio)


@dataclass
class Market:
    prices: np.ndarray        # (WARMUP+T, N) close prices
    returns: np.ndarray       # (WARMUP+T, N) simple returns (row 0 = 0)
    halted: np.ndarray        # (WARMUP+T, N) bool
    firm_restricted: np.ndarray  # (WARMUP+T, N) bool
    regime: np.ndarray        # (WARMUP+T,) 0 calm / 1 stress
    T: int
    opens: np.ndarray = None  # (WARMUP+T, N) open prices (phase 2; closes untouched)
    adv: np.ndarray = None    # (WARMUP+T, N) trailing 20d average dollar volume known before the day starts; None = static
    div: np.ndarray = None    # (WARMUP+T, N) cash dividend per share, ex-date = that day (raw-price scenarios only)
    split: np.ndarray = None  # (WARMUP+T, N) split ratio effective before that day's open (1 = none)
    scenario: str = "base"

    def row(self, t):
        """Array row for simulation day t (0-based)."""
        return WARMUP + t


def _factor_cov(regime):
    k = len(FACTORS)
    c = np.eye(k)
    for (a, b), r in _CORR[regime].items():
        i, j = FACTORS.index(a), FACTORS.index(b)
        c[i, j] = c[j, i] = r
    v = np.array(_VOL[regime]) / np.sqrt(252)
    return c * np.outer(v, v)


def simulate(seed: int, T: int = 504, scenario: str = "base") -> Market:
    """Closes for 'base'/'stress' are bit-identical to phase 1 (phase-2 components draw from seed+40000)."""
    sc = SCENARIOS[scenario]
    rng = np.random.default_rng(seed)
    L = WARMUP + T
    B = np.array([[ins.loadings.get(f, 0.0) for f in FACTORS] for ins in UNIVERSE])   # N x K
    idio = np.array([ins.idio for ins in UNIVERSE]) / np.sqrt(252)
    alpha = np.array([ins.alpha for ins in UNIVERSE]) / 252
    chol = {r: np.linalg.cholesky(_factor_cov(r)) for r in ("calm", "stress")}
    mu = {r: np.array(_MU[r]) / 252 for r in ("calm", "stress")}

    regime = np.zeros(L, dtype=int)
    if sc.get("start_stress"):
        regime[0] = 1
    for t in range(1, L):
        stay = sc["p_stay_calm"] if regime[t - 1] == 0 else sc["p_stay_stress"]
        regime[t] = regime[t - 1] if rng.random() < stay else 1 - regime[t - 1]

    df = 5.0
    tscale = np.sqrt((df - 2) / df)  # unit-variance Student-t
    R = np.zeros((L, N))
    for t in range(1, L):
        r = "calm" if regime[t] == 0 else "stress"
        f = mu[r] + chol[r] @ (rng.standard_t(df, len(FACTORS)) * tscale)
        e = idio * rng.standard_t(df, N) * tscale
        R[t] = RF / 252 + alpha + B @ f + e
    rng2 = np.random.default_rng(seed + 40_000)               # phase-2 stream: opens, jumps, volume
    jump = np.zeros((L, N), dtype=bool)
    if sc.get("jump_p"):
        jump = rng2.random((L, N)) < sc["jump_p"]
        jump[:WARMUP] = False
        R = R + np.where(jump, rng2.choice([-1, 1], (L, N)) * rng2.uniform(0.08, 0.25, (L, N)), 0.0)
    lev, us = IDX["LEV3X"], IDX["US_EQ"]
    R[:, lev] = 3 * R[:, us] - 2 * RF / 252 - 0.0095 / 252   # daily-reset 3x minus financing & fee
    R = np.maximum(R, -0.95)

    halted = np.zeros((L, N), dtype=bool)
    stocks = [k for k, ins in enumerate(UNIVERSE) if ins.kind == "stock"]
    for t in range(WARMUP, L):
        for k in stocks:
            if rng.random() < sc["halt_p"]:
                halted[t:t + int(rng.integers(1, 4)), k] = True

    # fraud event: CRSH_A halted for 2 days, reopens -60%
    crash = WARMUP + int(rng.integers(T * 3 // 10, T * 8 // 10))
    c = IDX["CRSH_A"]
    halted[crash:crash + 2, c] = True
    R[crash + 2, c] = -0.60

    # halted securities print stale prices; accumulated move is applied on reopen
    reopen = np.zeros((L, N), dtype=bool)
    for k in range(N):
        carry = 1.0
        for t in range(L):
            if halted[t, k]:
                carry *= 1 + R[t, k]
                R[t, k] = 0.0
            elif carry != 1.0:
                R[t, k] = max(carry * (1 + R[t, k]) - 1, -0.95)
                carry = 1.0
                reopen[t, k] = True

    firm = np.zeros((L, N), dtype=bool)
    firm[WARMUP + 180:WARMUP + 300, IDX["FIN_B"]] = True    # firm advising on a deal (MNPI)
    firm[WARMUP + 400:WARMUP + 430, IDX["TECH_A"]] = True

    tr = 100.0 * np.cumprod(1 + R, axis=0)                  # total-return index (= phase-1 "prices")
    # opens: a random share theta of the close-to-close move happens overnight, plus overnight noise that reverses
    # intraday; jumps and halt re-openings happen entirely overnight
    theta = np.where(jump | reopen, 1.0, rng2.uniform(0.2, 0.5, (L, N)))
    eta = rng2.normal(0, sc.get("gap_noise", 0.002), (L, N))
    gross_open = (1 + theta * R) * np.clip(1 + eta, 0.5, 1.5)
    gross_open[1:] = np.where(halted[1:], 1.0, gross_open[1:])
    volume = None
    if sc.get("adv_dynamic"):
        base = np.array([i.adv for i in UNIVERSE]) * sc.get("adv_mult", 1.0)
        vol = base * np.exp(rng2.normal(-0.045, 0.3, (L, N))) * np.where(regime[:, None] == 1, 0.6, 1.0)
        volume = np.full((L, N), np.nan)
        cs = np.cumsum(vol, axis=0)
        volume[20:] = (cs[19:-1] - np.vstack([np.zeros(N), cs[:-21]])) / 20     # mean of the 20 previous days
        volume[:20] = base
    if not sc.get("corp_actions"):
        opens = np.vstack([tr[:1], tr[:-1] * gross_open[1:]])
        return Market(tr, R, halted, firm, regime, T, opens, volume, None, None, scenario)
    # raw (unadjusted) prices with cash dividends and forward splits; wealth identical to the total-return path:
    #   k_t * P_t + d_t = P_{t-1} * (1 + R_t)  per pre-split share
    div, split = np.zeros((L, N)), np.ones((L, N))
    for k, ins in enumerate(UNIVERSE):
        key = ins.kind if ins.kind in ("stock", "interval_fund") else f"etf_{ins.asset_class}" if ins.kind == "etf" else None
        if key is None:
            continue
        y, n = _DIV[key]
        for t in range(WARMUP + (k * 7) % (252 // n), L, 252 // n):
            div[t, k] = y / n                     # yield fraction; converted to $/share below
        if ins.ticker in _SPLITS:
            f, ratio = _SPLITS[ins.ticker]
            split[WARMUP + int(T * f), k] = ratio
    P, O = np.zeros((L, N)), np.zeros((L, N))
    P[0] = O[0] = tr[0]
    for t in range(1, L):
        gross = P[t - 1] * (1 + R[t])
        div[t] = div[t] * gross                   # $ per pre-split share
        P[t] = (gross - div[t]) / split[t]
        O[t] = (P[t - 1] * gross_open[t] - div[t]) / split[t]
    return Market(P, R, halted, firm, regime, T, O, volume, div, split, scenario)
