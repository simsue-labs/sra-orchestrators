"""Write `results/gate.md`: the pool gate RFP 4 is missing, in its own numbers.

Run from the repository root: python3 scripts/gate4_run.py
Committed; CI fails if a rerun changes it.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sra.sim.gate4 import (break_even_pool, honest_fee_base,  # noqa: E402
                           honest_population, implied_gate, report, QUARTER_DAYS)

HEADER = """# RFP 4's missing gate

The draft has a bond and a 35% per-stream cap, and `results/adaptive.md` reports the
stream size at which an attacker's best response breaks even. That size means
nothing on its own. Set beside the fees honest operators actually pay, it says
something the draft does not: **the attack pays when the pool is smaller than the
honest fee base**, at every cap the draft might choose. This is the pool gate RFP 5
writes down explicitly in the sibling RFP 5 repository's gate table, and RFP 4 cannot do without it.

"""

BODY = """
## What the numbers say

1. **At the 40% cap the attack pays at 0.49x the honest fee base.** A design that
   pays a 40% share of a pool worth *half* what honest demand pays is paying for
   weight that does not exist. Tightening the cap helps only in dollars: 0.70x at
   12% and 0.84x at 6% — still below 1.
2. **The ratio is a fraction of demand, not a dollar figure.** Doubling clients and
   fees together leaves it at 0.51x, so a bigger SRA market does not outgrow the
   problem; it must gate the pool against demand at every size.
3. **The tail's shape moves it less than the cap does** (0.45–0.91 across four
   populations), which is why the recommendation is a rule, not a number.
4. **The bond cannot substitute**, which `results/bond_cap.md` shows from the other
   side: making the bond proportional moves the capital it locks and leaves the
   break-even pool unchanged.

## What the FIP should add

```
P_open <= k * F_honest          # k <= 0.9 measured here; 0.49 measured at the 40% cap,
                                # quoted as 0.45 by the rule in SPEC 7.4 (results/gate_policy.md)
```

with `k` re-quoted quarterly from the same attribution that scores the map. At the
default population that is $166 a day of envelope behind $335 a day of honest fees;
a draft that pays more must say which attack it has accepted.

The honest caveats, stated so a reviewer does not have to find them: the composite's
client advantage (a full 40-key swarm against a 25-client honest remainder) and
`cap.py`'s permission for one attacker to run eight identities both push the ratio
down, and neither is a measured property of the SRA — they are the model's
assumptions, and they are conservative in the sense that they make the attacker
stronger than a real one may be.

## Reproduce

```
python3 scripts/gate4_run.py                     # rewrites this file
python3 -m unittest sra.tests.test_gate4         # 6 tests
```
"""


def per_cap_table() -> str:
    pop = honest_population()
    base = honest_fee_base(pop)
    lines = ["| cap | honest fees $/day | break-even pool $/day | break-even pool $/quarter | gate |",
             "| --- | --- | --- | --- | --- |"]
    for cap in (6, 12, 40):
        g = implied_gate(pop, cap)
        lines.append(f"| {cap}% | ${g['honest_fees_per_day']:,.0f} "
                     f"| ${g['break_even_pool_per_day']:,.0f} "
                     f"| ${g['break_even_pool_per_quarter']:,.0f} "
                     f"| `P_open <= {g['gate_ratio']:.2f} x F_honest` |")
    return "\n".join(lines)


def main() -> None:
    path = ROOT / "results" / "gate.md"
    text = HEADER + report() + "\n\n" + BODY
    path.write_text(text)
    print("wrote", path, len(text), "chars")


if __name__ == "__main__":
    main()
