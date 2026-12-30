"""Regression tests for the Pantry snapshot writer.

Uses temporary vault fixtures only; never reads or writes the real vault.
"""

from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import pantry_snapshot as snapshot  # noqa: E402

OWNER = "workflow:pantry-snapshot"
EXPECTED_FRONTMATTER = (
    "---\n"
    "modified_at: 2026-12-31\n"
    "type: pantry-inventory-snapshots\n"
    "maintained_by:\n"
    f"  - {OWNER}\n"
    "---\n"
)


class PantrySnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.vault = Path(temp.name)
        self.pantry = self.vault / "Logistics/库存/Pantry.md"
        self.snapshot = self.vault / "Logistics/库存/Pantry 快照.md"
        self.pantry.parent.mkdir(parents=True)
        self.pantry.write_text("# Pantry\n", encoding="utf-8")
        for name, value in (
            ("VAULT", self.vault),
            ("PANTRY", self.pantry),
            ("SNAPSHOT", self.snapshot),
        ):
            patcher = patch.object(snapshot, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_header_emits_maintained_by_block_list(self):
        stamp = datetime(2026, 12, 31, 3, 0)
        snapshot.write_snapshot(stamp, 12, 34.5)
        text = self.snapshot.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(EXPECTED_FRONTMATTER))
        self.assertIn("# Pantry 库存快照\n", text)
        self.assertIn("| 2026-12-31 | $34.50 | 12 |\n", text)
        self.assertIn("- 2026-12-31 03:00 · $34.50 · 12 项\n", text)

    def test_same_day_rerun_is_idempotent_with_one_row(self):
        stamp = datetime(2026, 12, 31, 3, 0)
        snapshot.write_snapshot(stamp, 12, 34.5)
        first = self.snapshot.read_text(encoding="utf-8")
        snapshot.write_snapshot(stamp, 12, 34.5)
        self.assertEqual(self.snapshot.read_text(encoding="utf-8"), first)

        snapshot.write_snapshot(datetime(2026, 12, 31, 4, 5), 11, 30.25)
        second = self.snapshot.read_text(encoding="utf-8")
        self.assertTrue(second.startswith(EXPECTED_FRONTMATTER))
        self.assertEqual(second.count("| 2026-12-31 |"), 1)
        self.assertEqual(second.count("- 2026-12-31 "), 1)
        self.assertIn("| 2026-12-31 | $30.25 | 11 |\n", second)
        self.assertIn("- 2026-12-31 04:05 · $30.25 · 11 项\n", second)

    def test_existing_history_is_preserved_and_ordered(self):
        self.snapshot.write_text(
            "---\n"
            "modified_at: 2026-12-24\n"
            "type: pantry-inventory-snapshots\n"
            "---\n"
            "# Pantry 库存快照\n\n"
            "| 日期 | 现有库存 | 库存项数 |\n"
            "| --- | --- | --- |\n"
            "| 2026-12-24 | $10.00 | 2 |\n"
            "| 2026-12-17 | $20.00 | 4 |\n\n"
            "- 2026-12-24 03:00 · $10.00 · 2 项\n"
            "- 2026-12-17 03:00 · $20.00 · 4 项\n",
            encoding="utf-8",
        )
        snapshot.write_snapshot(datetime(2026, 12, 31, 3, 0), 5, 40.0)
        text = self.snapshot.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(EXPECTED_FRONTMATTER))
        self.assertLess(
            text.index("| 2026-12-17 | $20.00 | 4 |"),
            text.index("| 2026-12-24 | $10.00 | 2 |"),
        )
        self.assertLess(
            text.index("| 2026-12-24 | $10.00 | 2 |"),
            text.index("| 2026-12-31 | $40.00 | 5 |"),
        )
        self.assertLess(
            text.index("- 2026-12-17 03:00 · $20.00 · 4 项"),
            text.index("- 2026-12-24 03:00 · $10.00 · 2 项"),
        )
        self.assertLess(
            text.index("- 2026-12-24 03:00 · $10.00 · 2 项"),
            text.index("- 2026-12-31 03:00 · $40.00 · 5 项"),
        )
        self.assertEqual(text.count("maintained_by:"), 1)


if __name__ == "__main__":
    unittest.main()
