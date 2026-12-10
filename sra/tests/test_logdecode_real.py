"""The raw-log front end reads logs Filecoin Pay itself emitted.

`sra/sim/logdecode.py` was written against the contract's event signatures and tested on
synthesised logs, because Calibration no longer holds the range it would need. That leaves
one question a reviewer is right to ask: does the decoder read a log the contract actually
emitted, or only one shaped like it?

`sra/tests/data/real_logs_sample.jsonl` answers it. The five lines are copied from
`f02/fixtures/real_logs.jsonl` in github.com/simsue-labs/f02-auto-streams, produced by
running the real `FilecoinPayV1` (pinned `04ded6a`) in a Foundry test: two rail creations
and three settlements, with the fee split the contract computed itself. The chain
coordinates are the test harness's, which is why only the event *content* is asserted here.

Run from the repository root: python3 -m unittest discover -s sra/tests -t .
"""

from __future__ import annotations

import json
import pathlib
import unittest

from sra.sim.logdecode import RailCreated, RailSettled, decode_log

DATA = pathlib.Path(__file__).resolve().parent / "data" / "real_logs_sample.jsonl"


class ContractLogs(unittest.TestCase):
    def setUp(self):
        self.entries = [json.loads(line) for line in DATA.read_text().splitlines() if line.strip()]
        self.events = [decode_log(e) for e in self.entries]

    def test_every_line_is_an_event_the_decoder_knows(self):
        kinds = [type(e).__name__ for e in self.events if e is not None]
        self.assertEqual(kinds.count("RailCreated"), 2)
        self.assertEqual(kinds.count("RailSettled"), 3)

    def test_the_rails_are_the_ones_the_test_created(self):
        created = [e for e in self.events if isinstance(e, RailCreated)]
        self.assertEqual([e.rail_id for e in created], [1, 2])
        # the generator uses fixed addresses so the file is reproducible
        self.assertTrue(all(e.payer.startswith("0x") and len(e.payer) == 42 for e in created))
        self.assertEqual(len({e.operator for e in created}), 1)

    def test_the_fee_split_holds_on_the_contracts_own_numbers(self):
        for e in self.events:
            if isinstance(e, RailSettled):
                self.assertEqual(
                    e.total_settled,
                    e.net_payee + e.operator_commission + e.network_fee,
                    f"rail {e.rail_id} at {e.settled_up_to} does not split",
                )
                self.assertGreater(e.network_fee, 0)

    def test_the_decoder_refuses_a_tampered_split(self):
        broken = json.loads(json.dumps(self.entries))
        for entry in broken:
            event = decode_log(entry)
            if isinstance(event, RailSettled):
                data = entry["data"]
                entry["data"] = data[:64] + ("ff" * 32) + data[128:]
                break
        with self.assertRaises(ValueError):
            for entry in broken:
                decode_log(entry)


if __name__ == "__main__":
    unittest.main()
