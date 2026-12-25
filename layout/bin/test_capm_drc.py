#!/usr/bin/env python3
"""Unit tests for the tool-free helpers in layout/bin/capm-drc.py."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("capm_drc", HERE / "capm-drc.py")
capm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(capm)


class EnableFeol(unittest.TestCase):
    def test_flips_the_one_constant(self):
        out = capm.enable_feol("FEOL    = false # x\nBEOL    = true\n")
        self.assertEqual(out, "FEOL    = true # x\nBEOL    = true\n")

    def test_refuses_a_deck_without_the_line(self):
        with self.assertRaises(capm.BuildError):
            capm.enable_feol("BEOL = true\n")


class ParseReport(unittest.TestCase):
    def test_counts_every_category_and_lists_capm_rules(self):
        xml = (
            "<report-database><categories>"
            "<category><name>capm.1</name></category>"
            "<category><name>capm.10</name></category>"
            "<category><name>m3.1</name></category>"
            "</categories><items>"
            "<item><category>'capm.10'</category></item>"
            "<item><category>'capm.10'</category></item>"
            "<item><category>m3.1</category></item>"
            "</items></report-database>"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.lyrdb"
            path.write_text(xml)
            ran, counts = capm.parse_report(path)
        self.assertEqual(ran, ["capm.1", "capm.10"])
        self.assertEqual(counts, {"capm.10": 2, "m3.1": 1})


if __name__ == "__main__":
    unittest.main()
