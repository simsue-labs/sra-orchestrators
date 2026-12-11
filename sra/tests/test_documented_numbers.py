"""The numbers in the documents are the numbers the model produces.

`ATTACKS.md` and `REDTEAM.md` are read before the code, and their tables decide
how a reviewer judges the design ("break-even at $30.6k", "the client metric
breaks even at $237"). Those figures are generated, but they were pasted by hand,
which is how a document starts disagreeing with its own code.

Each test here recomputes the figure from `sra.sim.adaptive` and then asserts the
document states it. If the model moves, the test fails on the document; if the
document is edited without the model, it fails too.
"""

from __future__ import annotations

import pathlib
import unittest

from sra.sim import adaptive

ROOT = pathlib.Path(__file__).resolve().parents[2]


def break_even(metric: str) -> float:
    """The smallest quarterly stream at which the best response is not a loss."""
    lo, hi = 0.0, 5_000_000.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if adaptive.best_response(metric, mid)["profit"] >= 0:
            hi = mid
        else:
            lo = mid
    return hi


def docs() -> str:
    return "\n".join(p.read_text() for p in ROOT.glob("*.md"))


class TestTheBreakEvenFigures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs()

    def test_fee_metric_breaks_even_at_the_documented_stream(self) -> None:
        self.assertAlmostEqual(break_even("fpv"), 30_602, delta=2)
        self.assertIn("$30,602", self.text)

    def test_client_metric_breaks_even_at_the_documented_stream(self) -> None:
        self.assertAlmostEqual(break_even("clients"), 237, delta=2)
        self.assertIn("$237", self.text)

    def test_composite_breaks_even_at_the_documented_stream(self) -> None:
        self.assertAlmostEqual(break_even("composite"), 4_326, delta=5)
        self.assertIn("$4,326", self.text)

    def test_the_cap_binds_the_payout_at_every_metric(self) -> None:
        """The share the attacker reaches can exceed the cap; what it is *paid* cannot.

        `best_response` reports the raw share it can buy, and the profit applies
        `min(share, SHARE_CAP)`. So the claim "the cap is the dominant defence" is a
        claim about the payout: at a pool large enough that the metric stops
        mattering, profit must equal `SHARE_CAP x pool - spend`, for every metric.
        """
        pool = 10_000_000.0
        for metric in ("fpv", "fees", "clients", "composite"):
            br = adaptive.best_response(metric, pool)
            # the payout, not the raw share: min(share, CAP) x pool - spend
            self.assertAlmostEqual(br["profit"],
                                   min(br["share"], adaptive.SHARE_CAP) * pool - br["spend"],
                                   delta=1.0, msg=metric)
            if br["share"] >= adaptive.SHARE_CAP:
                # the metric alone would pay more than the cap; the cap is what stops it
                self.assertAlmostEqual(br["profit"],
                                       adaptive.SHARE_CAP * pool - br["spend"],
                                       delta=1.0, msg=metric)
        # the clients-only metric cannot even reach the cap: 40 keys against 157
        # honest ones is 20% of the client term, which is why it is not a candidate.
        self.assertLess(adaptive.best_response("clients", pool)["share"],
                        adaptive.SHARE_CAP)


class TestTheProfitColumns(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = docs()

    def test_profit_at_the_reference_stream_sizes(self) -> None:
        fpv = adaptive.best_response("fpv", 70_000)
        big = adaptive.best_response("fpv", 735_000)
        self.assertAlmostEqual(fpv["profit"], 7_433, delta=2)
        self.assertAlmostEqual(big["profit"], 227_248, delta=2)
        self.assertIn("$7,433", self.text)
        self.assertIn("$227,248", self.text)

    def test_the_client_metric_cell_a_reviewer_would_quote(self) -> None:
        cell = adaptive.best_response("clients", 70_000)
        self.assertAlmostEqual(cell["profit"], 14_153, delta=2)
        self.assertIn("$14,153", self.text)


class TestTheRedTeamBudgets(unittest.TestCase):
    """Every row of REDTEAM.md names a budget, and the budget arithmetic is here."""

    def test_the_redteam_table_is_present_with_its_budgets(self) -> None:
        redteam = (ROOT / "REDTEAM.md").read_text()
        for budget in ("$30k/q", "$180/q", "$4.3k/q", "$70k/q", "$735k/q"):
            self.assertIn(budget, redteam, budget)

    def test_the_client_swarm_cost_is_the_client_cost_the_model_charges(self) -> None:
        """40 keys for a quarter at the minimum ticket: what the model calls $60."""
        swarm = 40 * adaptive.CLIENT_COST
        self.assertAlmostEqual(swarm, 60.0, places=6)
        # Forty keys cost $60 a month in bond.py; a quarter is three of those. The documents
        # used to quote $60 a quarter (one month's cost labelled as a quarter's) and $360 a
        # quarter (six months'), which is what this asserts they no longer do.
        self.assertIn("$180/q", (ROOT / "REDTEAM.md").read_text())
        for doc in ("SPEC.md", "ATTACKS.md", "REDTEAM.md", "REVIEWER.md"):
            body = (ROOT / doc).read_text()
            self.assertNotIn("$60/q", body, doc)
            self.assertNotIn("$60 a quarter", body, doc)
            self.assertNotIn("$360 a quarter", body, doc)


if __name__ == "__main__":
    unittest.main()
