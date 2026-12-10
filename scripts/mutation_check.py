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
