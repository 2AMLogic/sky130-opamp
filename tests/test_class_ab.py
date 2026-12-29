"""Simulator-free tests for variants/class-ab tooling (issue 360).

The mismatch reduction (sample-index keying, successful / failed / railed
counts, median / nearest-rank p95 / maximum over successful unrailed samples)
and the fleet-comparison helpers are checked on synthetic responses; the
committed-state class pins the study manifest, the DUT identities and the
generated tables to the committed records.
"""

import copy
import json
import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _paths import EXP, load_module

VAR = EXP / "variants"
MM = load_module("class_ab_mismatch", VAR / "class-ab" / "mismatch.py")
RP = load_module("class_ab_report", VAR / "class-ab" / "report.py")


def unit(sample, sink_ua, pq_uw, vout, vdd=1.8, status="pass"):
    """One Monte Carlo unit in the shape `klt sim monte_carlo` returns."""
    values = {"i_vdd_a": None if pq_uw is None else -pq_uw * 1e-6 / vdd, "vdd_v": vdd,
              "pq_w": None if pq_uw is None else pq_uw * 1e-6,
              "i_sink_a": None if sink_ua is None else sink_ua * 1e-6, "vout_v": vout}
    return {"process": "tt_mm", "temperature_c": 27.0, "supply_v": {"vdd": vdd}, "status": status,
            "monte_carlo": {"sample_index": sample},
            "measurements": [{"name": k, "value": v, "status": "pass"} for k, v in values.items()]}


def response(units, n=MM.N_PLANNED):
    return {"status": "pass", "corner_count": len(units), "monte_carlo": {"n": n, "vary": "mismatch"}, "corners": units}


class ReducePopulation(unittest.TestCase):
    def test_counts_median_p95_and_max_use_successful_unrailed_samples_only(self):
        units = [unit(i, sink, pq, 0.9) for i, (sink, pq) in enumerate(
            [(50 + i, 117 + i) for i in range(98)])]
        units += [unit(98, 500.0, 900.0, 0.05), unit(99, 480.0, 880.0, 1.75)]  # railed: low and high
        out = MM.reduce_population(response(units))
        self.assertEqual(out["counts"], {"planned": 100, "returned": 100, "successful": 100,
                                         "failed": 0, "missing": 0, "railed": 100 - 98,
                                         "successful_unrailed": 98})
        self.assertEqual(out["rows"][98]["railed"], True)
        self.assertEqual(out["rows"][99]["railed"], True)
        s = out["stats"]
        self.assertAlmostEqual(s["i_sink_ua"]["median"], 98.5)
        self.assertEqual(s["i_sink_ua"]["p95"], 143.0)
        self.assertEqual(s["i_sink_ua"]["max"], 147.0)
        self.assertAlmostEqual(s["pq_uw"]["median"], 165.5)
        self.assertAlmostEqual(s["pq_uw"]["p95"], 210.0)
        self.assertAlmostEqual(s["pq_uw"]["max"], 214.0)
        self.assertEqual(s["vout_v"]["min"], 0.9)

    def test_odd_count_median_is_the_middle_order_statistic(self):
        out = MM.reduce_population(response([unit(i, 10 * i, 100 + i, 0.9) for i in range(5)]))
        self.assertEqual(out["stats"]["i_sink_ua"]["median"], 20.0)
        self.assertEqual(out["stats"]["i_sink_ua"]["p95"], 40.0)

    def test_missing_and_failed_samples_are_counted_not_silent(self):
        units = [unit(i, 50.0, 117.0, 0.9) for i in range(1, 97)]          # sample 0 absent
        units += [unit(97, 50.0, 117.0, 0.9, status="error"),
                  unit(98, None, 117.0, 0.9),                               # non-finite measurement
                  unit(99, 50.0, 117.0, 0.9, status="timeout")]
        out = MM.reduce_population(response(units))
        self.assertEqual(out["counts"]["planned"], 100)
        self.assertEqual(out["counts"]["returned"], 99)
        self.assertEqual(out["counts"]["successful"], 96)
        self.assertEqual(out["counts"]["failed"], 3)
        self.assertEqual(out["counts"]["missing"], 1)
        self.assertEqual(out["missing_samples"], [0])
        self.assertEqual(sorted(out["failed_samples"]), [97, 98, 99])
        self.assertEqual(out["stats"]["i_sink_ua"]["n"], 96)

    def test_duplicate_or_foreign_sample_index_is_refused(self):
        with self.assertRaises(MM.MismatchError):
            MM.reduce_population(response([unit(3, 50.0, 117.0, 0.9), unit(3, 51.0, 117.0, 0.9)]))
        with self.assertRaises(MM.MismatchError):
            MM.reduce_population(response([unit(100, 50.0, 117.0, 0.9)]))
        with self.assertRaises(MM.MismatchError):
            MM.reduce_population({"corners": [{"status": "pass", "measurements": []}]})

    def test_railed_uses_the_measured_supply_with_the_plan_margin(self):
        self.assertEqual(MM.RAIL_MARGIN_V, 0.10)
        edge = MM.reduce_population(response([unit(0, 50.0, 117.0, MM.RAIL_MARGIN_V)]))
        inside = MM.reduce_population(response([unit(0, 50.0, 117.0, MM.RAIL_MARGIN_V + 1e-9)]))
        high_edge = MM.reduce_population(response([unit(0, 50.0, 128.0, 1.98 - MM.RAIL_MARGIN_V, vdd=1.98)]))
        high_inside = MM.reduce_population(
            response([unit(0, 50.0, 128.0, 1.98 - MM.RAIL_MARGIN_V - 1e-9, vdd=1.98)]))
        self.assertEqual([r["counts"]["railed"] for r in (edge, inside, high_edge, high_inside)], [1, 0, 1, 0])

    def test_no_successful_unrailed_sample_leaves_statistics_unmeasured(self):
        out = MM.reduce_population(response([unit(0, 50.0, 117.0, 0.02)]))
        self.assertEqual(out["stats"]["i_sink_ua"], {"n": 0, "median": None, "p95": None, "max": None})
        self.assertEqual(out["counts"]["successful_unrailed"], 0)


