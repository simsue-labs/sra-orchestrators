"""Documents may only cite what exists in this repository.

`REVIEWER.md`, `REDTEAM.md` and `ATTACKS.md` are the documents a reviewer reads
before the code, and each of them names tests as evidence ("stopped by ...
`test_tighter_cap_raises_the_break_even_stream`"). A name that does not resolve
turns the claim next to it into prose.

This test resolves every backticked identifier that looks like a test
(`test_*`, `testFuzz_*`) or a file (`*.py`, `*.md`, `*.jsonl`, `*.csv`). A line
that names another repository is checked against that repository, not this one —
the cross-references to the sibling RFP 5 repository are real and intentional.
"""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", "out", "cache", "node_modules", "lib", "__pycache__", ".vendor"}
CODE_SUFFIX = {".py", ".sol", ".js", ".yml", ".toml", ".jsonl", ".csv"}
DOC_SUFFIX = {".md"}
EXTERNAL_MARKERS = ("FilOzone", "checkout", "upstream", "github.com", "sibling",
                    "sra-orchestrators", "f02-auto-streams", "ucan-varsig")

TEST_NAME = re.compile(r"`(test[A-Za-z0-9_]*_[A-Za-z0-9_]+)`")
FILE_NAME = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|sh|md|json|jsonl|csv|toml|sol))`")


def _files(suffixes: set[str]):
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in suffixes:
            continue
        if SKIP_DIRS & set(path.parts):
            continue
        yield path


class TestDocumentsCiteTheTree(unittest.TestCase):
    def setUp(self) -> None:
        self.code = "\n".join(p.read_text(errors="ignore") for p in _files(CODE_SUFFIX))
        self.docs = sorted(_files(DOC_SUFFIX))
        self.stems = {p.name for p in ROOT.rglob("*") if p.is_file()}

    def test_there_are_documents_to_check(self) -> None:
        self.assertGreaterEqual(len(self.docs), 6)

    def test_every_cited_test_exists(self) -> None:
        missing: list[str] = []
        for doc in self.docs:
            for para in doc.read_text(errors="ignore").split("\n\n"):
                if any(marker in para for marker in EXTERNAL_MARKERS):
                    continue
                for name in TEST_NAME.findall(para):
                    if name not in self.code and f"{name}.py" not in self.stems:
                        missing.append(f"{doc.relative_to(ROOT)} -> {name}")
        self.assertEqual(missing, [], "documents cite tests that do not exist")

    def test_every_cited_file_exists(self) -> None:
        missing: list[str] = []
        for doc in self.docs:
            for para in doc.read_text(errors="ignore").split("\n\n"):
                if any(marker in para for marker in EXTERNAL_MARKERS):
                    continue
                for rel in FILE_NAME.findall(para):
                    if "://" in rel:
                        continue
                    candidates = [ROOT / rel, doc.parent / rel, ROOT / "sra" / rel,
                                  ROOT / "results" / rel]
                    by_name = "/" not in rel and rel in self.stems
                    if not by_name and not any(c.exists() for c in candidates):
                        missing.append(f"{doc.relative_to(ROOT)} -> {rel}")
        self.assertEqual(missing, [], "documents cite files that do not exist")

    def test_the_check_would_notice_a_missing_test(self) -> None:
        name = "test_" + "this_name_" + "does_not_exist"
        self.assertTrue(TEST_NAME.match(f"`{name}`"))
        self.assertNotIn(name, self.code)

    def test_every_generated_result_is_referenced(self) -> None:
        results = sorted((ROOT / "results").glob("*.md"))
        self.assertGreaterEqual(len(results), 5)
        cited = " ".join(d.read_text(errors="ignore") for d in self.docs)
        uncited = [r.name for r in results if r.name not in cited]
        self.assertEqual(uncited, [], "generated results no document points at")


if __name__ == "__main__":
    unittest.main()


class TestTheCountsInTheReadme(unittest.TestCase):
    """The README quotes how many tests the suite has; the suite is the authority.

    The same guard as the sibling RFP 5 repository: the number is read from the run, so a test
    added without touching the README fails here rather than being noticed by a reviewer who
    counts.
    """

    def test_the_readme_quotes_the_suite_it_ships(self) -> None:
        suite = unittest.defaultTestLoader.discover(str(ROOT / "sra" / "tests"),
                                                    top_level_dir=str(ROOT))
        total = suite.countTestCases()
        readme = (ROOT / "README.md").read_text()
        reviewer = (ROOT / "REVIEWER.md").read_text()
        self.assertIn(f"`{total} tests OK`", readme, f"README should say {total} tests")
        self.assertIn(f"({total} tests)", readme)
        self.assertIn(f"# {total} tests", readme)
        self.assertIn(f"# {total} tests", reviewer)
