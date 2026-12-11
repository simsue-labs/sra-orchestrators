# SPEC — Permissionless orchestrators for the SRA (FIP-0118 Phase 2)

Status: draft for review · Filecoin PGF R&D, RFP 4
Scope: design, specification and simulation. No production contracts and no
governance vote.

---

## 0. The gap

Phase 1 admits and removes Service Orchestrators by SRA Governance judgement,
and `SplitRule` divides the service stream in proportion to Filecoin Pay Volume
(FPV). Volume alone is trivial to fake — an orchestrator can pay itself — and
today the defence is an off-chain opinion about who is really buying storage.

Phase 2 opens registration. This document specifies what replaces the opinion:
a bonded registry, a share metric that costs money to fake, and an attribution
interface anyone can recompute.

## 1. Objects

```
Orchestrator = { oid, bond, pairs[(payer, operator)], registered_q, status }
Registry     = { orchestrators, owner_of_pair, params }
ShareMap     = { oid -> share }        written to f02 by the SRA via SetShares
```

* `pairs` are the `(payer, operator)` pairs whose settlements count for this
  orchestrator. A pair belongs to **exactly one** orchestrator; the registry
  enforces it (`sra/sim/registry.py::register`).
* `bond` is locked, not spent. It is the only thing at risk after admission.
* `status` ∈ {active, defending, slashed, exited}.

## 2. Admission (permissionless, capital-costly)

Any address may call `RegisterOrchestrator(pairs, bond)`.

| rule | value | why |
| --- | --- | --- |
| minimum bond | `max(BOND_FLOOR, κ × trailing quarterly payout of the share the demand would earn)` | a bond must be worth more than one quarter of the share it defends, or collusion is a one-quarter bet |
| registration burn | fixed, small, sent to burn | prices spam, never returned |
| pair uniqueness | one orchestrator per pair | Sybil requires *distinct payers*, not just distinct names |
| eligibility | address not sanctioned; at least one pair with settled volume | no empty registrations |
| exit | any time after one quarter; bond returned unless slashed | no lock-in trap |

Admission **does not** grant share. A newly registered orchestrator enters the
map at its measured share in the next quarterly computation, and the quarterly
floor (§6) is the only protection it gets.

### 2.1 Slashing

Bond is slashed when self-dealing is **proven**, by a deterministic test over
public data (§5), and only then. A slashed orchestrator's share goes to **burn**,
not to the survivors: redistribution is what makes a colluding accuser
profitable, and removing it makes accusations cost-neutral at best.

## 3. The share metric

The RFP asks for a metric other than or alongside volume that is costly to
fake. The design uses the same composite as the sibling RFP on streams, and for
the same reason:

```
S_i = sqrt(F_i) · sqrt(min(C_i, C_CAP)) · (1 + R_i)
```

| term | meaning | why it is costly to fake |
| --- | --- | --- |
| `F_i` | EMA of network fees paid by this orchestrator's pairs | a wash payment burns the fee; `sqrt` makes the marginal dollar buy less |
| `C_i` | distinct paying clients above `MIN_TICKET` | each client must move real money every month |
| `R_i` | share of clients still paying after 90 days | cannot be bought; it must survive three months of fees |
| `C_CAP = 40` | client-count cap | Sybil splitting stops paying past the cap |

**What the metric does not claim.** With a uniform fee rate, a fee-burn metric
and gross volume produce the *same* share — both are scaled by `1/φ`. The
difference appears where a rail pays no fee. The metric's real work is done by
`C_i`, `MIN_TICKET`, and `R_i`, and the simulation says so plainly.

### 3.1 What the simulation says

With the per-orchestrator cap at 35% and a profit-maximising attacker, the cap
bounds the share an attacker can hold and the metric sets the price per unit of
share. Break-even stream size per quarter, against an honest base of $335/day
of fees and 157 clients (`results/adaptive.md`):

