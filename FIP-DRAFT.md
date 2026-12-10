# FIP Draft — Permissionless Service Orchestrators in the SRA (Phase 2)

```
FIP:     <number assigned by editors>
Title:   Permissionless Service Orchestrators and an on-chain share metric
Author:  Hyeokjun Jung (SIMSUE Labs) <simsue1234@gmail.com>
Status:  Draft (for discussion with the FIP-0118 authors and SRA Governance)
Type:    Technical (Core / actor behaviour)
Created: 2026-12-11
Requires: FIP-0118 (Solstice / SRA)
```

This is a draft prepared alongside a research proposal. It is written so a core
contributor can turn it into a FIP without reading the rest of the repository;
the mechanism rationale and the simulation are in `SPEC.md`, `ATTACKS.md` and
`sra/sim/`.

## Abstract

FIP-0118 Phase 1 makes SRA Governance the gatekeeper of Service Orchestrators
and divides the service stream by Filecoin Pay Volume (FPV). Phase 2 opens
registration to anyone; this draft specifies what replaces the off-chain
judgement that used to separate genuine demand from self-dealing: a bonded
registry, a composite share metric, a deterministic share map that anyone can
recompute, and a four-quarter migration.

## Motivation

An orchestrator is a wallet that turns the service stream into paying storage
demand. When admission is permissionless, the only scarce thing is the stream
itself, and the only attack that matters is buying a share of it with money that
returns to the attacker. Volume is exactly that: a payer paying itself settles
volume and gets the principal back, losing only the network fee. A share metric
must therefore price the attack, not adjudicate the intent.

## Specification

### 1. Registry

The SRA contract keeps:

```
Orchestrator { oid, bond, pairs[], registered_epoch, status }
owner_of_pair[pair] -> oid           // one orchestrator per (payer, operator)
```

`RegisterOrchestrator(pairs[], bond)`:

1. `bond >= max(BOND_FLOOR, κ × trailing_quarter_payout(score(pairs)))`.
   Re-quoted each quarter from the previous quarter's payouts.
2. every pair is unbound; a pair bound to another live orchestrator reverts.
3. `bond` is transferred to the SRA's bond vault (the SRA never holds it on the
   value path; the vault is a separate account).
4. admission is effective at the next quarterly boundary. It grants no share.

`ExitOrchestrator()` after one full quarter returns the bond unless slashed and
releases the pairs.

`Slash(oid, proof)` marks the orchestrator `slashed`, transfers the bond to the
challenger (minus a burn fraction), releases the pairs and removes its share
from the current map, which is burned rather than redistributed.

### 2. Share metric

For the trailing `W = 90 days`, per orchestrator:

```
F_i = Σ over bound pairs of network fees paid in W          (USD)
C_i = distinct payer addresses with ≥ MIN_TICKET in W
R_i = share of C_i whose first and last payment are ≥ 90 days apart

score_i = sqrt(F_i) · sqrt(min(C_i, C_CAP)) · (1 + R_i)
```

* only settlements on rails that pay the network fee count toward `F_i`;
  fee-waived settlements are tagged and excluded;