class RequestCheck(unittest.TestCase):
    def request(self, **override):
        req = {"netlist": "mc-tt-body.spice", "engine": "ngspice", "backend": "batch",
               "models": {"pdk": "sky130A", "lib": "libs.tech/ngspice/sky130.lib.spice"},
               "corners": {"process": ["tt_mm"], "supply_v": {"vdd": [1.8]}, "temperature_c": [27]},
               "analysis": {"kind": "dc", "args": "Vinp 0 1m 1m"},
               "measurements": [{"name": n, "unit": "x", "spice": f".meas dc {n}"} for n in MM.MEASUREMENTS],
               "monte_carlo": {"n": 100, "seed": 360027, "vary": "mismatch"}}
        for k, v in override.items():
            req[k] = v
        return req

    def test_committed_shape_is_accepted(self):
        self.assertEqual(MM.request_problems(self.request(), MM.POPULATIONS["tt"]), [])

    def test_deviation_from_the_plan_is_refused(self):
        pop = MM.POPULATIONS["tt"]
        for bad in ({"backend": "local"}, {"monte_carlo": {"n": 50, "seed": 360027, "vary": "mismatch"}},
                    {"monte_carlo": {"n": 100, "seed": 360125, "vary": "mismatch"}},
                    {"monte_carlo": {"n": 100, "seed": 360027, "vary": "process"}},
                    {"corners": {"process": ["ff_mm"], "supply_v": {"vdd": [1.8]}, "temperature_c": [27]}},
                    {"corners": {"process": ["tt_mm"], "supply_v": {"vdd": [1.98]}, "temperature_c": [27]}},
                    {"corners": {"process": ["tt_mm"], "supply_v": {"vdd": [1.8]}, "temperature_c": [125]}},
                    {"models": {"pdk": "sky130B", "lib": "x"}}, {"netlist": "mc-ff-body.spice"}):
            with self.subTest(bad=bad):
                self.assertTrue(MM.request_problems(self.request(**bad), pop))

    def test_populations_match_the_plan(self):
        self.assertEqual(MM.POPULATIONS["tt"], {"request": "mc-tt-request.json", "process": "tt_mm",
                                                "temperature_c": 27.0, "vdd_v": 1.8, "seed": 360027})
        self.assertEqual(MM.POPULATIONS["ff"], {"request": "mc-ff-request.json", "process": "ff_mm",
                                                "temperature_c": 125.0, "vdd_v": 1.98, "seed": 360125})
        self.assertEqual(MM.N_PLANNED, 100)

    def test_committed_requests_pass(self):
        for name, pop in MM.POPULATIONS.items():
            req = json.loads((MM.PRE_FLEET_DIR / pop["request"]).read_text())
            self.assertEqual(MM.request_problems(req, pop), [], name)


