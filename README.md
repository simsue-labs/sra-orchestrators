# sra-orchestrators — permissionless admission and a share metric that costs money to fake

**One line:** what an SRA orchestrator may earn should cost money to fake — a bonded registry, a composite share metric and a deterministic attribution path for Filecoin's FIP-0118 Phase 2.

**60-second start** (no dependencies, Python 3.10+): `python3 -m unittest discover -s sra/tests -t .` → `126 tests OK`; then `python3 -m sra.sim.cap` → `results/cap_policy.md`.

**Read next:** [DECISION-BRIEF.md](DECISION-BRIEF.md) (one page for governance: the two parameters that carry the design) · [REVIEWER.md](REVIEWER.md) (every claim → file → command in five minutes) · [FIP-DRAFT.md](FIP-DRAFT.md).

Response to **Filecoin Public Goods Funding, R&D RFP 4: Permissionless
Orchestrators in the SRA (FIP-0118 Phase 2)**.

Phase 2 opens orchestrator registration but leaves an off-chain judgement in
the value path: telling genuine demand from self-dealing. This repository
specifies what replaces it — a bonded registry, a composite share metric, a
deterministic attribution interface — and simulates the attack economics.

```
SPEC.md        registry, bond, metric, scoring, transition, FIP contents
ATTACKS.md     wash, Sybil, cartel, slashing and transition gaming, with numbers
FIP-DRAFT.md   a FIP a core contributor can adopt: registry, metric, map, migration
sra/sim/       the registry and share-map model (exact fixed point)
sra/tests/     invariant suite, randomised ops, indexer agreement, cap, bond, gate, gate re-quote, the documents' own citations, and the numbers those documents quote (126 tests)
sra/results/   generated tables
REVIEWER.md    the ten commands that reproduce every number
REDTEAM.md     an adversary budget per attack, and what is not closed
```

## Headline numbers

Eight quarters, five honest orchestrators, one attacker, 50 bps fee rate.
Break-even pool = the service-stream size at which the attack starts to pay.

With a profit-maximising attacker and the 35% per-orchestrator cap
(`results/adaptive.md`):

| metric | break-even stream/quarter | max attacker share |
| --- | --- | --- |
| FPV / fee burn | $30.6k | 50% (before the cap binds) |
| client count | $237 | 20% |
| composite | $4.3k | 35% |

The cap, not the metric, bounds the share; the metric sets the price. The
client cap is therefore modelled rather than assumed (`results/cap_policy.md`,
`sra/sim/cap.py`): against a long-tail honest population (40 orchestrators,
median 2 clients, p90 8) a cap quoted as `ceil(1.5 x p90)` lifts the attack
break-even from $14.9k to $21.2k per quarter while clipping 8.5% of honest
score, whereas "twice the median" lifts it to $25.2k but clips 19.7% and moves
8 points of the stream off the largest honest orchestrator. The model also
shows the 35% per-orchestrator cap is not a bound on an attacker that splits
into identities: the bond, not the cap, is what limits splitting.

And the honest side: migrating from FPV to the composite moves the largest
honest orchestrator from 16% to 33% of the stream while the wash trader falls
from 54% to 5%, in four steps of 25% with a 20% per-quarter floor.

## Run it

No dependencies, Python 3.10+.

```bash
python3 -m unittest discover -s sra/tests -t .   # 126 tests
python3 scripts/bond_run.py                      # results/bond.md
python3 -m sra.sim.run                           # writes sra/results/
```

The reference indexer (`sra/sim/indexer.py`) turns settlement events into the
same per-orchestrator flows the registry scores; a test asserts the two paths
agree, which is the M2 acceptance criterion in miniature.

## What is deliberately not claimed

* A fee-burn metric equals FPV while the fee rate is uniform; the composite's
  work is done by the client floor, the ticket floor and retention.
* Client count alone is cheap to Sybil; it must be capped and combined.
* A cartel with genuine external demand is not distinguishable from success.
* The bond floor has to be re-quoted as FIL moves; that is left as an open
  parameter, not hidden.

## Mutation check

A suite that cannot fail proves nothing. `python3 scripts/mutation_check.py` applies one mutant at a
time to a guardrail or the indexer, runs the suite that must notice, and restores the source:

| mutant | what it breaks | caught by |
|---|---|---|
| `bond-floor-ignored` | an under-bonded orchestrator is admitted | `test_registry` |
| `pair-reused` | one payer pair backs two identities (Sybil) | `test_registry` |
| `retention-follows-arrival` | a shuffled replay changes retention and the map | `test_indexer` |
| `replayed-page-counted-twice` | a re-sent page after a reorg doubles volume and fees | `test_indexer` |

Last run 2026-12-11: 4/4 caught (one further mutant is declared equivalent).

## Limits

Off-chain attribution stays off the value path (a wrong map costs the proposer
its bond). No production contracts, no governance vote — out of scope per the
RFP.

MIT.

**Interface draft:** `FRC-DRAFT.md` — the `Attributed` event, the map's recomputation
rules, and `ReplaceAddress` semantics, written for a reader who has not seen this
repository.

**Reviews:** `review/AI-REVIEW.md` — six findings with their measurements and the
responses; the external human review is the one M3 item not claimed.

**Figures:** `report/RESULTS.md` indexes every figure with the command that regenerates it
(`sra/tests/test_results_index.py` keeps the index complete).
