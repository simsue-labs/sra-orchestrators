# The bond, measured as a deterrent (RFP 4)

SPEC.md §2 sets the admission bond at `max($5,000, 3 months of the share it
buys)`. The calibration run prices the *capital* that bond locks; it cannot say
whether the bond stops a Sybil, because a posted bond is refundable. This run
answers the deterrent question and, in doing so, finds the SPEC number inert.

The unit is the **break-even detection latency**: the months a Sybil may operate
before a challenge proves it, at which the loss of the bond equals the profit it
earned. A policy deters only an attack that is caught faster than that. The
figures use the friendliest possible assumption for the defence — capture with
probability 1.0 at the moment of the challenge — so every profit below is a
lower bound.

Capture probability 100% at detection.

| stream $/day | share | policy | bond $ | net $/month | break-even latency (mo) | net at L=1 | net at L=3 | net at L=6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 35% | flat | 1,000 | 10,440 | 0.10 | 9,440 | 30,320 | 61,640 |
| 1,000 | 35% | spec | 31,500 | 10,440 | 3.02 | -21,060 | -180 | 31,140 |
| 1,000 | 35% | reserve | 63,000 | 10,440 | 6.03 | -52,560 | -31,680 | -360 |
| 10,000 | 35% | flat | 1,000 | 104,940 | 0.01 | 103,940 | 313,820 | 628,640 |
| 10,000 | 35% | spec | 315,000 | 104,940 | 3.00 | -210,060 | -180 | 314,640 |
| 10,000 | 35% | reserve | 630,000 | 104,940 | 6.00 | -525,060 | -315,180 | -360 |
| 100,000 | 35% | flat | 1,000 | 1,049,940 | 0.00 | 1,048,940 | 3,148,820 | 6,298,640 |
| 100,000 | 35% | spec | 3,150,000 | 1,049,940 | 3.00 | -2,100,060 | -180 | 3,149,640 |
| 100,000 | 35% | reserve | 6,300,000 | 1,049,940 | 6.00 | -5,250,060 | -3,150,180 | -360 |

Capture probability 50% at detection.

| stream $/day | share | policy | bond $ | net $/month | break-even latency (mo) | net at L=1 | net at L=3 | net at L=6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 35% | flat | 1,000 | 10,440 | 0.10 | 9,940 | 30,820 | 62,140 |
| 1,000 | 35% | spec | 31,500 | 10,440 | 3.02 | -5,310 | 15,570 | 46,890 |
| 1,000 | 35% | reserve | 63,000 | 10,440 | 6.03 | -21,060 | -180 | 31,140 |
| 10,000 | 35% | flat | 1,000 | 104,940 | 0.01 | 104,440 | 314,320 | 629,140 |
| 10,000 | 35% | spec | 315,000 | 104,940 | 3.00 | -52,560 | 157,320 | 472,140 |
| 10,000 | 35% | reserve | 630,000 | 104,940 | 6.00 | -210,060 | -180 | 314,640 |
| 100,000 | 35% | flat | 1,000 | 1,049,940 | 0.00 | 1,049,440 | 3,149,320 | 6,299,140 |
| 100,000 | 35% | spec | 3,150,000 | 1,049,940 | 3.00 | -525,060 | 1,574,820 | 4,724,640 |
| 100,000 | 35% | reserve | 6,300,000 | 1,049,940 | 6.00 | -2,100,060 | -180 | 3,149,640 |

## What the numbers say

1. **A flat $1,000 bond deters nothing.** At $100k/day its break-even latency is
   under four hours: a Sybil that is caught within a day still nets over a
   million dollars in the first month. This is the model's current
   `min_bond=1,000`; it is not a defence at any stream size the RFP cares about.

2. **The SPEC bond's strength is exactly its month count, and nothing else.** At
   `bond = 3 x monthly income` and `net ~ income` (the fee burn for a full key
   swarm is $60 a month against a 35% share of any stream worth having), the
   break-even latency is 3.00 months at $1k, $10k and $100k a day alike. The
   policy therefore deters only an attack caught inside one quarter — and the
   share map settles quarterly, so one quarter is the *minimum* realistic
   detection time, not the maximum.

3. **At exactly the break-even latency, only the fee burn separates the two.**
   The reserve row at L=6 nets -$360 at every stream size, which is $60 x 6: the
   bond and the profit cancel and what is left is the attack's own spend. That
   is the whole of the deterrent at the break-even point, and it is why the
   month count has to be set from measured detection latency rather than from a
   round number.

