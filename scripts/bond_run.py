"""Write `results/bond.md`: the SPEC bond measured as a deterrent.

Run from the repository root: python3 scripts/bond_run.py
The file is committed, and CI fails if a rerun changes it (the same rule the
calibration run follows).
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sra.sim import bond  # noqa: E402

HEADER = """# The bond, measured as a deterrent (RFP 4)

SPEC.md §2 sets the admission bond at `max($5,000, 3 months of the share it
buys)`. The calibration run prices the *capital* that bond locks; it cannot say
whether the bond stops a Sybil, because a posted bond is refundable. This run
answers the deterrent question and, in doing so, finds the SPEC number inert.

The unit is the **break-even detection latency**: the months a Sybil may operate
before a challenge proves it, at which the loss of the bond equals the profit it
earned. A policy deters only an attack that is caught faster than that. The
figures use the friendliest possible assumption for the defence — capture with
probability 1.0 at the moment of the challenge — so every profit below is a
lower bound.

"""


def table(capture: float = 1.0) -> str:
    out = [f"Capture probability {capture:.0%} at detection.",
           "",
           "| stream $/day | share | policy | bond $ | net $/month | break-even latency (mo) "
           "| net at L=1 | net at L=3 | net at L=6 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    policies = (bond.FlatBond(1_000), bond.SpecBond(3, 5_000), bond.RollingReserve(6, 5_000))
    for stream in (1_000, 10_000, 100_000):
        for policy in policies:
            share = bond.SHARE_CAP
            cells = [bond.attack_cycle(policy, stream, share, lat, capture_prob=capture)
                     for lat in (1, 3, 6)]
            out.append(
                f"| {stream:,} | {share:.0%} | {policy.name} "
                f"| {policy.bond_usd(stream, share):,.0f} "
                f"| {bond.net_monthly(stream, share):,.0f} "
                f"| {policy.breakeven_latency_months(stream, share):,.2f} "
                + "| " + " | ".join(f"{c['cycle_net_usd']:,.0f}" for c in cells) + " |")
    return "\n".join(out)


BODY = """
## What the numbers say

1. **A flat $1,000 bond deters nothing.** At $100k/day its break-even latency is
   under four hours: a Sybil that is caught within a day still nets over a
   million dollars in the first month. This is the model's current
   `min_bond=1,000`; it is not a defence at any stream size the RFP cares about.

2. **The SPEC bond's strength is exactly its month count, and nothing else.** At
   `bond = 3 x monthly income` and `net ~ income` (the fee burn for a full key
   swarm is $60 a month against a 35% share of any stream worth having), the
   break-even latency is 3.00 months at $1k, $10k and $100k a day alike. The
   policy therefore deters only an attack caught inside one quarter — and the
   share map settles quarterly, so one quarter is the *minimum* realistic
   detection time, not the maximum.

3. **At exactly the break-even latency, only the fee burn separates the two.**
   The reserve row at L=6 nets -$360 at every stream size, which is $60 x 6: the
   bond and the profit cancel and what is left is the attack's own spend. That
   is the whole of the deterrent at the break-even point, and it is why the
   month count has to be set from measured detection latency rather than from a
   round number.

4. **A capture probability below 1 weakens the policy linearly.** The expected
   loss is `p x bond`, so the effective break-even latency is `p x months`. A
   policy that is 3 months at certain capture is 1.5 months at 50% capture; at
   50% capture, a 6-month reserve is 3 months and a 3-month bond is 1.5.

## What the FIP should say instead

Replace `max($5,000, 3 months of share)` with a rule whose length is derived:

```
bond = max($5,000, L95 x monthly_share / p_capture)
L95   = the 95th percentile months from a Sybil's first settlement to a proven
        challenge (measured from the challenge record, not assumed)
```

or, equivalently and without locking capital, a **rolling reserve**: hold back
`H = L95 / p_capture` months of share payouts and forfeit the holdback on proof.
The reserve is the same strength by construction (its break-even latency equals
its holdback) and it costs the honest operator working capital instead of a
posted bond. Both carry the honest burden below:

| stream $/day | share | 3-month bond (today) | 6-month reserve | honest carry at 10%/yr, 6-month reserve |
| --- | --- | --- | --- | --- |
"""


def burden_table() -> str:
    out = []
    for stream in (1_000, 10_000, 100_000):
        for share in (0.02, 0.10, bond.SHARE_CAP):
            spec = bond.honest_burden(bond.SpecBond(3, 5_000), stream, share)
            res = bond.honest_burden(bond.RollingReserve(6, 5_000), stream, share)
            out.append(f"| {stream:,} | {share:.0%} | ${spec['bond_usd']:,.0f} "
                       f"| ${res['bond_usd']:,.0f} | ${res['carry_cost_usd_per_month']:,.0f}/mo "
                       f"({res['share_of_monthly_revenue_pct']}% of revenue) |")
    return "\n".join(out)


CAPITAL = """
## What a balance sheet can buy

The bond is refundable, so it is not a cost — but it is a *ceiling*. Under
`bond = 3 months of the share's payout`, capital `K` holds at most
`K / (3 x 30 x stream)`, so the 35% per-stream cap is no longer the binding limit
for anyone without a large balance sheet:

"""
CAPITAL_TAIL = """
Two things follow. First, the bond *does* do work as a ceiling: a $10,000 balance
sheet holds 11% of a $1k/day stream and only 0.11% of a $100k/day one, so a single
actor cannot buy a big stream without capital proportional to it. Second, it does
**not** work as a deterrent, because the return on that capital is large and the
capital comes back: 11% of a $1k/day stream nets $3,273 a month on $10,000 posted
-- about 33% a month, or 4x a year -- and the same ratio holds at every size. A
refundable bond with a 400%/year return is a business, not a barrier; what an
attacker cannot do is grow the *pool*, and that is the gate's job (SPEC 7.2).
"""

TAIL = """
The 6-month reserve costs an honest orchestrator 6 months of receivables whether
it serves 2% of the stream or 35% — the burden is proportional, so it does not
exclude the small operator the RFP is meant to admit, but it is real working
capital and must be stated in the FIP rather than discovered by the first
operator who joins.

## Reproduce

```
python3 scripts/bond_run.py       # rewrites this file
python3 -m unittest sra.tests.test_bond   # 19 tests on the model
```
"""


def capital_table() -> str:
    """What a given balance sheet can buy, under the SPEC bond."""
    out = ["| capital | stream $/day | max share | bond posted | net $/month | capped by the 35% rule |",
           "| --- | --- | --- | --- | --- | --- |"]
    for capital in (10_000, 50_000, 250_000, 1_000_000):
        for stream in (1_000, 10_000, 100_000):
            c = bond.capital_buys(bond.SpecBond(3, 5_000), stream, capital)
            out.append(f"| ${capital:,} | {stream:,} | {c['max_share']:.2%} "
                       f"| ${c['bond_posted_usd']:,.0f} | ${c['net_usd_per_month']:,.0f} "
                       f"| {'yes' if c['capped_by_stream'] else 'no'} |")
    return "\n".join(out)


def main() -> None:
    path = pathlib.Path(__file__).resolve().parent.parent / "results" / "bond.md"
    text = (HEADER + table(1.0) + "\n\n" + table(0.5) + "\n" + BODY
            + burden_table() + "\n" + CAPITAL + "\n" + capital_table() + "\n" + CAPITAL_TAIL + "\n" + TAIL)
    path.write_text(text)
    print("wrote", path, len(text), "chars")


if __name__ == "__main__":
    main()
