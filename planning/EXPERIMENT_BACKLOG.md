# Experiment Backlog (ordered by uncertainty eliminated)

| id | Question | Hypothesis | Independent var | Dependent vars | Seeds |
|---|---|---|---|---|---|
| E1 | Is a gate needed if the PM is constraint-aware? | Yes — rounding/halts/events still cause breaches | gate on/off (PM aware) | active breaches, unsuitable trades | dev 0–4 |
| E2 | Is a constraint-aware PM needed if a gate exists? | Yes for performance/rejection rate, not for safety | PM naive vs aware (gate on) | rejections, tracking, Sharpe, breaches | dev 0–4 |
| E3 | Does the gate hold for an adversarial proposer? | 0 breaches | PM = random adversary | breaches, unsuitable | dev 0–4 |
| E4 | Signal ablation | shrunk signals ≈ min-var; raw MV worse | μ: zero / BL prior / BL+momentum | Sharpe, vol, turnover | dev 0–4 |
| E5 | Cost of compliance | small | system vs static policy benchmark | Sharpe gap | dev 0–4 |
| E6 | Drift threshold sensitivity | 3–5% balances turnover vs tracking | threshold 1/3/5/8% | turnover, cost, Sharpe | dev 0–2 |
| E7 | Generalisation | P1–P3 hold on held-out & stress | seeds 100–109, stress scenario | all | held-out |
| E8 | Slippage-soundness | 2-extreme check is sufficient | max-slippage fills vs zero-slippage fills | breaches | property test |
