"""Simulator-free tests for the PSRR/noise runner's pure logic (issue #68).

Covers the frequency<->index map, the log-log noise-corner interpolation, the
`klt sim` request shape per bench and the klt payload -> CSV row folding.
No ngspice, PDK or klt is needed.
"""

import json
import math
import re
import unittest

import _paths
from _paths import EXP

m = _paths.load_module("psrr_noise_sweep_under_test", EXP / "bin" / "psrr_noise_sweep.py")


class FreqIndexTests(unittest.TestCase):
    def test_round_trip_over_whole_grid(self):
        for k in range(m.N_PTS):
            self.assertEqual(m.idx_of(m.freq_of(k)), k)

    def test_grid_endpoints(self):
        self.assertEqual(m.N_PTS, 201)
        self.assertAlmostEqual(m.freq_of(0), m.F0_HZ)
        self.assertAlmostEqual(m.freq_of(m.N_PTS - 1) / m.F1_HZ, 1.0)

    def test_decades_are_ppd_apart(self):
        self.assertEqual(m.idx_of(1e3), m.idx_of(1e2) + m.PPD)
        self.assertEqual(m.NOISE_HI_IDX - m.NOISE_LO_IDX, 4 * m.PPD)

    def test_off_grid_frequency_rejected(self):
        # 0.1 Hz * 10**(1/40) is half a grid step off any index.
        with self.assertRaises(AssertionError):
            m.idx_of(m.F0_HZ * 10 ** (0.5 / m.PPD))

    def test_out_of_range_frequency_not_range_checked(self):
        # On-grid but outside [F0, F1]: idx_of maps it to an index outside
        # [0, N_PTS) rather than raising. Recorded as current behaviour; the
        # callers only pass module constants inside the sweep.
        self.assertEqual(m.idx_of(m.F0_HZ / 10), -m.PPD)
        self.assertEqual(m.idx_of(m.F1_HZ * 10), m.N_PTS - 1 + m.PPD)

    def test_curve_indices_stay_inside_sweep(self):
        self.assertIn(m.N_PTS - 1, m.CURVE_IDX)
        self.assertNotIn(m.N_PTS - 1, m.PSRR_CURVE_IDX)
        self.assertTrue(all(0 <= k < m.N_PTS for k in m.CURVE_IDX))


class LogInterpCrossingTests(unittest.TestCase):
    def test_one_over_f_plus_white_analytic_crossing(self):
        # S^2 = W + K/f; en = sqrt(S^2). en^2 = 2 W at f = K/W.
        white, k = (10e-9) ** 2, (10e-9) ** 2 * 1e3  # corner at 1 kHz
        idx = m.CURVE_IDX
        freqs = [m.freq_of(i) for i in idx]
        en = [math.sqrt(white + k / f) for f in freqs]
        floor = min(en[i] for i, f in enumerate(freqs) if 1e5 <= f <= 1e7)
        self.assertAlmostEqual(floor, math.sqrt(white), delta=1e-3 * floor)
        got = m.log_interp_crossing(freqs, en, math.sqrt(2.0) * floor)
        # 4 pts/decade log-log chord: loose but well under a grid step (1.78x).
        self.assertAlmostEqual(math.log10(got), 3.0, delta=0.05)

    def test_exact_on_a_pure_power_law(self):
        # en = f**-0.5 is a straight line in log-log: interpolation is exact.
        freqs = [1.0, 10.0, 100.0]
        psd = [f ** -0.5 for f in freqs]
        level = 10 ** -0.75  # f = 10**1.5
        self.assertAlmostEqual(m.log_interp_crossing(freqs, psd, level), 10 ** 1.5, places=9)

    def test_crossing_absent_returns_none(self):
        freqs = [1.0, 10.0, 100.0]
        self.assertIsNone(m.log_interp_crossing(freqs, [5.0, 4.0, 3.0], 1.0))  # always above
        self.assertIsNone(m.log_interp_crossing(freqs, [5.0, 4.0, 3.0], 9.0))  # always below
        self.assertIsNone(m.log_interp_crossing(freqs, [1.0, 2.0, 3.0], 1.5))  # rising only
        self.assertIsNone(m.log_interp_crossing([1.0], [1.0], 0.5))            # too short

    def test_flat_psd_returns_none(self):
        self.assertIsNone(m.log_interp_crossing([1.0, 10.0, 100.0], [2.0, 2.0, 2.0], 2.0))

    def test_non_monotonic_returns_first_falling_crossing(self):
        # falls through 2 between f=10 and 100, rises, falls again 1e3..1e4
        freqs = [1.0, 10.0, 100.0, 1e3, 1e4]
        psd = [4.0, 3.0, 1.0, 3.0, 1.0]
        got = m.log_interp_crossing(freqs, psd, 2.0)
        self.assertGreater(got, 10.0)
        self.assertLess(got, 100.0)

    def test_level_equal_to_sample_counts_when_next_is_lower(self):
        self.assertAlmostEqual(m.log_interp_crossing([1.0, 10.0], [2.0, 1.0], 2.0), 1.0)


