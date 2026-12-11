"""A share above the cap is burned, not handed to the capped.

`SPEC.md` §3.1 and the module docstring say the withheld part goes to burn rather than
to the survivors, and give the reason: redistributing it would reward being capped, so
the cap would pay to be hit. Nothing tested that sentence — the mutation `cap-redistributes`
survived the whole suite — which is exactly the kind of claim that stays true until someone
"improves" the water-fill.

The test drives the cap directly with a population that cannot absorb the excess: two
orchestrators, both above the cap, so every unit taken from them has nowhere to go. The
sum of the map must then fall below the pool by the withheld amount, and each entry must
sit exactly at the cap.
"""

from __future__ import annotations

import unittest

from sra.sim.registry import SCALE, Registry


class CapBurnsTheExcessTest(unittest.TestCase):
    def test_share_above_the_cap_is_burned_not_redistributed(self):
        cap = SCALE * 35 // 100
        reg = Registry(min_bond=105_000, share_cap=cap)
        # Two orchestrators, each holding far more than a cap's worth.
        out = {"a": SCALE * 80 // 100, "b": SCALE * 70 // 100}
        total_before = sum(out.values())

        capped = reg._apply_cap(dict(out))

        self.assertEqual(capped["a"], cap)
        self.assertEqual(capped["b"], cap)
        self.assertEqual(sum(capped.values()), 2 * cap)
        self.assertLess(sum(capped.values()), total_before,
                        "the withheld share must leave the map, not move inside it")
        self.assertEqual(total_before - sum(capped.values()), SCALE * 80 // 100,
                         "exactly the excess is withheld: 50% + 35% - 2 x 35%")

    def test_one_orchestrator_above_the_cap_hands_the_excess_to_the_one_with_room(self):
        cap = SCALE * 35 // 100
        reg = Registry(min_bond=105_000, share_cap=cap)
        out = {"big": SCALE * 80 // 100, "small": SCALE * 10 // 100}
        capped = reg._apply_cap(dict(out))
        self.assertEqual(capped["big"], cap)
        self.assertGreater(capped["small"], SCALE * 10 // 100,
                           "an orchestrator under its cap should receive what fits")
        self.assertLessEqual(capped["small"], cap)

    def test_nobody_ends_above_the_cap(self):
        cap = SCALE * 35 // 100
        reg = Registry(min_bond=105_000, share_cap=cap)
        out = {"a": SCALE * 50 // 100, "b": SCALE * 50 // 100}
        capped = reg._apply_cap(dict(out))
        for oid, share in capped.items():
            self.assertLessEqual(share, cap, f"{oid} is above the cap after water-fill")


if __name__ == "__main__":
    unittest.main()
