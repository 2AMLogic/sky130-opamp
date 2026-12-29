"""Offset over temperature and supply at 0.96 V common mode (issue #614)."""
import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        for bad in ({"out_lo": 1.0}, {"vos_inp": 1.040}, {"vos_inp": 0.88}, {"vos_inp": None}, {"w_vcm": 0.9}, {"w_vdd": 1.8}, {"w_temp": 27.0}):
            with self.subTest(bad=bad):
                s = self.first(payload(**bad))
                self.assertFalse(s["ok"])
                self.assertNotIn("vos_v", s)

    def test_missing_sample_is_counted(self):
        pl = payload()
        del pl["corners"][0]
        out = pvt.extract(pl, "tt", -40.0, 3)
        agg = pvt.aggregate(out[1.62], 3)
        self.assertEqual((agg["n_returned"], agg["n_ok"], agg["n_failed"]), (2, 2, 1))
        self.assertEqual(agg["failure_reasons"], {"requested but not returned": 1})
        self.assertIsNone(agg["mean_abs_plus_3sigma_v"])

    def test_unrequested_extra_return_invalidates_a_complete_condition(self):
        for index in (3, -1, True, None, "1"):
            with self.subTest(index=index):
                pl = payload()
                extra = copy.deepcopy(pl["corners"][0])
                extra["status"] = "fail"
                extra["monte_carlo"]["sample_index"] = index
                pl["corners"].append(extra)
                agg = pvt.aggregate(pvt.extract(pl, "tt", -40, 3)[1.62], 3)
                self.assertEqual((agg["n_returned"], agg["n_ok"], agg["n_failed"]), (4, 3, 1))
                self.assertIsNone(agg["mean_abs_plus_3sigma_v"])

    def test_duplicate_returns_cannot_replace_a_missing_identity(self):
        pl = payload()
        pl["corners"][0]["monte_carlo"]["sample_index"] = 1
        agg = pvt.aggregate(pvt.extract(pl, "tt", -40, 3)[1.62], 3)
        self.assertEqual((agg["n_returned"], agg["n_ok"], agg["n_failed"]), (3, 1, 3))
        self.assertEqual(agg["failure_reasons"], {"returned more than once": 2, "requested but not returned": 1})

    def test_unknown_supply_is_not_dropped(self):
        pl = payload()
        pl["corners"][0]["supply_v"]["vdd"] = 1.75
        with self.assertRaisesRegex(pvt.op.ProbeError, "unrequested supply"):
            pvt.extract(pl, "tt", -40, 3)

    def test_wrong_process_or_seed_fails_every_sample(self):
        for pl in (payload(process="ss"), payload(n=2)):
            out = pvt.extract(pl, "tt", -40.0, 3)
            self.assertFalse(any(s["ok"] for ss in out.values() for s in ss))


class Request(unittest.TestCase):
    def test_common_mode_supplies_and_wait(self):
        req = pvt.build_request("ss", 125.0, pvt.N, "x.spice")
        self.assertEqual(req["corners"], {"process": ["ss_mm"], "supply_v": {"vdd": [1.62, 1.8, 1.98]},
                                          "temperature_c": [125.0]})
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(req["batch"]["capacity_wait_s"], 600)
        text = pvt.render_bench(pvt.op.BENCH_TEMPLATE.read_text())
        self.assertIn("Vinn inn 0 dc 0.96\n", text)


