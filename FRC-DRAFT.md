# FRC-DRAFT — the share map: registry, `Attributed`, and `ReplaceAddress`

**Status:** draft for discussion, not submitted · **Interface version:** 1 · **Reference
implementation:** `sra/sim/logdecode.py` and `sra/sim/registry.py` in this repository ·
**Written against:** Filecoin Pay `FilecoinPayV1` settlement logs.

M2 asks for "draft FRC text for `Attributed(...)`: fields, recomputation rules, fee-waiver
tagging, `ReplaceAddress` semantics". This document is that text, written so that a reader who
has not seen this repository can rebuild the share map from logs alone and get the same
numbers the registry would.

It is deliberately narrower than the sibling RFP 5 draft: that one argues about a stream
table's scoring. This one is about **who a payment belongs to** when the counterparties can be
replaced mid-quarter, which is the part a registry has to get right before any share is
computed.

---

## 1. What has to be recomputable, and why

A Filecoin Pay settlement says a payer's funds moved to a payee, minus a network fee and an
operator commission. It does not say which **orchestrator** the flow belongs to, and it cannot:
a rail is a payment channel and an orchestrator is a business. So the registry publishes a
binding — `(payer, operator) → oid` — and the share map is a function of that binding plus the
settlement logs.

Three properties make the map auditable rather than asserted:

1. **Order-independent.** The same logs, shuffled, paged or partly re-delivered, give the same
   map. (`test_event_order_does_not_change_the_flows` caught a real defect here: retention read
   0% on an out-of-order replay.)
2. **Refusal-visible.** A log the rules cannot score is named and kept for the report, never
   silently dropped: `results/calibration.md` prints the one refused settlement of its run.
3. **Replacement is a move, not a rewrite.** `ReplaceAddress` changes who a pair belongs to from
   a given epoch; it does not move the history those pairs produced before that epoch. §5.

## 2. The event

```solidity
event Attributed(
    uint256 indexed streamId,   // the stream whose envelope the flow counts against
    address indexed payer,      // rail payer
    address operator,           // rail validator (FIP-0118's operator field)
    bytes32 oid,                // registry id: the orchestrator the pair is bound to
    uint256 volumeUsd,          // gross settled volume, 1e-6 USD
    uint256 feeUsd,             // network fee + operator commission, 1e-6 USD
    uint256 clients,            // distinct payers at or above MIN_TICKET in the window
    uint256 epoch               // the epoch the counts are computed at
);
```

| field | type | encoding | meaning, exactly |
| --- | --- | --- | --- |
| `streamId` | `uint256` (indexed) | topic 1 | The stream the flow is attributed to. Streams have a fixed envelope (`P_open`), so this is what the weight is later computed against. |
| `payer` | `address` (indexed) | topic 2 | The rail's payer. The unit a "distinct client" is counted in. |
| `operator` | `address` | data word 0 | The rail's `validator`, falling back to its `operator` when the validator is unset — the same field the binding keys on. |
| `oid` | `bytes32` | data word 1 | The registry id the pair was bound to **at `epoch`**. Not indexed: a consumer that needs to filter by orchestrator joins through the binding table, which is small and public. |
| `volumeUsd` | `uint256` | data word 2 | Σ `totalSettled` over the attributed settlements, 1e-6 USD. Gross: the fee is not subtracted. |
| `feeUsd` | `uint256` | data word 3 | Σ (`networkFee` + `operatorCommission`), 1e-6 USD. A waived settlement contributes **0** — §4. |
| `clients` | `uint256` | data word 4 | Distinct payers at or above `MIN_TICKET` inside the window. Carried explicitly because it is the one number a reader cannot cheaply recompute from aggregates, and because it is the number a Sybil attack aims at. |
| `epoch` | `uint256` | data word 5 | The epoch the window closes at. Two events with the same oid and different `epoch` are different windows and both valid. |

What is absent, deliberately: no weight, no share, no `oid`-level total. A weight is a function
of the whole population and of parameters governance may change at any quarter boundary; putting
it in a log would freeze a policy into history.

## 3. Recomputing the map

Inputs: the Filecoin Pay log range, and the registry's binding events.

1. **Fold the rails** — `RailCreated` and `RailTerminated` in chain order give
   `railId → (payer, payee, token, operator, validator, commissionRateBps, endEpoch)`. A second
   `RailCreated` for one `railId` with a different party set is a contradiction: first writer
   wins, the conflict is reported.
2. **Bind pairs to orchestrators** — the registry holds `(payer, operator) → oid`, published as
   `PostShares`/binding events with an **effective epoch**. A pair bound twice is an error
   unless the second binding is a `ReplaceAddress` (§5).
3. **Score each settlement** — for each `RailSettled` inside the quarter:
   * refuse it if it does not decode or if the amount split disagrees (§6);
   * resolve `railId → pair → oid` **at the settlement's `settledUpTo`**, not at the current
     head, so a later replacement does not retroactively re-attribute it;
   * add `totalSettled` to `V` and (`networkFee + operatorCommission`) to `F`, and track the
     payer for `C`.
4. **Count clients and retention** — `C` counts distinct payers at or above `MIN_TICKET`;
   `R` is the share of those whose first payment predates the retention window and who paid
   again inside the active window. First/last seen are kept over the whole history seen, so a
   long-lived payer is not counted as new after a replay.
5. **Compute the share** — `score = sqrt(F) × sqrt(min(C, C_CAP)) × (1 + R)`; the share is
   `score_i / Σ score_j` with `C_CAP = max(6, ceil(1.5 × p90))` (re-quoted quarterly), then the
   Phase 1 blend and the per-quarter floor (20% of the previous share, funded from gainers).
