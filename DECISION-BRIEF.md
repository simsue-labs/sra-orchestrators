# Decision brief — one page for SRA Governance

**What is being decided.** Whether to admit orchestrators without a vote: a bonded registry, a
composite share metric, a pool gate, and the migration that keeps today's streams whole. The
specification and the numbers behind it are in this repository; this page is the decision, the
two parameters that carry it, and what a wrong choice costs.

## The decision in one paragraph

Admission becomes permissionless and worthless to fake at the same time: a new orchestrator
posts a bond, enters at weight zero, and earns weight only from verified demand. Weight is
paid from a fixed envelope carved out of the burn residual, so the `sum(w) <= 1` guardrail is
true by construction for any schedule. Two parameters decide whether that holds in practice —
the bond's length and the pool gate — and both are quotes from measurement, not opinions.

## Parameter 1: the bond's length, not its size

A posted bond is refundable, so what it deters is an attack caught before the bond is paid
back. `results/bond.md` measures that as **break-even detection latency = bond / monthly net**:

| policy | break-even latency | caught in 6 months, attacker net |
| --- | --- | --- |
| flat `$1,000` | 0.00–0.10 months | **+$61,640 to +$6,298,640** |
| 3 months of share (draft's rule) | **3.00 months** | +$31,140 (+$3,149,640 at $100k/day) |
| rolling reserve, 6 months | **6.00 months** | **−$360** |

**Recommendation:** `bond = max($5,000, L95 x monthly share / p_capture)`, or the same
strength as a rolling reserve. A flat bond is not a defence at any stream size; the draft's
three months deters only an attack caught inside one quarter, and one quarter is the shortest
realistic latency because the map itself settles quarterly.

**What it costs honest operators:** six months of receivables (5% of revenue a month at a 10%
cost of capital). That is the real price of the decision and it should be stated in the FIP,
not discovered in a support thread.

## Parameter 2: the gate, as a quote with an expiry

`results/gate.md` asks what stream size makes the attack break even, and the answer is
uncomfortable: **the attack pays when the pool is worth less than the honest fee base** —
0.49x at a 40% cap, 0.70x at 12%, 0.84x at 6%. Doubling demand leaves it at 0.51x, so growth
does not fix it, and `results/bond_cap.md` shows the bond cannot either.

**Recommendation:** adopt `P_open <= GATE_K x F_honest` (`SPEC.md` §7.4), where `GATE_K` is
re-quoted every quarter from the same attribution that scores the map: the measured ratio is
**0.49** at a 40% cap, so the quote is **0.45** (floored to a 0.05 step so it never rounds up
into paying the attack), with a ceiling of 0.9 and a 90-day expiry. A gate fixed on the day it
was measured stops being a gate — the attacker re-optimises every round.

## Migration: nothing today's streams lose

Phase 1 streams keep their terms; the open pool is carved from **burn**, not from `w1`/`w2`;
legacy streams convert when their term ends, at no less than their current weight. The
transition blends over four quarters with a **20% per-quarter floor** funded from gainers, so
no existing orchestrator can fall below four-fifths of its previous share in a single step.
A core contributor can implement from `FIP-DRAFT.md` without reading the model.

## What could go wrong, stated

* **The honest long tail may not arrive.** Five market slots cannot host a market; if six
  honest operators do not exist, the pool pays the attacker or nobody. This is why the gate
  is tied to `F_honest` rather than to a target share.
* **`F_honest` is only as good as fee verification.** A free rail makes volume metrics free;
  the fee term is load-bearing and must exclude waived rails (`SPEC.md` §3).
* **The bond can be a business, not a barrier.** At $10,000 it holds 11% of a $1k/day stream
  and returns 33% a month — a ceiling, not a deterrent. Say so in the FIP.
* **The model's attacker is stronger than a real one** (eight identities, a composite client
  advantage). Every number here is therefore conservative in the direction that matters.

## What adopting this buys, and what it does not

Buys: admission without a vote, a score that costs money to fake, and a market whose size is
tied to verified demand rather than to a decision. Does not buy: a working market on day one
(the slots are empty until operators register), on-chain enforcement (the FIP is a write path
for a core contributor), or protection from a well-funded attacker who is willing to lose six
months of holdback for a position — that attacker is priced, not excluded.

## The three things to approve

1. **Bond:** `max($5,000, L95 x monthly share / p_capture)`, or a 6-month rolling reserve.
2. **Gate:** `P_open <= GATE_K x F_honest`, `GATE_K` = 0.45 at a 40% cap, re-quoted quarterly,
   ceiling 0.9, 90-day expiry.
3. **Migration:** carve the pool from burn, blend over four quarters, 20% per-quarter floor.

Everything else in the specification follows from those three, and every number above is
reproducible from a committed script (`REVIEWER.md` lists the commands).
