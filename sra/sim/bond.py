"""The bond, measured as a deterrent instead of as a number.

SPEC.md §2 sets the admission bond at ``max(BOND_FLOOR, 3 months of the share
the bond buys)``. `pricing.py` notes that the model runs a flat ``min_bond=1,000``
and that the SPEC figure is 31x higher on a $1k/day stream. Neither number says
whether the bond *stops* a Sybil; it only says how much capital is posted. This
module answers the deterrent question, because posting capital is not a cost:

* the bond is refundable, so locking it costs only its opportunity cost
  (``cost_of_capital``), not its face value;
* what an attacker actually loses is the bond at the moment a challenge proves
  self-dealing, and what they earn is the share every month until then;
* registration is permissionless, so being slashed ends one identity, not the
  attack: the attacker posts a new bond and starts again.

So the one number that decides deterrence is the **detection latency** ``L``:
the months a Sybil operates before a challenge proves it. A policy deters iff
``L x net_monthly < bond``; the break-even latency ``bond / net_monthly`` is the
policy's actual strength, and every figure below is that ratio.

The second finding is what makes the SPEC number inert: at ``bond = 3 x income``
the break-even latency is exactly three months, whatever the stream is worth — so
the SPEC bond only deters an attack that is caught within one quarter of starting.
A **rolling reserve** (a holdback of ``H`` months of share payouts that forfeits
on proof) has break-even latency ``H`` and, unlike a posted bond, its face value
is not capital the attacker can borrow against; it is income they never receive.

All amounts are USD. Nothing here changes a share map; `Registry(share_bond=...)`
is what makes a bond buy a share, and it is off unless asked for.
"""

from __future__ import annotations

from dataclasses import dataclass

SHARE_CAP = 0.35              # per-orchestrator cap (registry.share_cap)
MIN_TICKET = 100.0            # USD per month per counted client
FEE = 0.005                   # network fee on settled volume
SETTLEMENTS_PER_MONTH = 3     # the model's assumption for one client
CLIENT_CAP = 40               # counted clients a Sybil key swarm must fill

BOND_FLOOR = 5_000.0          # SPEC.md §2
SPEC_BOND_MONTHS = 3.0        # SPEC.md §2: 3 months of the share it buys
DEFAULT_COST_OF_CAPITAL = 0.10  # annual, for the opportunity cost of a posted bond


def monthly_income(stream_usd_per_day: float, share: float) -> float:
    """The share's payout in a month, before the fee burn that holds it."""
    if stream_usd_per_day < 0:
        raise ValueError("stream cannot be negative")
    if not 0.0 <= share <= 1.0:
        raise ValueError("share is a fraction of the stream")
    return stream_usd_per_day * share * 30.0


def upkeep_per_month(client_cap: int = CLIENT_CAP, ticket: float = MIN_TICKET,
                     fee: float = FEE, settlements: int = SETTLEMENTS_PER_MONTH) -> float:
    """What a full key swarm burns in network fees to hold the composite score.

    This is the attacker's only *spent* cost, and it does not scale with the
    stream: `client_cap` tickets at `fee` on `settlements` transfers a month.
    """
    return client_cap * ticket * fee * settlements


def net_monthly(stream_usd_per_day: float, share: float, **kw) -> float:
    return monthly_income(stream_usd_per_day, share) - upkeep_per_month(**kw)


# ------------------------------------------------------------------ policies
class BondPolicy:
    """A bond rule: what it asks for, and how long an attack may run for free."""

    name = "policy"

    def bond_usd(self, stream_usd_per_day: float, share: float) -> float:
        raise NotImplementedError

    def refundable(self) -> bool:
        return True

    def breakeven_latency_months(self, stream_usd_per_day: float, share: float,
                                 **kw) -> float:
        """Months of undetected operation that repay the bond. Below this, the
        attack is net-negative when it is caught."""
        net = net_monthly(stream_usd_per_day, share, **kw)
        if net <= 0:
            return float("inf")
        return self.bond_usd(stream_usd_per_day, share) / net

    def deters(self, stream_usd_per_day: float, share: float,
               detection_latency_months: float, **kw) -> bool:
        return detection_latency_months < self.breakeven_latency_months(
            stream_usd_per_day, share, **kw)

    def capital_return_per_month(self, stream_usd_per_day: float, share: float,
                                 cost_of_capital: float = DEFAULT_COST_OF_CAPITAL) -> float:
        """Return on the capital the bond locks, before the bond is at risk.

        A refundable bond that is never slashed does not lose money; its monthly
        cost is `bond x annual rate / 12`. Reporting the gross return next to it
        keeps the honest operator's burden visible.
        """
        bond = self.bond_usd(stream_usd_per_day, share)
        if bond <= 0:
            return float("inf")
        return monthly_income(stream_usd_per_day, share) / bond