class RetryRule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="class-ab-mc-")
        self.addCleanup(self.tmp.cleanup)
        self.records = Path(self.tmp.name)

    def prior(self, rid, outcome):
        (self.records / f"{rid}-{MM.KIND}-tt.json").write_text(
            json.dumps({"record_id": rid, "outcome": outcome}))

    def test_first_submission_needs_no_retry_flag(self):
        self.assertIsNone(MM.retry_problem("tt", False, self.records))
        self.assertEqual(MM.attempts("tt", self.records), [])

    def test_one_retry_after_a_single_infrastructure_refusal(self):
        self.prior("r1", "infrastructure_refusal")
        self.assertTrue(MM.retry_problem("tt", False, self.records))
        self.assertIsNone(MM.retry_problem("tt", True, self.records))
        self.assertEqual([r for r, _ in MM.attempts("tt", self.records)], ["r1"])

    def test_a_measured_population_is_never_resubmitted(self):
        for outcome in ("measured", "measured_with_errors"):
            self.prior("r1", outcome)
            for retry in (False, True):
                with self.subTest(outcome=outcome, retry=retry):
                    self.assertIn("never resubmitted", MM.retry_problem("tt", retry, self.records))

    def test_the_retry_is_exhausted_after_one_use(self):
        self.prior("r1", "infrastructure_refusal")
        self.prior("r2", "infrastructure_refusal")
        self.assertTrue(MM.retry_problem("tt", True, self.records))

    def test_attempts_are_keyed_by_population(self):
        self.prior("r1", "measured")
        self.assertEqual(MM.attempts("ff", self.records), [])


class Gaps(unittest.TestCase):
    def test_missing_points_are_grouped_by_corner(self):
        expected = RP.expected_points()
        ac = {k: {} for k in expected if k[0] == "ff"}
        ac.pop(("ff", 27, 1.98))
        full = {a: {k: {} for k in expected} for a in RP.ANALYSES}
        grids = {"candidate": {**full, "ac": ac}, "canonical": {**full, "ac": {}, "tran_sr": {}}, "sink": dict(full)}
        self.assertEqual(RP.gap_lines(grids, expected, ("candidate", "canonical", "sink")), [
            "candidate: ac has no row at 13 of 15 points (FS, SF, SS, TT at all three temperatures; FF/27C/1.98V)",
            "canonical: ac has no row at 15 of 15 points (FF, FS, SF, SS, TT at all three temperatures)",
            "canonical: tran_sr has no row at 15 of 15 points (FF, FS, SF, SS, TT at all three temperatures)"])

    def test_non_finite_and_blank_values_are_missing(self):
        self.assertIsNone(RP._number("nan"))
        self.assertIsNone(RP._number(""))
        self.assertIsNone(RP._number(None))
        self.assertEqual(RP._number("7.16"), 7.16)
        self.assertEqual(RP._icmr_cell({"fall_sr_claim_v_per_us": "nan", "fall_class": "inconclusive"}),
                         "— (inconclusive: no claim)")

    def test_request_errors_keep_their_code_and_message(self):
        text = ('icmr-tt: klt sim exit 1: no JSON report on stdout (klt: batch job klt-sim-daa8ce7e0acc submitting\n'
                '{\n  "error": {\n    "message": "batch backend failed: AWS credential resolution failed",\n'
                '    "code": "batch_launch_credentials"\n  }\n})')
        self.assertEqual(RP._short_error(text),
                         "icmr-tt: batch_launch_credentials: batch backend failed: AWS credential resolution failed")
        self.assertEqual(RP._short_error("tran_sr_icmr: no icmr row (failed or absent) for tt/-40C/1.8V -- skipped"),
                         "tran_sr_icmr: no icmr row (failed or absent) for tt/-40C/1.8V -- skipped")

    def test_passive_areas_come_from_the_candidate_cards(self):
        mim, resistor = RP.passive_areas(RP.CANDIDATE.read_text())
        self.assertAlmostEqual(mim, 989.1025)
        self.assertAlmostEqual(resistor, 493.5)


