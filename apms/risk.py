"""RiskModelAgent (official covariance) and ResearchAgent (expected returns). Uses only data up to the decision row."""
import numpy as np

from . import universe as U

WINDOW = 252


def ledoit_wolf(X: np.ndarray) -> np.ndarray:
    """Ledoit-Wolf (2004) shrinkage toward scaled identity, textbook form (per-observation sum)."""
    n, p = X.shape
    X = X - X.mean(axis=0)
    S = X.T @ X / n
    m = np.trace(S) / p
    d2 = np.sum((S - m * np.eye(p)) ** 2)
    rn = np.einsum("ij,ij->i", X, X)                       # ||x_k||^2
    b2 = (np.sum(rn ** 2) - 2 * np.einsum("ij,jk,ik->", X, S, X) + n * np.sum(S ** 2)) / n ** 2
    b2 = min(b2, d2)
    s = 0.0 if d2 == 0 else b2 / d2
    return (1 - s) * S + s * m * np.eye(p)


def official_cov(returns: np.ndarray, row: int) -> np.ndarray:
    """Annualised covariance from the WINDOW returns ending at `row` (inclusive)."""
    return ledoit_wolf(returns[row - WINDOW + 1:row + 1]) * 252


# Reference ("market") portfolio for the Black-Litterman equilibrium prior
_REF = {"US_EQ": 0.30, "INTL_EQ": 0.15, "EM_EQ": 0.05, "TECH_A": 0.01, "TECH_B": 0.01, "HLTH_A": 0.01,
        "FIN_A": 0.01, "CONS_A": 0.01, "AGG": 0.20, "ST_TSY": 0.05, "TIPS": 0.05, "HY": 0.05,
        "TBILL": 0.04, "GOLD": 0.03, "REIT": 0.03}
W_REF = np.array([_REF.get(t, 0.0) for t in U.TICKERS])
W_REF = W_REF / W_REF.sum()


def expected_returns(returns: np.ndarray, row: int, cov: np.ndarray, signal: str) -> np.ndarray:
    """Annual expected total returns. signal: zero | prior | prior_mom."""
    if signal == "zero":
        return np.full(U.N, U.RF)
    pi = 2.5 * cov @ W_REF                                   # reverse-optimised equilibrium excess return
    mu = U.RF + pi
    if signal == "prior_mom":
        r = np.prod(1 + returns[row - 251:row - 20], axis=0) - 1     # 12-1 month momentum
        vol = np.sqrt(np.diag(cov))
        z = (r / np.maximum(vol, 1e-6))
        z = (z - z.mean()) / (z.std() + 1e-12)
        mu = mu + 0.01 * np.clip(z, -2, 2)                    # small tilt: heavily shrunk view (<= +-2%/yr)
    return mu