class MeasurementsTests(unittest.TestCase):
    def test_psrr_measurements_are_meas_cards(self):
        for bench in ("psrr_vdd", "psrr_vss"):
            ms = m.measurements(bench)
            names = [x["name"] for x in ms]
            self.assertEqual(names, [f"avs_k{k:03d}" for k in m.PSRR_CURVE_IDX] + ["avs_win_max"])
            self.assertEqual(len(set(names)), len(names))
            for x in ms:
                self.assertTrue(x["spice"].startswith(".meas ac "))
                self.assertNotIn("expr", x)
                self.assertEqual(x["unit"], "dB")

    def test_psrr_probe_frequencies_inside_sweep(self):
        for x in m.measurements("psrr_vdd")[:-1]:
            f = float(x["spice"].rsplit("at=", 1)[1])
            self.assertGreaterEqual(f, m.F0_HZ * (1 - 1e-9))
            self.assertLess(f, m.F1_HZ)

    def test_noise_measurements_use_expr(self):
        ms = m.measurements("noise")
        self.assertEqual([x["name"] for x in ms],
                         [f"en_k{k:03d}" for k in m.CURVE_IDX] + ["vn_int_band"]
                         + [x["name"] for x in m.noise_floor_measurements()])
        for x in ms[:len(m.CURVE_IDX)]:
            self.assertTrue(x["expr"].startswith("noise1.inoise_spectrum["))
        integ = ms[len(m.CURVE_IDX)]
        self.assertEqual(integ["name"], "vn_int_band")
        self.assertEqual(integ["unit"], "V")
        self.assertIn(f"[{m.NOISE_LO_IDX},{m.NOISE_HI_IDX}]", integ["expr"])

    def test_floor_window_is_nine_reported_spots_inclusive(self):
        # DR-018's sampled population: the nine CURVE_IDX spots from 100 kHz
        # through 10 MHz, endpoints included -- not the 41 underlying samples.
        self.assertEqual(m.FLOOR_WINDOW_IDX,
                         [m.idx_of(1e5) + i * m.CURVE_STEP for i in range(9)])
        self.assertEqual(m.freq_of(m.FLOOR_WINDOW_IDX[0]), 1e5)
        self.assertEqual(m.freq_of(m.FLOOR_WINDOW_IDX[-1]), 1e7)
        self.assertEqual(m.FLOOR_LO_IDX % m.CURVE_STEP, 0)
        self.assertEqual(m.FLOOR_HI_IDX % m.CURVE_STEP, 0)

    def test_floor_measurements_are_diagnostic(self):
        ms = m.noise_floor_measurements()
        self.assertEqual(ms[-1]["name"], "en_floor")
        self.assertEqual(ms[-1]["unit"], "V/rtHz")
        for x in ms:
            self.assertNotIn("\n", x["expr"])
            self.assertNotIn("<", x["expr"])
            self.assertNotIn(">", x["expr"])
            self.assertNotIn("limits", x)
            self.assertNotIn("spec_row", x)

    def test_floor_reduction_is_the_minimum_of_the_reported_spots(self):
        # Evaluate the emitted let tree exactly as ngspice would (declarations
        # in order) and compare against Python's min over the same spots:
        # inclusive endpoints, interior minimum, and the all-equal case.
        def resolve(spotvals):
            env = dict(spotvals)
            for x in m.noise_floor_measurements():
                env[x["name"]] = eval(x["expr"], {"abs": abs}, env)
            return env["en_floor"]
        cases = {
            "interior_min": {f"en_k{k:03d}": 40e-9 for k in m.FLOOR_WINDOW_IDX}
                            | {"en_k135": 22.5e-9},
            "min_at_low_endpoint": {f"en_k{k:03d}": 40e-9 for k in m.FLOOR_WINDOW_IDX}
                                   | {"en_k120": 15e-9},
            "min_at_high_endpoint": {f"en_k{k:03d}": 40e-9 for k in m.FLOOR_WINDOW_IDX}
                                    | {"en_k160": 17.25e-9},
            "all_equal": {f"en_k{k:03d}": 30e-9 for k in m.FLOOR_WINDOW_IDX},
            "all_above": {f"en_k{k:03d}": 47.2526e-9 for k in m.FLOOR_WINDOW_IDX},
            "all_below": {f"en_k{k:03d}": 28.19e-9 for k in m.FLOOR_WINDOW_IDX},
        }
        for label, spotvals in cases.items():
            got = resolve(spotvals)
            want = min(spotvals.values())
            self.assertAlmostEqual(got, want, delta=1e-12 * want, msg=label)
        # the tree's leaves are exactly the window's spots, nothing else
        leaves = set(re.findall(r"en_k\d+", " ".join(x["expr"] for x in m.noise_floor_measurements())))
        self.assertEqual(leaves, {f"en_k{k:03d}" for k in m.FLOOR_WINDOW_IDX})

    def test_floor_helpers_reference_only_earlier_declarations(self):
        # klt emits one let per expr in declaration order, so every referenced
        # name must be declared before its user.
        declared = {f"en_k{k:03d}" for k in m.CURVE_IDX}
        for x in m.noise_floor_measurements():
            for ref in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", x["expr"]):
                if ref in ("abs",):
                    continue
                self.assertIn(ref, declared, f"{x['name']} references {ref}")
            declared.add(x["name"])

    def test_no_bench_request_grades_a_measurement(self):
        for bench in m.BENCHES:
            req = m.build_request(bench, ["tt"], [27.0], "body.spice", keep_artifacts=True)
            for x in req["measurements"]:
                self.assertNotIn("limits", x)
                self.assertNotIn("spec_row", x)