6. **Emit** one `Attributed` per (oid, payer) pair at `epoch`.

## 4. Fee waivers

A settlement may carry volume at zero fee (a free tier, a waived rail, an operator at zero
commission). The rule is the same as the sibling draft, for the same reason:

* `volumeUsd` counts the volume;
* `feeUsd` adds **0**, and that flow does not count toward `F_i`;
* a consumer must treat volume and fee as independent measurements, never as `fee ≈ rate ×
  volume`.

The registry's economics depend on this: the composite metric's cost to an attacker is its
**fee bill**, and a stream that could mint fee-free volume would have a score it did not pay for.

## 5. `ReplaceAddress` — moves the pair, not the history

`ReplaceAddress` (FIP-0118) lets a party replace the address it controls. In a share map this
is dangerous in exactly one way: if replacement moved history, an orchestrator could absorb
another's past volume, or shed its own bad quarter, by replacing an address. The rule:

| question | answer |
| --- | --- |
| does the pair's past volume move to the new address? | **no.** Volume already attributed to an oid stays with it; the map is a function of `(settlement epoch, binding in force at that epoch)` |
| does a settlement after the replacement count for the new oid? | **yes**, from the replacement's effective epoch |
| what happens to a settlement in the same epoch as the replacement? | the binding in force at the start of that epoch applies; a replacement takes effect at the next epoch, so the answer never depends on log order within a block |
| can a replacement target a pair already bound to another oid? | **no** — that would make the binding ambiguous; the registry refuses and reports it |
| can a pair be replaced twice in one epoch? | **no** — the second is refused with the same reason, and the first stands |
| does the oid's bond follow the replacement? | the bond is the oid's, not the address's, so it stays with the oid; a *new* oid needs a new bond |

The reference implementation keeps bindings as `(pair, oid, from_epoch)` rows and resolves by
epoch, which is what makes the answers above mechanical rather than a convention:
`results/calibration.md` rebuilds the same map from a shuffled replay, and the replacement case
is exercised in `sra/tests/test_registry.py`.

## 6. Refusals, by name

| name | when | why it is not scored |
| --- | --- | --- |
| `split-mismatch` | `totalSettled != netPayee + commission + networkFee` | the settlement disagrees with itself; scoring one side of it would invent money on the other |
| `unknown-rail` | a `RailSettled` for a `railId` with no `RailCreated` | the counterparties are unknown, so the oid cannot be resolved |
| `malformed-log` | a topic of ours with the wrong topic count or data width, or a dirty address word | a log that disagrees with its own shape cannot be read consistently |
| `rail-conflict` | a second `RailCreated` for one `railId` with a different party set | first writer wins; reported so the conflict is visible |
| `pair-bound-twice` | a binding for a pair already bound to a different oid, with no replacement epoch | attribution would depend on iteration order |
| `settled-after-termination` | `settledUpTo > endEpoch` | the rail was not running for that period |

`results/calibration.md` prints the refusals it hit with the block, log index and the reason
string, which is the format a reviewer can diff against their own run.

## 7. What a conformant consumer must do

1. Decode by topic0 = keccak of the signature in §2, **and check the emitter address** — anyone
   can emit any topic.
2. Keep logs keyed by `(blockHash, txHash, logIndex)` so a re-delivery changes nothing and a
   reorg is rolled back rather than double counted.
3. Resolve bindings **at the settlement epoch**, never at the head.
4. Recompute the share itself if it needs one; never accept a weight from an untrusted party.
5. Report refusals by name, and the parameters of §8, with every share it publishes.

## 8. Parameters and who may change them

| parameter | default | changed by |
| --- | --- | --- |
| `MIN_TICKET` | $100 / month | governance (FIP) |
| `C_CAP` | `max(6, ceil(1.5 × p90))`, re-quoted quarterly | governance, from on-chain client counts |
| `GATE_K` | 0.45 at a 40% cap (ceiling 0.9, step 0.05, floored) | governance, quarterly |
| per-quarter floor | 20% of the previous share | governance, and only for Phase 1 |
| retention / active window | 90 / 30 days | governance |

A parameter change takes effect at a quarter boundary, and a consumer must record the boundary
it used: two consumers that disagree about it will publish different shares for the same logs.

## 9. Reference run

`python3 scripts/calibration_run.py` regenerates `results/calibration.md` from
`results/calibration_logs.jsonl`: **1,376 logs read, 1,308 settlements scored, 1 refused**
(`split-mismatch`), and the map it produces has three orchestrators — two at the 35.00% cap and
one at 29.90%. The logs are synthesised (Calibration was reset) but ABI-exact and decoded by the
same code that would read an archived range; what the run establishes is the decoder, the two
independent paths agreeing, and the refusal, not the economics of a particular month.

## 10. Limits, and open questions for the FRC

* **The binding is off-chain today.** `(payer, operator) → oid` is published by the registry; a
  reviewer should say whether it belongs in an event of its own, so the map needs no trusted
  table.
* **Replacement across oids is not modelled.** This draft assumes a replacement keeps the oid.
  A party that replaces an address *and* moves to a new oid is a new bond and a new score; the
  FRC should say so explicitly rather than leave it to the reader.
* **`clients` is carried, not derived.** A consumer that does not trust the writer can recompute
  it from `RailSettled` payers, at the cost of keeping per-payer state; the event exists so that
  a light consumer does not have to.
* **The floor and the blend are Phase 1 mechanics**, not part of the interface; they are in
  `FIP-DRAFT.md` and should not be read as permanent.
