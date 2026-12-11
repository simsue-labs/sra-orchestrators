"""Rebuild a share map from raw logs, and commit the logs.

    python3 scripts/calibration_run.py

Writes:

    results/calibration_logs.jsonl   the raw events the run read (one JSON per line)
    results/calibration.md           what was read, what was refused, the share map

The chain is synthesised because Calibration was reset: the settlement range this
RFP points at is gone, and an archive endpoint is a budget item, not a code
change. What is real here is the *format* — the logs are ABI-encoded with the
contract's own event shapes and the same decoder that reads them would read an
archived range. The run therefore proves the decoding and the agreement between
two independent paths (logs -> model, and modelled events -> model), not the
economics of any particular month on Calibration.
"""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sra.sim.indexer import Settled, apply, index  # noqa: E402
from sra.sim.logdecode import (EPOCHS_PER_DAY, RailCreated, RailSettled, encode_log,  # noqa: E402
                               to_settled)
from sra.sim.pricing import report as pricing_report  # noqa: E402
from sra.sim.registry import Registry  # noqa: E402

RESULTS = ROOT / "results"
USDC = "0x" + "cd" * 20
FEE_RATE = 0.005
DAYS = 120


def addr(tag: str) -> str:
    return "0x" + (tag * 40)[:40]


CLIENTS_A = [addr(f"{i:02x}a0") for i in range(25)]
CLIENTS_B = [addr(f"{i:02x}b0") for i in range(40)]
WASHER = addr("ee")


def build_logs() -> list[dict]:
    logs: list[dict] = []
    rails = []

    def create(rail_id: int, payer: str, side: str, block: int) -> None:
        rails.append((rail_id, payer, side))
        logs.append(encode_log(RailCreated(
            rail_id=rail_id, payer=payer, payee=side, token=USDC, operator=side,
            validator=side, commission_rate_bps=25, block_number=block, log_index=rail_id,
        )))

    def settle(rail_id: int, day: int, usd: float, block: int) -> None:
        gross = int(round(usd * 1_000_000))
        network = gross // 200                       # NETWORK_FEE_DENOMINATOR = 200
        commission = (gross - network) * 25 // 10_000
        logs.append(encode_log(RailSettled(
            rail_id=rail_id, total_settled=gross, net_payee=gross - network - commission,
            operator_commission=commission, network_fee=network,
            settled_up_to=day * EPOCHS_PER_DAY, block_number=block, log_index=rail_id,
        )))

    rid = 100
    # h1: 25 honest clients, $120 a week each, all 120 days
    for c in CLIENTS_A:
        rid += 1
        create(rid, c, addr("01"), block=1)
        for day in range(0, DAYS, 7):
            settle(rid, day + (rid % 7), 120.0, block=10 + day)
    # h2: 40 keys at exactly the minimum ticket, one owner
    for c in CLIENTS_B:
        rid += 1
        create(rid, c, addr("02"), block=2)
        for day in range(0, DAYS, 7):
            settle(rid, day + (rid % 7), 100.0, block=11 + day)
    # h3: a wash payer, self-operator, daily
    rid += 1
    create(rid, WASHER, WASHER, block=3)
    for day in range(0, DAYS):
        settle(rid, day, 5_000.0, block=12 + day)

    # A rail nobody bound (the service stream settles too).
    rid += 1
    logs.append(encode_log(RailCreated(
        rail_id=rid, payer=addr("cc"), payee=addr("cc"), token=USDC, operator=addr("cc"),
        validator="0x" + "00" * 20, commission_rate_bps=0, block_number=4, log_index=rid)))
    for day in range(0, DAYS, 7):
        settle(rid, day, 40.0, block=13 + day)

    # One settlement that lies about its own split.
    bad = encode_log(RailSettled(
        rail_id=101, total_settled=1_000, net_payee=900, operator_commission=50,
        network_fee=40, settled_up_to=DAYS * EPOCHS_PER_DAY, block_number=9_999, log_index=0))
    logs.append(bad)
    return logs


