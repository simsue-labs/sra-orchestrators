"""Write `results/bond_cap.md`: the bond's length moves the capital, not the profit.

Run from the repository root: python3 scripts/bond_cap_run.py
Committed; CI fails if a rerun changes it.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sra.sim.bond_cap import report  # noqa: E402
from sra.sim.cap import honest_population  # noqa: E402
from sra.sim.bond import SpecBond  # noqa: E402
from sra.sim.bond_cap import best_response_with_bond, break_even_with_bond  # noqa: E402

HEADER = """# The bond's length moves the capital, not the profit (RFP 4)

`results/bond.md` measures the bond as a deterrent on a single stream's arithmetic.
`results/adaptive.md` and `results/cap_policy.md` measure the attacker's best
response on the honest population, but with a flat `BOND = $5,000`. This run puts
the SPEC's proportional bond (`months x the share's payout`) into that same grid
search, so the two models answer one question together: **does making the bond
proportional change when the attack pays?**

"""


def body() -> str:
    pop = honest_population()
    rows = []
    for months in (3, 6, 12):
        be = break_even_with_bond(pop, 40, SpecBond(months, 5_000))
        br = best_response_with_bond(pop, 40, be, SpecBond(months, 5_000))
        rows.append(f"| {months} | ${be:,.0f} | {br['share']:.2%} | ${br['bond']:,.0f} |")
    table = "\n".join(rows)

    return report() + f"""

At the break-even pool the three lengths produce the same number, and the reason is
the same in each row: the attack that pays at the margin is a *small* one, and a
small share never earns past the $5,000 floor, so every policy collapses to the
same floor exactly where the economics are decided.

| bond months | break-even pool | share the best response takes | bond it must lock |
| --- | --- | --- | --- |
{table}

## What follows

1. **The length is not a profitability lever.** A proportional bond changes what an
   attacker must lock at a large pool ($391,821 at 3 months, $1,567,282 at 12 for the
   same 72.9% at a $4.3M pool) but leaves the break-even pool unchanged, because the
   floor dominates near it. Only a loss — a slash with real probability, or a reserve
   that is never paid — changes the profitability, which is why
   `results/bond.md` computes the strength as `bond / net_monthly`.
2. **The carrying cost is the only cost a refundable bond imposes**, and the model's
   own 2.5% a quarter is 10x too small to matter: at 10% a quarter the break-even
   pool rises 1.77x for every shape alike, still without separating them.
3. **So the bond's job is to bound one actor's weight**, which
   `sra/sim/registry.py::ShareBond` now enforces, and the profitability question is
   the gate's (the gate table in the sibling RFP 5 repository; SPEC §7.2 here). A FIP that sizes the
   bond as if it were the defence will be sizing the wrong parameter.

## Reproduce

```
python3 scripts/bond_cap_run.py                    # rewrites this file
python3 -m unittest sra.tests.test_bond            # 23 tests
```
"""


def main() -> None:
    path = ROOT / "results" / "bond_cap.md"
    text = HEADER + body()
    path.write_text(text)
    print("wrote", path, len(text), "chars")


if __name__ == "__main__":
    main()
