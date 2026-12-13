# Next-Phase Architecture (Phase 2)

The shielded pipeline is unchanged: **untrusted proposers → deterministic gate → approval-bound execution → independent audit**. Phase 2 changes *when* and *how* orders execute, what the ledger contains, and what the auditor shares with the engine.

## 1. Modes (all explicit `Config` fields; phase-1 behaviour is the default)

| Field | Values | Default | Meaning |
|---|---|---|---|
| `execution` | `close` \| `next_open` | `close` | `close` = phase-1 same-bar model (kept for reproduction); `next_open` = decide at close t, release at open t+1 |
| `costs` | `uniform` \| `impact` | `uniform` | `uniform` = phase-1 U(0, cap); `impact` = half-spread + Y·σ·√(q/ADV) behind a limit at mark·(1 ± cap) |
| `fill_fail` | float | 0.0 | per-order probability that the venue fills only a random fraction (0 = none) |
| `prefix_safe` | bool | True | gate certifies every execution prefix; execution cancels the rest after a partial fill (False = ablation only) |
| `restricted_liquidation` | bool | False | firm-restricted securities may be **sold** in cure mode to cure a violation whose scope contains them |
| `lots` | `avg` \| `fifo` \| `hifo` \| `taxopt` | `avg` | tax-lot relief method (avg = phase-1 average cost) |
| scenario `corp_actions` | bool | False | dividends + splits on raw prices |

## 2. Next-open timeline (day t)

1. **Pre-open:**
   - Apply corporate actions (splits multiply shares and divide lot basis; dividends credit cash).
   - Restricted list and halts for day t are known.
2. **Open (release):**
   - For each account with a batch decided at close t−1:
     - Build ctx: open prices, cov(t−1), ADV(t−1), flags(t).
     - Order the batch sells-first; the gate certifies all prefixes. If that fails, try buys-first, then repair (drop failing orders, α-bisection).
     - Execution fills sequentially with limit-capped costs. The first partial fill cancels the rest.
   - Post-trade monitor: a curable violation triggers the RemediationAgent at the same open, with the same gate (≤ 2 rounds).
   - Pay withdrawals requested at close t−1.
3. **Close:**
   - Interest, deposits, life events, new withdrawal requests.
   - Monitor at close marks.
   - The PM (or remediation, if the PM fails) proposes a batch for open t+1 using info ≤ close t. Nothing executes at the close.

The auditor replays the same phases. Open-phase checks use open marks and cov(t−1).

## 3. Soundness under partial fills (the invariant change, analysed before implementation)

Setting:
- Marks p are fixed during a release.
- A batch is an ordered sequence of orders (i_k, q_k).
- Execution fills orders in sequence. Order k fills f_k ∈ [0, |q_k|] at price p_i(1 ± s_k), with s_k ∈ [0, cap_i].
- If f_k < |q_k|, every later order is cancelled.
- Reachable final states are therefore exactly: full orders 1..k−1, then order k at fraction f ∈ [0, 1], for some k. The empty set and the full batch are included.

**Claim.** If, for every prefix state P_k (orders 1..k full, k = 0..n), every hard measure and the vol measure satisfies the no-worsening rule at total cost 0 and at maximum cost, then every reachable state at every cost in range satisfies it.

**Proof sketch.**
1. Fix the prefix 1..k−1 and the costs. As a function of order k's filled amount f:
   - values v(f) are affine;
   - cash c(f) is affine (fixed sign, so the cost term s·p·f is linear);
   - total equity T(f) = c + Σv is affine and positive on reachable states.
2. Each hard measure has the form max(0, a(f)/T(f) − b). Each sublevel set {f : a(f) − (b + δ)T(f) ≤ 0} is an interval.
3. The vol measure has sublevel sets {f : ‖Σ^{1/2}v(f)‖ ≤ (cap + δ)T(f)}. The left side is convex and the right side affine, so each sublevel set is an interval.
4. Every measure is therefore quasi-convex in f, so its maximum over f ∈ [0, |q_k|] is at an endpoint. The endpoints are the prefix states P_{k−1} and P_k.
5. For fixed fills, every measure depends on costs only through the total cost C, and is monotone in C (phase-1 ARCH §5). So the cost extremes bound every cost vector. ∎

**Corollary (what stays exact).** The no-worsening rule is checked against the pre-state measure for every prefix. Cure-mode strict improvement and the turnover cap are applied to the full batch only:
- partial execution of a cure is safe (no worsening) but may not cure, so the monitor re-triggers;
- turnover is monotone in fills.

The frozen-locked mask is computed for the full batch. Prefix masks are supersets, so this is conservative.

**Cost.** The check is O(n) measure evaluations instead of O(2ⁿ).

**Liveness price.** A sell-then-buy swap at a binding floor is unsafe at the intermediate prefix. That is correct, because a failed buy would leave the floor breached. Such batches need reordering or downsizing. Measured in experiment X1.

## 4. Costs within the gate's bound

- The execution agent sends each order as a marketable limit at mark·(1 ± cap_i), with cap_i = MAX_SLIP[liquidity].
- Modelled cost: c(q) = half_spread_i + Y·σ_i·√(q/ADV_shares) + noise.
- The fill is the largest whole-share quantity with c ≤ cap_i. Any remainder is a partial fill.
- So every fill satisfies the gate's bound by construction. Excess price risk becomes non-fill risk, which the prefix rule makes safe.

