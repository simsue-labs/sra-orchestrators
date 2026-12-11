#!/usr/bin/env python3
"""Mutation check for the permissionless-orchestrator model.

A suite that cannot fail proves nothing. Each mutant is one plausible bug in an
admission guardrail or the indexer; the check applies it, runs the suite that must
notice, and restores the source afterwards.

This mirrors the criterion in the RFP 4 milestone: a reviewer can weaken a guardrail and
watch a test fail.

Usage: python3 scripts/mutation_check.py [--verbose]
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# name -> (file, old, new, unittest target, expectation, why)
MUTANTS = {
    "bond-floor-ignored": (
        "sra/sim/registry.py",
        '            raise PermissionError(f"bond {bond} below the floor {self.min_bond}")',
        "            pass  # mutant: the bond floor is not enforced",
        "sra.tests.test_registry",
        "caught",
        "an under-bonded orchestrator is admitted",
    ),
    "pair-reused": (
        "sra/sim/registry.py",
        '                raise PermissionError(f"pair {pair} already belongs to {holder}")',
        "                pass  # mutant: one payer pair can back two orchestrators",
        "sra.tests.test_registry",
        "caught",
        "Sybil admission becomes possible (one pair, two identities)",
    ),
    "retention-follows-arrival": (
        "sra/sim/indexer.py",
        "        f.first_seen[e.payer] = e.epoch if first is None else min(first, e.epoch)",
        "        f.first_seen[e.payer] = e.epoch  # mutant: first seen wins over the minimum",
        "sra.tests.test_indexer",
        "caught",
        "a reorg-style shuffled replay changes retention and therefore the map",
    ),
    # A re-sent page must not be new volume: SPEC 4.1 asks that a replay which repeats
    # a range after a reorg produce the same map. Dropping the dedupe doubles it silently.
    "replayed-page-counted-twice": (
        "sra/sim/indexer.py",
        "        if key in seen:\n            continue",
        "        if key in seen:\n            pass  # mutant: a re-sent settlement is counted again",
        "sra.tests.test_indexer",
        "caught",
        "a page delivered twice (reorg re-send, overlapping backfill) doubles volume and fees",
    ),
    # The gate must floor. Rounding to the nearest step turns 0.49 into 0.50, and a k above
    # the break-even ratio is a design that pays the attack (SPEC 7).
    "gate-rounds-up": (
        "sra/sim/gatepolicy.py",
        "    stepped = int(ratio / GATE_STEP) * GATE_STEP",
        "    stepped = round(ratio / GATE_STEP) * GATE_STEP  # mutant: rounds instead of flooring",
        "sra.tests.test_gatepolicy",
        "caught",
        "the published k lands above the break-even ratio and re-opens the attack",
    ),
    # The client cap must bind. Removing it makes the composite score a function of fees and
    # retention only, which is the Sybil door the cap exists to close (SPEC 3.2).
    "client-cap-uncapped": (
        "sra/sim/registry.py",
        "                    * min(max(self.clients, 0.0), float(client_cap)) ** 0.5",
        "                    * max(self.clients, 0.0) ** 0.5  # mutant: the client cap is ignored",
        "sra.tests.test_cap",
        "caught",
        "one orchestrator's share stops being bounded by the quoted client cap",
    ),
    # Withheld share must be burned, never handed to the orchestrators already at the cap:
    # redistribution would reward being capped (SPEC 3.1).
    "cap-redistributes": (
        "sra/sim/registry.py",
        "            recv = [o for o in out if out[o] > 0 and out[o] < cap_for(o)]",
        "            recv = [o for o in out if out[o] > 0]  # mutant: capped orchestrators receive too",
        "sra.tests.test_cap_burn",
        "equivalent",
        "the caller clamps every share to its cap before handing over the excess, so the "
        "capped orchestrators have zero room and adding them to the pool moves nothing",
    ),
}



def run(test: str, verbose: bool = False) -> int:
    return subprocess.run([sys.executable, "-m", "unittest", test], cwd=ROOT,
                          capture_output=not verbose, text=True).returncode


def main() -> int:
    verbose = "--verbose" in sys.argv
    failures = 0
    for name, (path, old, new, test, expectation, why) in MUTANTS.items():
        p = ROOT / path
        backup = p.with_suffix(p.suffix + ".bak")
        src = p.read_text()
        if old not in src:
            print(f"SKIP      {name}: anchor not found in {path}")
            failures += 1
            continue
        shutil.copyfile(p, backup)
        try:
            p.write_text(src.replace(old, new, 1))
            status = run(test, verbose)
        finally:
            shutil.move(backup, p)
        if status != 0 and expectation == "caught":
            print(f"caught      {name}  ({test})")
        elif status == 0 and expectation == "equivalent":
            print(f"equivalent  {name}  — survives as expected: {why}")
        elif status == 0:
            print(f"SURVIVED    {name}  ({test}) — not covered")
            failures += 1
        else:
            print(f"caught      {name}  (unexpected: declared equivalent)")
    if failures:
        print(f"{failures} mutant(s) not caught")
        return 1
    print("mutation check passed: every non-equivalent mutant caught")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
