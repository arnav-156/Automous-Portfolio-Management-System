# Next-Phase Research (Phase 2)

Date: 2026-12-12. Scope: what is needed to make the phase-1 safety evidence survive more realistic conditions.
Phase-1 research (research/RESEARCH_REPORT.md) is not repeated here.

Source-quality key:
- **A** = primary regulation or official documentation.
- **B** = peer-reviewed or canonical academic work.
- **C** = practitioner/industry write-up.
- **D** = secondary summary only (used only to locate a primary source).

## 0. Baseline reconstruction (verified, not assumed)

These were re-run on 2026-12-12, before anything was changed. Logs are in `experiments/results/phase2/P0_*`.
- `python -m pytest tests -q`: 19 passed (38.9 s).
- `python run.py --seed 0`: ledger hash `4dc1450f…1ce2`, identical to the phase-1 record. AUDIT PASSED.

What was checked in the code itself, rather than taken from the documentation:

| Question | Finding (from source code) |
|---|---|
| Implemented | Synthetic market (`market.py`); 50 clients with life events; the gate (`compliance.py`); execution with state-bound single-use approvals; aware/naive/adversarial PMs; remediation; independent auditor (`audit.py`); metrics. |
| Independently verified | Auditor re-derives eligibility, limits, holdings, cash and Σ (via sklearn). The property test judges gate decisions with auditor code. |
| Only claimed / weakly verified | Auditor independence. `audit.py` imports **every policy table** from `universe.py` (`RISK_BANDS`, `MAX_*`, `CASH_MIN`, `VOL_CAP`, `WASH_DAYS`, `ADV_FRAC`, product attributes). One table typo would be invisible to both gate and auditor (C14). |
| Embedded assumptions | (1) Decision and fill happen at the same close, so the decision "sees" the fill-day close. (2) Fill cost is uniform within a hard cap and always fills completely. (3) ADV is a constant per instrument. (4) Prices are total-return: no dividends or splits ever touch the ledger. (5) Wash-sale "loss" is judged against average cost. (6) Restricted securities are frozen on both sides. (7) One execution RNG is shared across accounts, so account outcomes are not isolated. (8) The engine is one monolithic `run()` with no checkpoint or restart. |
| Hard-to-reverse decisions | Gate semantics: per-measure no-worsening at both cost extremes; cure mode; D8/D9/D12. The approval-binding format. Ledger tuple format `(day, cid, i, q, px)` feeds the published ledger hashes, so changing it breaks reproducibility of phase-1 evidence. |
| Failed experiments | Momentum signal (E4: −0.28 Sharpe vs benchmark, turnover 1.37). Black-Litterman prior (+0.016 Sharpe, within noise, 2× turnover). Mean-variance without an anchor (churn). F1–F14 liveness failures, all fixed (project_memory/KNOWN_FAILURES.md). |
| Fundamental vs engineering limits | **Fundamental:** "zero breaches" can only be shown for a finite set of runs. A cure needs a trade, so any breach that appears between execution windows exists until the next window. Real-data validation needs data access. **Engineering:** same-bar fills, unbounded real costs, partial fills, corporate actions, tax lots, shared tables, restartability. |

## 1. Real market data (workstream WS1)