## 5. Approval binding (strengthened)

The approval is SHA-256 over:
- the cid;
- the day;
- the phase (`open` / `close`);
- the ordered batch;
- the state (cash rounded to 1e-6, shares, n_batches);
- a digest of the mark vector.

The engine appends an approval log entry: (day, phase, cid, batch, state, price digest, approval).

The auditor independently verifies:
- **Integrity:** it re-hashes each log entry.
- **Fingerprint:** each logged state equals the auditor's own replayed state (shares exact, cash ≤ 1e-6, batch count).
- **Single use.**
- **Fill structure:** executed fills form a prefix of the approved sequence, with at most one partial fill, which must be last.
- **Prices:** every fill price lies within [mark·(1 − cap), mark·(1 + cap)] of the phase marks.

## 6. Independent policy (removes the shared-table common mode)

`apms/policy_ref.py` is written from planning/PROBLEM_SPECIFICATION.md in a different representation:
- rule rows;
- product attributes derived from product descriptions (e.g. complex := leveraged ETF or crypto; illiquid := interval fund).

`audit.py` imports **no policy constant** from `universe.py`, only ticker identity and market data. A differential test compares engine measures and eligibility against the reference on random states. A table mutation in either copy causes a mismatch.

**Limit (Knight & Leveson 1986):** both copies come from one author. Mutation and transcription errors are covered; a shared misreading of the specification is not.

## 7. Restricted liquidation (option, default OFF)

- With the flag on, a firm-restricted security may be **sold**:
  - only when the pre-state has a hard violation whose scope (a position cap of that security, or a max group containing it) includes it;
  - only in an approved cure-mode batch.
- Buys stay blocked. Halts and personal (insider) restrictions stay frozen on both sides.
- The frozen-locked exemption no longer applies to such violations. They become curable, so they are counted as non-exempt if left open.
- The auditor implements the same rule separately.

## 8. Corporate actions and tax lots

- Raw price P and total-return index TR satisfy: dividend d_t on the ex-date credits shares·d_t in cash; a split k multiplies shares by k and divides P and lot basis by k. Wealth is identical to the total-return path.
- The risk model keeps using total-return (adjusted) returns.
- Lots are (qty, basis/share, acquisition day).
- Relief methods:
  - **FIFO**;
  - **HIFO** (highest basis first);
  - **TAXOPT**: loss lots first (largest loss/share), then long-term gains, smallest gain first, then short-term.
- A sale is a "loss sale" if the realised P&L on relieved lots is < 0. This drives the buy-side wash-sale block, in the gate and independently in the auditor.
- Wash sales that do occur are recorded with their disallowed loss, which is added to the replacement lot's basis:
  - D9 floor-cure buys within 21 days after a loss sale;
  - a loss sale within 21 days after a purchase.

## 9. Liveness under the prefix certificate (added after X1 v1 — F17)

**Problem found by experiment, not foreseen in §3.** §3 proves that checking every prefix at both cost extremes is
*sound*. It is not *live*: with costs > 0, a prefix that sells instrument A lowers total value T by its cost, so every
other weight w_j = V_j / T rises by ~1e-6. A breached position cap j that the prefix has not yet traded therefore
"worsens", and the strict rule rejects the prefix. When ≥2 tradeable breaches exist (a big profile change does that),
**no sequential order exists** in which every prefix passes. X1 v1: 19% of account-days left a curable breach
unresolved after the open window; episodes up to 357 days.

**Two mechanisms, both needed (seed 0, 50 × 250 days: 828 unresolved → 404 with D27 only, 828 with D28 only, 0 with
both).**

- **D27 `prefix_nudge` (option, default OFF — semantics extension, needs compliance sign-off).** At an intermediate
  prefix only, a position-cap or max-group breach that already exists, and whose scope the prefix trades nothing in, is
  exempt from no-worsening. Its numerator is unchanged, so it can rise only through T, and T falls only by costs:
  increase ≤ w_pre · (T_pre − T_post)/T_post ≤ (T_pre − T_post)/T_post. This is the D8 argument (frozen positions)
  extended to *tradeable-but-not-yet-traded* positions. Not exempt: creation of a new breach, any breach whose scope
  the prefix trades (e.g. buying into an over-limit group before selling out of it — test + mutation row 18), floors
  (they move the other way), cash rules, the full batch (strict, unchanged). The auditor applies the same rule only to
  batches that actually stopped early, and counts every use (`prefix_nudge_exempt`; X1f: 9 states in 126,000
  account-days, bounded by the cost cap).
- **D28 `prefix_order` planner (untrusted).** Fixed sells-first / buys-first orders miss safe interleavings, e.g. a
  cure that sells HY (over cap) and buys another bond fund while the bond floor is breached and cash is short. The
  greedy picks, at each step, the first remaining order (sells by size, then buys) whose prefix passes the gate's
  state rules. The full gate re-checks its output; a wrong planner can only cost liveness.
- **Remainder resubmission** (`resubmit`): after cancel-on-partial, the remainder is re-gated from the new state.
  X1i/X1R: at 5% per-order venue failure, 1 resubmission leaves 813 unresolved account-days (episode 94 days);
  5 resubmissions → 8 (3 days). Safety-neutral (every resubmission is a fresh gated batch).
- `Config.partial_fills` (impact costs or venue failure > 0) decides whether the certificate is needed at all (F16).
