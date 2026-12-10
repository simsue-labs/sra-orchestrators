"""Best-response attacker for the orchestrator share map.

`run.py` fixes the attacker's flow. This module lets it choose: for each
candidate metric it finds the spend that maximises `share(pool) - spend`, and
reports the share, the profit and the pool size at which the attack breaks even.

Why the answer is not a single number: the attacker's best response depends on
how large the service stream is, and the stream's size is exactly what SRA
Governance controls through `w2`. The table is the decision aid.

Run: python3 -m sra.sim.adaptive
"""

from __future__ import annotations

import json
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "results"

FEE = 0.005
QUARTER_DAYS = 90
TICKET = 100.0
# Cost of keeping one counted client for a quarter: it must settle the minimum
# ticket every month, and the fee on that is what the attacker loses.
CLIENT_COST = TICKET * FEE * 3
CLIENT_CAP = 40
SHARE_CAP = 0.35

# Honest demand in the reference environment, per quarter ($335/day of fees).
HONEST = {"fees": 335.0 * QUARTER_DAYS, "clients": 157.0,
          "volume": 335.0 * QUARTER_DAYS / FEE, "retention": 0.6}


def honest_score(metric: str) -> float:
    if metric == "fpv":
        return HONEST["volume"]
    if metric == "fees":
        return HONEST["fees"]
    if metric == "clients":
        return HONEST["clients"]
    return (HONEST["fees"] ** 0.5) * (min(HONEST["clients"], CLIENT_CAP) ** 0.5) * (1 + HONEST["retention"])


def attack_score(metric: str, fees: float, clients: float) -> float:
    if metric == "fpv":
        return fees / FEE
    if metric == "fees":
        return fees
    if metric == "clients":
        return clients
    return (max(fees, 0.0) ** 0.5) * (min(clients, CLIENT_CAP) ** 0.5)


def best_response(metric: str, pool_per_quarter: float) -> dict:
    """Grid search: the attacker picks client keys and fee spend together."""
    h = honest_score(metric)
    best = {"profit": -1e18, "spend": 0.0, "share": 0.0}
    fee_grid = [0.0, 10.0, 30.0, 100.0, 300.0, 1_000.0, 3_000.0, 10_000.0,
                30_000.0, 100_000.0, 300_000.0, 1_000_000.0]
    for clients in range(1, CLIENT_CAP + 1):
        upkeep = clients * CLIENT_COST
        for fees in fee_grid:
            s = attack_score(metric, fees, float(clients))
            share = s / (s + h) if s + h > 0 else 0.0
            profit = min(share, SHARE_CAP) * pool_per_quarter - fees - upkeep
            if profit > best["profit"]:
                best = {"profit": profit, "spend": fees + upkeep, "share": share}
    return best


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for metric in ("fpv", "fees", "clients", "composite"):
        row = {"metric": metric, "honest_score": round(honest_score(metric), 1)}
        # break-even pool: smallest stream size at which the best response is >= 0
        lo, hi = 0.0, 5_000_000.0
        for _ in range(30):
            mid = (lo + hi) / 2
            br = best_response(metric, mid)
            if br["profit"] >= 0:
                hi = mid
            else:
                lo = mid
        row["break_even_pool_per_quarter"] = round(hi, 0)
        for pool in (10_000, 70_000, 100_000, 735_000):
            br = best_response(metric, pool)
            row[f"pool_{pool}"] = {"share": round(br["share"], 3),
                                   "spend": round(br["spend"], 1),
                                   "profit": round(br["profit"], 1)}
        rows.append(row)
    (OUT / "adaptive.json").write_text(json.dumps(rows, indent=2))

    lines = ["# Best-response attacker by stream size", "",
             "Honest demand: $335/day fees, 157 paying clients, 0.6 retention. "
             "Each cell is the profit-maximising attack at that quarterly stream size.", "",
             "| metric | break-even stream/quarter | profit at $10k | at $70k | at $100k | at $735k |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        cells = []
        for pool in (10_000, 70_000, 100_000, 735_000):
            c = r[f"pool_{pool}"]
            cells.append(f"${c['profit']:,.0f} ({c['share']:.0%})")
        lines.append(f"| {r['metric']} | ${r['break_even_pool_per_quarter']:,.0f} | "
                     + " | ".join(cells) + " |")
    lines += ["", "Parentheses: the share the attacker reaches at that stream size.", ""]
    (OUT / "adaptive.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
