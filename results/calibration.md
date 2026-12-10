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
| h2 | 72,000 | 360 | 40 | 100% | 35.70% |
| h3 | 600,000 | 3,000 | 1 | 100% | 29.20% |

## Refusals, with the reason kept

- block 9999, log 0: rail 101 at 9999:0: settled 1000 != net 900 + commission 50 + network 40

## What a share costs the party buying it

| orchestrator | fees $/day | share | $/day per 1% of share |
| --- | --- | --- | --- |
| h1 | 2.25 | 35.0% | 0.06 |
| h2 | 3.00 | 35.7% | 0.08 |
| h3 | 25.00 | 29.2% | 0.86 |

For h1 the fees are paid by its clients: an honest operator spends nothing to earn
its share, so h1's row is a reference, not an attack. The attack rows are h2 and h3,
where the same party funds the flow. h2 is 40 keys paying exactly the minimum
ticket: it out-earns 25 honest clients while spending $360 over the quarter, which
makes its $/day per 1% about a twentieth of the wash payer's. The composite's client term is what
makes breadth cheap, and nothing in the mechanism prices breadth against the size of
the stream it is competing for. This is the same weakness RFP 5's attribution run
found in its own minimum ticket, and it is why both designs need either a ticket
indexed to the stream's value or an absolute floor under a share.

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