class BuildRequestTests(unittest.TestCase):
    CORNERS = list(m.DEFAULT_CORNERS)
    TEMPS = list(m.DEFAULT_TEMPS_C)

    def req(self, bench, corners=None, temps=None, **kw):
        return m.build_request(bench, corners or self.CORNERS, temps or self.TEMPS,
                               "body.spice", keep_artifacts=True, **kw)

    def test_one_matrix_request_per_bench_no_loop(self):
        for bench in m.BENCHES:
            r = self.req(bench)
            self.assertEqual(r["corners"]["process"], self.CORNERS)
            self.assertEqual(r["corners"]["temperature_c"], self.TEMPS)
            self.assertIsInstance(r["analysis"], dict)  # a single analysis, not a list
            self.assertNotIn("loop", " ".join(str(v) for v in r["analysis"].values()).lower())
            self.assertEqual(r["netlist"], "body.spice")

    def test_literal_vdd_pairing_excludes_cross_products(self):
        r = self.req("psrr_vdd")
        self.assertEqual(r["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])
        keep = set()
        for c in self.CORNERS:
            for v in r["corners"]["supply_v"]["vdd"]:
                if {"process": c, "supply_v": {"vdd": v}} not in r["exclude"]:
                    keep.add((c, v))
        self.assertEqual(keep, {(c, m.VDD_BY_CORNER[c]) for c in self.CORNERS})
        self.assertEqual(len(keep) * len(self.TEMPS), 15)
        for v in r["corners"]["supply_v"]["vdd"]:
            self.assertIsInstance(v, float)  # literal numbers, never a template string

    def test_single_corner_has_single_supply_and_no_exclude(self):
        r = self.req("noise", corners=["ss"], temps=[125.0])
        self.assertEqual(r["corners"]["supply_v"]["vdd"], [1.62])
        self.assertEqual(r["exclude"], [])

    def test_ac_benches(self):
        for bench in ("psrr_vdd", "psrr_vss"):
            r = self.req(bench)
            self.assertEqual(r["analysis"]["kind"], "ac")
            self.assertEqual(r["analysis"]["args"], f"dec {m.PPD} 0.1 1e+09")
            self.assertEqual([x["name"] for x in r["measurements"]],
                             [x["name"] for x in m.measurements(bench)])
            self.assertNotIn("ngspice_init", r["options"])

    def test_noise_bench(self):
        r = self.req("noise")
        self.assertEqual(r["analysis"]["kind"], "noise")
        self.assertTrue(r["analysis"]["args"].startswith("v(out) Vinp dec "))
        self.assertEqual(r["options"]["ngspice_init"], ["set numdgt=8"])
        self.assertIn("vn_int_band", [x["name"] for x in r["measurements"]])

    def test_options_and_version_check(self):
        # `capacity_wait_s` rides the batch block only (issue #315: a batch
        # backend must carry it, a local one must carry no `batch` block at
        # all); `runner_version_check` stays opt-in.
        r = self.req("noise")
        self.assertTrue(r["options"]["keep_artifacts"])
        # Default backend is "local": the case that must still have no block.
        self.assertNotIn("batch", r)
        r = self.req("noise", backend="batch")
        self.assertEqual(r["batch"], {"capacity_wait_s": m.BATCH_CAPACITY_WAIT_S})
        r = self.req("noise", backend="batch", runner_version_check="enforce")
        self.assertEqual(r["batch"], {"runner_version_check": "enforce",
                                      "capacity_wait_s": m.BATCH_CAPACITY_WAIT_S})

    def test_capacity_wait_matches_pvt_sweep(self):
        """The two campaigns must not drift apart on the host-rule budget."""
        pvt = _paths.load_module(
            "pvt_sweep", _paths.REPO / "sim" / "opamp-characterization" / "bin" / "pvt_sweep.py")
        self.assertEqual(m.BATCH_CAPACITY_WAIT_S, pvt.BATCH_CAPACITY_WAIT_S)

    def test_every_selected_bench_carries_the_capacity_wait(self):
        for bench in m.BENCHES:
            self.assertEqual(self.req(bench, backend="batch")["batch"]["capacity_wait_s"],
                             m.BATCH_CAPACITY_WAIT_S, bench)

    def test_unknown_bench_and_corner_raise(self):
        with self.assertRaises(KeyError):
            self.req("bogus")
        with self.assertRaises(KeyError):
            self.req("noise", corners=["xx"])


def meas(**kv):
    return [{"name": k, "value": v} for k, v in kv.items()]


def corner(proc, temp, vdd, status, measurements):
    return {"process": proc, "temperature_c": temp, "supply_v": {"vdd": vdd},
            "status": status, "measurements": measurements, "diagnostics": []}


class CornerRowsTests(unittest.TestCase):
    def psrr_meas(self, offset=0.0):
        d = {f"avs_k{k:03d}": -60.0 - offset - k * 0.1 for k in m.PSRR_CURVE_IDX}
        d["avs_win_max"] = -55.0 - offset
        return meas(**d)

    def test_psrr_rows_negate_gain_and_keep_failed_corner(self):
        payload = {"corners": [
            corner("tt", 27.0, 1.8, "pass", self.psrr_meas()),
            corner("ss", 125.0, 1.62, "error", []),  # runner produced nothing
        ]}
        rows, fields = m.corner_rows("psrr_vdd", payload)
        self.assertEqual(len(rows), 2)  # failed corner is not dropped
        ok, bad = rows
        self.assertEqual(ok["status"], "pass")
        self.assertEqual(ok["psrr_dc_0p1hz_db"], 60.0)
        self.assertAlmostEqual(ok["psrr_1khz_db"], 60.0 + m.PSRR_WIN_HI_IDX * 0.1)
        self.assertEqual(ok["psrr_window_min_db"], 55.0)
        self.assertEqual((bad["corner"], bad["temp_c"], bad["vdd_v"]), ("ss", 125.0, 1.62))
        self.assertEqual(bad["status"], "error")
        for f in fields:
            if f.startswith("psrr_"):
                self.assertIsNone(bad[f], f)
        self.assertEqual(list(ok), fields)
        self.assertEqual(list(bad), fields)

    def test_psrr_partial_measurements_become_none_not_zero(self):
        ms = [x for x in self.psrr_meas() if x["name"] != "avs_win_max"]
        rows, _ = m.corner_rows("psrr_vss", {"corners": [corner("tt", 27.0, 1.8, "fail", ms)]})
        self.assertIsNone(rows[0]["psrr_window_min_db"])
        self.assertEqual(rows[0]["psrr_dc_0p1hz_db"], 60.0)
        self.assertEqual(rows[0]["status"], "fail")

    def noise_meas(self, drop=None, floor=None):
        white, k = (10e-9) ** 2, (10e-9) ** 2 * 1e3
        d = {f"en_k{i:03d}": math.sqrt(white + k / m.freq_of(i)) for i in m.CURVE_IDX}
        d["vn_int_band"] = 2e-6
        if floor is not None:
            d["en_floor"] = floor
        if drop:
            d.pop(drop)
        return meas(**d)

    def test_noise_rows_floor_corner_and_units(self):
        rows, fields = m.corner_rows("noise", {"corners": [
            corner("tt", 27.0, 1.8, "pass", self.noise_meas())]})
        r = rows[0]
        self.assertAlmostEqual(r["vn_int_100hz_1mhz_uvrms"], 2.0)
        self.assertAlmostEqual(r["en_floor_nv_rthz"], 10.0, delta=0.05)
        self.assertAlmostEqual(math.log10(r["f_1overf_corner_hz"]), 3.0, delta=0.05)
        self.assertIn("en_nv_rthz@0.1Hz", fields)
        self.assertIsNone(r["en_floor_deck_nv_rthz"])
        self.assertIn("en_floor_deck_nv_rthz", fields)

    def test_noise_deck_floor_column_reports_the_deck_value(self):
        rows, _ = m.corner_rows("noise", {"corners": [
            corner("tt", 27.0, 1.8, "pass",
                   self.noise_meas(floor=28.19e-9)),
            corner("ss", 125.0, 1.62, "fail",
                   self.noise_meas(floor=47.2526e-9)),
        ]})
        self.assertAlmostEqual(rows[0]["en_floor_deck_nv_rthz"], 28.19, places=6)
        self.assertAlmostEqual(rows[1]["en_floor_deck_nv_rthz"], 47.2526, places=6)
        self.assertEqual(rows[1]["status"], "fail")  # preserve a backend failure

    def test_noise_deck_floor_missing_stays_none_not_zero(self):
        rows, _ = m.corner_rows("noise", {"corners": [
            corner("ff", -40.0, 1.98, "error", [])]})
        self.assertIsNone(rows[0]["en_floor_deck_nv_rthz"])
        self.assertIsNone(rows[0]["en_floor_nv_rthz"])

    def test_floor_agreement_requires_valid_matching_densities(self):
        def check_corner(name, deck, spot):
            values = {f"en_k{k:03d}": 22e-9 for k in m.FLOOR_WINDOW_IDX}
            values[f"en_k{m.FLOOR_WINDOW_IDX[-1]:03d}"] = spot
            return {"corner_id": name, "measurements": meas(**values, en_floor=deck)}

        good = check_corner("good", 22e-9, 22e-9)
        for deck, spot, agrees in (
            (22e-9, 22e-9, True), (0.0, 0.0, True), (22e-9, 0.0, False),
            (-1e-9, -1e-9, False), (22e-9, -1e-9, False), (-1e-9, 22e-9, False),
            (22e-9, math.nan, False), (22e-9, math.inf, False), (math.inf, 22e-9, False),
        ):
            with self.subTest(deck=deck, spot=spot):
                result = m.floor_diagnostic_meta({"corners": [good, check_corner("test", deck, spot)]})
                self.assertIs(result["corners"][1]["agrees"], agrees)
                self.assertIs(result["klt_vs_python"]["agrees"], agrees)
                if spot == 0 and deck != 0:
                    self.assertIsNone(result["corners"][1]["rel_delta"])
                    self.assertEqual(result["klt_vs_python"]["max_abs_delta_v"], deck)
                json.dumps(result, allow_nan=False)

    def test_floor_aggregate_skips_ungraded_corners(self):
        def payload_corner(name, deck=22e-9, drop_spot=False):
            values = {f"en_k{k:03d}": 22e-9 for k in m.FLOOR_WINDOW_IDX}
            if drop_spot:
                values.pop(f"en_k{m.FLOOR_WINDOW_IDX[0]:03d}")
            measurements = meas(**values, vn_int_band=2e-6)
            if deck is not None:
                measurements += meas(en_floor=deck)
            return {"corner_id": name, **corner("tt", 27.0, 1.8, "pass", measurements)}

        agree = payload_corner("agree")
        disagree = payload_corner("disagree", deck=47e-9)
        no_python_min = payload_corner("no_python_min", drop_spot=True)
        errored = payload_corner("errored", deck=None)

        def meta(*corners):
            return m.floor_diagnostic_meta({"corners": list(corners)})

        def check(corners, agrees, ungraded):
            result = meta(*corners)
            self.assertIs(result["klt_vs_python"]["agrees"], agrees)
            self.assertEqual(result["klt_vs_python"]["ungraded_corners"], ungraded)
            json.dumps(result, allow_nan=False)
            return result

        check([], None, 0)
        check([agree], True, 0)
        result = check([agree, errored], True, 1)
        self.assertEqual([c["agrees"] for c in result["corners"]], [True, None])
        self.assertEqual(result["klt_vs_python"]["reported_points"], 1)
        self.assertEqual(result["comparison"]["unverified"], 1)
        check([agree, disagree, errored], False, 1)
        self.assertIs(meta(agree, no_python_min)["corners"][1]["agrees"], False)
        check([agree, no_python_min], False, 0)
        check([errored], None, 1)
        check([errored, payload_corner("errored2", deck=None)], None, 2)

        grade, rows, _ = m.campaign_results("noise", {
            "corners": [agree, errored], "status": "pass", "corner_count": 2,
            "passed": 2, "failed": 0, "errored": 0})
        self.assertEqual([r["status"] for r in rows], ["pass", "error"])
        self.assertEqual((grade["passed"], grade["errored"], grade["status"]), (1, 1, "error"))
        self.assertIs(grade["floor_diagnostic"]["klt_vs_python"]["agrees"], True)

    def test_noise_failed_corner_reported_with_none_fields(self):
        payload = {"corners": [
            corner("tt", 27.0, 1.8, "pass", self.noise_meas()),
            corner("ff", -40.0, 1.98, "error", []),
        ]}
        rows, _ = m.corner_rows("noise", payload)
        self.assertEqual([r["status"] for r in rows], ["pass", "error"])
        bad = rows[1]
        for f in ("vn_int_100hz_1mhz_uvrms", "en_floor_nv_rthz", "f_1overf_corner_hz"):
            self.assertIsNone(bad[f])

    def test_noise_missing_spot_point_suppresses_floor_and_corner(self):
        # a missing point inside the floor window must not yield a bogus min
        k = next(i for i in m.CURVE_IDX if m.FLOOR_LO_IDX <= i <= m.FLOOR_HI_IDX)
        rows, _ = m.corner_rows("noise", {"corners": [
            corner("tt", 27.0, 1.8, "pass", self.noise_meas(drop=f"en_k{k:03d}"))]})
        self.assertIsNone(rows[0]["en_floor_nv_rthz"])
        self.assertIsNone(rows[0]["f_1overf_corner_hz"])

    def test_empty_payload(self):
        self.assertEqual(m.corner_rows("noise", {"corners": []}), ([], []))


if __name__ == "__main__":
    unittest.main()
