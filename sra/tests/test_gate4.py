"""RFP 4's missing gate: the attack pays below the honest fee base.

1. the ratio `break-even_pool / F_honest` is below 1 at every cap the draft might
   choose (0.49 at 40%, 0.70 at 12%, 0.84 at 6% on the default population);
2. a smaller cap makes the ratio *higher* (better for the defence) in dollars but
   the attack still pays below the honest base — the two statements are consistent
   and both are needed;
3. the ratio is a fraction of demand, not a dollar figure: doubling clients and
   fees together leaves it near 0.5 at the 40% cap;
4. the tail's shape moves it less than the cap does (0.45 to 0.91 across four
   populations);
5. a population with no fees cannot gate anything.

Run from the repository root: python3 -m unittest discover -s sra/tests -t .
"""

from __future__ import annotations

import unittest

from sra.sim import gate4


class GateRatio(unittest.TestCase):
    def setUp(self):
        self.pop = gate4.honest_population()

    def test_the_attack_pays_below_the_honest_fee_base(self):
        for cap in (6, 12, 40):
            self.assertLess(gate4.gate_ratio(self.pop, cap), 1.0, cap)

    def test_a_larger_cap_lowers_the_ratio(self):
        ratios = [gate4.gate_ratio(self.pop, c) for c in (6, 12, 40)]
        self.assertEqual(ratios, sorted(ratios, reverse=True))

    def test_implied_gate_reports_dollars_and_share(self):
        g = gate4.implied_gate(self.pop, 40)
        self.assertAlmostEqual(g["gate_ratio"], 0.495, places=2)
        self.assertGreater(g["gate_dollars_per_day"], 100)
        self.assertLess(g["gate_dollars_per_day"], g["honest_fees_per_day"])

    def test_the_ratio_is_a_fraction_of_demand_not_a_dollar_figure(self):
        big = gate4.honest_population(total_clients=314, total_fees=670.0 * 90)
        self.assertLess(abs(gate4.gate_ratio(big, 40) - 0.50), 0.08)
        self.assertGreater(gate4.honest_fee_base(big), 2 * gate4.honest_fee_base(self.pop) * 0.99)

    def test_every_population_stays_below_one(self):
        for name, pop in gate4.population_variants().items():
            for cap in (6, 12, 40):
                self.assertLess(gate4.gate_ratio(pop, cap), 1.0, f"{name} cap {cap}")

    def test_a_population_without_fees_is_refused(self):
        with self.assertRaises(ValueError):
            gate4.gate_ratio([{"fees": 0.0}], 40)


if __name__ == "__main__":
    unittest.main()