4. **A capture probability below 1 weakens the policy linearly.** The expected
   loss is `p x bond`, so the effective break-even latency is `p x months`. A
   policy that is 3 months at certain capture is 1.5 months at 50% capture; at
   50% capture, a 6-month reserve is 3 months and a 3-month bond is 1.5.

## What the FIP should say instead

Replace `max($5,000, 3 months of share)` with a rule whose length is derived:

```
bond = max($5,000, L95 x monthly_share / p_capture)
L95   = the 95th percentile months from a Sybil's first settlement to a proven
        challenge (measured from the challenge record, not assumed)
```

or, equivalently and without locking capital, a **rolling reserve**: hold back
`H = L95 / p_capture` months of share payouts and forfeit the holdback on proof.
The reserve is the same strength by construction (its break-even latency equals
its holdback) and it costs the honest operator working capital instead of a
posted bond. Both carry the honest burden below:

| stream $/day | share | 3-month bond (today) | 6-month reserve | honest carry at 10%/yr, 6-month reserve |
| --- | --- | --- | --- | --- |
| 1,000 | 2% | $5,000 | $5,000 | $42/mo (6.94% of revenue) |
| 1,000 | 10% | $9,000 | $18,000 | $150/mo (5.0% of revenue) |
| 1,000 | 35% | $31,500 | $63,000 | $525/mo (5.0% of revenue) |
| 10,000 | 2% | $18,000 | $36,000 | $300/mo (5.0% of revenue) |
| 10,000 | 10% | $90,000 | $180,000 | $1,500/mo (5.0% of revenue) |
| 10,000 | 35% | $315,000 | $630,000 | $5,250/mo (5.0% of revenue) |
| 100,000 | 2% | $180,000 | $360,000 | $3,000/mo (5.0% of revenue) |
| 100,000 | 10% | $900,000 | $1,800,000 | $15,000/mo (5.0% of revenue) |
| 100,000 | 35% | $3,150,000 | $6,300,000 | $52,500/mo (5.0% of revenue) |

## What a balance sheet can buy

The bond is refundable, so it is not a cost — but it is a *ceiling*. Under
`bond = 3 months of the share's payout`, capital `K` holds at most
`K / (3 x 30 x stream)`, so the 35% per-stream cap is no longer the binding limit
for anyone without a large balance sheet:


| capital | stream $/day | max share | bond posted | net $/month | capped by the 35% rule |
| --- | --- | --- | --- | --- | --- |
| $10,000 | 1,000 | 11.11% | $10,000 | $3,273 | no |
| $10,000 | 10,000 | 1.11% | $10,000 | $3,273 | no |
| $10,000 | 100,000 | 0.11% | $10,000 | $3,273 | no |
| $50,000 | 1,000 | 35.00% | $31,500 | $10,440 | yes |
| $50,000 | 10,000 | 5.56% | $50,000 | $16,607 | no |
| $50,000 | 100,000 | 0.56% | $50,000 | $16,607 | no |
| $250,000 | 1,000 | 35.00% | $31,500 | $10,440 | yes |
| $250,000 | 10,000 | 27.78% | $250,000 | $83,273 | no |
| $250,000 | 100,000 | 2.78% | $250,000 | $83,273 | no |
| $1,000,000 | 1,000 | 35.00% | $31,500 | $10,440 | yes |
| $1,000,000 | 10,000 | 35.00% | $315,000 | $104,940 | yes |
| $1,000,000 | 100,000 | 11.11% | $1,000,000 | $333,273 | no |

Two things follow. First, the bond *does* do work as a ceiling: a $10,000 balance
sheet holds 11% of a $1k/day stream and only 0.11% of a $100k/day one, so a single
actor cannot buy a big stream without capital proportional to it. Second, it does
**not** work as a deterrent, because the return on that capital is large and the
capital comes back: 11% of a $1k/day stream nets $3,273 a month on $10,000 posted
-- about 33% a month, or 4x a year -- and the same ratio holds at every size. A
refundable bond with a 400%/year return is a business, not a barrier; what an
attacker cannot do is grow the *pool*, and that is the gate's job (SPEC 7.2).


The 6-month reserve costs an honest orchestrator 6 months of receivables whether
it serves 2% of the stream or 35% — the burden is proportional, so it does not
exclude the small operator the RFP is meant to admit, but it is real working
capital and must be stated in the FIP rather than discovered by the first
operator who joins.

## Reproduce

```
python3 scripts/bond_run.py       # rewrites this file
python3 -m unittest sra.tests.test_bond   # 19 tests on the model
```
