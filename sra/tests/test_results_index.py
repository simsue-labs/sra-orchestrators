"""Every file in results/ is in the report index, and every command in it exists.

M2 asks for "a report with every figure reproducible from committed scripts". A report is only
as good as its index: a figure quoted without the command that produced it is a number the
reviewer has to trust, and this repository's whole argument is that a reviewer should not have
to. So the index is checked rather than written once:

* every file in `results/` and `sra/results/` has a row;
* every `scripts/*.py` or `python3 -m ...` command in a row resolves;
* the index states where the model is wrong, because the acceptance names that too.

A new figure that is not indexed fails here, which is the moment to write the row.
"""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "report" / "RESULTS.md"
RESULT_DIRS = [ROOT / "results", ROOT / "sra" / "results"]

# Figures a reader is meant to open; jsonl is data behind another figure, not one itself.
SKIP_SUFFIX = {".jsonl"}


class TestEveryFigureIsIndexed(unittest.TestCase):
    def setUp(self) -> None:
        self.text = INDEX.read_text()
        self.rows = [l for l in self.text.splitlines() if l.startswith("| ") and "`" in l]

    def test_every_result_file_has_a_row(self):
        missing = []
        for d in RESULT_DIRS:
            for path in sorted(d.iterdir()):
                if not path.is_file() or path.suffix in SKIP_SUFFIX:
                    continue
                if f"{path.parent.name}/{path.name}" not in self.text:
                    missing.append(str(path.relative_to(ROOT)))
        self.assertEqual(missing, [], f"figures with no row in report/RESULTS.md: {missing}")

    def test_every_command_resolves(self):
        commands = re.findall(r"`(python3 (?:scripts/[a-z_0-9]+\.py|-m [a-z_.]+))`", self.text)
        self.assertGreater(len(commands), 5, "the index should name more than five commands")
        died = []
        for cmd in commands:
            if cmd.startswith("python3 scripts/"):
                if not (ROOT / cmd.split()[1]).exists():
                    died.append(cmd)
            else:
                mod = cmd.split()[-1]
                if not (ROOT / (mod.replace(".", "/") + ".py")).exists() and not (
                        ROOT / mod.replace(".", "/") / "__init__.py").exists():
                    died.append(cmd)
        self.assertEqual(died, [], f"commands in the index that do not resolve: {died}")

    def test_the_index_says_where_the_model_is_wrong(self):
        # M2's acceptance has two halves, and this is the half a report can quietly skip.
        self.assertIn("Where the model is wrong", self.text)
        for claim in ("exogenous", "synthesised", "Phase 1"):
            self.assertIn(claim, self.text, f"the limitations section should name {claim}")


if __name__ == "__main__":
    unittest.main()
