"""The front end must not change the answer.

MILESTONES.md M2 asks for a reference indexer that rebuilds the share map from
Filecoin Pay settlement events on Calibration, with the raw events committed.
The test that matters is the last one in this file: take the same economics,
express it once as modelled events and once as raw logs, and require the two
paths to produce an identical share map.
"""

from __future__ import annotations

import random
import unittest

from sra.sim.indexer import Settled, apply, index
from sra.sim.logdecode import (EPOCHS_PER_DAY, RAIL_SETTLED_TOPIC, LogError,
                               RailCreated, RailSettled, decode_log, encode_log,
                               keccak256, to_settled, topic0)
from sra.sim.registry import Registry

FEE = 0.005
USDC = "0x" + "cd" * 20
VALIDATOR = "0x" + "0f" + "00" * 18 + "01"
# Real logs carry addresses; the fixture uses fixed ones so the registry's
# (payer, operator) pairs and the decoded pairs are the same strings.
ALICE = "0x" + "a1" * 20
BOB = "0x" + "b0" * 20
CAROL = "0x" + "ca" * 20
MALLORY = "0x" + "11" * 20
OP1 = "0x" + "01" * 20
OP2 = "0x" + "02" * 20


def rail(rail_id: int, payer: str, operator: str = "0x" + "0e" * 20,
         validator: str = VALIDATOR, block: int = 1) -> RailCreated:
    return RailCreated(rail_id=rail_id, payer=payer, payee=operator, token=USDC,
                       operator=operator, validator=validator, commission_rate_bps=50,
                       block_number=block, log_index=rail_id)


def settlement(rail_id: int, day: int, usd: float, block: int | None = None) -> RailSettled:
    gross = int(round(usd * 1_000_000))
    network = gross // 200
    commission = (gross - network) * 50 // 10_000
    return RailSettled(rail_id=rail_id, total_settled=gross,
                       net_payee=gross - network - commission,
                       operator_commission=commission, network_fee=network,
                       settled_up_to=day * EPOCHS_PER_DAY,
                       block_number=block if block is not None else 10 + day,
                       log_index=rail_id)


class Decoding(unittest.TestCase):
    def test_keccak_vectors(self):
        self.assertEqual(keccak256(b"").hex(),
                         "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(topic0("Transfer(address,address,uint256)"),
                         "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef")
        self.assertEqual(RAIL_SETTLED_TOPIC,
                         topic0("RailSettled(uint256,uint256,uint256,uint256,uint256,uint256)"))

    def test_round_trip(self):
        for original in (rail(7, "0x" + "aa" * 20), settlement(7, 30, 123.45)):
            decoded = decode_log(encode_log(original))
            self.assertEqual(decoded, original)

    def test_split_that_does_not_add_up_is_refused(self):
        log = encode_log(settlement(7, 1, 10.0))
        words = [1000, 900, 50, 40, EPOCHS_PER_DAY]
        log["data"] = "0x" + "".join(f"{w:064x}" for w in words)
        with self.assertRaises(LogError) as ctx:
            decode_log(log)
        self.assertIn("!=", str(ctx.exception))

    def test_foreign_log_is_ignored(self):
        self.assertIsNone(decode_log({"topics": ["0x" + "11" * 32], "data": "0x",
                                      "blockNumber": "0x1", "logIndex": "0x0"}))

    def test_validator_is_the_pair_side_and_operator_is_the_fallback(self):
        self.assertEqual(rail(1, "0x" + "aa" * 20).pair, ("0x" + "aa" * 20, VALIDATOR))
        no_validator = rail(2, "0x" + "bb" * 20, validator="0x" + "00" * 20)
        self.assertEqual(no_validator.pair, ("0x" + "bb" * 20, "0x" + "0e" * 20))

    def test_epochs_become_days_and_base_units_become_usd(self):
        evs, refused = to_settled([encode_log(rail(1, "0x" + "aa" * 20)),
                                   encode_log(settlement(1, 7, 250.0))])
        self.assertEqual(refused, [])
        self.assertEqual(evs, [Settled("0x" + "aa" * 20, VALIDATOR, 250.0, 7)])


