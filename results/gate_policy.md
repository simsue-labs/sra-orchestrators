# The gate's quarterly re-quote

`results/gate.md` measures the gate RFP 4 needs *today*: `P_open <= k x F_honest`, with
`k` ≈ 0.49 at a 40% cap. That number is not a constant. It moves with the cap the draft
chooses (0.70 at 12%, 0.84 at 6%), with demand (0.51 when clients double), and with the
tail's shape (0.45–0.91). A FIP that writes `k = 0.5` and never re-quotes is quoting a
measurement from the day it was taken, against an adversary that keeps adapting.

`sra/sim/gatepolicy.py` is the rule that keeps the gate honest a quarter later. It makes
three decisions a reviewer can check:

* **`k` floors, never rounds.** A `k` above the break-even ratio pays the attack, so the
  quote floors to a 0.05 step. The cost of flooring is honest payout, which is why the
  quote is the *widest* gate that keeps the attack non-positive — not the narrowest one
  that is safe.
* **there is a ceiling, not a floor.** Above `0.9` the measurement stops being a gate and
  becomes "pay out almost what honest demand pays". The quote caps there and says so
  (`ceiling_applied`), and the draft then has to name the attack it accepted.
* **the quote expires.** `QUOTE_PERIOD_DAYS = 90`, the same quarter the share map settles
  in, so a re-quote coincides with a scoring round; past it `due` is true.

## What it quotes now

| population | cap | break-even ratio | quoted `k` | gate $/day | honest fees $/day |
| --- | --- | --- | --- | --- | --- |
| default (40 orch, median 4, $335/day) | 6% | 0.84 | **0.80** | $268 | $335 |
| default (40 orch, median 4, $335/day) | 12% | 0.70 | **0.70** | $234 | $335 |
| default (40 orch, median 4, $335/day) | 40% | 0.49 | **0.45** | $151 | $335 |
| thin tail (median 2, same fees) | 6% | 0.84 | **0.80** | $268 | $335 |
| thin tail (median 2, same fees) | 12% | 0.70 | **0.70** | $234 | $335 |
| thin tail (median 2, same fees) | 40% | 0.49 | **0.45** | $151 | $335 |
| wide tail (median 8, same fees) | 6% | 0.84 | **0.80** | $268 | $335 |
| wide tail (median 8, same fees) | 12% | 0.70 | **0.70** | $234 | $335 |
| wide tail (median 8, same fees) | 40% | 0.49 | **0.45** | $151 | $335 |
| 2x demand (314 clients, $670/day) | 6% | 0.72 | **0.70** | $469 | $670 |
| 2x demand (314 clients, $670/day) | 12% | 0.65 | **0.65** | $436 | $670 |
| 2x demand (314 clients, $670/day) | 40% | 0.51 | **0.50** | $335 | $670 |
| long tail (120 orch) | 6% | 0.91 | **0.90** | $302 | $335 |
| long tail (120 orch) | 12% | 0.69 | **0.65** | $218 | $335 |
| long tail (120 orch) | 40% | 0.45 | **0.40** | $134 | $335 |

Read the `quoted k` column as the FIP's parameter: at the 40% cap the gate is
**0.45 x F_honest**, i.e. $151 a day of
envelope behind $335 a day of honest fees on the
default population. Anything above that is a design that pays an attacker out of demand
it did not create.

## The quarter's diary

| what happened | ratio | quoted `k` | action |
| --- | --- | --- | --- |
| default population, measured 2026-12-11 | 0.49 | 0.45 | baseline |
| clients and fees double (2x demand) | 0.51 | 0.50 | tighten (+0.01) |
| thin tail (median 2 clients, same fees) | 0.49 | 0.45 | hold (+0.00) |

Scale does not rescue the gate — doubling clients and fees together moves the ratio the
*wrong* way for the defence — and the tail's shape moves it less than the cap does. That
is why the parameter is a rule with an expiry, not a number in a table.

## The procedure the FIP adopts

1. **At each quarterly scoring round, re-run the attribution** the map is scored from
   (`sra/sim/logdecode.py` on the quarter's logs, or `cap.py`'s population when the
   quarter has no measured flow), and compute `gate_ratio` for the cap in force.
2. **Quote `k`** with `gatepolicy.recommended_k` — floored to 0.05, capped at 0.9.
3. **Compare with the previous quarter** (`compare_quotes`): a rising ratio means the
   attack pays in a bigger pool than last quarter, so the gate tightens; a falling ratio
   means the measurement was made under a weaker attacker and the gate can honestly
   relax. Both directions are published with the round.
4. **Publish the quote and its expiry**: measured date, `k`, gate dollars, and
   `days_remaining`. A quote with `due = true` may not be cited in a support letter.

The expiry is not decoration: a gate is the only parameter in this draft whose correct
value depends on the attacker's *measured* behaviour, and the attacker is the one party
who re-optimises every round (`results/adaptive.md`).

## What the quote cannot fix

* It is a **pool-level** gate, so it bounds what the market pays at all; it does not
  decide who shares it. That is the cap and the bond, and their failure modes are in
  `results/cap_policy.md` and `results/bond_cap.md`.
* It depends on `F_honest` being **verified** fees. If verification is weak, the gate is
  measured against a number the attacker partly controls — which is the fee-attribution
  problem `results/gate.md` states and RFP 5's indexer answers.
* It assumes the model's attacker (eight identities, composite client advantage). Both
  assumptions make the attacker stronger than a real one may be, so the quote is
  conservative in the direction that matters: it will not under-gate a real attack.

## Reproduce

```
python3 scripts/gate_review.py                   # rewrites this file
python3 -m unittest sra.tests.test_gatepolicy    # 13 tests
python3 -m sra.sim.gatepolicy                    # the table alone
```

