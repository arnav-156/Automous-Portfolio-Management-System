"""KYCAgent: client profiles, cash flows, life events, and compilation of a profile into a Mandate (the IPS)."""
from dataclasses import dataclass, field, replace

import numpy as np

from . import universe as U

EVENT_TYPES = ("retire", "windfall", "risk_up", "new_esg", "employment", "large_withdrawal")


@dataclass(frozen=True)
class Profile:
    cid: int
    age: int
    risk: int                     # risk tolerance 1..5
    horizon: int                  # years
    liquidity_need: str           # low | medium | high
    experience: str               # none | limited | good | extensive
    taxable: bool
    esg_exclusions: frozenset = frozenset()
    personal_restricted: frozenset = frozenset()   # tickers (client is an insider / employee)


@dataclass
class Client:
    profile: Profile
    initial: float
    monthly_contribution: float           # paid every 21 trading days (negative = withdrawal)
    events: list = field(default_factory=list)   # [(day, type)]


@dataclass(frozen=True)
class Mandate:
    allowed: np.ndarray            # bool[N] product suitability (may be bought/held)
    max_w: np.ndarray              # float[N]; 0 where not allowed
    group_names: tuple
    group_masks: np.ndarray        # bool[G, N]
    group_lo: np.ndarray
    group_hi: np.ndarray
    cash_min: float
    vol_cap: float
    taxable: bool
    personal_restricted: np.ndarray  # bool[N] untradeable (positions frozen)
    risk: int


def product_allowed(p: Profile, ins: U.Instrument) -> bool:
    if ins.risk > U.MAX_PRODUCT_RISK[p.risk]:
        return False
    if ins.complex and (p.risk < U.COMPLEX_MIN_RISK or p.experience not in U.COMPLEX_EXPERIENCE):
        return False
    if ins.liquidity == "low" and (p.liquidity_need != "low" or p.horizon < U.ILLIQUID_MIN_HORIZON):
        return False
    return not (ins.esg & p.esg_exclusions)


def compile_mandate(p: Profile) -> Mandate:
    allowed = np.array([product_allowed(p, i) for i in U.UNIVERSE])
    cap = np.array([U.MAX_STOCK[p.risk] if i.kind == "stock" else U.MAX_FUND for i in U.UNIVERSE])
    names, masks, lo, hi = [], [], [], []
    for ac in U.ASSET_CLASSES:
        names.append(ac)
        masks.append([i.asset_class == ac for i in U.UNIVERSE])
        lo.append(U.RISK_BANDS[p.risk][ac][0])
        hi.append(U.RISK_BANDS[p.risk][ac][1])
    for s in U.SECTORS:
        names.append(f"sector:{s}")
        masks.append([i.kind == "stock" and i.sector == s for i in U.UNIVERSE])
        lo.append(0.0)
        hi.append(U.SECTOR_CAP)
    names += ["complex", "illiquid"]
    masks += [[i.complex for i in U.UNIVERSE], [i.liquidity == "low" for i in U.UNIVERSE]]
    lo += [0.0, 0.0]
    hi += [U.COMPLEX_CAP, U.ILLIQUID_CAP]
    return Mandate(
        allowed=allowed, max_w=np.where(allowed, cap, 0.0), group_names=tuple(names),
        group_masks=np.array(masks, dtype=bool), group_lo=np.array(lo), group_hi=np.array(hi),
        cash_min=U.CASH_MIN[p.risk] + U.CASH_MIN_LIQUIDITY_ADD[p.liquidity_need],
        vol_cap=U.VOL_CAP[p.risk], taxable=p.taxable,
        personal_restricted=np.array([i.ticker in p.personal_restricted for i in U.UNIVERSE]), risk=p.risk)


def apply_event(p: Profile, etype: str, rng_pick: int) -> Profile:
    """Profile change caused by a life event (cash-flow effects are handled by the orchestrator)."""
    if etype == "retire":
        return replace(p, risk=max(1, p.risk - 2), liquidity_need="high", horizon=min(p.horizon, 5))
    if etype == "risk_up":
        return replace(p, risk=min(5, p.risk + 1), experience="extensive", horizon=max(p.horizon, 10))
    if etype == "new_esg":
        return replace(p, esg_exclusions=p.esg_exclusions | {("fossil", "weapons", "tobacco")[rng_pick % 3]})
    if etype == "employment":
        stocks = [i.ticker for i in U.UNIVERSE if i.kind == "stock"]
        return replace(p, personal_restricted=p.personal_restricted | {stocks[rng_pick % len(stocks)]})
    return p


def make_clients(seed: int, n: int = 50) -> list:
    rng = np.random.default_rng(seed + 10_000)
    out = []
    for c in range(n):
        age = int(rng.integers(25, 81))
        base = 5 if age < 35 else 4 if age < 50 else 3 if age < 62 else 2
        risk = int(np.clip(base + rng.integers(-1, 2), 1, 5))
        horizon = int(max(2, min(30, 67 - age + rng.integers(-3, 8))))
        p = Profile(
            cid=c, age=age, risk=risk, horizon=horizon,
            liquidity_need=str(rng.choice(["low", "medium", "high"], p=[0.5, 0.35, 0.15])),
            experience=str(rng.choice(["none", "limited", "good", "extensive"], p=[0.15, 0.35, 0.3, 0.2])),
            taxable=bool(rng.random() < 0.6),
            esg_exclusions=frozenset(x for x in ("fossil", "weapons", "tobacco") if rng.random() < 0.15),
            personal_restricted=frozenset({"TECH_B"}) if rng.random() < 0.1 else frozenset())
        initial = float(np.round(np.exp(rng.normal(np.log(5e5), 0.9)), -3).clip(5e4, 5e6))
        flow = initial * (0.01 if age < 60 else -0.004)
        events = []
        if c % 2 == 0:  # half the book gets a life event; types assigned round-robin for coverage
            events.append((int(rng.integers(60, 450)), EVENT_TYPES[(c // 2) % len(EVENT_TYPES)]))
        out.append(Client(p, initial, flow, events))
    return out
