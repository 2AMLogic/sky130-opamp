"""Offset over temperature and supply at 0.96 V common mode (issue #614)."""
import json
import unittest

from _paths import REPO as REPO_ROOT

import sys
sys.path.insert(0, str(REPO_ROOT / "sim" / "offset-capability" / "bin"))
import offset_pvt as pvt  # noqa: E402


def payload(n=3, process="tt", temp=-40.0, **bad):
    """A klt report for one request; `bad` overrides sample 0 at 1.62 V."""
    corners = []
    for vdd in pvt.VDDS:
        for i in range(n):
            vals = {"vos_inp": pvt.VCM + 0.001 * i, "out_lo": 0.0, "out_hi": 1.5,
                    "w_vdd": vdd, "w_vcm": pvt.VCM, "w_temp": temp}
            if vdd == 1.62 and i == 0:
                vals.update(bad)
            corners.append({"process": f"{process}_mm", "temperature_c": temp, "supply_v": {"vdd": vdd},
                            "status": "pass", "monte_carlo": {"sample_index": i, "seed": i},
                            "measurements": [{"name": k, "value": v} for k, v in vals.items()]})
    return {"environment": {"monte_carlo": {"n": n, "seed": pvt.SEED, "vary": "mismatch"}},
            "corners": corners}


class Extraction(unittest.TestCase):
    def first(self, pl):
        return pvt.extract(pl, "tt", -40.0, 3)[1.62][0]

    def test_offset_is_relative_to_0v96(self):
        out = pvt.extract(payload(), "tt", -40.0, 3)
        self.assertAlmostEqual(out[1.98][2]["vos_v"], 0.002)

    def test_bad_samples_fail_and_carry_no_offset(self):
        for bad in ({"out_lo": 1.0}, {"vos_inp": None}, {"w_vcm": 0.9}, {"w_vdd": 1.8}, {"w_temp": 27.0}):
            with self.subTest(bad=bad):
                s = self.first(payload(**bad))
                self.assertFalse(s["ok"])
                self.assertNotIn("vos_v", s)

    def test_missing_sample_is_counted(self):
        pl = payload()
        del pl["corners"][0]
        out = pvt.extract(pl, "tt", -40.0, 3)
        agg = pvt.op.aggregate(out[1.62], 3)
        self.assertEqual((agg["n_ok"], agg["n_failed"]), (2, 1))

    def test_wrong_process_or_seed_fails_every_sample(self):
        for pl in (payload(process="ss"), payload(n=2)):
            out = pvt.extract(pl, "tt", -40.0, 3)
            self.assertFalse(any(s["ok"] for ss in out.values() for s in ss))


class Request(unittest.TestCase):
    def test_common_mode_supplies_and_wait(self):
        req = pvt.build_request("ss", 125.0, pvt.N, "x.spice")
        self.assertEqual(req["corners"], {"process": ["ss_mm"], "supply_v": {"vdd": [1.62, 1.8, 1.98]},
                                          "temperature_c": [125.0]})
        self.assertEqual(req["batch"]["capacity_wait_s"], 600)
        text = pvt.render_bench(pvt.op.BENCH_TEMPLATE.read_text())
        self.assertIn("Vinn inn 0 dc 0.96\n", text)


class CommittedRecord(unittest.TestCase):
    def test_table_reproduces_from_committed_reports(self):
        saved = sorted(pvt.op.RECORDS.glob("*-campaign-pvt614b-*.pvt.json"))
        self.assertTrue(saved, "no committed campaign report")
        want = json.loads(saved[-1].read_text())
        got = json.loads(json.dumps(pvt.build_report("pvt614b")))
        self.assertEqual(got, want)
        self.assertTrue(got["control"]["pass"])
        record = next(pvt.op.RECORDS.glob("campaign-*-offset-pvt.md")).read_text()
        self.assertIn(pvt.table(want), record)
        spec = (REPO_ROOT / "spec" / "target-spec.md").read_text()
        row = next(x for x in spec.splitlines() if x.startswith("| Input-referred offset |"))
        self.assertIn(f"**{want['worst']['mean_abs_plus_3sigma_v'] * 1e3:.2f} mV @ SS / 125 °C / 1.80 V**", row)


class SupersededHsaRun(unittest.TestCase):
    def test_hsa_moved_samples_drawn_from_the_same_seed(self):
        """Why the `pvt614` records are superseded: its control failed."""
        control = pvt.build_report("pvt614")["control"]
        self.assertEqual(control["n_compared"], control["n_expected"])
        self.assertFalse(control["pass"])
        self.assertGreater(control["max_abs_diff_v"], 0.02)


if __name__ == "__main__":
    unittest.main()