class EndToEnd(unittest.TestCase):
    """Raw logs -> Settled -> index -> shares, against the modelled path."""

    def setUp(self):
        self.reg = Registry(min_bond=1_000)
        self.reg.register("h1", 1_000, [(ALICE, OP1), (BOB, OP1)], 0)
        self.reg.register("h2", 1_000, [(CAROL, OP2)], 0)

    def _raw(self) -> list[dict]:
        logs = [encode_log(rail(1, ALICE, operator=OP1, validator=OP1)),
                encode_log(rail(2, BOB, operator=OP1, validator=OP1)),
                encode_log(rail(3, CAROL, operator=OP2, validator=OP2)),
                encode_log(rail(4, MALLORY, operator=OP1, validator=OP1))]
        for day in range(0, 120, 10):
            logs.append(encode_log(settlement(1, day, 200.0)))
        for day in range(0, 30, 10):
            logs.append(encode_log(settlement(2, day, 200.0)))
        for day in range(0, 200, 10):
            logs.append(encode_log(settlement(3, day, 150.0)))
        # rail 4 is created but its settlements are unbound: it settles against
        # a rail nobody bound, which must be visible and ignored.
        logs.append(encode_log(settlement(99, 5, 5_000.0)))
        bad = encode_log(settlement(1, 9, 10.0))
        bad["data"] = "0x" + "".join(f"{w:064x}" for w in (1000, 900, 50, 40, 0))
        logs.append(bad)
        return logs

    def _modelled(self) -> list[Settled]:
        out = []
        for day in range(0, 120, 10):
            out.append(Settled(ALICE, OP1, 200.0, day))
        for day in range(0, 30, 10):
            out.append(Settled(BOB, OP1, 200.0, day))
        for day in range(0, 200, 10):
            out.append(Settled(CAROL, OP2, 150.0, day))
        return out

    def test_raw_logs_rebuild_the_same_share_map(self):
        evs, refused = to_settled(self._raw())
        self.assertEqual(len(refused), 2, [r.reason for r in refused])   # unknown rail + bad split

        raw_reg = Registry(min_bond=1_000)
        raw_reg.register("h1", 1_000, [(ALICE, OP1), (BOB, OP1)], 0)
        raw_reg.register("h2", 1_000, [(CAROL, OP2)], 0)
        apply(index(evs, raw_reg, FEE), raw_reg)

        modelled_reg = Registry(min_bond=1_000)
        modelled_reg.register("h1", 1_000, [(ALICE, OP1), (BOB, OP1)], 0)
        modelled_reg.register("h2", 1_000, [(CAROL, OP2)], 0)
        apply(index(self._modelled(), modelled_reg, FEE), modelled_reg)

        self.assertEqual(raw_reg.shares("composite"), modelled_reg.shares("composite"))
        self.assertEqual(raw_reg.shares("fpv"), modelled_reg.shares("fpv"))

    def test_arrival_order_does_not_change_the_share_map(self):
        logs = self._raw()
        evs, _ = to_settled(logs)
        ref = Registry(min_bond=1_000)
        ref.register("h1", 1_000, [(ALICE, OP1), (BOB, OP1)], 0)
        ref.register("h2", 1_000, [(CAROL, OP2)], 0)
        apply(index(evs, ref, FEE), ref)
        expected = ref.shares("composite")

        rng = random.Random(4)
        for _ in range(5):
            shuffled = list(logs)
            rng.shuffle(shuffled)
            got_evs, _ = to_settled(shuffled)
            reg = Registry(min_bond=1_000)
            reg.register("h1", 1_000, [(ALICE, OP1), (BOB, OP1)], 0)
            reg.register("h2", 1_000, [(CAROL, OP2)], 0)
            apply(index(got_evs, reg, FEE), reg)
            self.assertEqual(reg.shares("composite"), expected)

    def test_conflicting_rail_creation_keeps_the_first(self):
        logs = [encode_log(rail(5, ALICE, operator=OP1, validator=OP1)),
                encode_log(rail(5, MALLORY, operator=OP1, validator=OP1, block=2)),
                encode_log(settlement(5, 3, 10.0))]
        evs, refused = to_settled(logs)
        self.assertEqual(len(refused), 1)
        self.assertIn("different parties", refused[0].reason)
        self.assertEqual([e.payer for e in evs], [ALICE])


if __name__ == "__main__":
    unittest.main()

    def test_the_committed_calibration_run_is_reproducible(self):
        # CI runs scripts/calibration_run.py and requires `git diff --exit-code`;
        # this pins the numbers the committed report states, so a silent change
        # in the metric or the decoder fails the suite too.
        import importlib.util
        import pathlib
        root = pathlib.Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location("calibration_run", root / "scripts" / "calibration_run.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = mod.run()
        self.assertTrue(out["two_paths_agree"])
        self.assertEqual(out["events"], 1308)
        self.assertEqual(len(out["refused"]), 1)
        self.assertIn("!=", out["refused"][0]["reason"])
        shares = out["shares"]["composite"]
        self.assertAlmostEqual(shares["h2"], 0.3570, places=3)


class Pricing(unittest.TestCase):
    """The pricing numbers the calibration report states, pinned."""

    def test_ticket_and_bond_levers(self):
        from sra.sim.pricing import (bond_that_matches_the_share, breakeven_ticket,
                                     client_upkeep_per_month, proportional_bond,
                                     return_on_min_bond, share_value_per_day)
        self.assertAlmostEqual(share_value_per_day(1_000), 350.0)
        self.assertAlmostEqual(client_upkeep_per_month(), 1.5)
        self.assertAlmostEqual(breakeven_ticket(1_000), 17_500.0, places=-2)
        self.assertAlmostEqual(return_on_min_bond(1_000), 10.5, places=2)
        self.assertAlmostEqual(bond_that_matches_the_share(1_000), 10_500.0, places=-1)
        # The spec's bond rule and the model's flat floor disagree by ~31x here.
        self.assertGreaterEqual(proportional_bond(share_value_per_day(1_000)), 31_000)
