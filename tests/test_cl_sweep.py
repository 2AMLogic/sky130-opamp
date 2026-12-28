"""Crossover / phase-margin extraction and load summary of bin/cl_sweep.py (issue #613)."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim" / "opamp-characterization" / "bin"))
import cl_sweep  # noqa: E402

FREQ = [10 ** (k / 50) for k in range(451)]


def loop(a0, *poles):
    out = []
    for f in FREQ:
        t = complex(a0)
        for fp in poles:
            t /= 1 + 1j * f / fp
        out.append(t)
    return out


def row(cl, pm, status="ok"):
    return {"cl": cl, "cl_f": cl_sweep.load_farads(cl), "corner": "tt", "temp_c": 27.0, "vdd_v": 1.8,
            "status": status, "crossover_hz": 1e6, "phase_margin_deg": pm}


class AnalyzeLoopGain(unittest.TestCase):
    def test_single_pole(self):
        r = cl_sweep.analyze_loop_gain(FREQ, loop(1000, 1e3))
        self.assertEqual(r["status"], "ok")
        self.assertAlmostEqual(r["crossover_hz"] / 1e6, 1.0, places=3)
        self.assertAlmostEqual(r["phase_margin_deg"], 90.06, places=1)

    def test_phase_beyond_minus_180_is_unwrapped_to_negative_margin(self):
        r = cl_sweep.analyze_loop_gain(FREQ, loop(1e4, 1e3, 1e4, 1e5))
        self.assertEqual(r["status"], "ok")
        fc = r["crossover_hz"]
        expected = 180 - sum(math.degrees(math.atan(fc / fp)) for fp in (1e3, 1e4, 1e5))
        self.assertLess(r["phase_margin_deg"], 0)
        self.assertAlmostEqual(r["phase_margin_deg"], expected, places=1)

    def test_flags(self):
        self.assertEqual(cl_sweep.analyze_loop_gain(FREQ, loop(1e12, 1e3))["status"], "no_crossing")
        self.assertEqual(cl_sweep.analyze_loop_gain(FREQ, loop(0.5, 1e3))["status"], "invalid_low_frequency_loop")
        bumpy = [complex(10 if (i < 100 or 200 <= i < 300) else 0.1) for i in range(len(FREQ))]
        r = cl_sweep.analyze_loop_gain(FREQ, bumpy)
        self.assertEqual((r["status"], r["n_crossings"]), ("multiple_crossings", 3))
        self.assertFalse(cl_sweep.meets({**r, "phase_margin_deg": 90.0}))


class DoubleInjection(unittest.TestCase):
    def test_recovers_return_ratio_with_input_loading(self):
        gm, yo, yin = 1e-3, 2e-6 + 3e-5j, 5e-7j
        v_out_over_inn = -(gm + yin) / yo  # voltage injection
        current_ratio = (gm + yo) / yin  # current injection
        t = cl_sweep.tian_loop_gain(v_out_over_inn, 1, current_ratio, 1)
        self.assertAlmostEqual(abs(t - gm / (yo + yin)) / abs(t), 0, places=9)

    def test_degenerate_sample_is_flagged(self):
        t = cl_sweep.tian_loop_gain(1, 0, 1, 1)
        self.assertEqual(cl_sweep.analyze_loop_gain(FREQ[:2], [t, t])["status"], "invalid_data")


class Summarize(unittest.TestCase):
    def test_bracket_and_nonmonotonic(self):
        s = cl_sweep.summarize([row("2p", 64), row("3p", 56), row("5p", 61)], ["2p", "3p", "5p"], 1)
        self.assertEqual(s["largest_all_corner_pass"], "2p")
        self.assertEqual(s["first_load_not_all_passing"], "3p")
        self.assertEqual(s["passes_above_first_fail"], ["5p"])
        self.assertEqual([(n["from"], n["to"]) for n in s["nonmonotonic"]], [("3p", "5p")])

    def test_incomplete_coverage_cannot_pass(self):
        s = cl_sweep.summarize([row("2p", 64)], ["2p"], 2)
        self.assertIsNone(s["largest_all_corner_pass"])


if __name__ == "__main__":
    unittest.main()
