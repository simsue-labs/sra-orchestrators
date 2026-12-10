"""The quarterly re-quote for the pool gate: `P_open <= k x F_honest`.

`results/gate.md` measures what the gate has to be *today*. This module is the rule
that keeps it true a quarter later, because `k` is not a constant: it moves with the
cap the draft chooses (0.49x at 40%, 0.70x at 12%, 0.84x at 6% on the default
population), with demand (0.51x when clients double), and with the tail's shape
(0.45–0.91). A FIP that writes "k = 0.5" and never re-quotes is quoting a measurement
from the day it was taken.

Three decisions are made here, and each is a decision a reviewer can check:

* **`k` rounds down, never up.** `k` above the break-even ratio is a design that pays
  the attack; rounding to the nearest step could round up, so the quote floors to a
  `0.05` step. The cost of flooring is honest payout, so the quote is the *widest*
  gate that keeps the attack at or below zero, not the narrowest one that is safe.
* **there is a ceiling, not a floor.** Above `0.9` the measurement stops being a gate
  and becomes "pay out nearly what honest demand pays", which is the design paying for
  weight it did not create; `k` is capped there and the draft has to say which attack
  it accepted. A floor of 0 would starve honest operators, and the quote never reaches
  it: the ratio stays above 0.4 across every population measured in `results/gate.md`.
* **the quote expires.** `QUOTE_PERIOD_DAYS` is one quarter, the same period the share
  map settles in, so a gate re-quote always coincides with a scoring round. Past that
  the quote is stale and `due` says so.

The re-quote is not a formula applied to an old number: it re-runs `gate4.gate_ratio`
against the *current* attribution (`cap.py`'s population, or a measured one), which is
why this module takes a population rather than a saved ratio.
"""

from __future__ import annotations

from .cap import QUARTER_DAYS
from .gate4 import gate_ratio, honest_fee_base

GATE_CEILING = 0.9
GATE_STEP = 0.05
QUOTE_PERIOD_DAYS = 90


def _check_cap(cap: int) -> None:
    if not isinstance(cap, int) or isinstance(cap, bool):
        raise TypeError("the cap is an integer percentage")
    if cap <= 0 or cap > 100:
        raise ValueError("a cap outside 1..100 percent cannot gate anything")


def recommended_k(population: list[dict], cap: int) -> float:
    """The widest gate that keeps the attack at or below break-even, floored to a step."""
    _check_cap(cap)
    ratio = gate_ratio(population, cap)
    if ratio <= 0:
        raise ValueError("a non-positive ratio means the model is inverted; re-derive it")
    # floor to the step: 0.49 -> 0.45. Rounding up would re-open the attack.
    stepped = int(ratio / GATE_STEP) * GATE_STEP
    return round(min(GATE_CEILING, max(GATE_STEP, stepped)), 4)


def requote(population: list[dict], cap: int, *, measured_on: str | None = None,
            as_of: str | None = None) -> dict:
    """One quarter's gate, with the money it leaves in the envelope and its expiry.

    `measured_on` and `as_of` are ISO dates (`YYYY-MM-DD`); the expiry is measured
    against `as_of`, defaulting to `measured_on` (a fresh quote is not stale).
    """
    _check_cap(cap)
    ratio = gate_ratio(population, cap)
    base_quarter = honest_fee_base(population)
    k = recommended_k(population, cap)
    out = {
        "cap_pct": cap,
        "measured_ratio": round(ratio, 3),
        "recommended_k": k,
        "gate_usd_per_quarter": round(k * base_quarter, 2),
        "gate_usd_per_day": round(k * base_quarter / QUARTER_DAYS, 2),
        "honest_fees_per_quarter": round(base_quarter, 2),
        "ceiling_applied": k >= GATE_CEILING and ratio > GATE_CEILING,
        "measured_on": measured_on,
        "as_of": as_of or measured_on,
    }
    if measured_on:
        out.update(staleness(measured_on, out["as_of"]))
    return out


def staleness(measured_on: str, as_of: str) -> dict:
    """Whether a quote is still inside its quarter."""
    from datetime import date

    start = date.fromisoformat(measured_on)
    now = date.fromisoformat(as_of)
    age = (now - start).days
    if age < 0:
        raise ValueError("a quote cannot be measured after it is used")
    return {
        "age_days": age,
        "period_days": QUOTE_PERIOD_DAYS,
        "due": age >= QUOTE_PERIOD_DAYS,
        "days_remaining": max(0, QUOTE_PERIOD_DAYS - age),
    }


def compare_quotes(previous: dict, current: dict) -> dict:
    """What moved between two quarters, and whether the gate has to tighten."""
    ratio_delta = round(current["measured_ratio"] - previous["measured_ratio"], 3)
    k_delta = round(current["recommended_k"] - previous["recommended_k"], 4)
    if ratio_delta > 0:
        action = "tighten"      # the attack pays in a bigger pool than last quarter
    elif ratio_delta < 0:
        action = "relax"        # measured under a weaker attacker; widen honestly
    else:
        action = "hold"
    return {
        "ratio_delta": ratio_delta,
        "k_delta": k_delta,
        "action": action,
        "gate_usd_per_day_delta": round(
            current["gate_usd_per_day"] - previous["gate_usd_per_day"], 2),
    }


def report(populations: dict[str, list[dict]], caps=(6, 12, 40)) -> str:
    """The table a FIP cites: what `k` is for each population and cap."""
    lines = [
        "| population | cap | break-even ratio | quoted `k` | gate $/day | honest fees $/day |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, pop in populations.items():
        for cap in caps:
            q = requote(pop, cap)
            lines.append(
                f"| {name} | {cap}% | {q['measured_ratio']:.2f} | **{q['recommended_k']:.2f}** "
                f"| ${q['gate_usd_per_day']:,.0f} | ${q['honest_fees_per_quarter'] / QUARTER_DAYS:,.0f} |")
    return "\n".join(lines)
