"""Invariants and claims for the client-cap model (`sra/sim/cap.py`).

Each test pins one statement the report makes, so a reader can check the prose
against code that fails when the statement stops being true.
"""

import math
import unittest

from sra.sim.cap import (BOND, BOND_RATE_Q, C_FLOOR, C_MAX, CLIENT_COST,
                         TOTAL_CLIENTS, TOTAL_FEES, attacker_best_response,
                         break_even_pool, composite, honest_distortion,
                         honest_population, honest_scores, median_client_count,
                         percentile_client_count, policy_cap, POLICIES,
                         relative_cap, share_map, SHARE_CAP)


class PopulationTest(unittest.TestCase):
    def test_shape_matches_the_reference_environment(self):
        pop = honest_population()
        self.assertEqual(len(pop), 40)
        self.assertEqual(sum(p["clients"] for p in pop), TOTAL_CLIENTS)
        self.assertAlmostEqual(sum(p["fees"] for p in pop), TOTAL_FEES, places=6)
        self.assertTrue(all(p["clients"] >= 1 for p in pop))
        self.assertTrue(all(0 <= p["retention"] <= 1 for p in pop))

    def test_long_tail(self):
        pop = honest_population()
        self.assertLessEqual(median_client_count(pop), 3)
        self.assertGreater(percentile_client_count(pop, 0.9), median_client_count(pop))


class CapTest(unittest.TestCase):
    def test_clamped(self):
        self.assertEqual(relative_cap(1.0, 2.0), C_FLOOR)
        self.assertEqual(relative_cap(10_000.0, 2.0), C_MAX)
        self.assertEqual(relative_cap(6.0, 2.0), 12)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            relative_cap(5.0, 0.0)
        with self.assertRaises(ValueError):
            relative_cap(5.0, 2.0, floor=10, ceiling=5)

    def test_monotone_in_the_basis(self):
        prev = 0
        for basis in (1, 2, 3, 4, 5, 8):
            cap = relative_cap(basis, 1.5)
            self.assertGreaterEqual(cap, prev)
            prev = cap

    def test_policies_are_ordered(self):
        pop = honest_population()
        caps = {p["key"]: policy_cap(p, pop) for p in POLICIES}
        self.assertEqual(caps["abs40"], 40)
        self.assertLess(caps["rel2med"], caps["rel15p90"])
        self.assertLess(caps["rel15p90"], caps["rel2p90"])
        self.assertLess(caps["rel2p90"], caps["abs40"])
        self.assertGreaterEqual(caps["nocap"], 10 ** 6)


class ScoreTest(unittest.TestCase):
    def test_cap_is_an_upper_bound(self):
        pop = honest_population()
        tight, loose = honest_scores(pop, 6), honest_scores(pop, 40)
        self.assertTrue(all(t <= l + 1e-9 for t, l in zip(tight, loose)))
        self.assertLess(sum(tight), sum(loose))

    def test_retention_cannot_exceed_one(self):
        self.assertAlmostEqual(composite(100, 10, 5.0, 40), composite(100, 10, 1.0, 40))

    def test_negative_fees_are_zero_not_complex(self):
        self.assertEqual(composite(-1.0, 10, 0.5, 40), 0.0)