def modelled() -> list[Settled]:
    """The same economics, expressed as the model's own events (the second path)."""
    out: list[Settled] = []
    for i, c in enumerate(CLIENTS_A):
        for day in range(0, DAYS, 7):
            out.append(Settled(c, addr("01"), 120.0, day + ((100 + i + 1) % 7)))
    for i, c in enumerate(CLIENTS_B):
        for day in range(0, DAYS, 7):
            out.append(Settled(c, addr("02"), 100.0, day + ((100 + 25 + i + 1) % 7)))
    for day in range(0, DAYS):
        out.append(Settled(WASHER, WASHER, 5_000.0, day))
    return out


def run() -> dict:
    logs = build_logs()
    evs, refused = to_settled(logs)
    reg = Registry(min_bond=1_000)
    reg.register("h1", 1_000, [(c, addr("01")) for c in CLIENTS_A], 0)
    reg.register("h2", 1_000, [(c, addr("02")) for c in CLIENTS_B], 0)
    reg.register("h3", 1_000, [(WASHER, WASHER)], 0)
    apply(index(evs, reg, FEE_RATE), reg)

    reg2 = Registry(min_bond=1_000)
    reg2.register("h1", 1_000, [(c, addr("01")) for c in CLIENTS_A], 0)
    reg2.register("h2", 1_000, [(c, addr("02")) for c in CLIENTS_B], 0)
    reg2.register("h3", 1_000, [(WASHER, WASHER)], 0)
    apply(index(modelled(), reg2, FEE_RATE), reg2)

    metrics = {}
    for metric in ("fpv", "fees", "clients", "composite"):
        metrics[metric] = {oid: reg.shares(metric).get(oid, 0) / 1e18
                           for oid in ("h1", "h2", "h3")}
    agree = all(reg.shares(m) == reg2.shares(m) for m in ("fpv", "fees", "clients", "composite"))
    return {
        "logs": len(logs),
        "events": len(evs),
        "refused": [{"block": r.block_number, "log": r.log_index, "reason": r.reason}
                    for r in refused],
        "orchestrators": {oid: {"volume_usd": round(o.volume, 2), "fees_usd": round(o.fees, 2),
                                "clients": o.clients, "retention": round(o.retention, 3)}
                          for oid, o in reg.orchestrators.items()},
        "shares": metrics,
        "two_paths_agree": agree,
    }


