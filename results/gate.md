# RFP 4's missing gate

The draft has a bond and a 35% per-stream cap, and `results/adaptive.md` reports the
stream size at which an attacker's best response breaks even. That size means
nothing on its own. Set beside the fees honest operators actually pay, it says
something the draft does not: **the attack pays when the pool is smaller than the
honest fee base**, at every cap the draft might choose. This is the pool gate RFP 5
writes down explicitly in the sibling RFP 5 repository's gate table, and RFP 4 cannot do without it.

| population | cap | honest fees $/day | break-even pool $/day | gate the attack needs |
| --- | --- | --- | --- | --- |
| default (40 orch, median 4, $335/day) | 6% | $335 | $280 | `P_open <= 0.84 x F_honest` |
| default (40 orch, median 4, $335/day) | 12% | $335 | $235 | `P_open <= 0.70 x F_honest` |
| default (40 orch, median 4, $335/day) | 40% | $335 | $166 | `P_open <= 0.49 x F_honest` |
| thin tail (median 2, same fees) | 6% | $335 | $280 | `P_open <= 0.84 x F_honest` |
| thin tail (median 2, same fees) | 12% | $335 | $235 | `P_open <= 0.70 x F_honest` |
| thin tail (median 2, same fees) | 40% | $335 | $166 | `P_open <= 0.49 x F_honest` |
| wide tail (median 8, same fees) | 6% | $335 | $280 | `P_open <= 0.84 x F_honest` |
| wide tail (median 8, same fees) | 12% | $335 | $235 | `P_open <= 0.70 x F_honest` |
| wide tail (median 8, same fees) | 40% | $335 | $166 | `P_open <= 0.49 x F_honest` |
| 2x demand (314 clients, $670/day) | 6% | $670 | $480 | `P_open <= 0.72 x F_honest` |
| 2x demand (314 clients, $670/day) | 12% | $670 | $436 | `P_open <= 0.65 x F_honest` |
| 2x demand (314 clients, $670/day) | 40% | $670 | $339 | `P_open <= 0.51 x F_honest` |
| long tail (120 orch) | 6% | $335 | $305 | `P_open <= 0.91 x F_honest` |
| long tail (120 orch) | 12% | $335 | $231 | `P_open <= 0.69 x F_honest` |
| long tail (120 orch) | 40% | $335 | $150 | `P_open <= 0.45 x F_honest` |


## What the numbers say

1. **At the 40% cap the attack pays at 0.49x the honest fee base.** A design that
   pays a 40% share of a pool worth *half* what honest demand pays is paying for
   weight that does not exist. Tightening the cap helps only in dollars: 0.70x at
   12% and 0.84x at 6% — still below 1.
2. **The ratio is a fraction of demand, not a dollar figure.** Doubling clients and
   fees together leaves it at 0.51x, so a bigger SRA market does not outgrow the
   problem; it must gate the pool against demand at every size.
3. **The tail's shape moves it less than the cap does** (0.45–0.91 across four
   populations), which is why the recommendation is a rule, not a number.
4. **The bond cannot substitute**, which `results/bond_cap.md` shows from the other
   side: making the bond proportional moves the capital it locks and leaves the
   break-even pool unchanged.

## What the FIP should add

```
P_open <= k * F_honest          # k <= 0.9 measured here; 0.49 measured at the 40% cap,
                                # quoted as 0.45 by the rule in SPEC 7.4 (results/gate_policy.md)
```

with `k` re-quoted quarterly from the same attribution that scores the map. At the
default population that is $166 a day of envelope behind $335 a day of honest fees;
a draft that pays more must say which attack it has accepted.

The honest caveats, stated so a reviewer does not have to find them: the composite's
client advantage (a full 40-key swarm against a 25-client honest remainder) and
`cap.py`'s permission for one attacker to run eight identities both push the ratio
down, and neither is a measured property of the SRA — they are the model's
assumptions, and they are conservative in the sense that they make the attacker
stronger than a real one may be.

## Reproduce

```
python3 scripts/gate4_run.py                     # rewrites this file
python3 -m unittest sra.tests.test_gate4         # 6 tests
```
