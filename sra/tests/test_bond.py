"""The bond as a deterrent: break-even latency, and a bond that buys a share.

1. the SPEC bond's break-even latency is its month count, whatever the stream is
   worth (bond = months x income, net ~ income, so bond / net = months);
2. the flat $1,000 bond's break-even latency collapses as the stream grows — it
   deters nothing on a real-sized stream;
3. a rolling reserve has break-even latency equal to its holdback, and only the
   fee burn separates the two at exactly that latency;
4. capture probability below 1 only helps the attacker, so the table is a lower
   bound on their profit;
5. a bond buys at most its share, and the water-fill hands the excess to whoever
   is not capped, keeping the map inside the pool;
6. without a bond policy the share map is unchanged (regression).

Run from the repository root: python3 -m unittest discover -s sra/tests -t .
"""

from __future__ import annotations

import unittest

from sra.sim import bond
from sra.sim import bond_cap
from sra.sim.fixed import SCALE
from sra.sim.registry import Registry


class BreakEven(unittest.TestCase):
    def test_spec_latency_is_its_month_count(self):
        for stream in (1_000, 10_000, 100_000):
            p = bond.SpecBond(months=3, floor=5_000)
            self.assertAlmostEqual(p.breakeven_latency_months(stream, 0.35), 3.0, delta=0.05)

    def test_floor_dominates_the_multiple_on_a_small_share(self):
        p = bond.SpecBond(months=3, floor=5_000)
        self.assertEqual(p.bond_usd(1_000, 0.01), 5_000)   # 3 x $300 < floor
        self.assertGreater(p.bond_usd(100_000, 0.35), p.floor)

    def test_flat_bond_stops_working_as_the_stream_grows(self):
        p = bond.FlatBond(1_000)
        self.assertGreater(p.breakeven_latency_months(1_000, 0.35), 0.09)
        self.assertLess(p.breakeven_latency_months(100_000, 0.35), 0.01)
        self.assertFalse(p.deters(100_000, 0.35, detection_latency_months=1))

    def test_reserve_latency_equals_holdback(self):
        p = bond.RollingReserve(months=6)
        self.assertAlmostEqual(p.breakeven_latency_months(10_000, 0.35), 6.0, places=2)
        self.assertFalse(p.refundable())
        self.assertTrue(p.deters(10_000, 0.35, detection_latency_months=3))
        self.assertFalse(p.deters(10_000, 0.35, detection_latency_months=9))

    def test_at_the_breakeven_latency_only_the_fee_burn_separates_them(self):
        p = bond.RollingReserve(months=6)
        c = bond.attack_cycle(p, 10_000, 0.35, detection_latency_months=6)
        self.assertAlmostEqual(c["cycle_net_usd"], -6 * bond.upkeep_per_month(), places=2)
        self.assertFalse(c["profitable"])

    def test_uncertain_capture_only_helps_the_attacker(self):
        p = bond.SpecBond()
        sure = bond.attack_cycle(p, 1_000, 0.35, 6, capture_prob=1.0)
        half = bond.attack_cycle(p, 1_000, 0.35, 6, capture_prob=0.5)
        self.assertGreater(half["cycle_net_usd"], sure["cycle_net_usd"])

    def test_attack_cycle_rejects_nonsense(self):
        with self.assertRaises(ValueError):
            bond.attack_cycle(bond.FlatBond(), 1_000, 0.35, 0)
        with self.assertRaises(ValueError):
            bond.attack_cycle(bond.FlatBond(), 1_000, 0.35, 1, capture_prob=1.5)


class Capital(unittest.TestCase):
    def test_share_and_capital_are_inverse(self):
        p = bond.SpecBond(months=3, floor=5_000)
        share = 0.10
        capital = bond.capital_for_share(p, 10_000, share)
        self.assertAlmostEqual(bond.max_share_for_capital(p, 10_000, capital), share, places=6)

    def test_a_floor_sized_bond_buys_nothing_under_the_floor(self):
        p = bond.SpecBond(months=3, floor=5_000)
        self.assertEqual(bond.max_share_for_capital(p, 10_000, 4_999), 0.0)

    def test_capital_can_never_buy_past_the_stream_cap(self):
        p = bond.SpecBond(months=3, floor=5_000)
        huge = bond.capital_for_share(p, 1_000, 0.35) * 100
        self.assertAlmostEqual(bond.max_share_for_capital(p, 1_000, huge), 0.35, places=6)

    def test_honest_burden_is_months_of_revenue_plus_carry(self):
        b = bond.honest_burden(bond.SpecBond(), 10_000, 0.10)
        self.assertAlmostEqual(b["months_of_revenue_locked"], 3.0, places=2)
        self.assertGreater(b["carry_cost_usd_per_month"], 0)


class CapitalBuys(unittest.TestCase):
    def test_capital_sets_the_weight_and_the_cap_still_binds(self):
        p = bond.SpecBond(months=3, floor=5_000)
        small = bond.capital_buys(p, 10_000, 50_000)
        self.assertAlmostEqual(small["max_share"], 0.0556, places=3)
        self.assertFalse(small["capped_by_stream"])
        big = bond.capital_buys(p, 10_000, 10_000_000)
        self.assertAlmostEqual(big["max_share"], bond.SHARE_CAP, places=4)
        self.assertTrue(big["capped_by_stream"])

    def test_the_bond_is_posted_not_spent(self):
        p = bond.SpecBond()
        c = bond.capital_buys(p, 10_000, 100_000)
        self.assertAlmostEqual(c["bond_posted_usd"], 100_000, places=0)
        self.assertGreater(c["net_usd_per_month"], 0)

    def test_capital_below_the_floor_buys_nothing(self):
        c = bond.capital_buys(bond.SpecBond(), 10_000, 4_000)
        self.assertEqual(c["max_share"], 0.0)
        self.assertEqual(c["net_usd_per_month"], -round(bond.upkeep_per_month(), 2))

    def test_a_bigger_stream_needs_proportionally_more_capital(self):
        p = bond.SpecBond()
        need = [bond.capital_for_share(p, s, 0.10) for s in (1_000, 10_000, 100_000)]
        self.assertEqual(need, sorted(need))