class CampaignCommands(unittest.TestCase):
    """Run the CLI against a small grid and an in-process fleet stand-in."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        design = root / "design.spice"
        design.write_text("* test DUT\n")
        self.records = root / "records"
        self.enter(patch.multiple(pvt.op, REPO=root, RECORDS=self.records, DESIGN_NETLIST=design))
        self.enter(patch.multiple(pvt, N=3, CONTROL_N=2, PROCESSES=("tt", "ss"), TEMPS=(27.0,)))
        self.enter(patch.object(pvt, "klt_version", return_value="fixture"))
        self.submit = self.enter(patch.object(pvt.op, "run_klt", side_effect=self.fleet))
        self.enter(patch.dict(os.environ))
        os.environ.pop("KLT_SIM_BACKEND", None)
        self.control_shift = 0.0

    def enter(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def fleet(self, request_path, outdir, backend):
        self.assertEqual(backend, "batch")
        req = json.loads(request_path.read_text())
        n = req["monte_carlo"]["n"]
        process, = req["corners"]["process"]
        temp, = req["corners"]["temperature_c"]
        pl = payload(n, process.removesuffix("_mm"), temp)
        bench = self.records / req["netlist"]
        closure = [{"path": f.relative_to(pvt.op.REPO).as_posix(),
                    "sha256": pvt.dut_identity.sha256_file(f).removeprefix("sha256:")}
                   for f in (bench, bench.with_name(pvt.dut_identity.SNAPSHOT_NAME))]
        pl["environment"].update(backend={"resolved": backend}, netlist_closure=closure,
                                 remote={"runner_netlist_closure": closure},
                                 ngspice_init={"observed": {"source": "thread_pin", "lines": ["set num_threads=1"]}})
        if n == pvt.CONTROL_N:
            for c in pl["corners"]:
                c["measurements"][0]["value"] += self.control_shift
            pl["corners"].reverse()
        return ["klt", "sim", "--backend", backend], 0, pl, ""

    def cli(self, cmd, label="sample", *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return pvt.main([cmd, "--label", label, *args])

    def test_backend_overrides_refused_before_creating_a_plan(self):
        for cmd in ("run", "control"):
            with self.subTest(cmd=cmd):
                with self.assertRaises(SystemExit):
                    self.cli(cmd, "sample", "--backend", "local")
                with patch.dict(os.environ, KLT_SIM_BACKEND="local"), self.assertRaises(SystemExit):
                    self.cli(cmd)
        self.assertFalse(self.records.exists())
        self.submit.assert_not_called()

    def test_resume_uses_only_complete_label_and_original_setup(self):
        self.assertEqual(self.cli("run", "sample", "--only", "ss:27"), 0)
        self.assertEqual(self.cli("run", "sample", "--only", "ss:27"), 0)
        self.assertEqual(self.submit.call_count, 1)
        with self.assertRaisesRegex(pvt.op.ProbeError, "no campaign plan"):
            pvt.build_report("sample-ss")
        self.assertEqual(self.cli("run", "sample-ss", "--only", "ss:27"), 0)
        self.assertEqual(self.submit.call_count, 2)
        report = pvt.build_report("sample-ss")
        self.assertTrue(all("-mc-sample-ss-ss-" in c["record_id"] for c in report["conditions"] if c["record_id"]))
        with patch.object(pvt, "SEED", pvt.SEED + 1), self.assertRaises(SystemExit):
            self.cli("run")
        self.assertEqual(self.submit.call_count, 2)

    def test_missing_or_failed_control_prevents_overall_result(self):
        self.assertEqual(self.cli("run"), 0)
        self.assertIsNone(pvt.build_report("sample")["worst"])
        self.control_shift = 0.005
        self.assertEqual(self.cli("control"), 0)
        rep = pvt.build_report("sample")
        self.assertTrue(all(c["mean_abs_plus_3sigma_v"] is not None for c in rep["conditions"]))
        self.assertFalse(rep["control"]["pass"])
        self.assertIsNone(rep["worst"])
        self.assertEqual(self.cli("report"), 2)

    def test_complete_campaign_replays_after_canonical_dut_changes(self):
        self.assertEqual(self.cli("run"), 0)
        self.assertEqual(self.cli("control"), 0)
        pvt.op.DESIGN_NETLIST.write_text("* revised design\n")
        rep = pvt.build_report("sample")
        self.assertTrue(rep["control"]["pass"])
        self.assertEqual(rep["control"]["n_compared"], 6)
        self.assertIsNotNone(rep["worst"])

    def test_control_with_an_extra_return_invalidates_otherwise_matching_grid(self):
        self.assertEqual(self.cli("run"), 0)
        self.assertEqual(self.cli("control"), 0)
        report_path, = self.records.glob("*-control-*.klt.json")
        pl = json.loads(report_path.read_text())
        extra = copy.deepcopy(pl["corners"][0])
        extra["monte_carlo"]["sample_index"] = pvt.CONTROL_N
        pl["corners"].append(extra)
        report_path.write_text(json.dumps(pl))
        summary_path, = self.records.glob("*-control-*.summary.json")
        meta = json.loads(summary_path.read_text())
        meta["n_returned"] += 1
        summary_path.write_text(json.dumps(meta))
        rep = pvt.build_report("sample")
        self.assertEqual(rep["control"]["max_abs_diff_v"], 0.0)
        self.assertFalse(rep["control"]["pass"])
        self.assertIsNone(rep["worst"])

    def test_control_from_another_snapshot_is_rejected(self):
        self.assertEqual(self.cli("control"), 0)
        path, = self.records.glob("*.klt.json")
        pl = json.loads(path.read_text())
        pl["environment"]["netlist_closure"][0]["path"] = "records/dut-other/offset_pvt.spice"
        path.write_text(json.dumps(pl))
        with self.assertRaisesRegex(pvt.op.ProbeError, "fleet bench and DUT"):
            pvt.build_report("sample")

    def test_incompatible_request_is_rejected_before_resume_or_report(self):
        self.assertEqual(self.cli("run", "sample", "--only", "ss:27"), 0)
        path, = self.records.glob("*.request.json")
        req = json.loads(path.read_text())
        req["options"]["ngspice_init"] = ["set ngbehavior=hsa"]
        path.write_text(json.dumps(req))
        for cmd in ("run", "control", "report"):
            with self.subTest(cmd=cmd), self.assertRaises(SystemExit):
                self.cli(cmd)
        self.assertEqual(self.submit.call_count, 1)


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


class SupersededHsaRun(unittest.TestCase):
    def test_hsa_moved_samples_drawn_from_the_same_seed(self):
        """Why the `pvt614` records are superseded: its control failed."""
        rep = pvt.build_report("pvt614")
        control = rep["control"]
        self.assertIsNone(rep["worst"])
        for c in rep["conditions"]:
            if c["process"] == "ff":
                self.assertEqual((c["n_returned"], c["n_ok"], c["n_failed"]), (0, 0, 300))
                self.assertEqual(c["failure_reasons"], {"requested but not returned": 300})
        self.assertEqual(control["n_compared"], control["n_expected"])
        self.assertFalse(control["pass"])
        self.assertGreater(control["max_abs_diff_v"], 0.02)

    def test_superseded_configuration_cannot_be_resumed(self):
        with self.assertRaisesRegex(pvt.op.ProbeError, "incompatible simulation request"):
            pvt.read_campaign("pvt614", for_submission=True)


if __name__ == "__main__":
    unittest.main()
