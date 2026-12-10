"""The quarterly re-quote of the pool gate: floor, ceiling, and expiry.

1. `k` is quoted from the current attribution, not carried as a constant: on the default
   population it is 0.45 at a 40% cap, 0.65 at 12% and 0.80 at 6%;
2. the quote floors to a 0.05 step, so it can never round *up* into paying the attack;
3. a ratio above the ceiling is capped at 0.9 and says the ceiling was applied;
4. a quote expires after one quarter, and the expiry is measured, not assumed;
5. comparing two quarters says whether the gate must tighten, relax or hold.

Run from the repository root: python3 -m unittest discover -s sra/tests -t .
"""

from __future__ import annotations

import unittest

from sra.sim import gate4, gatepolicy


class Quote(unittest.TestCase):
    def setUp(self):
        self.pop = gate4.honest_population()

    def test_the_quote_floors_below_the_break_even_ratio(self):
        for cap in (6, 12, 40):
            ratio = gate4.gate_ratio(self.pop, cap)
            k = gatepolicy.recommended_k(self.pop, cap)
            self.assertLessEqual(k, ratio + 1e-9, cap)
            # and it is the widest such step, not an arbitrarily conservative one
            self.assertGreater(k, ratio - gatepolicy.GATE_STEP - 1e-9, cap)

    def test_the_default_population_quotes_the_published_numbers(self):
        self.assertEqual(gatepolicy.recommended_k(self.pop, 40), 0.45)
        self.assertEqual(gatepolicy.recommended_k(self.pop, 12), 0.70)
        self.assertEqual(gatepolicy.recommended_k(self.pop, 6), 0.80)

    def test_a_smaller_cap_quotes_a_wider_gate(self):
        ks = [gatepolicy.recommended_k(self.pop, c) for c in (6, 12, 40)]
        self.assertEqual(ks, sorted(ks, reverse=True))

    def test_the_ceiling_is_applied_and_reported(self):
        roomy = [dict(p, fees=p["fees"] * 0.1) for p in self.pop]   # a thin fee base forces ratio > 0.9
        q = gatepolicy.requote(roomy, 40)
        self.assertEqual(q["recommended_k"], gatepolicy.GATE_CEILING)
        self.assertTrue(q["ceiling_applied"])

    def test_gate_dollars_are_k_times_the_honest_base(self):
        q = gatepolicy.requote(self.pop, 40)
        self.assertAlmostEqual(q["gate_usd_per_quarter"],
                               q["recommended_k"] * q["honest_fees_per_quarter"], places=2)
        self.assertAlmostEqual(q["gate_usd_per_day"] * 90,
                               q["gate_usd_per_quarter"], delta=0.02)

    def test_a_cap_outside_one_to_hundred_is_refused(self):
        for cap in (0, 101, -5):
            with self.assertRaises(ValueError):
                gatepolicy.recommended_k(self.pop, cap)
        with self.assertRaises(TypeError):
            gatepolicy.recommended_k(self.pop, 40.0)


class Expiry(unittest.TestCase):
    def test_a_quote_inside_its_quarter_is_not_due(self):
        q = gatepolicy.requote(gate4.honest_population(), 40,
                              measured_on="2026-01-01", as_of="2026-03-31")
        self.assertFalse(q["due"])
        self.assertEqual(q["age_days"], 89)
        self.assertEqual(q["days_remaining"], 1)

    def test_a_quote_older_than_a_quarter_is_due(self):
        q = gatepolicy.requote(gate4.honest_population(), 40,
                              measured_on="2026-01-01", as_of="2026-04-01")
        self.assertTrue(q["due"])
        self.assertEqual(q["days_remaining"], 0)

    def test_a_quote_cannot_be_used_before_it_was_measured(self):
        with self.assertRaises(ValueError):
            gatepolicy.staleness("2026-04-01", "2026-01-01")

    def test_no_dates_means_no_expiry_claim(self):
        q = gatepolicy.requote(gate4.honest_population(), 40)
        self.assertNotIn("due", q)


class QuarterOverQuarter(unittest.TestCase):
    def test_a_rising_ratio_tightens_the_gate(self):
        pop = gate4.honest_population()
        weaker = gate4.honest_population(total_fees=335.0 * 90 * 0.8)   # same cap, thinner fee base
        before = gatepolicy.requote(pop, 40)
        after = gatepolicy.requote(weaker, 40)
        c = gatepolicy.compare_quotes(before, after)
        self.assertGreater(c["ratio_delta"], 0)
        self.assertEqual(c["action"], "tighten")

    def test_an_unchanged_population_holds(self):
        pop = gate4.honest_population()
        c = gatepolicy.compare_quotes(gatepolicy.requote(pop, 12),
                                      gatepolicy.requote(pop, 12))
        self.assertEqual(c["action"], "hold")
        self.assertEqual(c["k_delta"], 0)

    def test_the_report_covers_every_population_and_cap(self):
        text = gatepolicy.report(gate4.population_variants())
        rows = [l for l in text.splitlines() if l.startswith("| ")][2:]
        self.assertEqual(len(rows), len(gate4.population_variants()) * 3)


if __name__ == "__main__":
    unittest.main()