class RegistryBond(unittest.TestCase):
    def _reg(self, **kw) -> Registry:
        return Registry(min_bond=1_000, share_bond=bond.ShareBond(
            stream_usd_per_day=1_000, months=3, floor=5_000), **kw)

    def test_admission_floor_follows_the_policy(self):
        r = self._reg()
        self.assertEqual(r.min_bond, 5_000)
        with self.assertRaises(PermissionError):
            r.register("a", 4_999, [("pa", "o")], 0)

    def test_the_bond_caps_the_share_and_the_excess_is_not_lost(self):
        # $5,000 at $1k/day buys 5000/(3*30*1000) = 5.6%; the other orchestrator
        # takes what the first could not hold.
        r = self._reg()
        a = r.register("a", 5_000, [("pa", "o")], 0)
        b = r.register("b", 500_000, [("pb", "o")], 0)
        a.volume, a.fees, a.clients, a.retention = 90_000, 450, 40, 1.0
        b.volume, b.fees, b.clients, b.retention = 10_000, 50, 10, 0.5
        shares = r.shares("composite")
        self.assertLessEqual(shares["a"], r.share_bond.max_share_units(5_000) + 1)
        self.assertGreater(shares["b"], 0)
        self.assertLessEqual(sum(shares.values()), SCALE)
        self.assertGreater(r.bond_shortfalls(shares)["a"], 0)
        self.assertGreater(r.cap_withheld(shares)["a"], 0)

    def test_a_bond_that_covers_the_share_is_not_capped(self):
        r = self._reg()
        a = r.register("a", 500_000, [("pa", "o")], 0)
        b = r.register("b", 500_000, [("pb", "o")], 0)
        a.volume, a.fees, a.clients, a.retention = 10_000, 50, 20, 0.5
        b.volume, b.fees, b.clients, b.retention = 30_000, 150, 40, 0.8
        shares = r.shares("fees")
        self.assertEqual(r.bond_shortfalls(shares), {})
        # b is still clipped, but by the stream cap, not by its bond.
        self.assertNotIn("a", r.cap_withheld(shares))
        self.assertIn("b", r.cap_withheld(shares))

    def test_no_policy_means_no_change(self):
        with_policy = Registry(min_bond=1_000)
        a = with_policy.register("a", 1_000, [("pa", "o")], 0)
        b = with_policy.register("b", 1_000, [("pb", "o")], 0)
        a.volume, a.fees, a.clients, a.retention = 90_000, 450, 40, 1.0
        b.volume, b.fees, b.clients, b.retention = 10_000, 50, 10, 0.5
        shares = with_policy.shares("composite")
        self.assertEqual(with_policy.bond_shortfalls(shares), {})
        self.assertEqual(shares["a"] + shares["b"], with_policy.share_cap + shares["b"])


class BondCapModel(unittest.TestCase):
    """The proportional bond inside the honest-population grid search."""

    def setUp(self):
        self.pop = bond_cap.honest_population()

    def test_a_flat_policy_reproduces_the_unbonded_model(self):
        flat = bond_cap.best_response_with_bond(self.pop, 40, 4_300_000, None)
        base = bond_cap.attacker_best_response(self.pop, 40, 4_300_000)
        self.assertAlmostEqual(flat["profit"], base["profit"], places=6)
        self.assertEqual(flat["share"], base["share"])

    def test_a_longer_bond_locks_more_capital_at_a_big_pool(self):
        b3 = bond_cap.best_response_with_bond(self.pop, 40, 4_300_000, bond.SpecBond(3, 5_000))
        b12 = bond_cap.best_response_with_bond(self.pop, 40, 4_300_000, bond.SpecBond(12, 5_000))
        self.assertGreater(b12["bond"] * 12 / 3, b3["bond"] * 3 / 3)
        self.assertGreater(b12["spend"], b3["spend"])

    def test_the_floor_binds_near_the_break_even_pool(self):
        be = bond_cap.break_even_with_bond(self.pop, 40, bond.SpecBond(3, 5_000))
        br = bond_cap.best_response_with_bond(self.pop, 40, be, bond.SpecBond(3, 5_000))
        self.assertEqual(br["bond"], 5_000)
        self.assertLess(br["share"], 0.10)

    def test_length_does_not_move_the_break_even_pool(self):
        be3 = bond_cap.break_even_with_bond(self.pop, 40, bond.SpecBond(3, 5_000))
        be12 = bond_cap.break_even_with_bond(self.pop, 40, bond.SpecBond(12, 5_000))
        self.assertAlmostEqual(be3, be12, places=0)

    def test_a_high_carrying_cost_raises_the_break_even_pool(self):
        low = bond_cap.break_even_with_bond(self.pop, 40, bond.SpecBond(3, 5_000),
                                            cost_of_capital=0.025)
        high = bond_cap.break_even_with_bond(self.pop, 40, bond.SpecBond(3, 5_000),
                                             cost_of_capital=0.10)
        self.assertGreater(high, low * 1.5)


if __name__ == "__main__":
    unittest.main()