| metric | break-even stream | note |
| --- | --- | --- |
| FPV / fee burn | $30.6k | identical under a uniform fee rate |
| client count | $237 | forty keys cost $180 a quarter ($60 a month) |
| composite | $4.3k | **worse than fees here**: with 157 honest clients, `C_CAP = 40` is cheap to fill |

That last row is why `C_CAP` is an open parameter. Modelling the choice
(`results/cap_policy.md`, `sra/sim/cap.py`) changes the recommendation: a rule
of "twice the median" is **not** the fix, because the honest side is a long
tail (40 orchestrators, median 2 clients, 90th percentile 8) and a median-based
cap clips six of the forty and removes 19.7% of honest score, moving 8 points of
the stream away from the largest honest orchestrator.

### 3.2 Setting `C_CAP`: absolute, median-based, percentile-based

The model holds the honest population at the reference demand, gives the
attacker up to eight identities (a per-orchestrator rule cannot stop splitting),
and charges it fees, client upkeep and the bond's carrying cost
($5,000 locked, 10% APR). Shares are after the 35% per-orchestrator cap.

| policy | cap | break-even stream/q | attack at $70k/q | honest score clipped |
| --- | --- | --- | --- | --- |
| absolute 40 (draft) | 40 | $14.9k | $13.6k profit, 33% | 0% |
| 2x median (the earlier suggestion) | 6 | $25.2k | $4.6k profit, 12% | 19.7% |
| 1.5x p90 (**recommended**) | 12 | $21.2k | $6.8k profit, 23% | 8.5% |
| 2x p90 | 16 | $19.5k | $8.1k profit, 25% | 5.0% |
| no cap | — | $10.4k | $25.2k profit, 52% | 0% |

Three conclusions, each pinned by a test:

1. **The cap is worth having.** Removing it drops the attack's break-even from
   $14.9k to $10.4k and doubles its take at $70k to 52%.
2. **Quote it from the tail, not the median.** `C_CAP = ceil(1.5 x p90)` of the
   trailing quarter's client counts (floor 6, no permanent ceiling) raises the
   break-even 42% above the constant while clipping 8.5% of honest score instead
   of 19.7%. A median basis doubles the attacker's cost but taxes legitimate
   scale; that trade needs a governance decision, not an implicit default. The
   ceiling is the part that ages: at four times today's base the p90 quote
   reaches 40 and a clamp makes the relative rule identical to the constant, and
   at eight times it clips 22.4% of honest score where an unclamped quote clips
   6.8% (`results/cap_policy.md`, growth table).
3. **A per-orchestrator cap is not a bound on the attacker.** In every policy
   the best response splits into eight identities and holds 23-52% of the
   stream at $70k. What limits splitting is the bond and the requirement that
   each identity bring its own paying clients — which is why the bond's carrying
   cost is in the model, and why admission cost, not the cap, is the lever.

The registry carries the choice: `Registry(..., client_cap=...)`, with
`quote_client_cap(counts)` deriving `ceil(1.5 x p90)` from a quarter's client
counts (clamped to `[6, 40]`). The constant 40 stays the default, so a chain that
has not yet voted on a parameter file keeps today's behaviour.

At ten times the honest base (400 orchestrators, 1,570 clients) the constant 40
still held the attacker to 8% at $700k/quarter; the relative rule kept a 37%
higher break-even. Neither breaks, so the choice is about honest distortion, not
about the base growing.

The uncapped comparison — where a metric's score is proportional to its share —
is in the sibling RFP 5 repository's optimal-path table (github.com/simsue-labs/f02-auto-streams) and shows the same ordering over a wider range.

## 4. Scoring: who computes, who is kept honest

There is no scorer with discretion.

* the share map is a **pure function** of Filecoin Pay settlement events plus a
  published parameter file;
* any address may post the computed map with a bond (`PostShares`); the SRA
  accepts the first map that matches its own recomputation, so a wrong proposal
  loses gas and its bond, not the network's money;