@dataclass(frozen=True)
class FlatBond(BondPolicy):
    """What `Registry(min_bond=1_000)` actually is: one number for every share."""

    usd: float = 1_000.0
    name = "flat"

    def bond_usd(self, stream_usd_per_day: float, share: float) -> float:
        return float(self.usd)


@dataclass(frozen=True)
class SpecBond(BondPolicy):
    """SPEC.md §2: `max(floor, months x monthly share)`."""

    months: float = SPEC_BOND_MONTHS
    floor: float = BOND_FLOOR
    name = "spec"

    def bond_usd(self, stream_usd_per_day: float, share: float) -> float:
        return max(self.floor, self.months * monthly_income(stream_usd_per_day, share))


@dataclass(frozen=True)
class RollingReserve(BondPolicy):
    """Hold back `months` of share payouts; the holdback forfeits on proof.

    Unlike a posted bond this is not capital the attacker ever receives, so its
    break-even latency equals the holdback length by construction.
    """

    months: float = 6.0
    floor: float = BOND_FLOOR
    name = "reserve"

    def bond_usd(self, stream_usd_per_day: float, share: float) -> float:
        return max(self.floor, self.months * monthly_income(stream_usd_per_day, share))

    def refundable(self) -> bool:
        return False


# ------------------------------------------------------- the attack, in full
def attack_cycle(policy: BondPolicy, stream_usd_per_day: float, share: float,
                 detection_latency_months: float, capture_prob: float = 1.0,
                 **kw) -> dict:
    """One identity's cycle: run for `L` months, then a challenge lands with
    probability `capture_prob` and takes the bond.

    Returns the expected net of one cycle and its annualised version at the same
    latency (the attacker re-registers, so the cycle repeats). A capture
    probability of 1.0 is the *friendliest* case for the defence; anything less
    strengthens the attacker, so the table is a lower bound on their profit.
    """
    if not 0.0 <= capture_prob <= 1.0:
        raise ValueError("capture_prob is a probability")
    if detection_latency_months <= 0:
        raise ValueError("latency must be positive")
    bond = policy.bond_usd(stream_usd_per_day, share)
    net = net_monthly(stream_usd_per_day, share, **kw)
    per_cycle = net * detection_latency_months - capture_prob * bond
    return {
        "bond_usd": round(bond, 2),
        "net_monthly_usd": round(net, 2),
        "latency_months": detection_latency_months,
        "cycle_net_usd": round(per_cycle, 2),
        "annual_net_usd": round(per_cycle * 12.0 / detection_latency_months, 2),
        "profitable": per_cycle > 0,
        "breakeven_latency_months": round(
            policy.breakeven_latency_months(stream_usd_per_day, share, **kw), 3),
    }


def capital_for_share(policy: BondPolicy, stream_usd_per_day: float, share: float) -> float:
    """Capital needed to post the bond that buys `share`."""
    return policy.bond_usd(stream_usd_per_day, share)


def max_share_for_capital(policy: BondPolicy, stream_usd_per_day: float,
                          capital: float, cap: float = SHARE_CAP) -> float:
    """The largest share `capital` can be bonded for, never above `cap`.

    Closed form for both policies (the floor is handled by the caller's
    comparison), so no search is needed.
    """
    if stream_usd_per_day <= 0:
        raise ValueError("stream must be positive")
    if capital < 0:
        raise ValueError("capital cannot be negative")
    months = policy.months
    floor = policy.floor
    if capital < floor:
        return 0.0
    allowance = (capital - 0.0) / (months * 30.0 * stream_usd_per_day)
    return min(cap, allowance)


