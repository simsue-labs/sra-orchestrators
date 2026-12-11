# Red team: what an adversary buys for its budget

M3 asks for an explicit adversary budget per attack and the parameter change
that closes it. This is that pass, written against the code in this repository:
each row names the budget, the measured result, the mechanism that closes it,
and the test that fails if the mechanism is removed. Where nothing closes it,
the row says so.

All figures are quarterly and come from `sra/sim/adaptive.py` (aggregate model)
and `sra/sim/cap.py` (long-tail population, multi-identity attacker); the pool
is the service stream, and the attacker's profit is what it keeps after fees,
client upkeep and bond carry.

## Budgets

| # | attack | budget | result | closed by | test |
| --- | --- | --- | --- | --- | --- |
| 1 | wash fees to buy share | $30k/q of fee burn | break-even stream $30.6k on the fee metric; $71k→$735k of stream needed to make it pay versus FPV | `sqrt(F)`, fee burn, pool size | `test_profit_monotone_in_stream_size` |
| 2 | 40 minimum-ticket client keys | $180/q of client fees ($60 a month) | break-even stream **$237/q** on a clients-only metric — not viable alone | `C_CAP`, `MIN_TICKET`, composite | `test_cap_is_an_upper_bound` |
| 3 | composite, one identity | $4.3k/q (aggregate model) | reaches the 35% per-orchestrator cap at a $4.3k/q stream | 35% share cap, `C_CAP` | `test_share_cap_binds` |
| 4 | composite, eight identities | $70k/q stream, ~$13.6k/q spend | **33%** of the stream at the constant cap; **23%** under `ceil(1.5×p90)` | bond carry ($5,000 × 8 × 2.5%), p90 cap | `test_splitting_is_allowed_and_used` |
| 5 | composite, eight identities, big pool | $735k/q stream | **43–78%** of the stream depending on the cap: the share cap does *not* bound a splitter | nothing fully; see "What is not closed" | `test_tighter_cap_raises_the_break_even_stream` |
| 6 | client Sybil under a median-based cap | $180/q | cap of 6 clips 19.7% of honest score and moves 8 points off the largest honest orchestrator — the attacker is not the only one paying | rejected in favour of p90 | `test_large_orchestrator_loses_when_cap_is_low` |
| 7 | post a wrong share map | bond | a wrong map loses gas and its bond; the SRA accepts the first map that matches its own recomputation | bond, 2-day challenge, recompute | `test_pair_is_unique` |
| 8 | buy a pair already bound | — | `register` refuses a pair owned by another orchestrator | pair uniqueness | `test_pair_is_unique` |
| 9 | leave to erase history | — | a participant with non-void expenses cannot leave, so paid/owed still reconcile | `MILESTONES` M1, registry exit rule | `test_exit_releases_pairs` |
| 10 | transition gaming (hold FPV gains) | — | four quarterly steps of 25% with a 20% per-quarter floor | blend schedule | `test_blend_never_exceeds` |
| 11 | replay events out of order (reorg, backfill) | none | retention used to read 0% when a payer's latest event arrived first, which would have lowered an honest share | min/max first- and last-seen epochs | `test_event_order_does_not_change_the_flows` |

## What is not closed, and what would close it

1. **A well-funded splitter at a large pool.** At $735k/quarter, eight identities
   hold 43–78% of the stream. Nothing in the registry stops an attacker with
   that budget: the share cap is per orchestrator, the bond carry is small next
   to the prize, and the cap on client credit only slows it. What would close it:
   an identity-level admission cost that scales with the pool (a bond quoted as
   a fraction of the stream, not a constant), and a client-overlap rule that
   refuses to count the same payer under two identities. Both are parameter and
   FRC work, not code that exists here.
2. **Cartel behaviour.** Two orchestrators can split payers between them and
   both stay under the 35% cap while coordinating prices. The model treats them
   as independent. A cross-identity correlation test on payer graphs would be the
   first instrument; it is not implemented.
3. **Attribution integrity.** The indexer is a reference implementation over
   raw `RailSettled` logs decoded by `sra/sim/logdecode.py` (fixtures in
`results/calibration_logs.jsonl`). It has not read an *archived* Calibration
range, because the reset removed it, so
   an attribution bug would currently be found by the challenge window, not by
   this repository.
4. **Bond staleness.** `BOND_FLOOR` is a constant; a violent FIL price move
   makes it stale. A per-epoch re-quote is left open in SPEC §7.

## How to re-run this pass

```
python3 -m sra.sim.adaptive     # rows 1-3
python3 -m sra.sim.cap          # rows 4-6 and the honest-distortion column
python3 -m unittest discover -s sra/tests
```

The red team is a document, not a proof: it lists what was measured and where
the measurement stops. A reviewer who disagrees with a number can regenerate it
and point at the line.