* a challenge window (2 days) lets anyone contest a posted map with the
  recomputation that contradicts it; an upheld challenge cancels the map and
  pays the challenger from the proposer's bond;
* the SRA itself never holds value (FIP-0118 §2), so there is nothing to steal
  by controlling it.

### 4.1 Attribution interface (FRC draft)

```
event Attributed(
  streamId, payer, operator, oid,
  volumeUsd, feeUsd, clients, epoch
)
```

* emitted by the indexer that binds `(payer, operator)` to an orchestrator;
* every field is re-derivable from `RailSettled` events on Filecoin Pay, so a
  reader can rebuild the map without trusting the indexer;
* settlements on a fee-waived rail are tagged `feeUsd = 0` and do not count
  toward `F_i`;
* `ReplaceAddress` (FIP-0118) moves the pair, not the history.
* The aggregates are a *function of the event set*, not of arrival order: a
  replay that backfills or repeats a range after a reorg must produce the same
  map. The reference indexer keeps the minimum first-seen and maximum
  last-seen epoch per payer for exactly this reason, and a shuffled replay is a
  test (`test_event_order_does_not_change_the_flows`) — it caught a real defect
  where retention read 0% on an out-of-order replay.

## 5. Replacing the off-chain self-dealing judgement

The mechanism does not try to prove intent. It makes intent expensive and
leaves a narrow, deterministic escape hatch:

1. **Cost.** Self-dealing pays the network fee every month and must keep doing
   so for the retention window. The share it buys is capped by `C_CAP` and
   sub-linear in fees.
2. **Bond.** A proven case costs the whole bond, and the share goes to burn.
3. **Proof, not opinion.** The deterministic test is narrow: a pair is
   self-dealing if the payer's funding address is the orchestrator's own bond
   address, or if a payer's funds demonstrably originate from it within a fixed
   window. Anything less clear-cut is left to the price, not to a judgement.
4. **Residual governance.** SRA Governance keeps: pausing new admissions,
   cancelling a map that fails the invariance checks, and removing an
   orchestrator that breaks the law of the mechanism (a proven exploit). It
   cannot pick a winner or set a share.

## 6. Transition from Phase 1

Phase 1 payouts must not be disrupted. The move is a blend with a floor:

```
share(q) = (1 - plan(q)) · share_phase1(q) + plan(q) · share_phase2(q)
plan:    0% → 25% → 50% → 75% → 100%   (one step per quarter)
```

* **Floor.** No active orchestrator loses more than 20% of its previous share in
  one quarter. The floor is funded from what other orchestrators gained; if
  nobody gained, it cannot be paid and the raw map stands. That bound is stated
  because the alternative — diluting another loser — is worse.
* **No cliff.** An orchestrator that ends Phase 1 below the dust floor keeps its
  Phase 1 share for the first two quarters.
* **The FIP would contain:** the registry and bond rules, the metric and its
  parameters, the attribution event, the scoring/challenge flow, the transition
  plan and the floor, and the exact `SetShares` calls the SRA makes.

## 7. Parameters

| parameter | initial | note |
| --- | --- | --- |
| `BOND_FLOOR` | $5,000 equivalent | one quarter of a mid-sized share |
| `κ` | `L95 / p_capture` (6 until measured) | bond ≥ the months a Sybil runs before a proven challenge; see §7.2 — a flat 3 months is inert |
| `MIN_TICKET` | $100/month | Sybil floor per counted client; prices breadth, not the Sybil defence (§7.3) |
| `GATE_K` | `0.45` at a 40% cap (ceiling 0.9, step 0.05) | `P_open <= GATE_K x F_honest`; re-quoted every quarter from the attribution, floored so it never pays the attack, expiring after 90 days (§7.4, `results/gate_policy.md`) |
| `C_CAP` | `max(6, ceil(1.5 x p90))` | Sybil ceiling; re-quoted quarterly from on-chain client counts, floor 6 for a young network, no permanent ceiling (absolute 40 if governance prefers a constant) |
| retention window | 90 days | cannot be bought |
| EMA half-life | 30 days | smoothing |
| challenge window | 2 days | within the timelock |
| transition step | 25% per quarter | four quarters |
| per-quarter floor | 20% of previous share | funded from gainers |