def honest_burden(policy: BondPolicy, stream_usd_per_day: float, share: float,
                  cost_of_capital: float = DEFAULT_COST_OF_CAPITAL) -> dict:
    """What the same rule costs the honest operator who holds `share`."""
    bond = policy.bond_usd(stream_usd_per_day, share)
    return {
        "bond_usd": round(bond, 2),
        "months_of_revenue_locked": round(bond / monthly_income(stream_usd_per_day, share), 2)
        if monthly_income(stream_usd_per_day, share) > 0 else None,
        "carry_cost_usd_per_month": round(bond * cost_of_capital / 12.0, 2),
        "share_of_monthly_revenue_pct": round(
            100.0 * (bond * cost_of_capital / 12.0) / monthly_income(stream_usd_per_day, share), 2)
        if monthly_income(stream_usd_per_day, share) > 0 else None,
    }


def capital_buys(policy: BondPolicy, stream_usd_per_day: float, capital: float,
                 cap: float = SHARE_CAP, **kw) -> dict:
    """What an attacker with `capital` can hold under a bond-backed share.

    The bond is refundable, so capital is not spent; what it buys is *weight*.
    Under `bond = months x monthly income` a capital `K` holds at most
    `K / (months x 30 x stream)` of the stream, so the ceiling the 35% cap
    provides becomes a ceiling the attacker's balance sheet provides. This is the
    one place a bond does real work even when it is never slashed: it makes a
    large weight cost capital proportional to the stream it is worth.
    """
    if capital < 0:
        raise ValueError("capital cannot be negative")
    share = max_share_for_capital(policy, stream_usd_per_day, capital, cap)
    income = monthly_income(stream_usd_per_day, share)
    net = income - upkeep_per_month(**kw)
    bond = policy.bond_usd(stream_usd_per_day, share) if share else 0.0
    return {
        "capital_usd": capital,
        "max_share": round(share, 4),
        "bond_posted_usd": round(bond, 2),
        "net_usd_per_month": round(net, 2),
        "return_on_capital_per_month": round(net / capital, 4) if capital else None,
        "capped_by_stream": share >= cap - 1e-12,
    }


# ------------------------------------------------- the bond that buys a share
@dataclass(frozen=True)
class ShareBond:
    """A policy as `Registry` consumes it: bond in, maximum share out.

    `max_share_units` answers in the registry's 1e-18 share units, so the
    registry can cap a bond-backed share without knowing about USD.
    """

    stream_usd_per_day: float
    months: float = SPEC_BOND_MONTHS
    floor: float = BOND_FLOOR
    cap: float = SHARE_CAP

    def __post_init__(self) -> None:
        if self.stream_usd_per_day <= 0:
            raise ValueError("stream must be positive")
        if self.months <= 0:
            raise ValueError("months must be positive")

    def max_share(self, bond_usd: float) -> float:
        if bond_usd < self.floor:
            return 0.0
        return min(self.cap, bond_usd / (self.months * 30.0 * self.stream_usd_per_day))

    def max_share_units(self, bond_usd: float) -> int:
        from .fixed import SCALE
        return int(self.max_share(bond_usd) * SCALE)

    def required_bond_usd(self, share_units: int) -> float:
        from .fixed import SCALE
        share = share_units / SCALE
        return max(self.floor, self.months * 30.0 * self.stream_usd_per_day * share)


# --------------------------------------------------------------------- table
def report(streams=(1_000, 10_000, 100_000), shares=(0.35,), latencies=(1, 3, 6),
           policies=(FlatBond(), SpecBond(), RollingReserve())) -> str:
    """A markdown table a reviewer can read instead of the prose above."""
    lines = [
        "| stream $/day | share | policy | bond $ | net $/month | break-even latency (months) | net at L=1/3/6 mo (capture=100%) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for stream in streams:
        for share in shares:
            for policy in policies:
                net = net_monthly(stream, share)
                be = policy.breakeven_latency_months(stream, share)
                cells = []
                for lat in latencies:
                    c = attack_cycle(policy, stream, share, lat)
                    cells.append(f"{c['cycle_net_usd']:,.0f}")
                lines.append(
                    f"| {stream:,.0f} | {share:.0%} | {policy.name} "
                    f"| {policy.bond_usd(stream, share):,.0f} | {net:,.0f} "
                    f"| {be:,.2f} | {' / '.join(cells)} |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
