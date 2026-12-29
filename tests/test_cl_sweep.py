"""Crossover / phase-margin extraction and load summary of bin/cl_sweep.py (issue #613)."""

import csv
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

    def test_unity_contact_that_does_not_traverse_cannot_pass(self):
        freq = [1, 10, 100, 1000, 10000]
        cases = {
            "tangency_at_minus_180": [2, -2j, -1, -2j, -0.5j],
            "tangency_from_below": [2, -0.5j, -1j, -0.5j, -0.5j],
            "plateau": [2, -2j, -1j, -1j, -0.5j],
            "ends_on_unity": [2, -2j, -2j, -2j, -1j],
        }
        for name, t in cases.items():
            with self.subTest(name):
                r = cl_sweep.analyze_loop_gain(freq, [complex(v) for v in t])
                self.assertEqual(r["status"], "ambiguous_unity_contact")
                self.assertFalse(cl_sweep.meets(r))

    def test_sample_exactly_on_unity_counts_once(self):
        r = cl_sweep.analyze_loop_gain([1, 10, 100], [2+0j, -1j, -0.5j])
        self.assertEqual((r["status"], r["n_crossings"], r["crossover_hz"]), ("ok", 1, 10))
        self.assertAlmostEqual(r["phase_margin_deg"], 90)
        extra = cl_sweep.analyze_loop_gain([1, 10, 100, 1000], [2+0j, -1j, -0.5j, -2j])
        self.assertEqual((extra["status"], extra["n_crossings"]), ("multiple_crossings", 2))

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

    def test_flagged_margins_are_left_out_of_extrema_and_trends(self):
        rows = [row("2p", 64), row("3p", 180, "multiple_crossings"), row("5p", 61)]
        s = cl_sweep.summarize(rows, ["2p", "3p", "5p"], 1)
        self.assertEqual(s["nonmonotonic"], [])
        flagged = s["per_load"][1]
        self.assertEqual((flagged["flagged"], flagged["worst"], flagged["pm_max_deg"]), (1, None, None))

    def test_incomplete_coverage_cannot_pass(self):
        s = cl_sweep.summarize([row("2p", 64)], ["2p"], 2)
        self.assertIsNone(s["largest_all_corner_pass"])


