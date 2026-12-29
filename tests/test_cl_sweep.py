"""Crossover / phase-margin extraction and load summary of bin/cl_sweep.py (issue #613)."""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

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

    def test_invalid_frequency_axis_cannot_pass(self):
        for freq in ([1, 1], [2, 1], [0, 1], [-1, 1], [1, math.nan], [1, math.inf]):
            with self.subTest(freq=freq):
                result = cl_sweep.analyze_loop_gain(freq, [2+0j, 0.5+0j])
                self.assertEqual(result["status"], "invalid_data")
                self.assertIsNone(result["crossover_hz"])
                self.assertFalse(cl_sweep.meets(result))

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
        self.assertEqual(s["largest_all_corner_pass"], "5p")
        self.assertEqual(s["first_load_not_all_passing"], "3p")
        self.assertEqual(s["passes_above_first_fail"], ["5p"])
        self.assertEqual([(n["from"], n["to"]) for n in s["nonmonotonic"]], [("3p", "5p")])

    def test_incomplete_coverage_cannot_pass(self):
        s = cl_sweep.summarize([row("2p", 64)], ["2p"], 2)
        self.assertIsNone(s["largest_all_corner_pass"])


class Campaign(unittest.TestCase):
    def run_campaign(self, status, *, include_vectors=False):
        p = cl_sweep.p
        pdk = SimpleNamespace(matches_pin=True, variant="sky130A", installed_commit="pin",
                              pin={"open_pdks_commit": "pin"})
        control = {"status": "pass", "corners": [
            {"process": corner, "temperature_c": temp, "supply_v": {"vdd": vdd}, "status": "pass",
             "measurements": [{"name": "gbw_hz", "value": 1e7}, {"name": "phase_margin_deg", "value": 65}]}
            for corner, temp, vdd in p.supply_points(cl_sweep.CORNERS, cl_sweep.TEMPS, "cartesian", cl_sweep.SUPPLIES)
        ]}

        def submit(path, tag, stage, backend):
            if tag == "ac":
                return control, 1.0, None
            unity = {"status": status, "corners": []}
            if include_vectors:
                # Tv approaches -1 with nearly 180 degrees of lag while Ti stays at 10.
                vectors = {"out": ([-10, 0.9], [0, 0.1]), "inn": ([1, 1], [0, 0]),
                           "ix": ([10, 10], [0, 0]), "iy": ([1, 1], [0, 0])}
                data = {f"v({name}{cl_sweep.tag_of(cl)})": {"real": real, "imag": imag}
                        for cl in cl_sweep.LOADS for name, (real, imag) in vectors.items()}
                sidecar = stage / "vectors.json"
                sidecar.write_text(json.dumps({"frequency_hz": [1, 1e6], "data": data}))
                unity["corners"] = [{**point, "artifacts": {"complex_vectors": str(sidecar)}}
                                    for point in control["corners"]]
            return unity, 1.0, None

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reference = f"{cl_sweep.CONTROL_REFERENCE}-ac.csv"
            (root / reference).write_bytes((p.RECORDS_DIR / reference).read_bytes())
            with (mock.patch.multiple(p, RECORDS_DIR=root, SNAPSHOT_DIR=root / "snapshots", REPO_ROOT=root,
                                      resolve_pdk=lambda: pdk, git_sha=lambda _: "abcdef1",
                                      klt_version=lambda: "test", _timed_klt_submit=submit),
                  mock.patch.multiple(p.artifact_store, preflight=mock.Mock(), stage_dir=mock.Mock(return_value=root),
                                      store=mock.Mock())):
                code = cl_sweep.main()
            return code, json.loads(next(root.glob("*.clload.json")).read_text())

    def test_missing_unity_coverage_keeps_diagnostics_and_fails(self):
        for status in ("fail", "pass"):
            with self.subTest(status=status):
                code, record = self.run_campaign(status)
                self.assertEqual(record["control"]["points"], 45)
                self.assertEqual(sum(e.endswith("sim_error") for e in record["errors"]), 765)
                self.assertNotEqual(code, 0)

    def test_measured_low_margin_is_successful_characterization(self):
        code, record = self.run_campaign("pass", include_vectors=True)
        self.assertEqual(record["errors"], [])
        self.assertIsNone(record["summary"]["largest_all_corner_pass"])
        self.assertEqual(code, 0)

    def test_failed_report_with_complete_vectors_still_fails(self):
        code, record = self.run_campaign("fail", include_vectors=True)
        self.assertIn("cl-unity: report status fail", record["errors"])
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
