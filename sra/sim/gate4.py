"""RFP 4 has no pool gate. This measures what that costs, in the model's own numbers.

`cap.py` reports the stream size at which the attacker's best response breaks even
(`break_even_pool`). That number is only meaningful next to the honest fee base:
if the attack pays when the pool is *below* what the honest operators already pay,
no bond or cap parameter rescues the design, because the attacker is being paid out
of demand it did not create.

So the ratio `break_even_pool / F_honest` is the design's own statement of the gate
it is missing. RFP 5 states that gate explicitly (`P_open <= F_honest` or tighter,
`f02/results/gate.md`); this module asks whether RFP 4 can do without one, and the
answer is no: at a 40% cap the attack pays at **half** the honest fee base, and
tightening the cap moves the ratio the wrong way for the defence — the same
inversion RFP 5 found, because a smaller weight costs the attacker less.

Two reasons the ratio sits below 1 here and not in fee-linear arithmetic: the
composite's `sqrt(fees)` gives a full key swarm a client advantage (0.625x on the
fees it must burn against a 25-client honest remainder), and `cap.py`'s attacker
may split across eight identities, which cuts the spend for a given total weight.
"""

from __future__ import annotations

from .cap import QUARTER_DAYS, break_even_pool, honest_population


def honest_fee_base(population: list[dict]) -> float:
    """Verified fees the honest operators pay over one quarter."""
    return sum(p["fees"] for p in population)


def gate_ratio(population: list[dict], cap: int) -> float:
    """`break_even_pool / F_honest`: above this the attack pays; below it does not.

    A number of 1.0 would mean the design is safe exactly when the pool never
    exceeds what honest demand pays. A number below 1 means the pool has to be
    *smaller* than honest demand before the attack stops — i.e. the design pays an
    attacker out of the honest base.
    """
    base = honest_fee_base(population)
    if base <= 0:
        raise ValueError("an honest population with no fees cannot gate anything")
    return break_even_pool(population, cap) / base


def implied_gate(population: list[dict], cap: int) -> dict:
    """The gate RFP 4 would have to state, in dollars and as a share of F_honest."""
    ratio = gate_ratio(population, cap)
    base = honest_fee_base(population)
    return {
        "cap_pct": cap * 100 // 100,
        "honest_fees_per_quarter": round(base, 2),
        "honest_fees_per_day": round(base / QUARTER_DAYS, 2),
        "break_even_pool_per_quarter": round(ratio * base, 2),
        "break_even_pool_per_day": round(ratio * base / QUARTER_DAYS, 2),
        "gate_ratio": round(ratio, 3),
        "gate_dollars_per_day": round(ratio * base / QUARTER_DAYS, 2),
    }


def population_variants() -> dict[str, list[dict]]:
    """Four honest populations: shape and size, so one draw cannot carry it.

    `honest_population` normalises fees to `total_fees`, so a variant that only
    changes the median keeps the fee base and tests the *shape*; the 2x variant
    scales clients and fees together and tests whether the ratio is a fraction of
    demand or a dollar figure that scale moves.
    """
    return {
        "default (40 orch, median 4, $335/day)": honest_population(),
        "thin tail (median 2, same fees)": honest_population(median=2.0),
        "wide tail (median 8, same fees)": honest_population(median=8.0),
        "2x demand (314 clients, $670/day)": honest_population(total_clients=314,
                                                               total_fees=670.0 * QUARTER_DAYS),
        "long tail (120 orch)": honest_population(n=120),
    }


def report(caps: tuple[int, ...] = (6, 12, 40)) -> str:
    lines = ["| population | cap | honest fees $/day | break-even pool $/day | gate the attack needs |",
             "| --- | --- | --- | --- | --- |"]
    for name, pop in population_variants().items():
        for cap in caps:
            g = implied_gate(pop, cap)
            lines.append(
                f"| {name} | {cap}% | ${g['honest_fees_per_day']:,.0f} "
                f"| ${g['break_even_pool_per_day']:,.0f} "
                f"| `P_open <= {g['gate_ratio']:.2f} x F_honest` |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
