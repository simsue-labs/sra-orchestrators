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
| client count | $237 | forty keys cost $60/quarter |
| composite | $4.3k | **worse than fees here**: with 157 honest clients, `C_CAP = 40` is cheap to fill |

That last row is why `C_CAP` is listed as an open parameter: a constant cap is
too generous when the honest client base is large. A relative cap (twice the
median honest client count, re-quoted quarterly) is the recommended direction
and is deliberately not modelled yet.

The uncapped comparison — where a metric's score is proportional to its share —
is in `results/optimal.md` and shows the same ordering over a wider range.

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
| `κ` | 1.0 | bond ≥ one quarter of the share's payout |
| `MIN_TICKET` | $100/month | Sybil floor per counted client |
| `C_CAP` | 40 | Sybil ceiling |
| retention window | 90 days | cannot be bought |
| EMA half-life | 30 days | smoothing |
| challenge window | 2 days | within the timelock |
| transition step | 25% per quarter | four quarters |
| per-quarter floor | 20% of previous share | funded from gainers |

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
python3 -m unittest discover -s sra/tests -t .   # 12 invariant tests
python3 -m sra.sim.run                           # quarterly scenarios + transition
```