## 7.1 What the parameters cost, in the model's own numbers

`results/calibration.md` prices the two levers against the value of the share a
single orchestrator may hold (35% of the stream, `sra/sim/pricing.py`):

| stream $/day | 35% share $/day | ticket that prices 40 clients to the share | $1,000 bond returns (per month) | proportional bond (§2 rule) |
| --- | --- | --- | --- | --- |
| 1,000 | 350 | $17,500/month | 10.5x | $31,500 |
| 10,000 | 3,500 | $175,000/month | 105x | $315,000 |

Two things follow, and they are why the bond rule in §2 matters more than the
ticket in §7:

* a ticket priced to the share is a bond, not a ticket, and it would exclude the
  honest long tail this RFP exists to serve;
* the model runs a flat `min_bond = $1,000`, while §2 specifies
  `max(BOND_FLOOR, 3 months x the share's payout)`. At a $1k/day stream the two
  differ by 31x. The model's attacker is therefore *cheaper* than the spec's, so
  every attack number in `results/` is conservative, not optimistic.

## 7.2 The bond's length is its only strength

`results/bond.md` (`sra/sim/bond.py`) measures the §2 rule as a *deterrent*
rather than as capital. A posted bond is refundable, so what an attacker loses
is the bond at the moment a challenge proves self-dealing, and what they earn is
the share every month until then; registration is permissionless, so a slash ends
one identity, not the attack. The deciding number is the **break-even detection
latency** `bond / net_monthly` — a policy deters only an attack caught faster
than that.

| policy | bond at $1k / $10k / $100k a day | break-even latency | net at L=6 months (capture 100%) |
| --- | --- | --- | --- |
| flat `min_bond=$1,000` | $1,000 / $1,000 / $1,000 | 0.10 / 0.01 / 0.00 months | +$61,640 / +$628,640 / +$6,298,640 |
| §2 today: 3 months | $31,500 / $315,000 / $3,150,000 | 3.02 / 3.00 / 3.00 months | +$31,140 / +$314,640 / +$3,149,640 |
| rolling reserve, 6 months | $63,000 / $630,000 / $6,300,000 | 6.03 / 6.00 / 6.00 months | -$360 / -$360 / -$360 |

Three consequences:

* the flat bond is not a defence at any stream size: at $100k/day a Sybil caught
  within a day still nets over a million dollars in its first month;
* the §2 bond's strength is exactly its month count and does not grow with the
  stream — it deters only an attack caught inside one quarter, and the share map
  itself settles quarterly, so one quarter is the minimum realistic latency;
* at exactly the break-even latency the bond and the profit cancel and the only
  thing left is the attacker's fee burn ($60/month for a full key swarm), which
  is why the length has to come from measured detection latency.

The bond does work as a *ceiling* rather than a deterrent: `results/bond.md`
measures what a balance sheet buys, and `K / (3 x 30 x stream)` caps the weight,
so $10,000 holds 11% of a $1k/day stream and 0.11% of a $100k/day one. But that
capital comes back with a 33% monthly return at every size (11% of a $1k/day stream
nets $3,273/month on $10,000), which is a business, not a barrier. A FIP that wants
the bond to deter needs the length (§ below); a FIP that wants to bound one actor's
weight can use it as a ceiling and say so.

§7 therefore proposes `bond = max(BOND_FLOOR, L95 x monthly share / p_capture)`,
or the same rule written as a rolling reserve that forfeits on proof (same
strength by construction, costs working capital instead of a posted bond). Both
carry 6 months of receivables for an honest operator at 6-month strength — 5% of
revenue a month at a 10% cost of capital — so the FIP must state that burden.

