# Reviewer's guide — five minutes, eleven commands

This repository is a specification plus a model; nothing here needs a node, a
wallet or a network. Every number in `SPEC.md`, `ATTACKS.md`, `README.md` and
`results/` is produced by the commands below, so a reviewer can reproduce a
claim instead of trusting it.

```
git clone https://github.com/simsue-labs/sra-orchestrators && cd sra-orchestrators
python3 -m unittest discover -s sra/tests       # 126 tests, ~82 s
python3 -m sra.sim.run                          # results/summary.md, optimal.md
python3 -m sra.sim.adaptive                     # results/adaptive.md
python3 -m sra.sim.cap                          # results/cap_policy.md
python3 scripts/calibration_run.py               # results/calibration.md + raw logs
python3 scripts/bond_run.py                      # results/bond.md (the bond as a deterrent)
python3 scripts/bond_cap_run.py                   # results/bond_cap.md (bond vs the attacker grid)
python3 scripts/gate4_run.py                      # results/gate.md (the gate RFP 4 is missing)
python3 scripts/gate_review.py                    # results/gate_policy.md (the gate's quarterly re-quote)
python3 scripts/mutation_check.py               # 3/3 guardrail mutants caught
```

Python 3.11+, standard library only, no install step.

## Where each claim lives

| claim | file | command | expected |
| --- | --- | --- | --- |
| pair uniqueness, bond floor, share-map invariants, 20% quarterly floor | `sra/sim/registry.py`, `sra/tests/test_registry.py` | `unittest` | 18 registry tests pass |
| a wrong map costs its proposer the bond, not the protocol | `SPEC.md` §4, `registry.py::_apply_cap` | `unittest` | `test_shares_sum_to_the_stream` |
| wash trader falls from 54% to 5% as the metric replaces FPV | `results/summary.md` | `sra.sim.run` | same ordering over 8 quarters |
| break-even stream per metric (FPV $30.6k, clients $237, composite $4.3k) | `results/adaptive.md` | `sra.sim.adaptive` | identical table |
| the 35% per-orchestrator cap is not a bound on a splitting attacker | `results/cap_policy.md` §1 | `sra.sim.cap` | 8 identities, 23–52% at $70k |
| `C_CAP = ceil(1.5 x p90)` beats the constant and the median rule | `results/cap_policy.md`, `SPEC.md` §3.2 | `sra.sim.cap` | break-even $21.2k, honest clip 8.5% |
| the registry honours a quoted cap, not just the constant | `sra/sim/registry.py::quote_client_cap` | `unittest` | `test_large_orchestrator_loses_when_cap_is_low` |
| the map is a function of the events, not of their arrival order | `sra/sim/indexer.py` | `unittest` | shuffled replay gives the same flows (100 seeds) |
| the map is rebuilt from **raw logs**, not modelled events | `sra/sim/logdecode.py`, `results/calibration.md` | `scripts/calibration_run.py` | 1,376 logs -> 1,308 settlements, 1 refused by name, same map under all four metrics as the modelled path |
| the decoder reads a log the contract itself emitted | `sra/tests/data/real_logs_sample.jsonl`, `test_logdecode_real.py` | `unittest` | 5 real logs (2 creations, 3 settlements) decode; the split holds on the contract's own numbers |
| a share's price, in the run's own numbers | `results/calibration.md` | `scripts/calibration_run.py` | 40 minimum-ticket keys out-earn 25 honest clients for $180 a quarter |
| the constant cap does not break at ten times the base | `results/cap_policy.md` §2 | `sra.sim.cap` | attacker 8% of $700k |
| the ceiling, not the multiplier, is what ages | `results/cap_policy.md` §3 (growth) | `sra.sim.cap` | at 8x a fixed 40 clips 22.4%, an unclamped quote 6.8% |
| the §2 bond's strength is its length, not its size; a flat $1,000 deters nothing | `results/bond.md`, `sra/sim/bond.py` | `scripts/bond_run.py` | break-even latency 3.00 / 6.00 months for 3-month bond / 6-month reserve, at every stream size |
| RFP 4 pays an attacker even when the pool is half the honest fee base | `results/gate.md`, `sra/sim/gate4.py` | `scripts/gate4_run.py` | 0.49x at 40%, 0.70x at 12%, 0.84x at 6% |
| the gate is a quote with an expiry, not a constant | `results/gate_policy.md`, `sra/sim/gatepolicy.py` | `scripts/gate_review.py` | k = 0.45/0.70/0.80 at 40/12/6%, floored to 0.05, ceiling 0.9, `due` after 90 days |
| a proportional bond moves the capital, not the profitability | `results/bond_cap.md`, `sra/sim/bond_cap.py` | `scripts/bond_cap_run.py` | break-even pool $14,911 for 3/6/12-month bonds alike; $391,821 vs $1,567,282 locked at a $4.3M pool |
| a bond buys at most its share, and the map still stays inside the pool | `sra/sim/registry.py::ShareBond`, `sra/tests/test_bond.py` | `unittest` | 15 bond tests pass |
| FIP a core contributor can adopt | `FIP-DRAFT.md` | — | parameters, calls, migration |
| an adversary budget per attack and what is not closed | `REDTEAM.md` | `sra.sim.adaptive` + `sra.sim.cap` | the rows' numbers reproduce |

## What is finished and what is not

Finished: the specification, the registry model with exact fixed-point
arithmetic, the invariant suite, the attacker models, the cap study, and the FIP
draft.

Not finished, and said so where it matters: the attribution indexer is a
reference implementation with a raw-log front end (`sra/sim/logdecode.py`) and a
committed run (`results/calibration.md`), but the logs it reads are synthesised —
Calibration was reset, so a real range needs an archive endpoint (M2); the honest population in the cap study is a modelled long tail, not
measured SRA data (M2); the migration has not been executed anywhere. `SPEC.md`
§8 lists the limits, and `results/cap_policy.md` records where the cap model
contradicts the draft's earlier guess rather than tuning the guess away.

## Breaking it on purpose

The invariant tests are meant to fail when a design rule is removed. In a fork,
change `Registry._apply_cap` to skip the 35% cap, or let `register` accept a
pair already owned by another orchestrator, and re-run the suite: the failing
test names the rule. That is the acceptance check M1 asks for.
