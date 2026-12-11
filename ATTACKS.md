# Attack analysis

Numbers come from `python3 -m sra.sim.run` (eight quarters, five honest
orchestrators, one attacker, fee rate 50 bps). The run's service stream is
$10k/quarter on purpose: at that size *no* attack pays, so the interesting
column is **break-even pool** — the stream size at which the attack starts to
pay. That is the number governance should compare against the stream the
network actually runs.

With the per-orchestrator cap (35%) in place and a profit-maximising attacker
(`sra/sim/adaptive.py`), the question changes: the cap bounds what an attacker
can *hold*, so the metric only changes what a unit of share *costs*. Measured
against an honest base of $335/day of fees and 157 paying clients:

| metric | break-even stream (per quarter) | profit at $70k | profit at $735k |
| --- | --- | --- | --- |
| FPV (today) | **$30,602** | +$7,433 (25% share) | +$227,248 (50%) |
| fee burn | $30,602 (same as FPV) | +$7,433 | +$227,248 |
| client count | **$237** | +$14,153 (20%) | +$149,179 (20%) |
| composite | **$4,326** | +$8,468 (16%) | +$227,205 (35%) |

Three readings, and one of them argues against the design.

1. **The cap is the dominant defence.** It bounds an attacker at 35% no matter
   which metric is used; without it the best response bought 95% of the stream.
2. **Client count alone is the weakest metric** — break-even at $237 per quarter,
   because forty minimum-ticket keys cost $180 a quarter in fees ($60 a month). It is not a
   candidate by itself.
3. **The composite's client term is too cheap when the honest base is large.**
   Against 157 honest clients, forty keys take 20% of the client term for very
   little money, so the composite's break-even ($4.3k in the aggregate model)
   is *better for the attacker* than the fee metric's ($30.6k). Modelling the
   cap itself (`results/cap_policy.md`) shows the fix is narrower than "make it
   relative": a 1.5x p90 cap raises the attack break-even from $14.9k to $21.2k
   while clipping 8.5% of honest score, whereas a 2x median cap raises it to
   $25.2k but clips 19.7% and moves 8 points of the stream off the largest
   honest orchestrator. The trade is reported rather than tuned away.

## 1. Wash trading

A self-payer settles volume `V` and gets `V` back; the loss is the fee `φV`.
Under FPV the score is `V`, so a dollar of fee buys `1/φ = 200` dollars of
score. Under the composite the marginal dollar buys less (`sqrt`), and the
client term does not move at all: one self-payer is one client. Cost of the cap
rises from `$71k/quarter of stream` to `$735k/quarter`.

**Mitigations that do real work:** `sqrt(F)`, `C_CAP`, `MIN_TICKET`, the bond
floor, and the fact that fees are burned rather than recycled to the attacker.

## 2. Sybil orchestrators and Sybil clients

* **Orchestrator Sybil.** A pair belongs to exactly one orchestrator, so a Sybil
  set needs *distinct payers* with real settlements. Each extra orchestrator
  locks another bond and earns nothing until it has its own paying clients.
* **Client Sybil.** Splitting one payer into `n` keys multiplies the client term
  by `sqrt(n)` but costs `n × MIN_TICKET × φ` per month; `C_CAP` bounds `n` per
  identity. The simulation's Sybil attacker takes 10% of the stream under the
  composite and breaks even only on a $60k/quarter stream — and it must keep 40
  clients paying every month to stay there.
* **Splitting the orchestrator, not the client.** A per-orchestrator cap is not
  a bound on a multi-identity attacker: the best response in `cap_policy.md`
  splits into eight identities and holds 23-52% of a $70k/quarter stream. The
  binding cost is the bond ($5,000 locked per identity, carried at 10% APR in
  the model) plus each identity's own paying clients, not the share cap.

## 3. Cartel

Several orchestrators pay each other's clients. The ring's share under FPV is
31%; under the composite 9%, because the same fee money is split across more
clients than the cap allows to compound. The ring pays fees on every leg, and a
member that stops paying loses retention first, then share.

Residual risk: a ring with genuine external demand is a successful group of
orchestrators and is supposed to be paid. What the mechanism prevents is a ring
that pays only itself.

## 4. Scorer collusion and proposal games

There is no discretionary scorer to bribe. The map is a pure function of
settlement events; a proposer that posts a different map is ignored by the SRA's
own recomputation and loses bond on an upheld challenge. Collusion would have to
happen in the data — that is the wash/cartel case, priced above.

## 5. Slashing griefing

A false accusation costs the challenger its bond if the challenge is not upheld,
and an upheld challenge pays the challenger from the proposer's bond — not from
the slashed orchestrator's share, which goes to burn. So an accuser cannot
profit from the share of the accused, only from a correct proof.

## 6. Transition gaming

During the four-quarter blend an attacker's FPV share decays step by step
(54% → 42% → 30% → 18% → 5%). Two properties matter:

* the blend cannot be front-run, because `plan(q)` is fixed in the FIP and the
  map is recomputed from settlements, not from the attacker's behaviour;
* the per-quarter floor protects incumbents (no more than a 20% relative drop in
  one quarter) and is funded only from what others gained, so it cannot be used
  to dilute a second incumbent.

An attacker that ramps wash volume during the blend still pays the fee every
month and still ends at the composite share; it buys a higher interim share at a
known price, which is the definition of a priced attack rather than a free one.

## 7. What this does not fix

* an orchestrator with real external demand is indistinguishable from an honest
  one, and should be;
* if every Filecoin Pay rail becomes fee-free, the fee term stops discriminating
  and the bond floor plus `MIN_TICKET` carry the design;
* the service stream's real size is unknown to me; the break-even table is the
  input governance needs to set the bond floor.