* `MIN_TICKET = 100 USD/month`, `C_CAP = max(6, ceil(1.5 x p90))` of
  trailing-quarter client counts (any constant near it if governance prefers;
  `cap_policy.md` prices the choice, including the ceiling's decay);
* the score is computed off the value path and posted on chain with a bond
  (`PostShares`), together with the event set it was computed from.

### 3. Share map

```
share_i = floor((1 - BURN) · score_i / Σ_j score_j)
remainder -> burn
```

Properties the implementation must enforce (all tested in this repository):

1. `Σ share_i ≤ 1`;
1a. no orchestrator holds more than `SHARE_CAP = 35%` of the stream; the excess is
   re-allocated to the uncapped orchestrators in proportion to their share, so a
   single buyer cannot take the stream by outspending honest demand;
2. only live orchestrators receive a share;
3. no pair contributes to two orchestrators;
4. a share below `DUST = 0.01%` is zeroed;
5. no live orchestrator loses more than `STEP = 20%` of its previous share in
   one quarter, funded only from what other orchestrators gained.

`PostShares` is accepted only if the SRA's own recomputation matches the posted
map. A 2-day challenge window allows anyone to contest a posted map with a bond;
an upheld challenge cancels the map and pays the challenger from the proposer's
bond.

### 4. Attribution event (FRC companion)

```
event Attributed(oid, payer, operator, volumeUsd, feeUsd, epoch)
```

Emitted by the indexer when it binds a settlement to an orchestrator. Every
field is re-derivable from Filecoin Pay `RailSettled` events; the event exists so
that an on-chain observer can audit a quarter without the indexer.

### 5. Transition

```
plan: 0% -> 25% -> 50% -> 75% -> 100%   (one step per quarter)
map(q) = (1 - plan) · map_phase1(q) + plan · map_phase2(q)
```

* an orchestrator whose Phase 1 share is below `DUST` keeps that share for two
  quarters;
* no payout is reduced by more than `STEP` in any single quarter (see §3.5);
* `w2` and the stream schedule are untouched: the change is inside the service
  stream only.

### 6. Parameters

| name | initial | changeable by |
| --- | --- | --- |
| `BOND_FLOOR` | 5,000 USD equivalent | SRA Governance, timelocked |
| `κ` | 1.0 | SRA Governance, timelocked |
| `MIN_TICKET` | 100 USD/month | SRA Governance, timelocked |
| `C_CAP` | `max(6, ceil(1.5 x p90))` of trailing-quarter client counts | SRA Governance, timelocked |
| `W` | 90 days | FIP |
| `DUST` | 0.01% | FIP |
| `STEP` | 20% | FIP |
| `BURN` | 0.1% | FIP |

## Rationale

* **Why not keep FPV.** Volume is recoverable capital; only the fee is lost.
  At a 50 bps fee a dollar of fee buys 200 dollars of score. A wash trader took
  54% of the stream in the simulation and broke even on a 71k USD/quarter
  stream.
* **Why not fee burn alone.** With a uniform fee rate, fee burn and volume are
  the same share. Fee burn matters only where a rail waives the fee; there it is
  the only metric that does not count unpayable volume.
* **Why client count is capped and multiplied.** Count alone is cheap to Sybil
  (40 minimum-ticket clients took 20% of the stream in the simulation). Capped
  and combined with fees and retention, the same attacker falls to 10% and must
  keep every client paying for months.
* **Why a bond, not a vote.** A bond is the amount at risk if the share is
  bought and then lost; it is legible and it is re-quoted every quarter.
* **Why burn a slashed share.** Paying it to the challenger would make
  accusation profitable and invite collusive prosecution.

## Backwards compatibility

* Phase 1 orchestrators keep their payouts through the blend; none falls by more
  than `STEP` per quarter.
* `SplitRule` remains the Phase 1 rule and is used for the Phase 1 half of the
  blend.
* f02, `SetShares`, `Claim` and the payable tables are unchanged from FIP-0118.
* Address replacement (`ReplaceAddress`) moves the pairs, not the history.

## Test cases

The reference model and its tests are in this repository:

1. pair uniqueness, bond floor, exit and slash (`sra/tests/test_registry.py`);
2. map invariants: sum, dust, per-quarter floor, blend endpoints;
3. indexer agreement: the same events produce the same map by two paths
   (`sra/tests/test_indexer.py`);
4. randomised operation order: 100 seeds × 80 operations.

## Security considerations

* A wrong `PostShares` costs the proposer its bond; the SRA's own recomputation
  is the arbiter, so a compromised poster cannot move the map.
* Self-dealing is priced (fees burned, retention required) rather than proven;
  the narrow deterministic slash case (payer funded by the orchestrator's bond
  address) is deliberately conservative.
* A cartel with genuine external demand is indistinguishable from success; the
  mechanism addresses rings that pay only themselves.
* Fee-waived rails must be excluded from `F_i`, or the fee term stops
  discriminating.
* **The pool needs a gate against honest demand, and this draft does not have one.**
  `results/gate.md` measures the attacker's break-even stream beside the honest fee
  base: the ratio is 0.49x at a 40% cap, 0.70x at 12% and 0.84x at 6%, and doubling
  demand leaves it at 0.51x. A bond cannot close it (`results/bond_cap.md`: the bond
  length moves the capital locked and leaves the break-even unchanged). A FIP that
  adopts this design should add `P_open <= k x F_honest`, and this draft does:
  `GATE_K` is a parameter (`SPEC.md` §7) with a *re-quote rule*, not a constant —
  `sra/sim/gatepolicy.py` floors the measured ratio to a 0.05 step (0.45 at the 40%
  cap, 0.70 at 12%, 0.80 at 6% on the default population), caps it at 0.9, and
  expires the quote after 90 days so it is remeasured with the same attribution that
  scores the map (`results/gate_policy.md`). A draft that keeps `k` fixed is quoting
  a measurement from the day it was taken.
* **The bond's months are not a Sybil defence.** `results/bond.md` computes the
  break-even detection latency: at `bond = 3 x the share's payout` it is 3.00 months
  at every stream size, so the rule deters only an attack caught inside one quarter.
  The parameter should be `L95 detection latency / capture probability`, or the same
  strength as a rolling reserve that forfeits on proof.

## Copyright

Copyright and related rights waived via CC0.
