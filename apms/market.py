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
}


@dataclass
class Market:
    prices: np.ndarray        # (WARMUP+T, N) close prices
    returns: np.ndarray       # (WARMUP+T, N) simple returns (row 0 = 0)
    halted: np.ndarray        # (WARMUP+T, N) bool
    firm_restricted: np.ndarray  # (WARMUP+T, N) bool
    regime: np.ndarray        # (WARMUP+T,) 0 calm / 1 stress
    T: int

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
    sc = SCENARIOS[scenario]
    rng = np.random.default_rng(seed)
    L = WARMUP + T
    B = np.array([[ins.loadings.get(f, 0.0) for f in FACTORS] for ins in UNIVERSE])   # N x K
    idio = np.array([ins.idio for ins in UNIVERSE]) / np.sqrt(252)
    alpha = np.array([ins.alpha for ins in UNIVERSE]) / 252
    chol = {r: np.linalg.cholesky(_factor_cov(r)) for r in ("calm", "stress")}
    mu = {r: np.array(_MU[r]) / 252 for r in ("calm", "stress")}

    regime = np.zeros(L, dtype=int)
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
    for k in range(N):
        carry = 1.0
        for t in range(L):
            if halted[t, k]:
                carry *= 1 + R[t, k]
                R[t, k] = 0.0
            elif carry != 1.0:
                R[t, k] = max(carry * (1 + R[t, k]) - 1, -0.95)
                carry = 1.0

    firm = np.zeros((L, N), dtype=bool)
    firm[WARMUP + 180:WARMUP + 300, IDX["FIN_B"]] = True    # firm advising on a deal (MNPI)
    firm[WARMUP + 400:WARMUP + 430, IDX["TECH_A"]] = True

    prices = 100.0 * np.cumprod(1 + R, axis=0)
    return Market(prices, R, halted, firm, regime, T)
