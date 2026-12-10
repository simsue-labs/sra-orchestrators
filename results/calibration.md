# Calibration run: raw logs -> share map

`python3 scripts/calibration_run.py` regenerates this file and the raw events it
reads (`results/calibration_logs.jsonl`). Calibration was reset, so the range this
RFP points at is gone; the logs here are synthesised, but **ABI-exact** — encoded
with the contract's own event shapes and decoded by the same code that would read an
archived range. What the run establishes is the decoder and the agreement of two
independent paths, not the economics of a particular month.

1376 logs read, 1308 settlements scored, 1 refused.

| orchestrator | volume $ | fees $ | clients | retention | share (composite) |
| --- | --- | --- | --- | --- | --- |
| h1 | 54,000 | 270 | 25 | 100% | 35.00% |
| h2 | 72,000 | 360 | 40 | 100% | 35.00% |
| h3 | 600,000 | 3,000 | 1 | 100% | 29.90% |

## Refusals, with the reason kept

- block 9999, log 0: rail 101 at 9999:0: settled 1000 != net 900 + commission 50 + network 40

## What a share costs the party buying it

| orchestrator | fees $/day | share | $/day per 1% of share |
| --- | --- | --- | --- |
| h1 | 2.25 | 35.0% | 0.06 |
| h2 | 3.00 | 35.0% | 0.09 |
| h3 | 25.00 | 29.9% | 0.84 |

For h1 the fees are paid by its clients: an honest operator spends nothing to earn
its share, so h1's row is a reference, not an attack. The attack rows are h2 and h3,
where the same party funds the flow. h2 is 40 keys paying exactly the minimum
ticket: it out-earns 25 honest clients while spending $360 over the quarter, which
makes its $/day per 1% about a twentieth of the wash payer's. The composite's client term is what
makes breadth cheap, and nothing in the mechanism prices breadth against the size of
the stream it is competing for. This is the same weakness RFP 5's attribution run
found in its own minimum ticket, and it is why both designs need either a ticket
indexed to the stream's value or an absolute floor under a share.

## What would make a share cost what it earns

`sra/sim/pricing.py` prices the two levers the SPEC exposes — `MIN_TICKET` and the
bond — against the value of the share a single orchestrator may hold (35% of the
stream). The service stream's daily value is not fixed here, so the table is a
function of it:

| stream $/day | 35% share $/day | ticket that prices 40 clients to the share | $1,000 bond returns (per month) | bond equal to the share's monthly value |
| --- | --- | --- | --- | --- |
| 1,000 | 350 | $17,500/month | 10.5x | $10,500 |
| 10,000 | 3,500 | $175,000/month | 105.0x | $105,000 |
| 100,000 | 35,000 | $1,750,000/month | 1,050.0x | $1,050,000 |

The ticket that would price the cap is $17.5k a month for a $1k/day stream — a bond,
not a ticket, and it would exclude the honest long tail the RFP is meant to serve. The
bond is the other lever and it is currently the *wrong* one: `min_bond=1,000` returns
10.5x a month on a $1k/day stream and 105x on a $10k/day one. A FIP should make the bond
proportional to the weight it buys — the last column is the anchor where the share no
longer pays for the capital locked to hold it — and stop presenting the ticket as the
Sybil defence. This is the same conclusion the RFP 5 attribution run reached from its
own numbers, independently.

## Two independent paths: identical

The same economics written as modelled events and as raw logs produce the same
share map under all four metrics (`fpv`, `fees`, `clients`, `composite`). That is
the M2 acceptance criterion in miniature.

## What a real run needs

1. an archive RPC endpoint (the public Calibration node keeps ~2,000 blocks);
2. the `FilecoinPayV1` address and the block range of one quarter;
3. nothing else — the decoder, the conversion and the refusal list are here.

The two conversion choices a reader should challenge: amounts are assumed to be a
6-decimal USD stablecoin, and epochs are floored to days. Both are stated in
`sra/sim/logdecode.py` rather than hidden in a constant.

## A cap that was exceeded by 0.7 points

Fixing the water-fill in `Registry._apply_cap` (a share could be handed back past
its own cap when the excess was redistributed proportionally, and two capped
orchestrators could pass the surplus back and forth) changes two rows above:
h2 now reads 35.00% instead of 35.70%. The cap is what the SPEC promises, so the
earlier row was a model bug, not a looser cap; every ordering and conclusion in
this file is unchanged, and `sra/tests/test_cap.py` now reads the map before the
cap when it asks what the client cap does to one orchestrator's weight.
