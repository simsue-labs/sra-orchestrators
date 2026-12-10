"""The indexer and the registry must agree on the same events.

This is the acceptance test for M2 in MILESTONES.md, in miniature: two
independent ways of getting from settlement events to a share map.
"""

from __future__ import annotations

import random
import unittest

from sra.sim.fixed import SCALE
from sra.sim.indexer import RETENTION_WINDOW, Settled, apply, index, unbound
from sra.sim.registry import Registry

FEE = 0.005


def events() -> list[Settled]:
    out = []
    # honest-1: two clients, one of them paying for longer than the window
    for day in range(0, 120, 10):
        out.append(Settled("alice", "op1", 200.0, day))
    for day in range(0, 30, 10):
        out.append(Settled("bob", "op1", 200.0, day))
    # honest-2: one client, long history
    for day in range(0, 200, 10):
        out.append(Settled("carol", "op2", 150.0, day))
    # an unbound pair: settles, counts for nobody
    for day in range(0, 60, 10):
        out.append(Settled("mallory", "opX", 5_000.0, day))
    return out


class Indexer(unittest.TestCase):
    def setUp(self) -> None:
        self.reg = Registry(min_bond=1_000)
        self.reg.register("h1", 1_000, [("alice", "op1"), ("bob", "op1")], 0)
        self.reg.register("h2", 1_000, [("carol", "op2")], 0)

    def test_index_matches_direct_aggregation(self):
        flows = index(events(), self.reg, FEE)
        self.assertEqual(flows["h1"].volume, 200.0 * 12 + 200.0 * 3)
        self.assertEqual(flows["h1"].fees, (200.0 * 12 + 200.0 * 3) * FEE)
        self.assertEqual(len(flows["h1"].clients), 2)
        self.assertEqual(flows["h2"].volume, 150.0 * 20)

    def test_retention_needs_the_window(self):
        flows = index(events(), self.reg, FEE)
        # alice spans 110 days -> retained; bob spans 20 days -> not
        self.assertAlmostEqual(flows["h1"].retention, 0.5)
        self.assertAlmostEqual(flows["h2"].retention, 1.0)
        self.assertGreaterEqual(RETENTION_WINDOW, 1)

    def test_unbound_events_are_visible_and_ignored(self):
        evs = events()
        self.assertEqual(unbound(evs, self.reg), 6)
        flows = index(evs, self.reg, FEE)
        self.assertNotIn("h3", flows)

    def test_apply_then_score_is_the_map(self):
        flows = index(events(), self.reg, FEE)
        apply(flows, self.reg)
        shares = self.reg.shares("composite")
        self.assertLessEqual(sum(shares.values()), SCALE)
        # equal fees; h1 has two clients at 50% retention, h2 one at 100%.
        # Both sit at the per-orchestrator cap, so the capped map cannot rank
        # them; what matters is that neither exceeds the cap.
        cap = self.reg.share_cap
        self.assertLessEqual(shares["h1"], cap)
        self.assertLessEqual(shares["h2"], cap)
        self.assertGreater(shares["h1"], 0)
        self.assertGreater(sum(shares.values()), 0)

    def test_slashed_orchestrator_events_are_dropped(self):
        self.reg.slash("h1")
        flows = index(events(), self.reg, FEE)
        self.assertNotIn("h1", flows)
        apply(flows, self.reg)
        self.assertEqual(self.reg.shares("composite")["h1"], 0)


class IndexerProperties(unittest.TestCase):
    """The map must be a function of the events, not of how they arrived."""

    def _reg(self):
        reg = Registry(min_bond=1_000)
        reg.register("h1", 1_000, [("alice", "op1"), ("bob", "op1")], 0)
        reg.register("h2", 1_000, [("carol", "op2")], 0)
        return reg

    def test_event_order_does_not_change_the_flows(self):
        base = index(events(), self._reg(), FEE)
        want = {oid: (round(f.volume, 6), round(f.fees, 6), len(f.clients),
                      round(f.retention, 6)) for oid, f in base.items()}
        rng = random.Random(11)
        for _ in range(100):
            evs = events()[:]
            rng.shuffle(evs)
            got = index(evs, self._reg(), FEE)
            self.assertEqual({oid: (round(f.volume, 6), round(f.fees, 6), len(f.clients),
                                    round(f.retention, 6)) for oid, f in got.items()}, want)

    def test_repeated_payer_is_one_client(self):
        evs = [Settled("alice", "op1", 100.0, d) for d in range(0, 40, 5)]
        flows = index(evs, self._reg(), FEE)
        self.assertEqual(len(flows["h1"].clients), 1)
        self.assertEqual(flows["h1"].volume, 800.0)

    def test_two_identical_registries_produce_one_map(self):
        a, b = self._reg(), self._reg()
        for reg in (a, b):
            apply(index(events(), reg, FEE), reg)
        self.assertEqual(a.shares("composite"), b.shares("composite"))

    def test_fee_rate_changes_the_map_not_the_clients(self):
        low, high = self._reg(), self._reg()
        apply(index(events(), low, 0.0025), low)
        apply(index(events(), high, 0.01), high)
        self.assertEqual(low.orchestrators["h1"].clients, high.orchestrators["h1"].clients)
        self.assertAlmostEqual(high.orchestrators["h1"].fees,
                               low.orchestrators["h1"].fees * 4, places=6)


if __name__ == "__main__":
    unittest.main()
