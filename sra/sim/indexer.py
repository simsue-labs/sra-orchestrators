"""Reference attribution indexer.

The claim in SPEC.md §4.1 is that the share map is recomputable from public
settlement events. This module is the smallest honest version of that claim: it
reads settlement events, groups them by the orchestrator that owns the
(payer, operator) pair, and produces exactly the flow aggregates the registry
scores.

The events are modelled on Filecoin Pay's `RailSettled` event: a payer, an
operator, a settled amount, the fee the protocol kept, and the epoch. Nothing
here is on-chain; the point is that the *only* inputs are events plus the
registry's pair bindings, so two independent implementations can be compared.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .registry import Registry

RETENTION_WINDOW = 90          # days
EMA_HALF_LIFE = 30             # days


@dataclass
class Settled:
    payer: str
    operator: str
    amount_usd: float
    epoch: int
    # A settlement's identity, when the source has one (a log index, a tx hash
    # plus a log index). Without it the tuple below is the identity.
    event_id: str | None = None


@dataclass
class Flows:
    fees: float = 0.0
    volume: float = 0.0
    clients: set[str] = field(default_factory=set)
    first_seen: dict[str, int] = field(default_factory=dict)
    last_seen: dict[str, int] = field(default_factory=dict)

    @property
    def retention(self) -> float:
        """Share of clients still paying inside the retention window."""
        if not self.clients:
            return 0.0
        live = sum(1 for c in self.clients
                   if self.last_seen[c] - self.first_seen[c] >= RETENTION_WINDOW)
        return live / len(self.clients)


def index(events: list[Settled], registry: Registry, fee_rate: float) -> dict[str, Flows]:
    """Aggregate events into per-orchestrator flows.

    An event whose pair is not bound to any orchestrator is ignored; a pair bound
    to a slashed orchestrator is ignored too, because its share is burned.
    """
    flows: dict[str, Flows] = {}
    seen: set[tuple] = set()
    for e in events:
        # SPEC.md asks that a replay which repeats a range after a reorg produce
        # the same map. Repeating a page is therefore not new volume: the same
        # settlement delivered twice is counted once. Two genuinely distinct
        # settlements are told apart by their event id; where the source has
        # none, by the whole settled tuple (payer, operator, amount, epoch),
        # which is the finest identity such a source can offer.
        key = (("id", e.event_id) if e.event_id is not None
               else ("tuple", e.payer, e.operator, e.amount_usd, e.epoch))
        if key in seen:
            continue
        seen.add(key)
        oid = registry.owner_of_pair.get((e.payer, e.operator))
        if oid is None:
            continue
        o = registry.orchestrators.get(oid)
        if o is None or o.slashed:
            continue
        f = flows.setdefault(oid, Flows())
        f.volume += e.amount_usd
        f.fees += e.amount_usd * fee_rate
        f.clients.add(e.payer)
        # min/max, not "first one seen": an indexer that backfills or replays a
        # range after a reorg receives events out of order, and retention must
        # not depend on arrival order (a shuffled replay used to read 0%.
        first = f.first_seen.get(e.payer)
        f.first_seen[e.payer] = e.epoch if first is None else min(first, e.epoch)
        f.last_seen[e.payer] = max(f.last_seen.get(e.payer, e.epoch), e.epoch)
    return flows


def apply(flows: dict[str, Flows], registry: Registry) -> None:
    """Write the indexed flows onto the registry's orchestrator records."""
    for oid, f in flows.items():
        o = registry.orchestrators.get(oid)
        if o is None:
            continue
        o.volume = f.volume
        o.fees = f.fees
        o.clients = float(len(f.clients))
        o.retention = f.retention


def unbound(events: list[Settled], registry: Registry) -> int:
    """Settlement events that count for nobody — the visible cost of an unbound pair."""
    return sum(1 for e in events
               if (e.payer, e.operator) not in registry.owner_of_pair)