class UngradedRows(unittest.TestCase):
    def grading(self):
        return {"rows": {
            "open_loop_dc_gain": {"status": "pass", "measurements": [
                {"envelope": "ac", "name": "gain_dc_db", "unit": "dB", "limits": {"min": 60.0}, "status": "pass",
                 "worst_case": {"corner_id": "fs/1.800V/125C", "value": 61.64, "margin": 1.64}}]},
            "slew_rate": {"status": "fail", "measurements": [
                {"envelope": "tran-sr", "name": "sr_rise_v_per_us", "unit": "V/us", "limits": {"min": 20.0},
                 "status": "fail", "worst_case": {"corner_id": "ss/1.620V/125C", "value": 16.255, "margin": -3.745}},
                {"envelope": "tran-sr", "name": "sr_fall_v_per_us", "unit": "V/us", "limits": {"min": 20.0},
                 "status": "fail", "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 7.16, "margin": -12.84}}]},
            "quiescent_power": {"status": "fail", "measurements": [
                {"envelope": "ac-iq", "name": "iq_a", "unit": "A", "limits": {"max": 6.5e-05}, "status": "fail",
                 "worst_case": {"corner_id": "ff/1.980V/125C", "value": 6.6e-05, "margin": -1e-06}}]}}}

    def test_missing_or_ungraded_row_is_reported_as_such(self):
        grading = self.grading()
        self.assertEqual(RP.ungraded_rows(grading), ["gbw_cl2pf", "phase_margin", "input_common_mode_range"])
        self.assertEqual(RP.ungraded_rows({"rows": {}}), list(RP.GRADED_ROWS))


class PowerCost(unittest.TestCase):
    def test_nominal_power_needs_the_full_grid_to_pass_and_one_measured_excess_to_fail(self):
        self.assertIsNone(RP.nominal_power_met(None, 131.92, False))
        self.assertIsNone(RP.nominal_power_met(131.90, 131.92, False))
        self.assertTrue(RP.nominal_power_met(131.92, 131.92, True))
        self.assertFalse(RP.nominal_power_met(131.921, 131.92, False))

    def test_excess_is_signed_against_each_figure(self):
        self.assertAlmostEqual(RP.ROW_FIGURE_UW, 128.7)
        self.assertEqual(RP.power_cost(131.92, 128.7, 131.92), (0.0, 3.22))
        self.assertEqual(RP.power_cost(140.0, 128.7, 131.92), (8.08, 11.3))
        self.assertEqual(RP.power_cost(120.0, 128.7, 131.92), (-11.92, -8.7))
        self.assertEqual(RP.power_cost(None, 128.7, 131.92), (None, None))


class Grade(unittest.TestCase):
    limits = {"gain_dc_db": {"min": 60.0}, "sr_fall_v_per_us": {"min": 20.0}, "iq_a": {"max": 6.5e-05},
              "lo_40db": {"max": 0.888}}

    def tables(self):
        pts = [("tt", 27, 1.8), ("ss", -40, 1.62)]
        ac = {k: {"gain_dc_db": g, "iq_a": q} for k, g, q in zip(pts, (65.0, 61.0), (6.4e-05, 6.7e-05))}
        sr = {k: {"sr_fall_v_per_us": v} for k, v in zip(pts, (15.7, 7.16))}
        return {"ac": ac, "tran_sr": sr}

    def test_worst_case_binding_point_and_failing_points(self):
        g = RP.grade(self.tables(), self.limits)
        self.assertEqual(g["sr_fall_v_per_us"]["value"], 7.16)
        self.assertEqual(g["sr_fall_v_per_us"]["point"], ("ss", -40, 1.62))
        self.assertEqual(g["sr_fall_v_per_us"]["margin"], 7.16 - 20.0)
        self.assertEqual(g["sr_fall_v_per_us"]["failing"], [("ss", -40, 1.62), ("tt", 27, 1.8)])
        self.assertEqual(g["gain_dc_db"]["failing"], [])
        self.assertEqual(g["iq_a"]["value"], 67.0)
        self.assertAlmostEqual(g["iq_a"]["margin"], 65.0 - 67.0)
        self.assertEqual(g["lo_40db"], None)

    def test_klt_grading_must_agree_with_the_table(self):
        meta = {"spec_row_grading": {"rows": {"slew_rate": {"status": "fail", "measurements": [
            {"name": "sr_fall_v_per_us", "status": "fail", "worst_case": {"value": 7.16}}]}}}}
        self.assertEqual(RP.grading_disagreements(meta, self.tables(), self.limits),
                         ["gain_dc_db: rows present but not graded by klt in this record",
                          "iq_a: rows present but not graded by klt in this record"])
        meta["spec_row_grading"]["rows"]["slew_rate"]["measurements"][0]["worst_case"]["value"] = 15.7
        problems = RP.grading_disagreements(meta, self.tables(), self.limits)
        self.assertIn("sr_fall_v_per_us: worst value klt 15.7 vs table 7.16", problems)
        meta["spec_row_grading"]["rows"]["slew_rate"]["measurements"][0]["worst_case"]["value"] = 7.16
        meta["spec_row_grading"]["rows"]["slew_rate"]["measurements"][0]["status"] = "pass"
        self.assertIn("sr_fall_v_per_us: status klt pass vs table 2 point(s) outside",
                      RP.grading_disagreements(meta, self.tables(), self.limits))

    def test_an_analysis_without_table_rows_has_nothing_to_compare(self):
        meta = {"spec_row_grading": {"rows": {"quiescent_power": {"status": "fail", "measurements": [
            {"name": "iq_a", "status": "fail", "worst_case": {"value": 6.7e-05, "corner_id": "ff/1.980V/125C"}}]}}}}
        self.assertEqual(RP.grading_disagreements(meta, {"ac": {}}, self.limits), [])
        self.assertEqual(RP.klt_graded(meta)["iq_a"]["worst_case"]["corner_id"], "ff/1.980V/125C")

    def test_limits_are_read_from_the_fleet_envelopes(self):
        meta = {"spec_row_grading": {"rows": {"slew_rate": {"status": "fail", "measurements": [
            {"name": "sr_fall_v_per_us", "limits": {"min": 20.0}, "status": "fail"}]}}}}
        self.assertEqual(RP.graded_limits([meta], names=("sr_fall_v_per_us",)), {"sr_fall_v_per_us": {"min": 20.0}})
        with self.assertRaises(RP.RecordError):
            RP.graded_limits([meta], names=("sr_fall_v_per_us", "iq_a"))


class MergeGroup(unittest.TestCase):
    def test_agreeing_overlap_keeps_the_first_row_and_a_retry_completes_the_campaign(self):
        tt, ff = ("tt", 27, 1.8), ("ff", 27, 1.98)
        campaign = {"record_id": "campaign"}, {"ac": {tt: {"gain_dc_db": "60.1", "elapsed_s": "1.0"}}}
        retry = {"record_id": "retry"}, {"ac": {tt: {"gain_dc_db": "60.1", "elapsed_s": "2.0"},
                                              ff: {"gain_dc_db": "55.0"}}}
        merged = RP.merge_group([campaign, retry])
        self.assertEqual(set(merged), set(RP.ANALYSES))
        self.assertEqual(merged["ac"], {tt: {"gain_dc_db": "60.1", "elapsed_s": "1.0"},
                                        ff: {"gain_dc_db": "55.0"}})
        self.assertEqual(RP.merge_group([]), {a: {} for a in RP.ANALYSES})

    def test_a_conflicting_overlap_row_is_refused(self):
        tt = ("tt", 27, 1.8)
        campaign = {"record_id": "campaign"}, {"ac": {tt: {"gain_dc_db": "60.1"}}}
        conflict = {"record_id": "conflict"}, {"ac": {tt: {"gain_dc_db": "61.0"}}}
        with self.assertRaisesRegex(RP.RecordError, r"ac TT/27C/1\.8V: conflict conflicts with an earlier record "
                                                    r"of the same DUT \(columns \['gain_dc_db'\]\)"):
            RP.merge_group([campaign, conflict])


class Paths(unittest.TestCase):
    def test_driver_paths_resolve_inside_the_repository(self):
        self.assertEqual(MM.REPO, Path(__file__).resolve().parents[1])
        self.assertEqual(MM.RECORDS, MM.REPO / "sim" / "opamp-characterization" / "records")
        self.assertTrue((MM.PRE_FLEET_DIR / "opamp_core.spice").is_file())


class CommittedStudy(unittest.TestCase):
    """The study manifest, the DUT identities and the generated tables, against the committed records."""

    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((VAR / "class-ab" / "records.json").read_text())
        cls.grids, cls.fleet, cls.archived = RP.load_fleet(cls.manifest)
        cls.text = RP.build(cls.manifest)

    def test_every_record_is_read_once_per_report(self):
        with mock.patch.object(RP, "load_campaign", wraps=RP.load_campaign) as read:
            self.assertEqual(RP.build(self.manifest), self.text)
        expected = {e["id"] for g in ("candidate", "canonical", "sink") for e in self.manifest[g]["records"]}
        expected |= {self.manifest["canonical"]["archived"][k] for k in ("standard", "icmr_aware")}
        expected.add(self.manifest["sink"]["archived"]["standard"])
        self.assertEqual(sorted(args[0] for args, _kw in read.call_args_list), sorted(expected))

    def test_a_partial_sink_campaign_lists_its_gap_and_is_read_once(self):
        manifest = json.loads(json.dumps(self.manifest))
        entry = manifest["sink"]["records"][0]
        entry["analyses"] = ["icmr", "tran_sr"]
        read_csv = RP.read_csv

        def without_slew_icmr(records, rid, suffix):
            return [] if (rid, suffix) == (entry["id"], "tran-sr-icmr") else read_csv(records, rid, suffix)

        with mock.patch.object(RP, "read_csv", without_slew_icmr), \
                mock.patch.object(RP, "load_campaign", wraps=RP.load_campaign) as read:
            text = RP.build(manifest)
        self.assertRegex(text, r"(?m)^.*sink.*tran_sr_icmr.* at 15 of 15.*$")
        self.assertEqual([args[0] for args, _kw in read.call_args_list].count(entry["id"]), 1)
        with mock.patch.object(RP, "read_csv", without_slew_icmr):
            grids, fleet, _ = RP.load_fleet(manifest)
        self.assertEqual(set(fleet["sink"][0][1]), {"icmr", "tran_sr"})
        self.assertEqual(grids["sink"]["tran_sr_icmr"], {})

    def test_retry_fills_a_sink_diagnostic_without_replacing_archived_slew(self):
        manifest = {"sink": {"records": [
            {"id": "campaign", "analyses": ["tran_sr", "icmr", "tran_sr_icmr"]},
            {"id": "later", "analyses": ["tran_sr_icmr"]},
        ]}}
        fs, ff = ("fs", 27, 1.8), ("ff", 27, 1.98)
        campaign = {"tran_sr": {fs: {"sr_fall_v_per_us": "17.67"}}, "icmr": {},
                    "tran_sr_icmr": {fs: {"fall_class": "inconclusive"}}}
        later = {"tran_sr_icmr": {ff: {"fall_class": "slew_limited"}}}
        with mock.patch.object(RP, "load_campaign", side_effect=[
                ({"record_id": "campaign"}, campaign), ({"record_id": "later"}, later)]) as load:
            _, diagnostics = RP.load_sink(manifest)
        self.assertEqual(diagnostics, {"icmr": {}, "tran_sr_icmr": {fs: campaign["tran_sr_icmr"][fs],
                                                                   ff: later["tran_sr_icmr"][ff]}})
        self.assertEqual([call.args[1] for call in load.call_args_list], [RP.SINK_SHA, RP.SINK_SHA])

    def _built(self, ac_rows, envelope_iq_a=None):
        grids = dict(self.grids, candidate={**self.grids["candidate"], "ac": ac_rows})
        fleet = dict(self.fleet)
        if envelope_iq_a is not None:
            meta, tables = fleet["candidate"][0]
            grading = copy.deepcopy(meta["spec_row_grading"])
            grading["rows"]["quiescent_power"] = {"measurements": [{
                "envelope": "ac-iq", "name": "iq_a", "limits": {"max": 6.5e-05}, "status": "fail",
                "worst_case": {"corner_id": "ff/1.980V/125C", "value": envelope_iq_a}}]}
            fleet["candidate"] = [({**meta, "spec_row_grading": grading}, tables), *fleet["candidate"][1:]]
        with mock.patch.object(RP, "load_fleet", return_value=(grids, fleet, self.archived)):
            return RP.build(self.manifest)

    def _power_verdict(self, text):
        return next(line for line in text.splitlines() if "zero nominal power cost" in line)

    def test_iq_envelope_grades_power_when_the_ac_sweep_is_missing(self):
        line = self._power_verdict(self._built({}, envelope_iq_a=70e-6))
        self.assertIn("- not met:", line)
        self.assertIn("138.60 µW", line)
        line = self._power_verdict(self._built({}, envelope_iq_a=60e-6))
        self.assertIn("- undetermined:", line)

    def test_nominal_power_pass_needs_15_finite_values(self):
        row = {"gain_dc_db": "66", "gbw_hz": "22e6", "phase_margin_deg": "68", "iq_a": "6e-5", "pq_w": "1.1e-4"}
        rows = {k: dict(row) for k in RP.expected_points()}
        self.assertIn("- met:", self._power_verdict(self._built(rows)))
        rows[("ff", 125, 1.98)]["pq_w"] = "nan"
        line = self._power_verdict(self._built(rows))
        self.assertIn("- undetermined:", line)
        self.assertIn("14 of 15", line)

    def test_control_iq_envelope_survives_a_partial_ac_sweep(self):
        row = {"gain_dc_db": "66", "gbw_hz": "22e6", "phase_margin_deg": "68", "iq_a": "6e-5", "pq_w": "1.1e-4"}
        grids = dict(self.grids, canonical={**self.grids["canonical"], "ac": {("tt", 27, 1.8): row}})
        with mock.patch.object(RP, "load_fleet", return_value=(grids, self.fleet, self.archived)):
            self.assertIn("`Iq` at 1 of 15 points) grades its worst `Iq` as 66.63", RP.build(self.manifest))

    def test_retry_link_must_name_the_same_dut_and_request(self):
        metas = {meta["record_id"]: meta for group in self.fleet.values() for meta, _ in group}
        refused = self.manifest["retries"]["refused"]
        RP.check_refusals(self.manifest, metas)
        cand, sink = (self.manifest[g]["records"][0]["id"] for g in ("candidate", "sink"))
        cand_retry, control_retry = (self.manifest[g]["records"][1]["id"] for g in ("candidate", "canonical"))
        for record, request, retry in (
                (cand, "tran-sr-icmr-ff--40C-1.98V", sink),  # another DUT, no such request
                (cand, "ac", control_retry),  # same request tag, another DUT
                (cand, "icmr-fs", cand_retry),  # same DUT, request never re-run
                (cand, "ac", cand)):  # not a retry
            entry = next(e for e in refused if (e["record"], e["request"]) == (record, request))
            manifest = {"retries": {"refused": [{**entry, "retry": [retry]}]}}
            with self.subTest(request=request, retry=retry), self.assertRaises(RP.RecordError):
                RP.check_refusals(manifest, metas)

    def test_grids_take_each_analysis_from_its_designated_record(self):
        self.assertEqual(set(self.grids["DR-013 archived"]), {"ac", "tran_sr", "dc_swing", "icmr"})
        self.assertEqual(set(self.grids["sink"]), {"ac", "tran_sr", "dc_swing", "icmr", "tran_sr_icmr"})
        for name in ("candidate", "canonical"):
            self.assertEqual(self.grids[name], RP.merge_group(self.fleet[name]))

    def test_manifest_records_exist_and_declare_the_expected_dut(self):
        for group, sha in (("candidate", MM.CANDIDATE_SHA), ("canonical", RP.BASE_SHA), ("sink", RP.SINK_SHA)):
            roles = [e["role"] for e in self.manifest[group]["records"]]
            self.assertEqual(roles[0], "campaign", group)
            for e in self.manifest[group]["records"]:
                rec = json.loads((EXP / "records" / f"{e['id']}.json").read_text())
                self.assertEqual(rec["dut"]["sha256"], sha, e["id"])
                self.assertEqual(rec["matrix"]["analyses"], e["analyses"], e["id"])
                if e["role"] != "campaign":
                    self.assertTrue(e["reason"], e["id"])
        self.assertEqual(self.manifest["candidate"]["sha256"], MM.CANDIDATE_SHA)
        self.assertEqual(self.manifest["canonical"]["sha256"], RP.BASE_SHA)
        self.assertEqual(self.manifest["sink"]["sha256"], RP.SINK_SHA)

    def test_every_refused_request_is_accounted_for(self):
        retried = {e["id"] for g in ("candidate", "canonical", "sink") for e in self.manifest[g]["records"]
                   if e["role"] != "campaign"}
        refused = {rid for r in self.manifest["retries"]["refused"] for rid in r["retry"]}
        self.assertEqual(retried, refused)
        for r in self.manifest["retries"]["refused"]:
            campaign = json.loads((EXP / "records" / f"{r['record']}.json").read_text())
            self.assertTrue(any(r["request"] in e for e in campaign["errors"]), r["record"])

    def test_tables_are_current(self):
        self.assertEqual((VAR / "class-ab" / "tables.out.md").read_text(), self.text)

    def test_standard_slew_is_complete_for_every_dut(self):
        for name in ("candidate", "canonical", "sink", "DR-013 archived"):
            self.assertEqual(set(self.grids[name]["tran_sr"]), RP.expected_points(), name)

    def test_every_missing_point_is_listed_as_a_gap(self):
        expected = RP.expected_points()
        lines = RP.gap_lines(self.grids, expected, ("candidate", "canonical", "sink"))
        section = self.text.split("Evidence gaps after retries")[1].split("Request errors recorded")[0]
        for line in lines:
            self.assertIn(line, section)
        total = sum(len(expected - set(rows)) for name in ("candidate", "canonical", "sink")
                    for rows in self.grids[name].values())
        self.assertEqual(sum(int(re.search(r"at (\d+) of 15", line).group(1)) for line in lines), total)
        self.assertIn(f"{len(lines)} line(s), ", self.text)

    def test_candidate_misses_the_fall_slew_floor_at_every_paired_point(self):
        limits = RP.graded_limits([json.loads((EXP / "records" / f"{e['id']}.json").read_text())
                                   for g in ("candidate", "canonical", "sink") for e in self.manifest[g]["records"]])
        g = RP.grade(self.grids["candidate"], limits)
        self.assertEqual(len(g["sr_fall_v_per_us"]["failing"]), 15)
        self.assertEqual(g["sr_fall_v_per_us"]["point"], ("ss", -40, 1.62))
        self.assertIn("Carry forward: no", self.text)
        self.assertIn("not met: standard fall slew reaching 20 V/µs across the grid", self.text)

    def test_mismatch_populations_are_recorded_and_summarised(self):
        for pop, rid in self.manifest["mismatch"].items():
            meta, rows = RP.mismatch_record(rid, pop)
            self.assertEqual(meta["outcome"], "measured", pop)
            self.assertEqual(meta["counts"]["planned"], MM.N_PLANNED, pop)
            self.assertEqual(meta["matrix"]["monte_carlo"]["seed"], MM.POPULATIONS[pop]["seed"], pop)
            self.assertEqual(len(rows), meta["counts"]["returned"], pop)
            self.assertIn(f"`{rid}`", self.text)

    def test_mismatch_median_does_not_grade_missing_nominal_power(self):
        grids = dict(self.grids, candidate={**self.grids["candidate"], "ac": {}})
        with mock.patch.object(RP, "load_fleet", return_value=(grids, self.fleet, self.archived)):
            self.assertIn("undetermined: zero nominal power cost", RP.build(self.manifest))

    def test_no_railed_mismatch_sample_and_ff_power_above_canonical(self):
        for pop, rid in self.manifest["mismatch"].items():
            meta, _ = RP.mismatch_record(rid, pop)
            self.assertEqual(meta["counts"]["railed"], 0, pop)
            self.assertEqual(meta["counts"]["successful"] + meta["counts"]["failed"] + meta["counts"]["missing"],
                             MM.N_PLANNED, pop)
        meta, _ = RP.mismatch_record(self.manifest["mismatch"]["ff"], "ff")
        self.assertGreater(meta["stats"]["pq_uw"]["median"], 131.92)
        self.assertGreater(meta["stats"]["pq_uw"]["p95"], 131.92)


if __name__ == "__main__":
    unittest.main()