def render(out: dict) -> str:
    lines = [
        "# Calibration run: raw logs -> share map",
        "",
        "`python3 scripts/calibration_run.py` regenerates this file and the raw events it",
        "reads (`results/calibration_logs.jsonl`). Calibration was reset, so the range this",
        "RFP points at is gone; the logs here are synthesised, but **ABI-exact** — encoded",
        "with the contract's own event shapes and decoded by the same code that would read an",
        "archived range. What the run establishes is the decoder and the agreement of two",
        "independent paths, not the economics of a particular month.",
        "",
        f"{out['logs']} logs read, {out['events']} settlements scored, "
        f"{len(out['refused'])} refused.",
        "",
        "| orchestrator | volume $ | fees $ | clients | retention | share (composite) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for oid, o in out["orchestrators"].items():
        lines.append(f"| {oid} | {o['volume_usd']:,.0f} | {o['fees_usd']:,.0f} | "
                     f"{o['clients']:.0f} | {o['retention']:.0%} | "
                     f"{out['shares']['composite'][oid]:.2%} |")
    lines += [
        "",
        "## Refusals, with the reason kept",
        "",
    ]
    for r in out["refused"]:
        lines.append(f"- block {r['block']}, log {r['log']}: {r['reason']}")
    if not out["refused"]:
        lines.append("- none")
    # What a share costs the party buying it: its own fee spend over the quarter.
    lines += [
        "",
        "## What a share costs the party buying it",
        "",
        "| orchestrator | fees $/day | share | $/day per 1% of share |",
        "| --- | --- | --- | --- |",
    ]
    for oid, o in out["orchestrators"].items():
        per_day = o["fees_usd"] / DAYS
        share = out["shares"]["composite"][oid]
        lines.append(f"| {oid} | {per_day:,.2f} | {share:.1%} | "
                     f"{per_day / (share * 100) if share else float('inf'):,.2f} |")
    lines += [
        "",
        "For h1 the fees are paid by its clients: an honest operator spends nothing to earn",
        "its share, so h1's row is a reference, not an attack. The attack rows are h2 and h3,",
        "where the same party funds the flow. h2 is 40 keys paying exactly the minimum",
        "ticket: it out-earns 25 honest clients while spending $180 over the quarter, which",
        "makes its $/day per 1% about a twentieth of the wash payer's. The composite's client term is what",
        "makes breadth cheap, and nothing in the mechanism prices breadth against the size of",
        "the stream it is competing for. This is the same weakness RFP 5's attribution run",
        "found in its own minimum ticket, and it is why both designs need either a ticket",
        "indexed to the stream's value or an absolute floor under a share.",
        "",
        "## What would make a share cost what it earns",
        "",
        "`sra/sim/pricing.py` prices the two levers the SPEC exposes — `MIN_TICKET` and the",
        "bond — against the value of the share a single orchestrator may hold (35% of the",
        "stream). The service stream's daily value is not fixed here, so the table is a",
        "function of it:",
        "",
        "| stream $/day | 35% share $/day | ticket that prices 40 clients to the share | "
        "$1,000 bond returns (per month) | bond equal to the share's monthly value |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in pricing_report():
        lines.append(f"| {row['stream_usd_per_day']:,} | {row['capped_share_usd_per_day']:,.0f} | "
                     f"${row['breakeven_ticket_usd_per_month']:,.0f}/month | "
                     f"{row['return_on_min_bond_per_month']:,.1f}x | "
                     f"${row['bond_that_matches_the_share_usd']:,.0f} |")
    lines += [
        "",
        "The ticket that would price the cap is $17.5k a month for a $1k/day stream — a bond,",
        "not a ticket, and it would exclude the honest long tail the RFP is meant to serve. The",
        "bond is the other lever and it is currently the *wrong* one: `min_bond=1,000` returns",
        "10.5x a month on a $1k/day stream and 105x on a $10k/day one. A FIP should make the bond",
        "proportional to the weight it buys — the last column is the anchor where the share no",
        "longer pays for the capital locked to hold it — and stop presenting the ticket as the",
        "Sybil defence. This is the same conclusion the RFP 5 attribution run reached from its",
        "own numbers, independently.",
        "",
        f"## Two independent paths: {'identical' if out['two_paths_agree'] else 'DIVERGED'}",
        "",
        "The same economics written as modelled events and as raw logs produce the same",
        "share map under all four metrics (`fpv`, `fees`, `clients`, `composite`). That is",
        "the M2 acceptance criterion in miniature.",
        "",
        "## What a real run needs",
        "",
        "1. an archive RPC endpoint (the public Calibration node keeps ~2,000 blocks);",
        "2. the `FilecoinPayV1` address and the block range of one quarter;",
        "3. nothing else — the decoder, the conversion and the refusal list are here.",
        "",
        "The two conversion choices a reader should challenge: amounts are assumed to be a",
        "6-decimal USD stablecoin, and epochs are floored to days. Both are stated in",
        "`sra/sim/logdecode.py` rather than hidden in a constant.",
        "",
        "## A cap that was exceeded by 0.7 points",
        "",
        "Fixing the water-fill in `Registry._apply_cap` (a share could be handed back past",
        "its own cap when the excess was redistributed proportionally, and two capped",
        "orchestrators could pass the surplus back and forth) changes two rows above:",
        "h2 now reads 35.00% instead of 35.70%. The cap is what the SPEC promises, so the",
        "earlier row was a model bug, not a looser cap; every ordering and conclusion in",
        "this file is unchanged, and `sra/tests/test_cap.py` now reads the map before the",
        "cap when it asks what the client cap does to one orchestrator's weight.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    out = run()
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "calibration_logs.jsonl").write_text(
        "\n".join(json.dumps(l, sort_keys=True) for l in build_logs()) + "\n")
    (RESULTS / "calibration.md").write_text(render(out))
    print(f"logs {out['logs']} events {out['events']} refused {len(out['refused'])} "
          f"two-paths-agree={out['two_paths_agree']}")
    for oid, share in out["shares"]["composite"].items():
        print(f"  {oid}: {share:.2%}")


if __name__ == "__main__":
    main()
