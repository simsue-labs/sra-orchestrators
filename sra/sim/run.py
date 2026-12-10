"""Quarterly simulation of the Phase 2 orchestrator market.

Question: if admission is permissionless and shares come from a metric, what
does an attacker get for its money, and what happens to the honest
orchestrators while the network migrates off FPV?

Run: python3 -m sra.sim.run
"""

from __future__ import annotations

import json
import pathlib
import sys

from .fixed import SCALE
from .registry import METRICS, Registry, blend

OUT = pathlib.Path(__file__).resolve().parent.parent / "results"
FEE_RATE = 0.005
QUARTER_POOL_USD = 10_000.0
QUARTERS = 8
ATTACK_START = 2
MIN_BOND = 5_000            # USD-equivalent locked per orchestrator


def honest(oid: str, fees: float, clients: float, retention: float) -> dict:
    return {"oid": oid, "volume": fees / FEE_RATE, "fees": fees,
            "clients": clients, "retention": retention}


def build(attack: str | None):
    reg = Registry(min_bond=MIN_BOND)
    honest_set = [honest("h1", 120, 55, 0.8), honest("h2", 90, 40, 0.7),
                  honest("h3", 60, 30, 0.6), honest("h4", 40, 20, 0.5),
                  honest("h5", 25, 12, 0.4)]
    for h in honest_set:
        reg.register(h["oid"], MIN_BOND * 2, [(f"p{h['oid']}x", "op")], 0)
        o = reg.orchestrators[h["oid"]]
        o.volume, o.fees, o.clients, o.retention = h["volume"], h["fees"], h["clients"], h["retention"]

    if attack:
        if attack == "wash":
            fees, clients, volume = 400.0, 1.0, 80_000.0
        elif attack == "sybil":
            fees, clients, volume = 40.0, 40.0, 8_000.0
        elif attack == "cartel":
            fees, clients, volume = 150.0, 8.0, 30_000.0
        else:
            raise ValueError(attack)
        reg.register("attacker", MIN_BOND * 3, [("pa", "oa")], ATTACK_START)
        o = reg.orchestrators["attacker"]
        o.volume, o.fees, o.clients, o.retention = volume, fees, clients, 0.0
    return reg, honest_set


def run(metric: str, attack: str | None) -> dict:
    reg, honest_set = build(attack)
    prev: dict[str, int] = {}
    q = QUARTERS
    shares = reg.shares(metric, prev or None)
    total_honest = sum(shares.get(h["oid"], 0) for h in honest_set)
    atk = shares.get("attacker", 0)

    atk_days = (q - ATTACK_START) * 90 if attack else 0
    atk_cost = (400.0 if attack == "wash" else 40.0 if attack == "sybil" else 150.0) * atk_days
    if attack:
        atk_cost += MIN_BOND * 3
    atk_revenue = (atk / SCALE) * QUARTER_POOL_USD * (q - ATTACK_START)
    # The pool that makes this attack break even, holding the share it wins:
    # a reader can compare it with the service stream the network actually runs.
    break_even_pool = (atk_cost / (q - ATTACK_START) / (atk / SCALE)) if atk else None
    return {
        "break_even_pool_per_quarter": round(break_even_pool, 1) if break_even_pool else None,
        "metric": metric,
        "attack": attack or "none",
        "attacker_share": round(atk / SCALE, 4),
        "honest_share": round(total_honest / SCALE, 4),
        "attacker_revenue_usd": round(atk_revenue, 1),
        "attacker_cost_usd": round(atk_cost, 1),
        "attacker_profit_usd": round(atk_revenue - atk_cost, 1),
        "sum_check": round(sum(shares.values()) / SCALE, 6),
    }


def transition() -> list[dict]:
    """Phase 1 map (FPV) to Phase 2 map (composite) over four quarters."""
    reg, _ = build("wash")
    p1 = reg.shares("fpv")
    p2 = reg.shares("composite")
    rows = []
    for plan in (0, 2500, 5000, 7500, 10_000):
        m = blend(p1, p2, plan)
        rows.append({"plan_bps": plan,
                     "attacker": round(m.get("attacker", 0) / SCALE, 4),
                     "h1": round(m.get("h1", 0) / SCALE, 4),
                     "sum": round(sum(m.values()) / SCALE, 6)})
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [run(m, a) for m in METRICS for a in (None, "wash", "sybil", "cartel")]
    tr = transition()
    (OUT / "orchestrators.json").write_text(json.dumps({"runs": rows, "transition": tr}, indent=2))

    lines = ["# Orchestrator share simulation", "",
             f"{QUARTERS} quarters, service stream ${QUARTER_POOL_USD:.0f}/quarter, "
             f"fee rate {FEE_RATE:.1%}, minimum bond ${MIN_BOND}.", "",
             "| metric | attack | attacker share | honest share | attacker profit (USD) | shares sum |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append(f"| {r['metric']} | {r['attack']} | {r['attacker_share']:.1%} | "
                     f"{r['honest_share']:.1%} | {r['attacker_profit_usd']:.0f} | {r['sum_check']} |")
    lines += ["", "## Phase 1 to Phase 2 transition", "",
              "| plan (bps) | attacker | h1 (largest honest) | sum |",
              "| --- | --- | --- | --- |"]
    for t in tr:
        lines.append(f"| {t['plan_bps']} | {t['attacker']:.1%} | {t['h1']:.1%} | {t['sum']} |")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    for r in rows:
        print(f"{r['metric']:9s} {r['attack']:7s} atk={r['attacker_share']:.2f} "
              f"honest={r['honest_share']:.2f} profit={r['attacker_profit_usd']:.0f}")
    for t in tr:
        print("plan", t["plan_bps"], "atk", t["attacker"], "sum", t["sum"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