class ShareMapTest(unittest.TestCase):
    def test_shares_sum_to_one(self):
        pop = honest_population()
        shares = share_map(honest_scores(pop, 12))
        self.assertAlmostEqual(sum(shares), 1.0, places=12)

    def test_share_cap_binds(self):
        shares = share_map([1000.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(max(shares), SHARE_CAP, places=12)

    def test_empty_and_zero(self):
        self.assertEqual(share_map([]), [])
        self.assertEqual(share_map([0.0, 0.0]), [0.0, 0.0])


class AttackerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pop = honest_population()

    def test_profit_monotone_in_stream_size(self):
        prev = -1e18
        for pool in (1_000, 10_000, 100_000, 1_000_000):
            profit = attacker_best_response(self.pop, 12, pool)["profit"]
            self.assertGreaterEqual(profit, prev)
            prev = profit

    def test_splitting_is_allowed_and_used(self):
        # A per-orchestrator share cap is not a bound on a multi-identity attacker.
        br = attacker_best_response(self.pop, 40, 735_000)
        self.assertGreater(br["identities"], 1)
        self.assertGreater(br["share"], SHARE_CAP)

    def test_tighter_cap_raises_the_break_even_stream(self):
        # The one quantitative claim the report rests on.
        be40 = break_even_pool(self.pop, 40)
        be12 = break_even_pool(self.pop, 12)
        be6 = break_even_pool(self.pop, 6)
        self.assertGreater(be12, be40 * 1.2)
        self.assertGreater(be6, be12)

    def test_uncapped_is_the_cheapest_attack(self):
        # Removing the cap can only make the attacker's client credit cheaper.
        self.assertLess(break_even_pool(self.pop, 10 ** 6), break_even_pool(self.pop, 40))

    def test_costs_are_counted(self):
        br = attacker_best_response(self.pop, 12, 100_000)
        expected_floor = br["identities"] * BOND * BOND_RATE_Q
        self.assertGreaterEqual(br["spend"], expected_floor - 1e-9)
        # and at least the fee burn is in the spend
        self.assertGreaterEqual(br["spend"], br["identities"] * CLIENT_COST)


if __name__ == "__main__":
    unittest.main()


class RegistryCapTest(unittest.TestCase):
    """The registry must honour the quoted cap, not only the standalone model."""

    def _registry(self, cap):
        from sra.sim.registry import Registry
        reg = Registry(min_bond=1_000, client_cap=cap)
        for oid, clients in (("small", 2), ("large", 40)):
            reg.register(oid, 2_000, [(f"p{oid}", f"o{oid}")], 0)
            reg.orchestrators[oid].fees = 100.0
            reg.orchestrators[oid].clients = float(clients)
            reg.orchestrators[oid].retention = 0.5
        return reg

    def test_quoted_cap_clamps_and_follows_p90(self):
        from sra.sim.registry import quote_client_cap
        self.assertEqual(quote_client_cap([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), 14)
        self.assertEqual(quote_client_cap([1, 1, 1]), 6)            # floor
        self.assertEqual(quote_client_cap([100] * 10), 40)          # ceiling
        with self.assertRaises(ValueError):
            quote_client_cap([])

    def test_large_orchestrator_loses_when_cap_is_low(self):
        # The per-orchestrator cap flattens any single row to 35%, so the effect
        # of the client cap is read on the map before that cap is applied.
        wide = self._registry(40).shares("composite", apply_cap=False)
        narrow = self._registry(6).shares("composite", apply_cap=False)
        self.assertGreater(wide["large"], narrow["large"])
        self.assertGreater(narrow["small"], 0)

    def test_shares_still_sum_to_the_stream(self):
        from sra.sim.fixed import SCALE
        out = self._registry(6).shares("composite")
        self.assertLessEqual(sum(out.values()), SCALE)
        self.assertGreater(sum(out.values()), 0)


class GrowthTest(unittest.TestCase):
    """The ceiling, not the multiplier, is what ages as the network grows."""

    def test_quote_follows_the_tail_without_a_ceiling(self):
        small = honest_population(total_clients=157, total_fees=TOTAL_FEES)
        big = honest_population(total_clients=157 * 8, total_fees=TOTAL_FEES * 8)
        self.assertLess(relative_cap(percentile_client_count(small, 0.9), 1.5),
                        relative_cap(percentile_client_count(big, 0.9), 1.5, ceiling=10 ** 6))

    def test_a_constant_ceiling_clips_more_as_the_base_grows(self):
        small = honest_population(total_clients=157, total_fees=TOTAL_FEES)
        big = honest_population(total_clients=157 * 8, total_fees=TOTAL_FEES * 8)
        clipped_small = honest_distortion(small, 40)["score_removed_pct"]
        clipped_big = honest_distortion(big, 40)["score_removed_pct"]
        self.assertGreater(clipped_big, clipped_small * 4)

    def test_unclamped_quote_keeps_clipping_flat(self):
        small = honest_population(total_clients=157, total_fees=TOTAL_FEES)
        big = honest_population(total_clients=157 * 8, total_fees=TOTAL_FEES * 8)
        a = honest_distortion(small, relative_cap(percentile_client_count(small, 0.9), 1.5, ceiling=10 ** 6))
        b = honest_distortion(big, relative_cap(percentile_client_count(big, 0.9), 1.5, ceiling=10 ** 6))
        self.assertLess(abs(a["score_removed_pct"] - b["score_removed_pct"]), 3.0)