class Campaign(unittest.TestCase):
    CONTROL_POINT = ("tt", 125.0, 1.62)

    def run_campaign(self, status, *, include_vectors=False, n_freq=len(cl_sweep.UNITY_AC_FREQS),
                     damage=None, local_tags=(), duplicate_tag=None,
                     control_values=None, control_status="pass"):
        p = cl_sweep.p
        pdk = SimpleNamespace(matches_pin=True, variant="sky130A", installed_commit="pin",
                              pin={"open_pdks_commit": "pin"})
        reference = p.RECORDS_DIR / f"{cl_sweep.CONTROL_REFERENCE}-ac.csv"
        with reference.open() as f:
            ref = {(r["corner"], float(r["temp_c"]), float(r["vdd_v"])): r for r in csv.DictReader(f)}
        points = list(p.supply_points(cl_sweep.CORNERS, cl_sweep.TEMPS, "cartesian", cl_sweep.SUPPLIES))
        control = {"status": control_status, "corners": []}
        for point in points:
            corner, temp, vdd = point
            values = {name: float(ref[point][name]) for name in ("gbw_hz", "phase_margin_deg")}
            unit_status = "pass"
            if point == self.CONTROL_POINT:
                values.update(control_values or {})
                unit_status = control_status
            control["corners"].append({
                "process": corner, "temperature_c": temp, "supply_v": {"vdd": vdd}, "status": unit_status,
                "measurements": [{"name": name, "value": value,
                                  "status": unit_status if name == "phase_margin_deg" else "pass"}
                                 for name, value in values.items()],
            })

        def submit(path, tag, stage, backend):
            env = {} if tag in local_tags else {"environment": {"remote": {"job_id": tag}}}
            if tag == "ac":
                extra = control["corners"][:1] if duplicate_tag == tag else []
                return {**control, "corners": control["corners"] + extra, **env}, 1.0, None
            unity = {"status": status, "corners": [], **env}
            if include_vectors:
                # Tv approaches -1 with nearly 180 degrees of lag while Ti stays at 10.
                n_low, n_high = 300, len(cl_sweep.UNITY_AC_FREQS) - 300
                vectors = {"out": ([-10] * n_low + [0.9] * n_high, [0] * n_low + [0.1] * n_high),
                           "inn": ([1] * (n_low + n_high), [0] * (n_low + n_high)),
                           "ix": ([10] * (n_low + n_high), [0] * (n_low + n_high)),
                           "iy": ([1] * (n_low + n_high), [0] * (n_low + n_high))}
                data = {f"v({name}{cl_sweep.tag_of(cl)})": {"real": real[:n_freq], "imag": imag[:n_freq]}
                        for cl in cl_sweep.LOADS for name, (real, imag) in vectors.items()}
                sidecar = stage / "vectors.json"
                payload = {"frequency_hz": list(cl_sweep.UNITY_AC_FREQS[:n_freq]), "data": data}
                sidecar.write_text(json.dumps(payload))
                paths = [str(sidecar)] * len(control["corners"])
                if damage == "missing_file":
                    paths[0] = str(stage / "absent.json")
                elif damage == "missing_vector":
                    del data[f"v(ix{cl_sweep.tag_of(cl_sweep.LOADS[0])})"]
                    partial = stage / "partial.json"
                    partial.write_text(json.dumps(payload))
                    paths[0] = str(partial)
                unity["corners"] = [
                    {"process": corner, "temperature_c": temp, "supply_v": {"vdd": vdd}, "status": "pass",
                     "artifacts": {"complex_vectors": path}}
                    for (corner, temp, vdd), path in zip(points, paths)
                ]
            if duplicate_tag == tag:
                unity["corners"] = unity["corners"] + unity["corners"][:1]
            return unity, 1.0, None

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / reference.name).write_bytes(reference.read_bytes())
            with (mock.patch.multiple(p, RECORDS_DIR=root, SNAPSHOT_DIR=root / "snapshots", REPO_ROOT=root,
                                      resolve_pdk=lambda: pdk, git_sha=lambda _: "abcdef1",
                                      klt_version=lambda: "test", _timed_klt_submit=submit),
                  mock.patch.multiple(p.artifact_store, preflight=mock.Mock(), stage_dir=mock.Mock(return_value=root),
                                      store=mock.Mock())):
                code = cl_sweep.main()
            record = json.loads(next(root.glob("*.clload.json")).read_text())
            control_csv = root / f"{record['record_id']}-clload-control.csv"
            control_rows = []
            if control_csv.exists():
                with control_csv.open() as f:
                    control_rows = list(csv.DictReader(f))
            return code, record, control_rows

    def test_control_limit_miss_is_included_in_drift_and_keeps_grade(self):
        code, record, controls = self.run_campaign(
            "pass", include_vectors=True,
            control_values={"gbw_hz": 18e6, "phase_margin_deg": 59.0}, control_status="fail")
        self.assertEqual(code, 1)
        self.assertEqual(record["errors"], ["ac: report status fail", "control tt/125C/1.62V: failed a control limit"])
        self.assertEqual(record["control"]["points"], 45)
        self.assertAlmostEqual(record["control"]["max_abs_pm_diff_deg"], 5.28773552655947)
        self.assertAlmostEqual(record["control"]["max_rel_gbw_diff"], 1 - 18e6 / 18448800)
        self.assertEqual(len(controls), 45)
        failed, = (r for r in controls if r["status"] == "fail")
        self.assertEqual((failed["corner"], float(failed["temp_c"]), float(failed["vdd_v"])),
                         self.CONTROL_POINT)
        self.assertEqual(float(failed["phase_margin_deg"]), 59.0)

    def test_invalid_control_measurements_are_reported_and_excluded(self):
        for name, value in (("phase_margin_deg", math.nan), ("phase_margin_deg", math.inf),
                            ("gbw_hz", math.inf), ("gbw_hz", 0.0), ("gbw_hz", -1.0),
                            ("phase_margin_deg", None), ("gbw_hz", "invalid"), ("gbw_hz", True)):
            with self.subTest(name=name, value=value):
                code, record, controls = self.run_campaign(
                    "pass", include_vectors=True, control_values={name: value})
                self.assertEqual(code, 1)
                error, = record["errors"]
                self.assertTrue(error.startswith("control tt/125C/1.62V:"), error)
                self.assertIn(name, error)
                self.assertEqual(record["control"]["points"], 44)
                self.assertEqual(record["control"]["max_abs_pm_diff_deg"], 0.0)
                self.assertEqual(record["control"]["max_rel_gbw_diff"], 0.0)
                self.assertEqual(len(controls), 44)
                self.assertNotIn(self.CONTROL_POINT, {
                    (r["corner"], float(r["temp_c"]), float(r["vdd_v"])) for r in controls
                })

    def test_missing_unity_coverage_keeps_diagnostics_and_fails(self):
        for status in ("fail", "pass"):
            with self.subTest(status=status):
                code, record, _ = self.run_campaign(status)
                self.assertEqual(record["control"]["points"], 45)
                self.assertEqual(sum(e.endswith("sim_error") for e in record["errors"]), 765)
                self.assertNotEqual(code, 0)

    def test_measured_low_margin_is_successful_characterization(self):
        code, record, _ = self.run_campaign("pass", include_vectors=True)
        self.assertEqual(record["errors"], [])
        self.assertIsNone(record["summary"]["largest_all_corner_pass"])
        self.assertEqual(code, 0)

    def test_truncated_trace_cannot_pass(self):
        code, record, _ = self.run_campaign("pass", include_vectors=True, n_freq=301)
        self.assertEqual(sum(e.endswith("incomplete_frequency_grid") for e in record["errors"]), 765)
        self.assertIsNone(record["summary"]["largest_all_corner_pass"])
        self.assertEqual(sum(e["meeting"] for e in record["summary"]["per_load"]), 0)
        self.assertNotEqual(code, 0)

    def test_unusable_shared_axis_reports_the_cause_for_every_load(self):
        cases = (
            (None, "sim_error"),
            ({}, "missing_vectors (KeyError: 'frequency_hz')"),
            ({"frequency_hz": [*FREQ[:-1], FREQ[-1] * 1.01]}, "incomplete_frequency_grid"),
        )
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                cl_sweep, CORNERS=["tt"], TEMPS=[27], SUPPLIES=[1.8]):
            sidecar = Path(tmp) / "vectors.json"
            report = {"corners": [{"process": "tt", "temperature_c": 27, "supply_v": {"vdd": 1.8},
                                   "status": "pass", "artifacts": {"complex_vectors": str(sidecar)}}]}
            for payload, diagnostic in cases:
                with self.subTest(diagnostic=diagnostic):
                    sidecar.write_text(json.dumps(payload))
                    errors = []
                    rows = cl_sweep.unity_rows(report, errors)
                    self.assertEqual(errors, [f"{cl} tt/27C/1.8V: {diagnostic}" for cl in cl_sweep.LOADS])
                    self.assertEqual([r["n_crossings"] for r in rows], [0] * len(cl_sweep.LOADS))

    def test_incomplete_vector_artifact_keeps_other_measurements(self):
        for damage, n_bad in (("missing_file", len(cl_sweep.LOADS)), ("missing_vector", 1)):
            with self.subTest(damage=damage):
                code, record, _ = self.run_campaign("pass", include_vectors=True, damage=damage)
                self.assertEqual(len(record["errors"]), n_bad)
                self.assertTrue(all("missing_vectors (" in e for e in record["errors"]))
                per_load = record["summary"]["per_load"]
                self.assertEqual(sum(e["flagged"] for e in per_load), n_bad)
                self.assertEqual(sum(e["worst"] is not None for e in per_load), len(cl_sweep.LOADS))
                self.assertNotEqual(code, 0)

    def test_response_without_fleet_provenance_is_not_graded(self):
        for tag in ("ac", "cl-unity"):
            with self.subTest(tag=tag):
                code, record, _ = self.run_campaign("pass", include_vectors=True, local_tags=(tag,))
                self.assertIn(f"{tag}: batch response carries no environment.remote provenance -- refusing",
                              record["errors"])
                self.assertEqual([j["tag"] for j in record["klt_jobs"]], ["ac", "cl-unity"])
                self.assertEqual(record["control"]["points"], 0 if tag == "ac" else 45)
                graded = sum(e["meeting"] + e["points"] - e["flagged"] for e in record["summary"]["per_load"])
                self.assertEqual(graded == 0, tag == "cl-unity")
                self.assertNotEqual(code, 0)

    def test_duplicate_corner_loses_only_its_own_job(self):
        for tag in ("ac", "cl-unity"):
            with self.subTest(tag=tag):
                code, record, _ = self.run_campaign("pass", include_vectors=True, duplicate_tag=tag)
                self.assertTrue(any(e.startswith(f"{tag}: duplicate klt report unit 46 ") for e in record["errors"]))
                self.assertEqual(record["control"]["points"], 0 if tag == "ac" else 45)
                flagged = sum(e["flagged"] for e in record["summary"]["per_load"])
                self.assertEqual(flagged, 765 if tag == "cl-unity" else 0)
                self.assertNotEqual(code, 0)

    def test_failed_report_with_complete_vectors_still_fails(self):
        code, record, _ = self.run_campaign("fail", include_vectors=True)
        self.assertIn("cl-unity: report status fail", record["errors"])
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
