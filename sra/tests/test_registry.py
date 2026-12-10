"""Invariant tests for the orchestrator registry and share map.

1. no pair belongs to two orchestrators;
2. a bond below the floor is refused;
3. shares sum to at most the stream, and only live orchestrators get any;
4. a slashed orchestrator gets no share and its pairs are released;
5. the quarterly floor keeps a live orchestrator from losing more than
   MAX_STEP_BPS of its previous share in one step, and the map still sums right;
6. the Phase 1 -> Phase 2 blend never exceeds the stream;
7. dust shares are zeroed rather than left to accumulate.

Run from the repository root: python3 -m unittest discover -s sra/tests -t .
"""

from __future__ import annotations

import unittest

from sra.sim.fixed import SCALE, InvariantError
from sra.sim.registry import MAX_STEP_BPS, Registry, blend


def reg() -> Registry:
    return Registry(min_bond=1_000)


class Admission(unittest.TestCase):
    def test_bond_floor(self):
        r = reg()
        with self.assertRaises(PermissionError):
            r.register("a", 999, [("p", "o")], 0)

    def test_pair_is_unique(self):
        r = reg()
        r.register("a", 1_000, [("p", "o")], 0)
        with self.assertRaises(PermissionError):
            r.register("b", 1_000, [("p", "o")], 0)

    def test_exit_releases_pairs(self):
        r = reg()
        r.register("a", 1_000, [("p", "o")], 0)
        r.exit("a", 1)
        r.register("b", 1_000, [("p", "o")], 1)
        self.assertEqual(len(r.orchestrators), 1)


class Shares(unittest.TestCase):
    def setUp(self) -> None:
        self.r = reg()
        self.r.register("a", 1_000, [("pa", "o")], 0)
        self.r.register("b", 1_000, [("pb", "o")], 0)
        a, b = self.r.orchestrators["a"], self.r.orchestrators["b"]
        a.volume, a.fees, a.clients, a.retention = 10_000, 50, 20, 0.5
        b.volume, b.fees, b.clients, b.retention = 20_000, 100, 40, 0.8

    def test_shares_sum_to_the_stream(self):
        for metric in ("fpv", "fees", "clients", "composite"):
            s = self.r.shares(metric)
            self.assertLessEqual(sum(s.values()), SCALE)
            self.assertGreater(sum(s.values()), 0)

    def test_slashed_gets_nothing(self):
        self.r.slash("b")
        s = self.r.shares("composite")
        self.assertEqual(s["b"], 0)
        self.assertEqual(self.r.orchestrators["b"].pairs, set())

    def test_only_live_orchestrators_get_share(self):
        s = self.r.shares("fpv")
        self.assertEqual(set(s), {"a", "b"})

    def test_quarterly_floor(self):
        # a gained this quarter, so it can fund b's floor. (A floor can only be
        # paid out of what another orchestrator gained; it never dilutes an
        # orchestrator that also lost ground.)
        prev = {"a": SCALE * 4 // 10, "b": SCALE * 4 // 10}
        # b's demand collapses, so the raw map would take almost all of its share
        self.r.orchestrators["b"].volume = 1
        self.r.orchestrators["b"].fees = 0.005
        self.r.orchestrators["b"].clients = 1
        self.r.orchestrators["b"].retention = 0
        s = self.r.shares("composite", prev)
        was = SCALE * 4 // 10
        floor = was - was * MAX_STEP_BPS // 10_000
        self.assertGreaterEqual(s["b"], floor)
        self.assertLessEqual(sum(s.values()), SCALE)

    def test_dust_is_zeroed(self):
        self.r.register("tiny", 1_000, [("pt", "o")], 0)
        t = self.r.orchestrators["tiny"]
        t.volume, t.fees, t.clients, t.retention = 1, 0.005, 1, 0
        s = self.r.shares("fpv")
        self.assertEqual(s["tiny"], 0)

    def test_zero_demand_gives_no_shares(self):
        for o in self.r.orchestrators.values():
            o.volume = o.fees = o.clients = o.retention = 0
        s = self.r.shares("composite")
        self.assertEqual(sum(s.values()), 0)


class Transition(unittest.TestCase):
    def test_blend_never_exceeds(self):
        p1 = {"a": SCALE // 2, "b": SCALE // 2}
        p2 = {"a": SCALE // 10, "b": 9 * SCALE // 10}
        for plan in (0, 2500, 5000, 7500, 10_000):
            m = blend(p1, p2, plan)
            self.assertLessEqual(sum(m.values()), SCALE)
            self.assertEqual(set(m), {"a", "b"})

    def test_blend_endpoints(self):
        p1 = {"a": SCALE // 3, "b": SCALE // 3}
        p2 = {"a": SCALE // 4, "c": SCALE // 4}
        self.assertEqual(blend(p1, p2, 0), p1)
        self.assertEqual(blend(p1, p2, 10_000), p2)

    def test_blend_rejects_bad_plan(self):
        with self.assertRaises(InvariantError):
            blend({"a": 1}, {"a": 1}, 10_001)


class RandomisedInvariants(unittest.TestCase):
    """Random operation order: every reachable state must keep the map honest."""

    def test_random_sequences(self):
        import random
        from sra.sim.fixed import InvariantError
        for seed in range(100):
            rng = random.Random(seed)
            r = Registry(min_bond=100)
            for _ in range(80):
                op = rng.randrange(5)
                oid = f"o{rng.randrange(6)}"
                try:
                    if op == 0:
                        pair = (f"p{rng.randrange(4)}", f"op{rng.randrange(2)}")
                        r.register(oid, 100, [pair], 0)
                    elif op == 1 and oid in r.orchestrators:
                        r.exit(oid, 1)
                    elif op == 2 and oid in r.orchestrators:
                        r.slash(oid)
                    elif op == 3 and oid in r.orchestrators:
                        o = r.orchestrators[oid]
                        o.volume = rng.random() * 1e5
                        o.fees = rng.random() * 1e3
                        o.clients = rng.randrange(0, 60)
                        o.retention = rng.random()
                except (PermissionError, InvariantError, KeyError):
                    pass
                shares = r.shares(rng.choice(("fpv", "fees", "clients", "composite")))
                r.assert_invariants(shares)
                self.assertLessEqual(sum(shares.values()), SCALE)
                for o, sh in shares.items():
                    if sh > 0:
                        self.assertFalse(r.orchestrators[o].slashed)


if __name__ == "__main__":
    unittest.main()