## 7.3 The gate RFP 4 does not state

`results/gate.md` sets the attacker's break-even stream beside the fees honest
operators pay. The ratio `break_even_pool / F_honest` is below 1 at every cap the
draft might choose — **0.49 at 40%, 0.70 at 12%, 0.84 at 6%** on the default honest
population — so the attack pays even when the pool is worth less than the honest fee
base. Doubling demand leaves it at 0.51x, so scale does not fix it, and
`results/bond_cap.md` shows the bond cannot either (it moves the capital locked, not
the break-even).

RFP 4 therefore needs the gate RFP 5 writes down: `P_open <= k x F_honest`, with `k`
re-quoted quarterly from the attribution (0.45 quoted at a 40% cap from the measured 0.49, ceiling 0.9 until a
measured population says otherwise). Everything else in this specification — the
bond, the cap, the composite — decides *who* shares the pool; the gate decides
whether there is a pool worth attacking.

## 7.4 The gate's quarter

`GATE_K` is the only parameter here whose correct value depends on the attacker's
*measured* behaviour, and the attacker re-optimises every round (`results/adaptive.md`).
So it is a quote with a date, not a constant: `sra/sim/gatepolicy.py` and
`results/gate_policy.md` fix the rule, and the rule is three decisions.

**It floors, never rounds.** `k` above the break-even ratio is a design that pays the
attack, so the quote floors to a 0.05 step (0.49 → 0.45). Flooring costs honest payout,
which is why the quote is the *widest* gate that keeps the attack non-positive.
**It has a ceiling, not a floor.** Above 0.9 the measurement stops being a gate; the
quote caps there, reports `ceiling_applied`, and the draft must name the attack it
accepted. **It expires.** `QUOTE_PERIOD_DAYS = 90`, the quarter the share map settles in,
so `due` is true and the quote may not be cited in a support letter past it.

The procedure, each scoring round:

1. re-run the attribution the map is scored from (`sra/sim/logdecode.py` on the quarter's
   logs; `cap.py`'s population when the quarter has no measured flow);
2. compute `gate_ratio` for the cap in force and quote `k` with
   `gatepolicy.recommended_k`;
3. compare with the previous quarter (`compare_quotes`) and publish the direction:
   a rising ratio tightens the gate, a falling one lets it relax honestly;
4. publish `k`, the gate in dollars, the measured date and `days_remaining` with the round.

What the quote cannot fix, stated so a reviewer does not have to find it: it is a
pool-level gate and says nothing about *who* shares the pool (the cap and bond do, with
their own failure modes in `results/cap_policy.md` and `results/bond_cap.md`); it is only
as honest as `F_honest` is verified, which is the fee-attribution problem RFP 5's indexer
answers; and it assumes the model's attacker, which is stronger than a real one, so the
quote errs toward not under-gating a real attack.

## 8. Limits

* Attribution is indexer-dependent and off the value path by design; a wrong
  map costs the proposer its bond, not the protocol.
* A cartel of orchestrators with genuine external demand is indistinguishable
  from successful orchestrators — and should be paid.
* The bond is denominated in USD-equivalent; a violent FIL move makes it stale,
  so a per-quarter re-quote is left as an open parameter.
* This design assumes Filecoin Pay keeps charging a non-zero network fee on at
  least one rail. If every rail becomes free, only `MIN_TICKET` and retention
  remain, and the bond floor has to carry the weight.

## 9. Reproduce

```
python3 -m unittest discover -s sra/tests -t .   # 85 tests (invariants, cap, logs, bond, gate)
python3 -m sra.sim.run                           # quarterly scenarios + transition
python3 scripts/bond_run.py                      # rewrites results/bond.md
python3 scripts/bond_cap_run.py                  # rewrites results/bond_cap.md
python3 scripts/gate4_run.py                     # rewrites results/gate.md (RFP 4's missing gate)
```
