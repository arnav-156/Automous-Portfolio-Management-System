"""Reference policy specification for the AuditAgent (phase 2, WS6).

Written from planning/PROBLEM_SPECIFICATION.md, NOT copied from universe.py, and in a different representation
(text tables in percent / basis points, product attributes derived from product type where the spec defines them).
The engine (universe.py / clients.py / compliance.py) never imports this module; the auditor imports nothing else
for policy. A differential test (tests/test_phase2.py) compares the two; any single-entry edit to either copy
produces a mismatch. Limitation: same author for both copies (Knight & Leveson 1986) - catches transcription and
edit errors, not a shared misreading of the spec.
"""

# ---------------------------------------------------------------- product master (security master, re-keyed)
# type: stock | etf | lev_etf | crypto | interval_fund ; liq: H/M/L ; adv in $mm ; tags: ESG flags ('-' = none)
_PRODUCTS = """
ticker   class  type           sector       rating liq adv_mm   tags
TECH_A   EQ     stock          tech         4      H   300      -
TECH_B   EQ     stock          tech         4      H   300      -
TECH_C   EQ     stock          tech         5      M   40       -
HLTH_A   EQ     stock          health       3      H   300      -
HLTH_B   EQ     stock          health       4      M   50       -
FIN_A    EQ     stock          financials   3      H   300      -
FIN_B    EQ     stock          financials   4      H   300      -
ENGY_A   EQ     stock          energy       4      H   300      fossil
ENGY_B   EQ     stock          energy       4      M   60       fossil
CONS_A   EQ     stock          consumer     3      H   300      -
TOBC_A   EQ     stock          consumer     3      H   300      tobacco
DEFN_A   EQ     stock          industrials  3      H   300      weapons
UTIL_A   EQ     stock          utilities    2      H   300      -
CRSH_A   EQ     stock          consumer     4      M   50       -
US_EQ    EQ     etf            -            3      H   20000    -
INTL_EQ  EQ     etf            -            3      H   5000     -
EM_EQ    EQ     etf            -            4      H   5000     -
REIT     ALT    etf            -            4      H   5000     -
GOLD     ALT    etf            -            3      H   5000     -
TBILL    BD     etf            -            1      H   20000    -
ST_TSY   BD     etf            -            1      H   5000     -
AGG      BD     etf            -            2      H   10000    -
TIPS     BD     etf            -            2      H   5000     -
MUNI     BD     etf            -            2      M   300      -
HY       BD     etf            -            4      H   5000     -
PRIV_CR  BD     interval_fund  -            3      L   2        -
LEV3X    EQ     lev_etf        -            5      H   5000     -
CRYPTO   ALT    crypto         -            5      M   100      -
"""
_CLASS = {"EQ": "equity", "BD": "bond", "ALT": "alternative"}
_LIQ = {"H": "high", "M": "medium", "L": "low"}
COMPLEX_TYPES = {"lev_etf", "crypto"}            # spec: leveraged/inverse ETFs and crypto are complex products


def _parse_products():
    rows = [r.split() for r in _PRODUCTS.strip().splitlines()[1:]]
    out = {}
    for t, c, typ, sec, rating, liq, adv, tags in rows:
        out[t] = dict(ticker=t, asset_class=_CLASS[c], type=typ, sector="" if sec == "-" else sec,
                      rating=int(rating), liquidity=_LIQ[liq], adv=float(adv) * 1e6,
                      complex=typ in COMPLEX_TYPES, illiquid=_LIQ[liq] == "low" or typ == "interval_fund",
                      tags=frozenset() if tags == "-" else frozenset(tags.split(",")))
    return out


PRODUCTS = _parse_products()

# ---------------------------------------------------------------- client policy by risk tolerance (percent)
_RISK = """
risk eq_lo eq_hi bd_lo bd_hi alt_lo alt_hi cash_min vol_cap max_rating stock_cap
1    0     20    55    100   0      5      5        6       3          5
2    15    40    40    85    0      10     3        9       3          5
3    35    65    20    60    0      15     2        13      4          10
4    50    85    5     40    0      20     1        17      4          10
5    60    100   0     30    0      25     1        22      5          10
"""


def _parse_risk():
    hdr, *rows = [r.split() for r in _RISK.strip().splitlines()]
    out = {}
    for r in rows:
        d = dict(zip(hdr, map(int, r)))
        out[d["risk"]] = dict(
            bands={"equity": (d["eq_lo"] / 100, d["eq_hi"] / 100), "bond": (d["bd_lo"] / 100, d["bd_hi"] / 100),
                   "alternative": (d["alt_lo"] / 100, d["alt_hi"] / 100)},
            cash_min=d["cash_min"] / 100, vol_cap=d["vol_cap"] / 100, max_rating=d["max_rating"],
            stock_cap=d["stock_cap"] / 100)
    return out


RISK = _parse_risk()
CASH_ADDON = {"low": 0.00, "medium": 0.02, "high": 0.05}        # by client liquidity need
FUND_CAP = 0.40                                                   # any non-stock position
SECTOR_CAP = 0.25                                                 # single-stock sector exposure
COMPLEX_CAP = 0.10
ILLIQUID_CAP = 0.10
COMPLEX_RULE = dict(min_risk=4, experience=("good", "extensive"))
ILLIQUID_RULE = dict(liquidity_need="low", min_horizon=7)

# ---------------------------------------------------------------- trading rules
ADV_PCT = 5.0                       # max order notional, % of ADV
TURNOVER_PCT = 150.0                # rolling 252d min(buys, sells) / average equity
WASH_TRADING_DAYS = 21              # ~30 calendar days
COST_CAP_BPS = {"high": 10, "medium": 25, "low": 50}    # max fill cost vs mark, by liquidity class
