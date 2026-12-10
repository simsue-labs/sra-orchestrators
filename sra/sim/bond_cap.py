"""Does a bond proportional to the weight change the attacker's best response?

`cap.py` charges every identity the same `BOND = $5,000` and a quarterly carrying
cost of 2.5% on it. `bond.py` shows that a fixed bond is the wrong shape: a bond of
`months x share` is what the SPEC intends, and it is the only version whose size
tracks what the attack is worth. This module puts that shape into the same model
so the two questions can be answered with one grid search:

* what does the attacker's best response become when the bond is proportional to
  the share each identity wins, instead of a flat $5,000?
* how far does the stream have to grow before the attack breaks even — the
  `break-even pool` that `cap.py` reports for the flat bond?

The bond is charged as a *carrying cost* (`cost_of_capital` per quarter on the
bond it must lock), not as a loss: a refundable bond that is never slashed costs
its opportunity cost, which is the assumption the rest of the model already makes.
That is deliberately generous to the defence's opponents: if a proportional bond
does not move the break-even pool even as a carrying cost, it will not move it as a
refundable deposit either.

Run: python3 -m sra.sim.bond_cap
"""

from __future__ import annotations

import json

from .bond import BOND_FLOOR, RollingReserve, SpecBond
from .cap import (BOND, BOND_RATE_Q, CLIENT_COST, FEE_GRID, MAX_IDENTITIES,
                  SHARE_CAP, attacker_best_response, break_even_pool,
                  composite, honest_population, honest_scores, share_map)

QUARTER_DAYS = 90


def _bond_for(policy, pool_per_quarter: float, share: float) -> float:
    """The bond `policy` demands for an identity holding `share` of the pool.

    The pool is quarterly and `bond.py` prices months, so the monthly stream is
    `pool / 3` and a share of it is the monthly payout the bond covers.
    """
    monthly_share_usd = pool_per_quarter / 3.0 * share
    if policy is None:
        return BOND
    if isinstance(policy, RollingReserve):
        return max(policy.floor, policy.months * monthly_share_usd)
    return max(policy.floor, policy.months * monthly_share_usd)


def best_response_with_bond(population: list[dict], cap: int, pool_per_quarter: float,
                            policy=None, max_identities: int = MAX_IDENTITIES,
                            cost_of_capital: float = BOND_RATE_Q) -> dict:
    """The same grid search as `cap.attacker_best_response`, with the bond sized
    from the share each identity wins. `policy=None` reproduces the flat bond."""
    h_scores = honest_scores(population, cap)
    best = {"profit": -1e18, "share": 0.0, "spend": 0.0, "bond": 0.0,
            "identities": 0, "clients": 0, "fees": 0.0}
    max_clients = min(cap, 200)
    for n_id in range(1, max_identities + 1):
        for clients in range(1, max_clients + 1):
            upkeep = n_id * clients * CLIENT_COST
            for fees in FEE_GRID:
                one = composite(fees, float(clients), 0.0, cap)
                shares = share_map(h_scores + [one] * n_id)
                share = sum(shares[len(h_scores):])
                per_identity = share / n_id
                bond = _bond_for(policy, pool_per_quarter, per_identity)
                carry = n_id * bond * cost_of_capital
                profit = share * pool_per_quarter - fees * n_id - upkeep - carry
                if profit > best["profit"]:
                    best = {"profit": profit, "share": share,
                            "spend": fees * n_id + upkeep + carry,
                            "bond": bond, "identities": n_id,
                            "clients": clients, "fees": fees}
    return best


def break_even_with_bond(population: list[dict], cap: int, policy=None,
                         hi: float = 20_000_000.0, cost_of_capital: float = BOND_RATE_Q) -> float:
    lo = 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if best_response_with_bond(population, cap, mid, policy,
                                   cost_of_capital=cost_of_capital)["profit"] >= 0:
            hi = mid
        else:
            lo = mid
    return hi


def report() -> str:
    pop = honest_population()
    policies = (None, SpecBond(3, BOND_FLOOR), RollingReserve(6, BOND_FLOOR),
                SpecBond(12, BOND_FLOOR))
    flat = break_even_pool(pop, 40)
    lines = ["| bond shape | carry 2.5%/qtr (model's own rate) | carry 10%/qtr | vs flat (at 10%/qtr) "
             "| bond the best response must lock at a $4.3M pool |",
             "| --- | --- | --- | --- | --- |"]
    for pol in policies:
        be_low = break_even_with_bond(pop, 40, pol, cost_of_capital=BOND_RATE_Q)
        be_high = break_even_with_bond(pop, 40, pol, cost_of_capital=0.10)
        name = "flat $5,000" if pol is None else f"{pol.name} {pol.months:g} months"
        br = best_response_with_bond(pop, 40, 4_300_000, pol, cost_of_capital=0.10)
        lines.append(f"| {name} | ${be_low:,.0f} | ${be_high:,.0f} | {be_high / flat:.3f}x "
                     f"| ${br['bond']:,.0f} ({br['share']:.1%} over {br['identities']} identities) |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
