# Milestones and deliverables

Request: **12,000 USDC**, 12 weeks, three milestones. Public, reproducible work;
no production contracts and no governance vote (out of scope per the RFP).

## M1 — Specification v1 and the registry model (weeks 1–4, 4,000 USDC)

* `SPEC.md` v1: registration/bond/slashing, pair ownership, the score, scoring
  and challenge flow, residual governance, the Phase 1 → 2 transition, the FIP
  contents.
* `sra/sim/registry.py` + `sra/tests/`: pair uniqueness, bond floor, share-map
  invariants, the per-quarter floor, the blend; randomised tests in CI.
* `ATTACKS.md` v1 with the wash/Sybil/cartel model and the break-even table.
* Acceptance: CI green from a clean clone; a reviewer can break an invariant in
  a fork and see a test fail; every RFP bullet has a section in SPEC.md.

## M2 — Attribution interface and economic simulation (weeks 5–8, 4,000 USDC)

* Draft FRC text for `Attributed(...)`: fields, recomputation rules, fee-waiver
  tagging, `ReplaceAddress` semantics.
  **Written** (`FRC-DRAFT.md`): the event with ABI types and encoding, the six
  recomputation steps (including "resolve the binding at the settlement epoch, never
  at the head"), the fee-waiver rule, a table that answers every `ReplaceAddress`
  question (history does not move; the pair moves from the next epoch; a replacement
  cannot target a bound pair), six refusals by name, the consumer rules, the parameter
  table with who may change each one, the calibration run's own numbers, and four open
  questions. It still needs to be opened upstream, which is an action under the
  project's name.
* A reference indexer that rebuilds the share map for a quarter from Filecoin
  Pay settlement events on Calibration, with the raw events committed.
  **Front end delivered** (`sra/sim/logdecode.py`: `RailCreated`/`RailSettled`
  decoded from raw logs, split mismatches and unknown rails refused with
  reasons) and a run of it (`scripts/calibration_run.py` →
  `results/calibration.md`, raw events in `results/calibration_logs.jsonl`).
  The logs are synthesised because Calibration was reset; reading a real range
  needs an archive endpoint and a block range, not new code.
* An optimising attacker (chooses spend per quarter, including splitting across
  identities), honest demand growth and churn, and sensitivity over fee rate,
  ticket size, client cap, bond floor, EMA half-life and stream size.
* A study of the client cap itself (`sra/sim/cap.py`, `results/cap_policy.md`):
  absolute vs median-relative vs percentile-relative, with the honest
  distortion each one causes — the SPEC's open parameter turned into a
  decision.
* A report with every figure reproducible from committed scripts.
  **Index done** (`report/RESULTS.md`): one row per figure with the command that regenerates
  it, plus the section the acceptance names — where the model is wrong. It is checked, not
  written once: `sra/tests/test_results_index.py` fails if a file in `results/` or
  `sra/results/` has no row, or if a row's command does not resolve.
* Acceptance: the indexer's map matches the model's on the same events; the
  report states where the model is wrong.

## M3 — FIP draft, red team, handover (weeks 9–12, 4,000 USDC)

* `FIP-DRAFT.md` a core contributor can adopt: registry, parameters, `SetShares`
  calls, transition plan and floor, migration guarantees.
* A red-team pass with an explicit adversary budget per attack and the parameter
  change that closes it (`REDTEAM.md`: ten budgets, four honest gaps).
* Two independent reviews with published responses.
  **AI review done** (`review/AI-REVIEW.md`): six findings, each with its measurement — the
  refundable bond makes the `$5,000` floor inert (0.00–0.10 months at any stream size), the
  gate is the load-bearing control the draft lacked ($166/day break-even against $335/day of
  honest fees at a 40% cap), the bond is a capital ceiling at scale rather than a deterrent at
  the margin, the percentile client cap moves with a thin quarter, the calibration map is
  rebuilt from synthesised logs, and `ReplaceAddress` needed a table rather than a sentence.
  Four changed documents or the recommendation; two were already stated. **The external
  (human) review is not here and is not claimed.**
* ~~A one-page decision brief~~ — **written** (`DECISION-BRIEF.md`: bond, gate, migration, what could go wrong); a 30-minute walkthrough recording sits with it
  covering the bond floor and the migration plan.
* Acceptance: a reader who has not seen this repository can implement the
  registry and the map from the FIP draft alone.