| Topic | What the evidence says | Source (date, quality) |
|---|---|---|
| Adjusted vs unadjusted prices | Trade and value at raw (unadjusted) prices with explicit split/dividend events. Use adjusted total-return series only for risk and return estimation. Mixing them corrupts share counts on split days. | Standard practice; CRSP distinguishes price, factor-to-adjust and distribution events (C) |
| Delistings / survivorship | Omitting delisting returns biases backtests. Shumway (1997) shows missing performance-delisting returns are large and negative. Price, Beaver & McNichols show value-strategy returns move by about 5 pp/yr. | Shumway, *J. Finance* 52(1) 1997 (B); [Alpha Architect 2016](https://alphaarchitect.com/2016/08/dealing-with-delistings-a-critical-aspect-for-stock-selection-research/) (C); [Shumway 1997](https://ideas.repec.org/a/bla/jfinan/v52y1997i1p327-40.html) |
| Look-ahead in benchmarks | A survivorship-free dataset does not remove ranking or look-ahead conditioning. | [arXiv 0810.1922](https://arxiv.org/pdf/0810.1922) (B-) |
| Licensing | Ken French Data Library: copyright notice, no explicit licence found; factor and portfolio returns only, no tradable prices. Yahoo and Stooq: terms not verified in this research. CRSP, Refinitiv and Bloomberg need paid licences. | [French library](https://mba.tuck.dartmouth.edu/pages/faculty/Ken.French/data_library.html) (A for the notice) |

**Conclusion:** real-data validation stays **BLOCKED**. No licensed dataset is available locally. Downloading one needs the user's explicit permission and a licence check, and the directive forbids bypassing licence terms. What can be done offline:
- (a) a pluggable CSV market-data provider with a data-quality validator;
- (b) corporate actions in the synthetic market, so the ledger and auditor must handle them;
- (c) a data-defect experiment.

| Technique | Problem solved | Foundation | Evidence | Complexity | Compute | Failure modes | Fit with architecture | Independent test |
|---|---|---|---|---|---|---|---|---|
| Provider abstraction (CSV → `Market`) | Swap synthetic for real data later | Plain loader + schema | Common practice | Low | Negligible | Schema drift; timezone/calendar mismatches | `Market` is already the only interface | Round-trip: simulator → CSV → loader gives an identical run hash |
| Validator: reject / quarantine / forward-fill | Bad ticks, gaps, stale prints | Rule checks (non-positive, NaN, \|r\| > k·σ, stale runs) | Standard data-QA practice (C) | Low | O(N·T) | False positives on real jumps (e.g. a fraud crash) | Quarantine maps to an existing concept: untradeable (= halted) | Injected-defect precision/recall |
| Corporate actions as ledger events | Dividends/splits change shares and cash, not wealth | Price identity P_raw·shares + cash = total-return wealth | Accounting identity (A) | Medium | Negligible | Basis/lot adjustment errors; ADV in shares | Applied before the open; auditor applies them independently from the CA calendar | Metamorphic: buy-and-hold wealth with CAs equals the total-return path |

## 2. Execution realism (WS2, WS3)

| Topic | Evidence | Source |
|---|---|---|
| Opening auction | MOO orders take the auction price with no limit. LOO orders execute only at the limit or better. Unmatched shares stay unfilled. NYSE rejects MOO/LOO cancels from 09:29. | [Interactive Brokers LOO](https://interactivebrokers.co.uk/en/trading/orders/loo.php) (C); [NYSE opening process fact sheet](https://www.nyse.com/publicdocs/nyse/NYSE_Auctions_Opening_Process_Fact_Sheet.pdf) (A) |
| Market impact | Square-root law: impact ≈ Y·σ·√(Q/V), Y ≈ 0.5–1, plus half-spread. Almgren et al. (2005) prefer a 3/5 power. The law fits only about 2 orders of magnitude of size. | [Zarinelli et al., arXiv 1412.2152](https://arxiv.org/pdf/1412.2152) (B); [Almgren et al. 2005](https://www.cis.upenn.edu/~mkearns/finread/costestim.pdf) (B) |
| Real institutional costs | Live-trading costs were an order of magnitude below academic estimates (single firm, commercial interest). Novy-Marx & Velikov find costs kill high-turnover anomalies. | [Frazzini, Israel, Moskowitz (NBER draft)](https://conference.nber.org/conf_papers/f68262/f68262.pdf) (B, caveated); [Novy-Marx & Velikov, NBER w20721](https://www.nber.org/papers/w20721.pdf) (B) |
| Pre-trade controls | SEC Rule 15c3-5 requires automated pre-trade rejection of orders exceeding credit/capital or price/size thresholds. FINRA exams repeatedly flag order types excluded from price controls (e.g. limit-on-close). Pre-trade checks at release are the legal norm. | [17 CFR 240.15c3-5](https://www.ecfr.gov/current/title-17/chapter-II/part-240/subject-group-ECFRc8401dcba174f73/section-240.15c3-5) (A); [FINRA 2025 oversight report](https://finra.org/rules-guidance/guidance/reports/2025-finra-annual-regulatory-oversight-report/market-access-rule) (A) |

**Key analytical finding (ours; derived in planning/NEXT_PHASE_ARCHITECTURE.md §3):** phase-1 soundness rests on two facts, "fills complete" and "cost ≤ cap". Real execution breaks both.
- **Cost:** with marketable **limit** orders priced at mark·(1 ± cap), cost ≤ cap holds *by construction*. The price risk is converted into fill risk.
- **Partial fills:** these create states the gate never checked. Example: in a swap, the sell fills but the buy does not, leaving an equity floor breached. Checking all 2ⁿ fill subsets is infeasible.
  - Every violation measure is a positive part of a ratio whose numerator is affine in a single order's filled quantity f. The denominator is total equity, which is affine and positive in f because costs are linear for fixed-sign orders.
  - So every sublevel set in f is an interval. The measures are quasi-convex in f, and the maximum over f ∈ [0, q] is attained at f = 0 or f = q. This holds for the vol cap too, since ‖Σ^{1/2}v(f)‖ ≤ c·T(f) is a convex set.
  - Execution therefore works as **prefix-closed sequential execution**: orders go in a fixed sequence, and the first partial or failed fill cancels the rest.
  - Under that protocol, the gate needs only to check the n+1 prefix states at both cost extremes. That is O(n) instead of O(2ⁿ), and it is exact.
- **Timing:** a decision at close t and a fill at open t+1 means the gate must check at the **release** snapshot (open marks). That is what 15c3-5 already does.
- **Consequence for the breach metric:** a market-driven breach at close t cannot be cured before open t+1. EOD breach-days are then a structural count, and the meaningful liveness metric becomes "curable breaches still open after the first execution window". This is a **definition change** and is reported as one, never silently.

| Technique | Problem | Foundation | Evidence | Complexity | Compute | Failure modes | Fit | Test |
|---|---|---|---|---|---|---|---|---|
| Next-open release with gate re-check | Same-bar look-ahead | Info-set discipline | 15c3-5 practice | Medium | ≈ same | Stale PM targets after gaps (liveness only) | Gate unchanged, new ctx | No-look-ahead perturbation test at the open |
| Limit-capped cost (spread + √ impact) | Unbounded cost | Square-root law + limit order | Above | Low | O(n) | Impact misestimation causes more unfilled orders (liveness) | Keeps the gate's bound true | Property test: every fill within the cap |
| Prefix-safe sequencing + cancel-on-partial | Partial fills | Quasi-convexity (above) | Our proof + property test | Medium | O(n) checks | Sell/buy swaps at a binding floor become infeasible, so batches are reordered or rejected (liveness cost) | Execution agent enforces cancel; auditor verifies the fill structure | Hypothesis: random partial-fill vectors after approval, judged by auditor code; ablation without cancel |
| Pro-rata uniform fills | Partial fills | Convexity along a segment | — | Low | O(1) | Unrealistic: venues do not fill uniformly | — | Not selected |

## 3. Portfolio-management realism (WS4, WS5)

| Topic | Evidence | Source |
|---|---|---|
| Wash sale (US) | Loss disallowed if substantially identical securities are bought within 30 days before **or** after the sale (61-day window). The disallowed loss is added to the replacement's basis (deferred, not lost). "Substantially identical" is facts-and-circumstances. | [SEC/Investor.gov](https://www.investor.gov/introduction-investing/investing-basics/glossary/wash-sales) (A); IRS Pub. 550 (A, basis wording not re-verified here) |
| HIFO / loss harvesting | Berkin & Ye (2003): HIFO + harvesting ≈ 40 bp/yr tax alpha, persistent with contributions, lower with withdrawals. Chaudhuri, Burnham & Lo (2020): ≈ 0.85%/yr with the wash-sale rule. | [Berkin & Ye, FAJ 2003](https://ideas.repec.org/a/taf/ufajxx/v59y2003i4p91-102.html) (B); [Chaudhuri et al.](https://dspace.mit.edu/bitstream/handle/1721.1/135992/SSRN-id3351382.pdf) (B) |
| Tax-aware optimisation | Moehle et al. (2020): the tax-aware Markowitz problem becomes convex once trade directions are fixed. | [arXiv 2008.04985](https://arxiv.org/abs/2008.04985v1) (B) |
| Restricted lists | Exchange Act §15(g) requires policies preventing MNPI misuse. Restricted and watch lists are standard controls. We found **no primary source** stating whether compliance-approved liquidation of a restricted security is allowed. Practice varies by firm. | [SEC OCIE information barriers](https://www.sec.gov/about/offices/ocie/informationbarriers.pdf) (A); [SIFMA](https://www.sifma.org/wp-content/uploads/2020/03/TA6-NEW-Protecting-Firm-and-Client-Information-MNPI-and-Client-Confidentiality.pdf) (C) |

| Technique | Problem | Complexity | Failure modes | Fit | Test |
|---|---|---|---|---|---|
| Tax lots (FIFO / HIFO / tax-optimal specific-ID) | Average-cost basis is not how US taxable accounts report; lot choice changes realised gains | Medium | Lot/basis drift between engine and auditor | Lots live in `Account`; the wash-sale "loss sale" is determined at lot level | Auditor reconstructs lots independently from fills and CAs; mutation: corrupt one lot |
| Wash-sale tax accounting (61-day, basis carry) | Phase 1 only blocked buys; any wash sale that does happen (e.g. D9 floor cures, sells shortly after buys) is not accounted for | Low-medium | "Substantially identical" is modelled as the same ticker only | Ledger-level tax report | Independent recomputation in the auditor |
| Tax-aware rebalancing optimisation | Realised-gain cost not in the PM objective | High | Nonconvex; interacts with turnover | PM-only change, so safety is untouched | Deferred (see roadmap) |
| Compliance-approved restricted liquidation (sell-only, cure-only) | 537 exempt frozen-breach days | Low | **Regulatory basis unverified.** Firm policy must authorise it. | Explicit policy flag in gate and auditor, default OFF | Ablation; property test with the flag on |

## 4. Independent safety verification (WS6)

| Topic | Evidence | Source |
|---|---|---|
| N-version independence | Knight & Leveson (1986): independently written versions fail coincidentally far more often than independence predicts, yet still give substantial reliability gains. **Implication:** our second policy table, written by the same author, mitigates transcription and edit errors (mutations), *not* shared misreading of the spec. | [Knight & Leveson, IEEE TSE 12(1) 1986](https://www.kth.se/social/files/564df871f2765419e306178d/KnightLeveson.pdf) (B) |
| Metamorphic testing | A relation between outputs of related inputs substitutes for a missing oracle. | [Chen et al., ACM CSUR 51(1) 2018](https://i.cs.hku.hk/~tse/Papers/2010s/hlmtCSUR.html) (B) |
| Stateful property testing | Hypothesis `RuleBasedStateMachine`: rules, bundles, preconditions, invariants. | [Hypothesis docs](https://hypothesis.works/articles/rule-based-stateful-testing/) (A) |
| Backtest overfitting | PBO via CSCV; Deflated Sharpe Ratio corrects for the number of trials and non-normality. This is relevant to any claim of out-performance. | [Bailey et al., PBO](https://papers.ssrn.com/abstract=2326253) (B); [Bailey & López de Prado, DSR, JPM 40(5)](https://papers.ssrn.com/abstract=2460551) (B) |

Techniques selected:
- **Reference policy specification.** Written separately, in a different representation (declarative rule rows plus product attributes *derived* from product descriptions where possible). The auditor uses it instead of `universe.py`.
- **Differential testing** of gate measures against reference measures (Hypothesis).
- **Mutation suite.** Deliberate defects, each with an expected detector.
- **Stateful approval-lifecycle machine.**
- **Metamorphic relations:**
  - corporate-action invariance;
  - account isolation (a subset of the book reproduces per-account ledgers when execution RNG is per account);
  - checkpoint/restore equals an uninterrupted run.
- **Approval↔fill verification** in the auditor. The approval log is re-hashed; state fingerprints are compared against the auditor's own reconstructed state; single use and the prefix/partial structure are checked.

## 5. Performance evaluation (E)

| Topic | Evidence | Source |
|---|---|---|
| 1/N | DeMiguel, Garlappi & Uppal (2009): none of 14 optimised models consistently beats 1/N out of sample. The required estimation window is about 3000 months for 25 assets. | [RFS 22(5) 1915–1953](https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:5:p:1915-1953) (B) |

Additions selected:
- a 1/N benchmark over the client's *eligible* broad funds, restricted to the risk-band asset-class split so it is not unsuitable;
- a buy-and-hold policy benchmark (never rebalanced);
- tracking error against the policy benchmark;
- 95% daily CVaR;
- a cost and turnover decomposition.

No alpha is expected or claimed. The PM tracks the policy portfolio (D15).

## 6. Unresolved questions

1. Is compliance-directed liquidation of a firm-restricted security permitted under the firm's (hypothetical) policy? This is a human compliance-officer decision. Implemented as a flag, default OFF.
2. Is "unresolved after first execution window" an acceptable replacement for "no EOD breach" once fills are next-open? This is a definition change and needs the user's or the compliance owner's acceptance. Both numbers are always reported.
3. Which licensed dataset, if any, may be used for real-data validation? BLOCKED until the user provides data or permission.
4. Are ETFs tracking the same index "substantially identical"? Modelled as same-ticker only (conservative for blocking, permissive for tax).
5. Exact IRS Pub. 550 basis-adjustment wording was not re-verified from the PDF in this session.
