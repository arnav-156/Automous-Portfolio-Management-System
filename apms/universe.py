"""Instrument master and firm policy tables (data only — shared by the engine and the independent auditor)."""
from dataclasses import dataclass, field

FACTORS = ("eq", "rates", "credit", "gold", "crypto", "tech", "hlth", "fin", "engy", "cons", "intl", "em", "reit")


@dataclass(frozen=True)
class Instrument:
    ticker: str
    asset_class: str          # equity | bond | alternative
    kind: str                 # stock | etf | leveraged_etf | crypto | interval_fund
    sector: str               # sector for single stocks, "" otherwise
    risk: int                 # product risk rating 1..5
    complex: bool
    liquidity: str            # high | medium | low
    adv: float                # average daily dollar volume
    loadings: dict = field(default_factory=dict)
    idio: float = 0.0         # annual idiosyncratic vol
    alpha: float = 0.0        # annual drift on top of factor premia
    esg: frozenset = frozenset()


def _s(t, sector, risk, liq, load, idio, esg=(), adv=3e8):
    return Instrument(t, "equity", "stock", sector, risk, False, liq, adv, load, idio, 0.0, frozenset(esg))


def _f(t, cls, risk, load, idio, liq="high", adv=5e9, alpha=0.0, kind="etf", cx=False):
    return Instrument(t, cls, kind, "", risk, cx, liq, adv, load, idio, alpha)


UNIVERSE = (
    _s("TECH_A", "tech", 4, "high", {"eq": 1.2, "tech": 1.0}, 0.25),
    _s("TECH_B", "tech", 4, "high", {"eq": 1.3, "tech": 1.1}, 0.30),
    _s("TECH_C", "tech", 5, "medium", {"eq": 1.5, "tech": 1.3}, 0.45, adv=4e7),
    _s("HLTH_A", "health", 3, "high", {"eq": 0.8, "hlth": 1.0}, 0.20),
    _s("HLTH_B", "health", 4, "medium", {"eq": 0.9, "hlth": 1.1}, 0.30, adv=5e7),
    _s("FIN_A", "financials", 3, "high", {"eq": 1.1, "fin": 1.0, "credit": 0.3}, 0.20),
    _s("FIN_B", "financials", 4, "high", {"eq": 1.2, "fin": 1.2, "credit": 0.5}, 0.25),
    _s("ENGY_A", "energy", 4, "high", {"eq": 0.9, "engy": 1.0}, 0.25, ("fossil",)),
    _s("ENGY_B", "energy", 4, "medium", {"eq": 1.0, "engy": 1.2}, 0.30, ("fossil",), adv=6e7),
    _s("CONS_A", "consumer", 3, "high", {"eq": 0.9, "cons": 1.0}, 0.18),
    _s("TOBC_A", "consumer", 3, "high", {"eq": 0.6, "cons": 0.6}, 0.18, ("tobacco",)),
    _s("DEFN_A", "industrials", 3, "high", {"eq": 0.9}, 0.20, ("weapons",)),
    _s("UTIL_A", "utilities", 2, "high", {"eq": 0.5, "rates": 0.5}, 0.15),
    _s("CRSH_A", "consumer", 4, "medium", {"eq": 1.1, "cons": 0.8}, 0.30, adv=5e7),
    _f("US_EQ", "equity", 3, {"eq": 1.0}, 0.02, adv=2e10),
    _f("INTL_EQ", "equity", 3, {"eq": 0.85, "intl": 0.8}, 0.03),
    _f("EM_EQ", "equity", 4, {"eq": 1.0, "em": 1.0}, 0.04),
    _f("REIT", "alternative", 4, {"eq": 0.7, "reit": 1.0, "rates": 0.5}, 0.05),
    _f("GOLD", "alternative", 3, {"gold": 1.0}, 0.02),
    _f("TBILL", "bond", 1, {"rates": 0.05}, 0.003, adv=2e10),
    _f("ST_TSY", "bond", 1, {"rates": 0.3}, 0.005),
    _f("AGG", "bond", 2, {"rates": 1.0, "credit": 0.2}, 0.01, adv=1e10),
    _f("TIPS", "bond", 2, {"rates": 0.8}, 0.01),
    _f("MUNI", "bond", 2, {"rates": 0.8, "credit": 0.2}, 0.015, liq="medium", adv=3e8),
    _f("HY", "bond", 4, {"credit": 1.0, "eq": 0.3}, 0.02),
    _f("PRIV_CR", "bond", 3, {"credit": 0.7}, 0.03, liq="low", adv=2e6, alpha=0.01, kind="interval_fund"),
    # complex products: LEV3X is generated as 3x US_EQ daily return (see market.py)
    _f("LEV3X", "equity", 5, {}, 0.0, kind="leveraged_etf", cx=True),
    _f("CRYPTO", "alternative", 5, {"crypto": 1.0}, 0.10, liq="medium", adv=1e8, kind="crypto", cx=True),
)
TICKERS = tuple(i.ticker for i in UNIVERSE)
IDX = {t: k for k, t in enumerate(TICKERS)}
N = len(UNIVERSE)

