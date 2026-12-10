# sra-orchestrators — permissionless admission and a share metric that costs money to fake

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
sra/tests/     invariant suite, randomised ops, indexer agreement (18 tests)
sra/results/   generated tables
```

## Headline numbers

Eight quarters, five honest orchestrators, one attacker, 50 bps fee rate.
Break-even pool = the service-stream size at which the attack starts to pay.

| metric | attacker share (wash) | break-even pool (wash) |
| --- | --- | --- |
| FPV (today) | 54% | $71k/quarter |
| fee burn | 54% | $71k/quarter |
| client count | 0.6% | $6.1M/quarter (but 20% vs Sybil) |
| **composite** | **5.2%** | **$735k/quarter** |

And the honest side: migrating from FPV to the composite moves the largest
honest orchestrator from 16% to 33% of the stream while the wash trader falls
from 54% to 5%, in four steps of 25% with a 20% per-quarter floor.

## Run it

No dependencies, Python 3.10+.

```bash
python3 -m unittest discover -s sra/tests -t .   # 18 tests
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

## Limits

Off-chain attribution stays off the value path (a wrong map costs the proposer
its bond). No production contracts, no governance vote — out of scope per the
RFP.

MIT.
