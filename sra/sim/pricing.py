"""What a share costs, and what would make it cost what it earns.

The calibration run prices a share on its own numbers: 40 keys at the minimum
ticket out-earn 25 honest clients for $360 a quarter. This module turns that into
the two levers a FIP can actually turn, so the report does not stop at "breadth
is cheap":

* **the ticket**, which prices one client's breadth. At `MIN_TICKET = $100/month`
  the fee an attacker pays to fill `C_CAP` keys is a rounding error next to the
  share it buys.
* **the bond**, which is the only lever proportional to the *share* rather than
  to the *clients*. `Registry(min_bond=1_000)` locks $1,000 for a 35% slice of the
  service stream, whatever that stream pays.

The service stream's daily value is a parameter here, not a constant, because this
repository has no authoritative figure for it: `share_value_per_day(stream_usd_per_day)`
is the function a reviewer should call with their own number.
"""

from __future__ import annotations

SHARE_CAP = 0.35          # the per-orchestrator cap the registry applies
TICKET = 100.0            # USD per month per counted client
FEE = 0.005               # network fee on settled volume
SETTLEMENTS_PER_MONTH = 3  # the model's assumption: a client settles three times a month
CLIENT_CAP = 40


def share_value_per_day(stream_usd_per_day: float, share_cap: float = SHARE_CAP) -> float:
    """What the largest share a single orchestrator may hold pays, per day."""
    return stream_usd_per_day * share_cap


def client_upkeep_per_month(ticket: float = TICKET, fee: float = FEE,
                            settlements: int = SETTLEMENTS_PER_MONTH) -> float:
    """The fee a client at the minimum ticket burns in a month."""
    return ticket * fee * settlements


def breakeven_ticket(stream_usd_per_day: float, retention_months: int = 3,
                     fee: float = FEE, settlements: int = SETTLEMENTS_PER_MONTH,
                     share_cap: float = SHARE_CAP, client_cap: int = CLIENT_CAP) -> float:
    """The ticket at which `client_cap` clients cost what the capped share earns.

    Over `retention_months`, a swarm of `client_cap` keys at ticket `T` burns
    `client_cap x T x fee x settlements x months`; setting that equal to the share's
    value over the same months gives the ticket below which the share is cheap.
    """
    months = retention_months
    spend_per_dollar_of_ticket = client_cap * fee * settlements * months
    value = share_value_per_day(stream_usd_per_day, share_cap) * 30 * months
    return value / spend_per_dollar_of_ticket


def return_on_min_bond(stream_usd_per_day: float, min_bond: float = 1_000,
                       share_cap: float = SHARE_CAP) -> float:
    """Monthly return on the minimum bond, from the share it lets a stream hold.

    A bond is not spent, so the right comparison is the return: what the capped
    share pays per month divided by the capital locked to hold it. `Registry`
    defaults to `min_bond=1_000`; at a $1k/day service stream that is a share
    worth $10.5k a month for $1,000 locked.
    """
    return share_value_per_day(stream_usd_per_day, share_cap) * 30 / min_bond


def bond_that_matches_the_share(stream_usd_per_day: float, months: int = 1,
                                share_cap: float = SHARE_CAP) -> float:
    """The bond at which the share's value equals the capital locked for `months`.

    Not a recommendation — an upper anchor. Between `min_bond` and this number the
    bond still pays more than it costs; above it, buying a share is a loan at a
    loss. A FIP should pick a bond proportional to the weight it buys, somewhere
    inside that range.
    """
    return share_value_per_day(stream_usd_per_day, share_cap) * 30 * months


def report(stream_levels=(1_000, 10_000, 100_000)) -> list[dict]:
    rows = []
    for stream in stream_levels:
        rows.append({
            "stream_usd_per_day": stream,
            "capped_share_usd_per_day": round(share_value_per_day(stream), 2),
            "client_upkeep_usd_per_month": round(client_upkeep_per_month(), 2),
            "breakeven_ticket_usd_per_month": round(breakeven_ticket(stream), 0),
            "min_bond_usd": 1_000,
            "return_on_min_bond_per_month": round(return_on_min_bond(stream), 2),
            "bond_that_matches_the_share_usd": round(bond_that_matches_the_share(stream), 0),
        })
    return rows


def proportional_bond(share_usd_per_day: float, months: int = 3,
                      floor: float = 5_000) -> float:
    """`SPEC.md` §2's bond rule, in dollars: `max(BOND_FLOOR, months x share payout)`.

    The spec already says a bond must be worth more than the share it defends; the
    *model* runs a flat `min_bond=1,000`. This function is the gap between them, so
    the report can say which one its numbers assume: the model's attacker is
    cheaper than the spec's, which makes every attack result in this repository
    conservative rather than optimistic.
    """
    return max(floor, share_usd_per_day * 30 * months)