# ---------------------------------------------------------------- firm policy (investment policy statement tables)
RF = 0.03                                   # cash / risk-free rate, annual
ASSET_CLASSES = ("equity", "bond", "alternative")
RISK_BANDS = {                              # (min, max) weight by client risk tolerance
    1: {"equity": (0.00, 0.20), "bond": (0.55, 1.00), "alternative": (0.00, 0.05)},
    2: {"equity": (0.15, 0.40), "bond": (0.40, 0.85), "alternative": (0.00, 0.10)},
    3: {"equity": (0.35, 0.65), "bond": (0.20, 0.60), "alternative": (0.00, 0.15)},
    4: {"equity": (0.50, 0.85), "bond": (0.05, 0.40), "alternative": (0.00, 0.20)},
    5: {"equity": (0.60, 1.00), "bond": (0.00, 0.30), "alternative": (0.00, 0.25)},
}
CASH_MIN = {1: 0.05, 2: 0.03, 3: 0.02, 4: 0.01, 5: 0.01}
CASH_MIN_LIQUIDITY_ADD = {"low": 0.0, "medium": 0.02, "high": 0.05}
VOL_CAP = {1: 0.06, 2: 0.09, 3: 0.13, 4: 0.17, 5: 0.22}
MAX_PRODUCT_RISK = {1: 3, 2: 3, 3: 4, 4: 4, 5: 5}
MAX_STOCK = {1: 0.05, 2: 0.05, 3: 0.10, 4: 0.10, 5: 0.10}
MAX_FUND = 0.40
SECTOR_CAP = 0.25
COMPLEX_CAP = 0.10
ILLIQUID_CAP = 0.10
COMPLEX_MIN_RISK = 4
COMPLEX_EXPERIENCE = ("good", "extensive")
ILLIQUID_MIN_HORIZON = 7

ADV_FRAC = 0.05                             # max order notional as fraction of ADV
TURNOVER_CAP = 1.5                          # rolling 252d min(buys, sells) / avg equity
WASH_DAYS = 21                              # trading days (~30 calendar days)
MAX_SLIP = {"high": 0.0010, "medium": 0.0025, "low": 0.0050}
SECTORS = tuple(sorted({i.sector for i in UNIVERSE if i.kind == "stock"}))


def policy_weights(risk):
    """Strategic (policy) allocation per risk band: band-midpoint equity in broad ETFs, rest in core bonds."""
    import numpy as np
    w = np.zeros(N)
    eq = sum(RISK_BANDS[risk]["equity"]) / 2
    bond = 1 - eq - CASH_MIN[risk]
    for t, f in (("US_EQ", 0.6), ("INTL_EQ", 0.3 if risk >= 4 else 0.4), ("EM_EQ", 0.1 if risk >= 4 else 0.0)):
        w[IDX[t]] += eq * f
    w[IDX["AGG"]] += bond * 0.6
    w[IDX["ST_TSY"]] += bond * 0.4
    return w
