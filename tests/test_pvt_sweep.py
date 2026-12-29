import csv
import dataclasses
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

import _paths
from _paths import EXP, RECORDS, REPO
import spice_harness as sh
import dut_identity
from unittest import mock


def fake_artifact_patches(root):
    """Stand-ins for the fleet artifact store (issue #240): no broker, nothing under the real repo."""
    import artifact_store

    def stage_dir(bench, run_id):
        d = Path(root) / ".stage" / f"{bench}-{run_id}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def store(bench, run_id, stage, klt):
        return Path(root) / "manifests" / f"{bench}-{run_id}.manifest.json", Path(root) / "x.summary.md"

    return [mock.patch.object(artifact_store, "preflight", lambda: ["klt"]),
            mock.patch.object(artifact_store, "stage_dir", stage_dir),
            mock.patch.object(artifact_store, "store", store)]

pvt = _paths.load_module("pvt_sweep", EXP / "bin" / "pvt_sweep.py")


def klt_backend_env(value):
    """Set $KLT_SIM_BACKEND to `value` for the block (None unsets it, '' empties it)."""
    import contextlib
    import os

    @contextlib.contextmanager
    def _cm():
        had = "KLT_SIM_BACKEND" in os.environ
        old = os.environ.get("KLT_SIM_BACKEND")
        if value is None:
            os.environ.pop("KLT_SIM_BACKEND", None)
        else:
            os.environ["KLT_SIM_BACKEND"] = value
        try:
            yield
        finally:
            if had:
                os.environ["KLT_SIM_BACKEND"] = old
            else:
                os.environ.pop("KLT_SIM_BACKEND", None)

    return _cm()


class FakePdk:
    """Stands in for OpampPdk: only the path accessors the subs builder uses."""

    def corner_include(self, corner):
        return Path(f"/pdk/corners/{corner}.spice")

    def rc_includes(self):
        return [Path("/pdk/rc/base.spice"), Path("/pdk/rc/lin.spice")]


class OpampPdkTests(unittest.TestCase):
    def test_opamp_pdk_rc_includes_from_own_pin(self):
        own = json.loads((EXP / "pdk.json").read_text())
        pin = json.loads((pvt.GMID_PDK_PIN_FILE).read_text())
        pdk = pvt.OpampPdk(pin, own)
        rels = own["rc_corner"]["include_files"]
        self.assertEqual(pdk.rc_includes(), [pdk.dir / r for r in rels])
        self.assertEqual(len(rels), 2)  # both files are required together

    def test_vdd_table_covers_default_corners(self):
        self.assertEqual(set(pvt.VDD_BY_CORNER), set(pvt.DEFAULT_CORNERS))
        self.assertAlmostEqual(pvt.VDD_BY_CORNER["ff"], 1.1 * 1.8)
        self.assertAlmostEqual(pvt.VDD_BY_CORNER["ss"], 0.9 * 1.8)


class AggregationTests(unittest.TestCase):
    def test_analyses_and_fieldnames_agree(self):
        self.assertEqual(set(pvt.FLEET_ANALYSES) | set(pvt.KLT_ANALYSES), set(pvt.FIELDNAMES))
        # the fleet analyses are the historical default set; the rest are opt-in
        self.assertEqual(set(pvt.FLEET_ANALYSES), set(pvt.DEFAULT_ANALYSES))
        self.assertFalse(set(pvt.KLT_ANALYSES) & set(pvt.DEFAULT_ANALYSES))

    def test_csv_roundtrip_with_runner_fieldnames(self):
        row = dict.fromkeys(pvt.FIELDNAMES["tran_sr"], 1.0)
        row.update(corner="tt", temp_c=27.0)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            with p.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=pvt.FIELDNAMES["tran_sr"], lineterminator="\n")
                w.writeheader()
                w.writerow(row)
            back = list(csv.DictReader(p.read_text().splitlines()))
        self.assertEqual(back[0]["corner"], "tt")
        self.assertEqual(list(back[0]), pvt.FIELDNAMES["tran_sr"])

    def test_extra_row_key_is_rejected_by_writer(self):
        import io
        w = csv.DictWriter(io.StringIO(), fieldnames=pvt.FIELDNAMES["ac"])
        with self.assertRaises(ValueError):
            w.writerow({"bogus": 1})


TEXT_COLUMNS = {"corner", "cm_point", "low_limiter", "high_limiter", "low_stop", "high_stop",
                "rise_class", "rise_reason", "fall_class", "fall_reason", "verdict",
                "rise_input_headroom_loss", "fall_input_headroom_loss"}


def pvt_records():
    """Committed PVT-bench records: JSON files carrying a `matrix` block."""
    out = []
    for p in sorted(RECORDS.glob("*.json")):
        try:
            d = json.loads(p.read_text())
        except ValueError:
            continue
        if isinstance(d, dict) and "matrix" in d and "analyses" in d["matrix"] \
                and d.get("experiment", {}).get("slug") == "opamp-characterization" \
                and any(k.endswith("_csv") for k in d.get("links", {})):
            out.append((p, d))
    return out


def analysis_error(analysis, error):
    """A unit label belongs to the longest matching bench tag."""
    label, colon, _ = error.partition(":")
    tag = label.replace("_", "-")
    benches = (*pvt.FIELDNAMES, "ac_iq")  # ac-iq has its own errors but no CSV
    matches = (a for a in benches if tag == a.replace("_", "-")
               or tag.startswith(a.replace("_", "-") + "-"))
    return bool(colon) and max(matches, key=len, default=None) == analysis


def refused_units(d, analysis, repo=REPO):
    """Grid units of `analysis` that a record's errors account for. An error is per request, not per
    unit: a refused multi-unit request (icmr: one per process corner; ac, tran_sr, dc_swing: the whole
    grid) removes every unit it would have run, and tran_sr_icmr's `skipped` error lists its points.
    One unit per error when the request file is not in the record's snapshot."""
    snap = (repo / d["dut"]["snapshot_path"]).parent if d.get("dut") else None
    lost = 0
    for e in d["errors"]:
        if not analysis_error(analysis, e):
            continue
        label = e.partition(":")[0]
        if label == "tran_sr_icmr":
            lost += e.count("C/")
            continue
        req = snap / f"{label.replace('_', '-')}-request.json" if snap else None
        if req is not None and req.is_file():
            corners = json.loads(req.read_text())["corners"]
            lost += len(corners["process"]) * len(corners["temperature_c"]) * len(corners["supply_v"]["vdd"])
        else:
            lost += 1
    return lost


class CommittedRecordShapeTests(unittest.TestCase):
    TOP = {"record_id", "timestamp", "git", "experiment", "matrix", "pdk",
           "tools", "links", "errors", "elapsed_s"}
    MATRIX = {"corners", "temps_c", "analyses", "vdd_by_corner", "cl_f",
              "ibias_a", "n_runs", "n_failed"}
    PDK = {"variant", "installed_commit", "pinned_commit", "matches_pin", "rc_corner"}

    def test_at_least_one_pvt_record_is_committed(self):
        self.assertTrue(pvt_records())

    def test_diagnostic_slew_error_cannot_explain_missing_standard_slew(self):
        failure = "tran-sr-icmr-sf--40C-1.62V: no JSON report"
        self.assertTrue(analysis_error("tran_sr_icmr", failure))
        self.assertFalse(analysis_error("tran_sr", failure))
        self.assertFalse(analysis_error("ac", "ac-iq: no JSON report"))
        for label in ("tran_sr", "tran-sr", "tran-sr-sf--40C-1.62V"):
            self.assertTrue(analysis_error("tran_sr", f"{label}: no JSON report"))

    def test_json_shape(self):
        for p, d in pvt_records():
            with self.subTest(record=p.name):
                self.assertLessEqual(self.TOP, set(d))
                self.assertLessEqual(self.MATRIX, set(d["matrix"]))
                self.assertLessEqual(self.PDK, set(d["pdk"]))
                self.assertEqual(d["record_id"], p.stem)
                self.assertIn("sha", d["git"])
                self.assertIsInstance(d["errors"], list)
                self.assertEqual(d["matrix"]["n_failed"], len(d["errors"]))
                m = d["matrix"]
                grid = len(m["corners"]) * len(m["temps_c"])
                if m.get("supply_mode") == "cartesian":  # supply is an independent axis
                    grid *= len(m["supplies_v"])
                # the cmrr bench is run at two CM bias points -> two rows per grid point
                units = sum(2 if a == "cmrr" else 1 for a in m["analyses"])
                if m["n_runs"] != grid * units:
                    # the first icmr/cmrr records (095419, 101813) counted passed units only
                    self.assertEqual(m["n_runs"], grid * units - m["n_failed"])
                for c in m["corners"]:
                    self.assertIn(c, m["vdd_by_corner"])

    def test_links_resolve_and_csv_matches_matrix(self):
        for p, d in pvt_records():
            m = d["matrix"]
            for analysis in m["analyses"]:
                with self.subTest(record=p.name, analysis=analysis):
                    if f"{analysis}_csv" not in d["links"]:
                        # whole bench refused by the fleet (#197 12f3e2): no rows, failure kept in errors.
                        self.assertTrue(any(analysis_error(analysis, e) for e in d["errors"]), analysis)
                        continue
                    rel = d["links"][f"{analysis}_csv"]
                    path = REPO / rel
                    self.assertTrue(path.is_file(), rel)
                    with path.open(newline="") as f:
                        reader = csv.DictReader(f)
                        self.assertEqual(reader.fieldnames, pvt.FIELDNAMES[analysis])
                        rows = list(reader)
                    per_point = 2 if analysis == "cmrr" else 1
                    cart = m.get("supply_mode") == "cartesian"  # absent in pre-#110 (paired) records
                    n_sup = len(m["supplies_v"]) if cart else 1
                    full = len(m["corners"]) * len(m["temps_c"]) * n_sup * per_point
                    self.assertLessEqual(len(rows), full)
                    self.assertGreaterEqual(len(rows), full - refused_units(d, analysis))
                    seen = set()
                    for r in rows:
                        for k, v in r.items():
                            if k not in TEXT_COLUMNS:
                                float(v)
                        self.assertIn(r["corner"], m["corners"])
                        self.assertIn(float(r["temp_c"]), m["temps_c"])
                        if cart:
                            self.assertIn(float(r["vdd_v"]), m["supplies_v"])
                        else:
                            self.assertAlmostEqual(
                                float(r["vdd_v"]), m["vdd_by_corner"][r["corner"]])
                        seen.add((r["corner"], float(r["temp_c"]), float(r["vdd_v"]), r.get("cm_point")))
                    self.assertEqual(len(seen), len(rows))  # no duplicate corner/temp/supply

    def test_refused_units_counts_units_not_requests(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            snap = repo / "sim" / "opamp-characterization" / "netlist-snapshots" / "r"
            snap.mkdir(parents=True)
            (snap / "icmr-tt-request.json").write_text(json.dumps(
                {"corners": {"process": ["tt"], "supply_v": {"vdd": [1.8]}, "temperature_c": [-40, 27, 125]}}))
            d = {"dut": {"snapshot_path": "sim/opamp-characterization/netlist-snapshots/r/opamp_core.spice"},
                 "errors": ["icmr-tt: klt sim exit 1: no JSON report on stdout",
                            "icmr-fs: klt sim exit 1: no JSON report on stdout",
                            "tran-sr-icmr-ff--40C-1.98V: klt sim exit 1: no JSON report on stdout",
                            "tran_sr_icmr: no icmr row (failed or absent) for tt/-40C/1.8V, tt/27C/1.8V -- skipped",
                            "ac: klt error"]}
            self.assertEqual(refused_units(d, "icmr", repo), 4)   # 3 units from the saved request, 1 without one
            self.assertEqual(refused_units(d, "tran_sr_icmr", repo), 3)
            self.assertEqual(refused_units(d, "tran_sr", repo), 0)
            self.assertEqual(refused_units(d, "ac", repo), 1)

    def test_ac_rows_are_self_consistent(self):
        for p, d in pvt_records():
            if "ac" not in d["matrix"]["analyses"] or "ac_csv" not in d["links"]:
                continue
            for r in csv.DictReader((REPO / d["links"]["ac_csv"]).read_text().splitlines()):
                with self.subTest(record=p.name, corner=r["corner"], t=r["temp_c"]):
                    self.assertAlmostEqual(
                        float(r["phase_margin_deg"]),
                        180.0 + float(r["phase_at_gbw_deg"]), places=6)
                    self.assertAlmostEqual(
                        float(r["vcm_v"]), 0.5 * float(r["vdd_v"]), places=6)


class FakeKltPdk(FakePdk):
    variant = "sky130A"


def klt_request(analysis, cm_point=None, vdd=None, corners=None, temps=(27.0,), **kw):
    corners = corners or list(pvt.DEFAULT_CORNERS)
    with tempfile.TemporaryDirectory() as d:
        path, tag = pvt.build_klt_request(
            analysis, cm_point, vdd, FakeKltPdk(), corners, list(temps), Path(d), "batch", **kw)
        body = (Path(d) / f"{tag}-body.spice").read_text()
        return json.loads(path.read_text()), body, tag


class KltBenchTests(unittest.TestCase):
    def test_bodies_are_klt_circuit_bodies_with_no_unrendered_placeholders(self):
        for analysis, cm, vdd in (("icmr", None, 1.8), ("cmrr", "mid", None), ("cmrr", "window", None)):
            with self.subTest(analysis=analysis, cm=cm):
                _req, body, _tag = klt_request(analysis, cm, vdd)
                live = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("*")) + "\n"
                self.assertNotRegex(live, r"\{[A-Za-z_]")
                for forbidden in (".control", ".end\n", ".lib", ".temp"):
                    self.assertNotIn(forbidden, live)

    def test_cmrr_request_pairs_vdd_with_corner_via_exclude(self):
        req, _b, _t = klt_request("cmrr", "mid")
        self.assertEqual(req["analysis"]["kind"], "ac")
        self.assertEqual(req["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])
        keep = {(c, v) for c in req["corners"]["process"] for v in req["corners"]["supply_v"]["vdd"]}
        for ex in req["exclude"]:
            keep.discard((ex["process"], ex["supply_v"]["vdd"]))
        self.assertEqual(keep, {(c, pvt.VDD_BY_CORNER[c]) for c in pvt.DEFAULT_CORNERS})
        self.assertEqual(req["batch"]["runner_version_check"], "warn")  # the --batch-runner-check default

    def test_cmrr_bounds_only_the_two_dr008_spots_at_each_bias(self):
        self.assertEqual(pvt.SPEC_CMRR_MIN_DB, 50.0)  # DR-008's floor, ratified by DR-008's ratification PR (issue #361)
        self.assertEqual(pvt.CMRR_GRADED_SPOTS, ("1hz", "1khz"))
        self.assertIn("cmrr", pvt.ITEM5_GRADED_ROWS)  # ratified: a campaign must grade it to claim full coverage
        for mode in ("paired", "cartesian"):
            for bias in ("mid", "window"):
                with self.subTest(mode=mode, bias=bias):
                    request, _body, _tag = klt_request("cmrr", bias, supply_mode=mode)
                    cards = {m["name"]: m for m in request["measurements"]}
                    names = list(cards)
                    spots = {f"cmrr_{label}_db" for label in pvt.CMRR_GRADED_SPOTS}
                    self.assertEqual({n for n, m in cards.items() if "limits" in m}, spots)
                    self.assertEqual({n for n, m in cards.items() if "spec_row" in m}, spots)
                    for label in pvt.CMRR_GRADED_SPOTS:
                        name = f"cmrr_{label}_db"
                        adm, acm = f"adm_{label}_db", f"acm_{label}_db"
                        self.assertLess(names.index(adm), names.index(name))
                        self.assertLess(names.index(acm), names.index(name))
                        self.assertEqual(cards[name]["spice"], f".meas ac {name} param='{adm}-{acm}'")
                        self.assertEqual(cards[name]["unit"], "dB")
                        self.assertEqual(cards[name]["limits"], {"min": pvt.SPEC_CMRR_MIN_DB})
                        self.assertEqual(cards[name]["spec_row"], "cmrr")
                    # the component gains, the other five spots and GBW stay ungraded
                    for name, card in cards.items():
                        if name not in spots:
                            self.assertNotIn("limits", card, name)
                            self.assertNotIn("spec_row", card, name)
                    self.assertEqual(sum(1 for n in names if n.startswith("adm_")), len(pvt.CMRR_SPOTS))

    def test_icmr_request_is_one_per_corner_with_literal_midpoint(self):
        req, _b, tag = klt_request("icmr", None, 1.62, ["ss"])
        self.assertEqual(tag, "icmr-ss")
        self.assertEqual(req["corners"]["process"], ["ss"])
        self.assertEqual(req["analysis"]["kind"], "dc")
        self.assertNotIn("exclude", req)
        meas = {m["name"]: m["spice"] for m in req["measurements"]}
        self.assertIn("at=0.81", meas["vid_mid_v"])
        # primary 40 dB level is 10**-2; 30/50 dB form the sensitivity band
        self.assertIn("v(k)=0.01 ", meas["lo_40db"] + " ")
        self.assertEqual(set(pvt.ICMR_CMRR_FLOORS_DB), {"40db", "30db", "50db"})

    def test_measurement_names_cover_the_row_builders(self):
        names = {m["name"] for m in pvt.icmr_measurements(1.8)}
        for label in pvt.ICMR_CMRR_FLOORS_DB:
            self.assertLessEqual({f"lo_{label}", f"hi_{label}"}, names)
        cn = {m["name"] for m in pvt.cmrr_measurements()}
        for label, _f in pvt.CMRR_SPOTS:
            self.assertLessEqual({f"adm_{label}_db", f"acm_{label}_db"}, cn)

    def test_target_window_is_the_ratified_one(self):
        self.assertEqual(pvt.TARGET_ICMR_V, (0.888, 1.024))
        self.assertEqual(pvt.CONSUMER_SENSE_V, 0.73)

    # -- T1 item 5 spec-row grading (issue #246) -----------------------------

    def test_graded_bounds_are_the_ratified_spec_values(self):
        """Every klt `limits` bound equals the RATIFIED target in
        spec/target-spec.md Sec 2 / DR-003. This test is the no-relaxation guard
        (CLAUDE.md): changing a bound here must fail until the spec changes."""
        self.assertEqual(pvt.SPEC_GAIN_MIN_DB, 60.0)        # ">= 60 dB"
        self.assertEqual(pvt.SPEC_GBW_MIN_HZ, 16e6)         # "~ 16 MHz", graded as a lower bound
        self.assertEqual(pvt.SPEC_PM_MIN_DEG, 60.0)         # ">= 60 deg"
        self.assertEqual(pvt.SPEC_SR_MIN_V_PER_US, 20.0)    # "~ 20 V/us", rise AND fall
        self.assertEqual(pvt.SPEC_IQ_MAX_A, 65e-6)
        # the two ratified quiescent-power figures ARE that current at their supplies
        self.assertAlmostEqual(pvt.SPEC_IQ_MAX_A * 1.98, 128.7e-6, places=9)
        self.assertAlmostEqual(pvt.SPEC_IQ_MAX_A * 1.80, 117.0e-6, places=9)
        # output swing (issue #358): "~ 0.072 - 1.464 V (~ 1.39 Vpp)" -- the row's
        # own numbers, graded as window containment plus the endpoints' difference
        self.assertEqual(pvt.SPEC_SWING_LOW_MAX_V, 0.072)
        self.assertEqual(pvt.SPEC_SWING_HIGH_MIN_V, 1.464)
        self.assertAlmostEqual(pvt.SPEC_SWING_VPP_MIN_V, 1.464 - 0.072, places=12)

    def test_item9_includes_the_templates_used_by_item5(self):
        inventory = json.loads((REPO / "manifests/inventory/item9.json").read_text())
        for analysis in ("ac", "tran_sr", "dc_swing", "icmr", "cmrr"):
            template = pvt.body_template(analysis).relative_to(REPO)
            self.assertIn(template.as_posix(), inventory["testbenches"])

    def test_every_graded_row_is_tagged_exactly_once_per_request_set(self):
        tagged = {}
        for ms in (pvt.ac_measurements(), pvt.ac_iq_measurements(),
                   pvt.tran_sr_measurements(), pvt.icmr_measurements(1.8),
                   pvt.swing_slope_band_measurements(), pvt.cmrr_measurements()):
            for m in ms:
                if "spec_row" in m:
                    tagged.setdefault(m["spec_row"], []).append(m["name"])
                    self.assertIn("limits", m, m["name"])  # a tag without limits covers nothing
        self.assertEqual(sorted(tagged), sorted(pvt.ITEM5_GRADED_ROWS))
        self.assertEqual(tagged["cmrr"], ["cmrr_1hz_db", "cmrr_1khz_db"])
        self.assertEqual(tagged["slew_rate"], ["sr_rise_v_per_us", "sr_fall_v_per_us"])
        self.assertEqual(tagged["input_common_mode_range"], ["lo_40db", "hi_40db"])
        self.assertEqual(tagged["output_swing"], ["swing_lo_v", "swing_hi_v", "swing_vpp_v"])
        # the 30/50 dB ICMR sensitivity band is reported, never graded
        for m in pvt.icmr_measurements(1.8):
            if m["name"].endswith(("_30db", "_50db")):
                self.assertNotIn("limits", m)
                self.assertNotIn("spec_row", m)

    def test_graded_and_ungraded_rows_partition_the_spec_section2_rows(self):
        self.assertEqual(set(pvt.ITEM5_GRADED_ROWS) & set(pvt.ITEM5_UNGRADED_ROWS), set())
        self.assertEqual(len(pvt.ITEM5_GRADED_ROWS) + len(pvt.ITEM5_UNGRADED_ROWS), 12)
        self.assertTrue(all(v and isinstance(v, str) for v in pvt.ITEM5_UNGRADED_ROWS.values()))
        self.assertIn("output_swing", pvt.ITEM5_GRADED_ROWS)  # graded by the dc-swing request (issue #358)
        self.assertNotIn("output_swing", pvt.ITEM5_UNGRADED_ROWS)

    def test_campaign_coverage_requires_the_ratified_cmrr_row(self):
        for rows, complete in ((pvt.ITEM5_GRADED_ROWS, True),
                               ([r for r in pvt.ITEM5_GRADED_ROWS if r != "cmrr"], False)):
            measurements = [{"name": r, "spec_row": r, "status": "pass"} for r in rows]
            summary = pvt.spec_row_grading([("example", {"measurements": measurements})], {})
            self.assertIs(summary["all_graded_rows_present"], complete)
            self.assertEqual(set(summary["rows"]) & set(summary["ungraded_rows"]), set())

    def test_icmr_bound_is_containment_of_the_target_window(self):
        by = {m["name"]: m for m in pvt.icmr_measurements(1.8)}
        self.assertEqual(by["lo_40db"]["limits"], {"max": pvt.TARGET_ICMR_V[0]})
        self.assertEqual(by["hi_40db"]["limits"], {"min": pvt.TARGET_ICMR_V[1]})

    # -- native slope_band swing emission (issue #358) -----------------------

    def test_dc_swing_request_grades_output_swing_by_default(self):
        """Phase B of issue #358: the dc_swing request carries the ratified row
        unconditionally -- klt >= 0.10.0, the first release with `slope_band`, is
        pinned for CI and runs on the fleet image -- so there is no opt-in flag
        and no campaign option left to leak into a later request."""
        names = ["vout_mid_v", "swing_lo_v", "swing_hi_v", "swing_vpp_v"]
        self.assertEqual([m["name"] for m in pvt.swing_measurements()], names)
        self.assertEqual([f.name for f in dataclasses.fields(pvt.CampaignConfig)],
                         ["dut_path", "export_envelope_dir", "runner_version_check", "timeout_s"])
        for corners in (None, ["ss"], ["ff"]):
            req, _body, _tag = klt_request("dc_swing", corners=corners)
            self.assertEqual([m["name"] for m in req["measurements"]], names)
        for m in req["measurements"][1:]:
            self.assertNotIn("spice", m, m["name"])
            self.assertEqual(m["spec_row"], "output_swing", m["name"])
            self.assertIn("limits", m, m["name"])  # a spec_row tag without limits covers nothing

    def test_swing_slope_band_emits_the_ratified_row_natively(self):
        by = {m["name"]: m for m in pvt.swing_slope_band_measurements()}
        self.assertEqual(sorted(by), ["swing_hi_v", "swing_lo_v", "swing_vpp_v"])
        self.assertEqual(sorted(m["name"] for m in pvt.swing_measurements()),
                         sorted(set(by) | {"vout_mid_v"}))
        for name, m in by.items():
            self.assertNotIn("spice", m, name)  # slope_band is an exclusive form
            self.assertEqual(m["spec_row"], "output_swing", name)
            self.assertIn("limits", m, name)  # a spec_row tag without limits covers nothing
            sb = m["slope_band"]
            self.assertEqual(sorted(sb), ["anchor", "max_slope", "min_slope", "report", "x", "y"], name)
            self.assertEqual((sb["y"], sb["x"]), ("v(out)", "v(inp_mid)"), name)
            # swing_row()'s own band constants: the native rule cannot drift
            self.assertEqual((sb["min_slope"], sb["max_slope"]),
                             (pvt.SWING_SLOPE_MIN, pvt.SWING_SLOPE_MAX), name)
            # anchor at 0.0 on v(inp_mid) = v(inp) - 0.5*v(vdd) -> active VDD/2 at every corner
            self.assertEqual(sb["anchor"], 0.0, name)
        self.assertEqual(by["swing_lo_v"]["slope_band"]["report"], "y_lo")
        self.assertEqual(by["swing_hi_v"]["slope_band"]["report"], "y_hi")
        self.assertEqual(by["swing_vpp_v"]["slope_band"]["report"], "y_span")
        # containment plus span, exactly as the ratified row states them
        self.assertEqual(by["swing_lo_v"]["limits"], {"max": pvt.SPEC_SWING_LOW_MAX_V})
        self.assertEqual(by["swing_hi_v"]["limits"], {"min": pvt.SPEC_SWING_HIGH_MIN_V})
        self.assertEqual(by["swing_vpp_v"]["limits"], {"min": pvt.SPEC_SWING_VPP_MIN_V})
        # full-grid and single-corner SS/FF requests all carry the shifted node and 0.0 anchor
        for corners, exp_vdd in ((None, [1.62, 1.8, 1.98]), (["ss"], [1.62]), (["ff"], [1.98])):
            req, body, _tag = klt_request("dc_swing", corners=corners)
            self.assertEqual(req["corners"]["supply_v"]["vdd"], exp_vdd)
            self.assertIn("Bmid inp_mid 0 V = v(inp) - 0.5*v(vdd)", body)
            names = [m["name"] for m in req["measurements"]]
            self.assertEqual(names[0], "vout_mid_v")
            self.assertEqual(sorted(names[1:]), ["swing_hi_v", "swing_lo_v", "swing_vpp_v"])
            self.assertEqual(len(names), len(set(names)))
            for m in req["measurements"][1:]:
                self.assertEqual(m["slope_band"]["x"], "v(inp_mid)")
                self.assertEqual(m["slope_band"]["anchor"], 0.0)

    def test_swing_slope_band_mid_supply_shift_tracks_active_vdd(self):
        """v(inp_mid) = v(inp) - 0.5*v(vdd) puts anchor=0.0 at each corner's own
        VDD/2 with identical V/V slope and unchanged v(out) values. Covers the
        off-nominal SS (1.62 V) and FF (1.98 V) cases where a fixed TT 0.9 V
        anchor sits outside a narrow linear window centred on VDD/2."""
        def central_slopes(xs, ys):
            n = len(xs)
            return ([(ys[1] - ys[0]) / (xs[1] - xs[0])]
                    + [(ys[i + 1] - ys[i - 1]) / (xs[i + 1] - xs[i - 1]) for i in range(1, n - 1)]
                    + [(ys[n - 1] - ys[n - 2]) / (xs[n - 1] - xs[n - 2])])

        def run_span_at(xs, ys, anchor):
            slopes = central_slopes(xs, ys)
            idx = min(range(len(xs)), key=lambda i: abs(xs[i] - anchor))
            if not (pvt.SWING_SLOPE_MIN <= slopes[idx] <= pvt.SWING_SLOPE_MAX):
                return None
            lo = hi = idx
            while lo > 0 and pvt.SWING_SLOPE_MIN <= slopes[lo - 1] <= pvt.SWING_SLOPE_MAX:
                lo -= 1
            while hi < len(xs) - 1 and pvt.SWING_SLOPE_MIN <= slopes[hi + 1] <= pvt.SWING_SLOPE_MAX:
                hi += 1
            return ys[lo], ys[hi], ys[hi] - ys[lo]

        # Judge counterexample (SS, 1.62 V -> VDD/2 = 0.81 V) and FF mirror (1.98 V -> VDD/2 = 0.99 V):
        # linear window contains VDD/2, excludes TT's 0.9 V.
        cases = [
            ("ss", 1.62, 0.74, 0.87, 0.117),
            ("ff", 1.98, 0.93, 1.06, 0.121),
        ]
        for corner, vdd, clip_lo, clip_hi, exp_span in cases:
            vin = [vdd * k / pvt.SWING_POINTS for k in range(pvt.SWING_POINTS + 1)]
            x_mid = [v - 0.5 * vdd for v in vin]
            vout = [max(clip_lo, min(v, clip_hi)) for v in vin]
            # Shifting x by a constant preserves central-difference slopes in V/V
            for s_in, s_mid in zip(central_slopes(vin, vout), central_slopes(x_mid, vout)):
                self.assertAlmostEqual(s_mid, s_in, places=10)
            # Fixed TT 0.9 V anchor fails (out of band), while shifted x_mid @ 0.0 succeeds
            self.assertIsNone(run_span_at(vin, vout, 0.5 * pvt.VDD_BY_CORNER["tt"]), corner)
            got_mid = run_span_at(x_mid, vout, 0.0)
            got_vdd2 = run_span_at(vin, vout, 0.5 * vdd)
            self.assertIsNotNone(got_mid, corner)
            self.assertEqual(got_mid, got_vdd2, corner)
            self.assertAlmostEqual(got_mid[2], exp_span, delta=0.01, msg=corner)

    def test_spec_row_grading_expects_output_swing_from_the_dc_swing_envelope(self):
        """output_swing is a graded row (issue #358): a dc-swing response carrying
        the three slope_band measurements puts the row in `rows` with klt's own
        verdict and the smallest-margin binding measurement. A `.meas`-only
        response -- every dc-swing envelope before klt 0.10.0 -- leaves the row
        out of BOTH partitions, so `all_graded_rows_present` is False and the
        record says the campaign did not grade the row."""
        env_dir = pvt.REPO_ROOT / "manifests" / "envelopes"
        prefix = "20261113-150556-60489db-8101bf-"
        committed = [
            (p.name[len(prefix):-len(".klt.json")], json.loads(p.read_text()))
            for p in sorted(env_dir.glob(f"{prefix}*.klt.json"))
        ]
        self.assertTrue(committed)

        old_out = pvt.spec_row_grading(committed, {})
        self.assertNotIn("output_swing", old_out["rows"])
        self.assertNotIn("output_swing", old_out["ungraded_rows"])
        self.assertEqual(set(old_out["rows"]) & set(old_out["ungraded_rows"]), set())
        # 10, not 12: output_swing and cmrr (no cmrr envelope in this campaign) are
        # neither graded nor declared gaps -- they are missing
        self.assertEqual(len(old_out["rows"]) + len(old_out["ungraded_rows"]), 10)
        self.assertFalse(old_out["all_graded_rows_present"])
        self.assertNotIn("swing_convention", old_out)

        # A dc-swing response carrying the three emitted slope_band measurements
        swing_meas = pvt.swing_slope_band_measurements()
        native = dict(zip(pvt.SWING_NATIVE_COLUMNS, (0.2590, 1.1984, 0.9394)))
        sim_swing_report = {
            "corner_count": 15,
            "measurements": [
                {**swing_meas[0], "status": "fail",
                 "worst_case": {"corner_id": "fs/1.800V/-40C", "value": 0.2763, "margin": -0.2043}},
                {**swing_meas[1], "status": "fail",
                 "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 1.2029, "margin": -0.2611}},
                {**swing_meas[2], "status": "fail",
                 "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 0.9431, "margin": -0.4489}},
            ],
            "corners": [{"process": "ss", "temperature_c": -40.0, "supply_v": {"vdd": 1.62},
                         "measurements": [{"name": n, "value": v} for n, v in native.items()]}],
        }
        with_swing = [(t, r) for t, r in committed if t != "dc-swing"] + [("dc-swing", sim_swing_report)]
        out = pvt.spec_row_grading(with_swing, {})
        self.assertIn("output_swing", out["rows"])
        self.assertNotIn("output_swing", out["ungraded_rows"])
        self.assertEqual(set(out["rows"]) & set(out["ungraded_rows"]), set())
        self.assertEqual(len(out["rows"]) + len(out["ungraded_rows"]), 11)
        self.assertEqual(sorted(out["rows"]), sorted(set(pvt.ITEM5_GRADED_ROWS) - {"cmrr"}))
        self.assertFalse(out["all_graded_rows_present"])
        swing = out["rows"]["output_swing"]
        self.assertEqual(swing["status"], "fail")  # one failing bound fails the row
        self.assertEqual(sorted(m["name"] for m in swing["measurements"]),
                         sorted(pvt.SWING_NATIVE_COLUMNS))
        # the binding measurement is the smallest-margin one, with ITS corner
        self.assertEqual(swing["binding"],
                         {"envelope": "dc-swing", "measurement": "swing_vpp_v",
                          "corner_id": "ss/1.620V/-40C", "value": 0.9431, "margin": -0.4489, "unit": "V"})
        # the native values ride the record only beside swing_row()'s CSV row:
        # with none to join they prove nothing, with it the pair is checked
        self.assertEqual((out["swing_convention"]["points"], out["swing_convention"]["agrees"]), (0, None))
        csv_row = {"corner": "ss", "temp_c": -40.0, "vdd_v": 1.62,
                   "vout_min_v": 0.2545, "vout_max_v": 1.2029, "vpp_v": 0.9484}
        joined = pvt.spec_row_grading(with_swing, {"dc_swing": [csv_row]})["swing_convention"]
        self.assertEqual(joined["points"], 1)
        self.assertTrue(joined["agrees"])

        # Partial campaign (dc-swing only): the row is graded, the other seven are absent
        partial_out = pvt.spec_row_grading([("dc-swing", sim_swing_report)], {})
        self.assertEqual(sorted(partial_out["rows"]), ["output_swing"])
        self.assertEqual(partial_out["ungraded_rows"], pvt.ITEM5_UNGRADED_ROWS)
        self.assertFalse(partial_out["all_graded_rows_present"])

        # The manifest's eleven cited envelopes (three campaigns, one DUT) grade all eight
        # rows, the cmrr row included since DR-008's ratification (issue #361). The
        # CMRR pair is Cartesian, so the cross-check join has to key on the supply too.
        manifest = json.loads((pvt.REPO_ROOT / "manifests" / "sky130-opamp.json").read_text())
        cited = [(Path(c["file"]).name.split("-", 4)[4][:-len(".klt.json")],
                  json.loads((pvt.REPO_ROOT / c["file"]).read_text())) for c in manifest["evidence"]["5"]]
        self.assertEqual(len(cited), 11)
        with self.assertRaisesRegex(pvt.HarnessError, r"duplicate value at normalized point \('tt', -40\.0, 'mid'\)"):
            pvt.spec_row_grading(cited, {})  # the paired key (corner, temperature) cannot hold three supplies
        cited_out = pvt.spec_row_grading(cited, {}, supply_mode="cartesian", supplies=[1.62, 1.8, 1.98])
        self.assertEqual(sorted(cited_out["rows"]), sorted(pvt.ITEM5_GRADED_ROWS))
        self.assertEqual(cited_out["ungraded_rows"], pvt.ITEM5_UNGRADED_ROWS)
        self.assertEqual(len(cited_out["rows"]) + len(cited_out["ungraded_rows"]), 12)
        self.assertTrue(cited_out["all_graded_rows_present"])
        self.assertEqual({r: cited_out["rows"][r]["status"] for r in cited_out["rows"]},
                         {"open_loop_dc_gain": "pass", "gbw_cl2pf": "pass", "phase_margin": "pass",
                          "input_common_mode_range": "pass", "slew_rate": "fail", "quiescent_power": "fail",
                          "output_swing": "fail", "cmrr": "pass"})
        self.assertEqual(cited_out["rows"]["cmrr"]["binding"],
                         {"envelope": "cmrr-mid", "measurement": "cmrr_1hz_db", "corner_id": "fs/1.620V/-40C",
                          "value": 51.3674, "margin": 51.3674 - pvt.SPEC_CMRR_MIN_DB, "unit": "dB"})
        self.assertEqual(cited_out["rows"]["cmrr"]["graded_measurement_points"], 180)  # 45 tuples x 2 spots x 2 biases

    def test_swing_convention_check_measures_steps_between_the_two_rules(self):
        """swing_convention_check joins the runner's native swing to swing_row()'s
        CSV row per corner and states each difference in sweep steps, against the
        documented convention tolerance -- never at the `param=` cards'
        print-precision floor, which both rules miss by construction."""
        vdd = 1.62
        step = vdd / pvt.SWING_POINTS

        def unit(lo, hi, span, v=vdd):
            return {"process": "ss", "temperature_c": -40.0, "supply_v": {"vdd": v},
                    "measurements": [{"name": n, "value": x}
                                     for n, x in zip(pvt.SWING_NATIVE_COLUMNS, (lo, hi, span))]}

        def row(lo, hi, v=vdd):
            return {"corner": "ss", "temp_c": -40.0, "vdd_v": v,
                    "vout_min_v": lo, "vout_max_v": hi, "vpp_v": hi - lo}

        def check(corners, rows, **kw):
            return pvt.swing_convention_check([("dc-swing", {"corners": corners})], rows, **kw)

        lo, hi = 0.2545, 1.2029
        # the native run ends one point inside swing_row()'s at each edge
        near = check([unit(lo + step, hi - step, hi - lo - 2 * step)], [row(lo, hi)])
        self.assertEqual(near["tolerance_steps"], pvt.SWING_CONVENTION_TOL_STEPS)
        self.assertEqual(near["points"], 1)
        self.assertEqual(near["table"], [{"corner": "ss", "temp_c": -40.0, "vdd_v": vdd,
                                          "swing_lo_v": 1.0, "swing_hi_v": -1.0, "swing_vpp_v": -2.0}])
        self.assertEqual((near["max_edge_delta_steps"], near["at"]), (1.0, "ss/-40C"))
        self.assertEqual((near["max_span_delta_steps"], near["span_at"]), (2.0, "ss/-40C"))
        self.assertTrue(near["agrees"])
        # at the tolerance (two steps an edge, four a span) still agrees ...
        edge = check([unit(lo + 2 * step, hi - 2 * step, hi - lo - 4 * step)], [row(lo, hi)])
        self.assertEqual((edge["max_edge_delta_steps"], edge["max_span_delta_steps"]), (2.0, 4.0))
        self.assertTrue(edge["agrees"])
        # ... one step past it does not
        far = check([unit(lo + 3 * step, hi - step, hi - lo - 4 * step)], [row(lo, hi)])
        self.assertEqual(far["max_edge_delta_steps"], 3.0)
        self.assertFalse(far["agrees"])
        # the worst corner of each kind is named, with the supply when it is an axis
        mixed = check([unit(lo + step, hi - step, hi - lo - 2 * step),
                       dict(unit(lo + 2.5 * step, hi, hi - lo - 2.5 * step, v=1.8), process="ff")],
                      [row(lo, hi), dict(row(lo, hi, v=1.8), corner="ff")], by_supply=True)
        self.assertEqual(mixed["points"], 2)
        self.assertEqual((mixed["at"], mixed["span_at"]), ("ff/-40C/1.8V", "ff/-40C/1.8V"))
        # CSV-shaped identity fields (strings) join like floats
        self.assertEqual(check([unit(lo, hi, hi - lo)], [dict(row(lo, hi), temp_c="-40.0", vdd_v="1.62")])["points"], 1)
        # no native values -> nothing to compare; values without a matching row -> no verdict
        self.assertIsNone(check([{"process": "ss", "temperature_c": -40.0, "supply_v": {"vdd": vdd},
                                  "measurements": [{"name": "vout_mid_v", "value": 0.81}]}], [row(lo, hi)]))
        alone = check([unit(lo, hi, hi - lo)], [])
        self.assertEqual((alone["points"], alone["agrees"]), (0, None))
        # two native values for one point may conflict; report order is no basis for one
        with self.assertRaises(sh.HarnessError):
            pvt.swing_convention_check([("dc-swing", {"corners": [unit(lo, hi, hi - lo)]}),
                                        ("dc-swing", {"corners": [unit(lo, hi, hi - lo)]})], [row(lo, hi)])
        with self.assertRaises(sh.HarnessError):  # a nonfinite identity never reaches a key
            check([dict(unit(lo, hi, hi - lo), temperature_c=float("nan"))], [row(lo, hi)])
        with self.assertRaises(sh.HarnessError):
            check([unit(lo, hi, hi - lo)], [dict(row(lo, hi), temp_c=float("inf"))])

    def test_slew_numerator_is_the_level_difference_not_a_vdd_literal(self):
        """0.6*span == v(l80) - v(l20) at EVERY supply, so one request spans the
        whole supply axis; a VDD literal would only be right for one group."""
        for vdd in (1.62, 1.80, 1.98):
            v20, v80 = vdd * (0.3 + 0.4 * 0.2), vdd * (0.3 + 0.4 * 0.8)
            span = pvt.SR_FRAC_HIGH * vdd - pvt.SR_FRAC_LOW * vdd
            self.assertAlmostEqual(v80 - v20, 0.6 * span, places=12)
        cards = {m["name"]: m.get("spice", "") for m in pvt.tran_sr_measurements()}
        for n in ("sr_rise_v_per_us", "sr_fall_v_per_us"):
            self.assertIn("(v80_level_v-v20_level_v)", cards[n])
            self.assertNotRegex(cards[n], r"1\.(62|8|98)")

    def test_spec_row_grading_summary_reports_what_the_envelope_decided(self):
        report = {"corner_count": 2, "measurements": [
            {"name": "sr_rise_v_per_us", "unit": "V/us", "limits": {"min": 20.0}, "status": "pass",
             "spec_row": "slew_rate",
             "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 20.4, "margin": 0.4}},
            {"name": "sr_fall_v_per_us", "unit": "V/us", "limits": {"min": 20.0}, "status": "fail",
             "spec_row": "slew_rate",
             "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 11.0, "margin": -9.0}},
            {"name": "t20_rise", "unit": "s", "limits": None, "status": "pass",
             "worst_case": {"corner_id": "ss/1.620V/-40C", "value": 1e-7, "margin": None}},
        ], "corners": [
            {"process": "ss", "temperature_c": -40.0, "measurements": [
                {"name": "sr_rise_v_per_us", "value": 20.4}, {"name": "sr_fall_v_per_us", "value": 11.0}]},
        ]}
        rows = [{"corner": "ss", "temp_c": -40.0, "sr_rise_v_per_us": 20.4, "sr_fall_v_per_us": 11.0}]
        out = pvt.spec_row_grading([("tran-sr", report)], {"tran_sr": rows})
        self.assertEqual(out["rows"]["slew_rate"]["status"], "fail")       # one failing edge fails the row
        self.assertEqual(len(out["rows"]["slew_rate"]["measurements"]), 2)  # the untagged card is not a row
        self.assertFalse(out["all_graded_rows_present"])                   # only one row in this fixture
        # the binding measurement is the smallest-margin one, with ITS corner
        self.assertEqual(out["rows"]["slew_rate"]["binding"],
                         {"envelope": "tran-sr", "measurement": "sr_fall_v_per_us",
                          "corner_id": "ss/1.620V/-40C", "value": 11.0, "margin": -9.0, "unit": "V/us"})
        checks = {c["measurement"]: c for c in out["klt_vs_python"]}
        self.assertTrue(checks["sr_rise_v_per_us"]["agrees"] and checks["sr_fall_v_per_us"]["agrees"])
        self.assertTrue(out["klt_vs_python_agrees"])
        self.assertEqual(checks["sr_fall_v_per_us"]["points"], 1)
        # print-precision deltas agree; a real disagreement does not (negative control)
        near = pvt.spec_row_grading([("tran-sr", report)],
                                    {"tran_sr": [dict(rows[0], sr_fall_v_per_us=11.0 * (1 + 5e-4))]})
        self.assertTrue({c["measurement"]: c for c in near["klt_vs_python"]}["sr_fall_v_per_us"]["agrees"])
        bad = pvt.spec_row_grading([("tran-sr", report)],
                                   {"tran_sr": [dict(rows[0], sr_fall_v_per_us=14.0)]})
        self.assertFalse({c["measurement"]: c for c in bad["klt_vs_python"]}["sr_fall_v_per_us"]["agrees"])
        self.assertFalse(bad["klt_vs_python_agrees"])

    def test_cmrr_row_is_adm_minus_acm_from_the_same_response(self):
        vals = {"gbw_hz": 1e7}
        for label, _f in pvt.CMRR_SPOTS:
            vals[f"adm_{label}_db"], vals[f"acm_{label}_db"] = 70.0, -3.0
        row = pvt.cmrr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0}, "mid")
        self.assertAlmostEqual(row["cmrr_1khz_db"], 73.0)
        self.assertEqual(set(row), set(pvt.FIELDNAMES["cmrr"]))
        self.assertAlmostEqual(row["vcm_v"], 0.9)
        vals.pop("acm_1khz_db")
        with self.assertRaises(sh.HarnessError):
            pvt.cmrr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0}, "mid")

    def test_icmr_row_flags_rail_vs_input_stage_and_target_coverage(self):
        vals = {"vid_mid_v": 1e-4, "vout_mid_v": 0.9, "iq_mid_a": -6e-5, "k_mid": 1e-3}
        for label in pvt.ICMR_CMRR_FLOORS_DB:
            vals[f"lo_{label}"], vals[f"hi_{label}"] = 0.6, 1.3
        vals["lo_40db"], vals["hi_40db"] = 0.0, 1.5  # rail-limited at 0 V, input-limited at 1.5 V
        row = pvt.icmr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0})
        self.assertEqual((row["low_limiter"], row["high_limiter"]), ("rail_0v", "input_stage"))
        self.assertEqual((row["covers_target_window"], row["covers_0v73"]), (1, 1))
        self.assertAlmostEqual(row["cmrr_mid_db"], 60.0)
        self.assertEqual(set(row), set(pvt.FIELDNAMES["icmr"]))
        vals["lo_40db"] = 0.95  # misses 0.73 V and the low end of the target window
        row = pvt.icmr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0})
        self.assertEqual((row["covers_target_window"], row["covers_0v73"]), (0, 0))

    def test_corner_values_maps_report_by_corner_and_temp(self):
        rep = {"corners": [{"process": "ss", "temperature_c": -40, "supply_v": {"vdd": 1.62},
                            "status": "pass", "runtime_s": 2.0,
                            "measurements": [{"name": "a", "value": 1.5}]}]}
        got = pvt._corner_values(rep)
        self.assertEqual(got[("ss", -40.0)]["values"], {"a": 1.5})
        self.assertEqual(got[("ss", -40.0)]["vdd"], 1.62)

    def test_crosscheck_agreement_and_disagreement(self):
        ref = RECORDS / "20261001-074923-c317ff9-ac.csv"
        rows = list(csv.DictReader(ref.open()))
        r = rows[0]
        reference = {"available": True, "rows": rows, "identity": {"reference": ref.name}}
        cm = {"corner": r["corner"], "temp_c": float(r["temp_c"]), "vdd_v": float(r["vdd_v"]),
              "vcm_v": float(r["vcm_v"]), "adm_1hz_db": float(r["gain_dc_db"]), "gbw_hz": float(r["gbw_hz"])}
        ic = {"corner": r["corner"], "temp_c": float(r["temp_c"]), "vdd_v": float(r["vdd_v"]),
              "iq_mid_a": float(r["iq_a"])}
        self.assertTrue(pvt.crosscheck(reference, [cm], [ic])["ok"])
        self.assertFalse(pvt.crosscheck(reference, [dict(cm, adm_1hz_db=cm["adm_1hz_db"] + 1.0)], [ic])["ok"])


def ac_ref_row(corner="tt", temp=27.0, vdd=1.8, gain=66.0, gbw=2.0e7, iq=6.5e-5, pm=65.0, vcm=None):
    return {"corner": corner, "temp_c": str(temp), "vdd_v": str(vdd), "vcm_v": str(0.5 * vdd if vcm is None else vcm),
            "iq_a": str(iq), "gain_dc_db": str(gain), "gbw_hz": str(gbw), "phase_margin_deg": str(pm)}


def cc_rows(vdd=1.8, gain=66.0, gbw=2.0e7, iq=6.5e-5, corner="tt", temp=27.0):
    cm = {"corner": corner, "temp_c": temp, "vdd_v": vdd, "vcm_v": 0.5 * vdd, "adm_1hz_db": gain, "gbw_hz": gbw}
    ic = {"corner": corner, "temp_c": temp, "vdd_v": vdd, "iq_mid_a": iq}
    return cm, ic


def ref_of(rows):
    return {"available": True, "rows": rows, "identity": {"reference": "x"}}


class ReferenceBindingTests(unittest.TestCase):
    """Issue #143: historical AC is usable only with verified matching DUT identity."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.rdir = self.root / "records"
        self.rdir.mkdir()
        self.addCleanup(self._tmp.cleanup)

    def add(self, rid, dut_bytes=b"* dut A\n", legacy=False, rows=None, corrupt=False):
        (self.rdir / f"{rid}-ac.csv").write_text(
            "corner,temp_c,vdd_v,vcm_v,iq_a,gain_dc_db,gbw_hz,phase_margin_deg\n"
            + "".join(f"{r['corner']},{r['temp_c']},{r['vdd_v']},{r['vcm_v']},{r['iq_a']},"
                      f"{r['gain_dc_db']},{r['gbw_hz']},{r['phase_margin_deg']}\n"
                      for r in (rows or [ac_ref_row()])))
        rec = {"record_id": rid}
        if not legacy:
            snap = self.root / "snap" / rid
            snap.mkdir(parents=True)
            (snap / "opamp_core.spice").write_bytes(dut_bytes)
            declared = dut_identity.sha256_bytes(b"other" if corrupt else dut_bytes)
            rec["dut"] = {"snapshot_path": f"snap/{rid}/opamp_core.spice", "sha256": declared}
        (self.rdir / f"{rid}.json").write_text(json.dumps(rec))

    def select(self, sha=None, before="20261010-000000-zzz-000000"):
        sha = dut_identity.sha256_bytes(b"* dut A\n") if sha is None else sha
        return pvt.select_ac_reference(before, sha, self.root, self.rdir)

    def test_newer_different_dut_cannot_displace_compatible_evidence(self):
        self.add("20261001-000000-aaa-000001")
        self.add("20261005-000000-bbb-000002", dut_bytes=b"* dut B\n")
        got = self.select()
        self.assertTrue(got["available"])
        self.assertEqual(got["identity"]["record_id"], "20261001-000000-aaa-000001")
        self.assertEqual(got["identity"]["dut_sha256"], dut_identity.sha256_bytes(b"* dut A\n"))
        self.assertIn("different DUT", got["skipped_candidates"][0]["reason"])

    def test_legacy_unverified_ac_is_unavailable(self):
        self.add("20261001-000000-aaa-000001", legacy=True)
        got = self.select()
        self.assertFalse(got["available"])
        self.assertIn("no earlier AC record with verified DUT identity", got["unavailable_reasons"][0])
        self.assertIn("legacy", got["skipped_candidates"][0]["reason"])
        cc = pvt.crosscheck(got, [cc_rows()[0]], [cc_rows()[1]])
        self.assertIsNone(cc["ok"])  # neither agreement nor disagreement
        self.assertEqual((cc["cmrr_points_compared"], cc["cmrr_points_unmatched"]), (0, 1))
        self.assertTrue(cc["unavailable_reasons"])

    def test_corrupt_snapshot_is_unavailable_and_later_records_only(self):
        self.add("20261001-000000-aaa-000001", corrupt=True)
        self.add("20261011-000000-ccc-000003")  # not earlier than before_id
        got = self.select()
        self.assertFalse(got["available"])
        self.assertIn("failed verification", got["skipped_candidates"][0]["reason"])

    def test_new_format_ids_rank_after_historical(self):
        old, new = "20260916-032327-edc9f22", "20261009-120000-abc1234-a1b2c3"
        self.add(old)
        self.add(new)
        self.assertEqual(self.select(before="20261009-120001-abc1234-ffffff")["identity"]["record_id"], new)
        self.assertEqual(self.select(before="20261009-120000-abc1234-000000")["identity"]["record_id"], old)

    def test_no_candidates(self):
        self.assertIn("no earlier AC record exists", self.select()["unavailable_reasons"][0])

    def test_current_campaign_preferred_over_matching_history(self):
        self.add("20261001-000000-aaa-000001")
        meta = {"sha256": dut_identity.sha256_bytes(b"* dut A\n")}
        cur = [ac_ref_row(gain=70.0)]
        got = pvt.choose_ac_reference("20261010-000000-zzz-000000", meta, cur, self.root, self.rdir)
        self.assertEqual(got["identity"]["source"], "current_campaign")
        self.assertIs(got["rows"], cur)
        got = pvt.choose_ac_reference("20261010-000000-zzz-000000", meta, None, self.root, self.rdir)
        self.assertEqual(got["identity"]["source"], "historical")

    def test_two_supplies_at_one_corner_do_not_overwrite(self):
        ref = ref_of([ac_ref_row(vdd=1.62, gain=60.0, iq=6.0e-5), ac_ref_row(vdd=1.98, gain=70.0, iq=7.0e-5)])
        a, b = cc_rows(vdd=1.62, gain=60.0, iq=6.0e-5), cc_rows(vdd=1.98, gain=70.0, iq=7.0e-5)
        cc = pvt.crosscheck(ref, [a[0], b[0]], [a[1], b[1]])
        self.assertEqual((cc["cmrr_points_compared"], cc["icmr_points_compared"]), (2, 2))
        self.assertTrue(cc["ok"] and cc["all_points_matched"])
        # a last-write-wins index would pair 1.62 V with the 1.98 V reference and fail
        bad = pvt.crosscheck(ref, [cc_rows(vdd=1.62, gain=70.0)[0]], [])
        self.assertFalse(bad["ok"])

    def test_missing_reference_point_is_diagnosed_not_agreement(self):
        ref = ref_of([ac_ref_row(vdd=1.8)])
        ok_cm, ok_ic = cc_rows(vdd=1.8)
        miss_cm, miss_ic = cc_rows(vdd=1.98)
        cc = pvt.crosscheck(ref, [ok_cm, miss_cm], [ok_ic, miss_ic])
        self.assertEqual((cc["cmrr_points_compared"], cc["cmrr_points_unmatched"]), (1, 1))
        self.assertEqual((cc["icmr_points_compared"], cc["icmr_points_unmatched"]), (1, 1))
        self.assertFalse(cc["all_points_matched"])
        self.assertTrue(cc["ok"])  # the valid pair is kept, not discarded
        self.assertTrue(any("no reference point" in d and "1.98" in d for d in cc["diagnostics"]))
        only_missing = pvt.crosscheck(ref, [miss_cm], [miss_ic])
        self.assertIsNone(only_missing["ok"])

    def test_duplicate_reference_points_are_not_resolved(self):
        ref = ref_of([ac_ref_row(gain=66.0), ac_ref_row(gain=50.0)])
        cm, ic = cc_rows()
        cc = pvt.crosscheck(ref, [cm], [ic])
        self.assertEqual(cc["cmrr_points_compared"], 0)
        self.assertIsNone(cc["ok"])
        self.assertTrue(any("duplicate" in d for d in cc["diagnostics"]))

    def test_common_mode_mismatch_is_unmatched(self):
        ref = ref_of([ac_ref_row(vcm=0.5)])
        cm, ic = cc_rows()
        cc = pvt.crosscheck(ref, [cm], [ic])
        self.assertEqual(cc["cmrr_points_compared"], 0)
        self.assertTrue(any("common-mode mismatch" in d for d in cc["diagnostics"]))

    def test_pm_table_does_not_guess_between_supplies(self):
        ac = [{"corner": "tt", "temp_c": "27", "vdd_v": v, "phase_margin_deg": "60"} for v in ("1.62", "1.98")]
        step = [{"corner": "tt", "temp_c": 27.0, "overshoot_pct": 9.0, "settle_1pct_ns": 1.0}]
        tab = pvt.pm_overshoot_table(ac, step)
        self.assertIsNone(tab[0]["agrees"])
        self.assertEqual(tab[0]["reference_status"], "ambiguous_supply")
        dup = pvt.pm_overshoot_table(ac + [ac[0]], [dict(step[0], vdd_v=1.62)])
        self.assertEqual(dup[0]["reference_status"], "duplicate_reference")
        self.assertEqual(pvt.pm_overshoot_summary(dup)["points_without_ac_reference"], ["tt/27C/1.62V (duplicate_reference)"])


class PointIdentityKeyTests(unittest.TestCase):
    """Issue #369: every (corner, temp_c, vdd_v) join in this bench keys through
    sim/lib/point_identity (via `_ref_key`/`point_key`), so a padded corner or a
    7th-decimal supply joins its point, and a nonfinite field raises instead of
    silently keying a point that never equals itself."""

    def test_ref_key_normalises_and_keeps_legacy_optional_supply(self):
        self.assertEqual(pvt._ref_key({"corner": " tt ", "temp_c": "27.0", "vdd_v": "1.8000001"}),
                         ("tt", 27.0, 1.8))
        self.assertEqual(pvt._ref_key({"corner": "ss", "temp_c": "-40", "vdd_v": ""}), ("ss", -40.0, None))
        self.assertEqual(pvt._ref_key({"corner": "ss", "temp_c": "-40"}), ("ss", -40.0, None))

    def test_ref_key_rejects_unusable_identity(self):
        for bad in ({"corner": "  ", "temp_c": "27", "vdd_v": "1.8"},
                    {"corner": "tt", "temp_c": "nan", "vdd_v": "1.8"},
                    {"corner": "tt", "temp_c": "27", "vdd_v": "inf"}):
            with self.subTest(bad=bad):
                with self.assertRaises((KeyError, TypeError, ValueError)):
                    pvt._ref_key(bad)

    def test_pm_overshoot_table_joins_padded_corner_and_seventh_decimal_supply(self):
        ac = [{"corner": " tt ", "temp_c": "27.0", "vdd_v": "1.8000001", "phase_margin_deg": "65"}]
        step = [{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.8, "overshoot_pct": pvt.pm_to_overshoot_pct(65.0),
                 "settle_1pct_ns": 10.0}]
        tab = pvt.pm_overshoot_table(ac, step)
        self.assertEqual(tab[0]["reference_status"], "matched")
        self.assertEqual(tab[0]["vdd_v"], 1.8)
        self.assertTrue(tab[0]["agrees"])

    def test_pm_overshoot_table_rejects_nonfinite_rows(self):
        ac = [{"corner": "tt", "temp_c": "nan", "vdd_v": "1.8", "phase_margin_deg": "65"}]
        step = [{"corner": "tt", "temp_c": "nan", "vdd_v": "1.8", "overshoot_pct": "5", "settle_1pct_ns": "10"}]
        with self.assertRaises(ValueError):
            pvt.pm_overshoot_table(ac, step)  # was: silent missing_reference (nan != nan)

    def test_swing_fixcm_comparison_rejects_nonfinite_rows(self):
        f = {"corner": "tt", "temp_c": "nan", "vdd_v": "1.8", "vcm_v": "0.9", "out_width_v": "1.0"}
        sw = {"corner": "tt", "temp_c": "27", "vdd_v": "1.8", "vpp_v": "1.0"}
        with self.assertRaises(ValueError):
            pvt.swing_fixcm_comparison([f], [sw], [])  # was: unmatched diagnostic on a nan key

    def test_plan_icmr_steps_rejects_nonfinite_rows(self):
        rows = [{"corner": "tt", "temp_c": "nan", "vdd_v": "1.8", "icmr_low_v": "0.4", "icmr_high_v": "1.3"}]
        with self.assertRaises(ValueError):
            pvt.plan_icmr_steps(rows)  # was: silently keyed {("tt", nan, 1.8): ...}

    def test_std_row_join_survives_the_key_owner(self):
        """run_tran_sr_icmr's std-row index and the ICMR_SR_STEPS plan are keyed
        by the same owner, so a padded/over-precise std row still joins."""
        plan = pvt.plan_icmr_steps([{"corner": "tt", "temp_c": "27", "vdd_v": "1.8",
                                     "icmr_low_v": "0.3", "icmr_high_v": "1.5"}])
        std_row = {"corner": " tt ", "temp_c": "27.0000001", "vdd_v": "1.8000001",
                   "sr_rise_v_per_us": "2.0", "sr_fall_v_per_us": "1.9"}
        self.assertIn(pvt.point_key(std_row), plan)


def synthetic_step(vdd=1.8, zeta=0.5, wn=2 * math.pi * 20e6, v_ofs=0.0, t_stop=pvt.STEP_T_STOP_S, dt=0.25e-9,
                   gain=1.0):
    """v(out) of a closed-loop second-order system for the +-20 mV step at
    T_DELAY (instant edge), on a uniform time axis. zeta >= 1 -> overdamped
    (zeta == 1 handled as the critically damped form)."""
    lo = 0.5 * vdd - pvt.STEP_HALF_V + v_ofs
    t, v = [], []
    n = round(t_stop / dt)
    for i in range(n + 1):
        ti = i * dt
        x = ti - pvt.STEP_T_DELAY_S
        if x <= 0:
            y = 0.0
        elif zeta < 1:
            wd = wn * math.sqrt(1 - zeta ** 2)
            y = 1 - math.exp(-zeta * wn * x) * (math.cos(wd * x) + zeta / math.sqrt(1 - zeta ** 2) * math.sin(wd * x))
        else:
            y = 1 - math.exp(-wn * x) * (1 + wn * x)
        t.append(ti)
        v.append(lo + gain * pvt.STEP_V * y)
    return t, v


class StepMetricsTests(unittest.TestCase):
    def test_template_renders_with_no_unrendered_placeholders(self):
        req, body, tag = klt_request("tran_step")
        live = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("*")) + "\n"
        self.assertNotRegex(live, r"\{[A-Za-z_]")
        self.assertEqual(tag, "tran-step")
        self.assertEqual(req["analysis"]["kind"], "tran")
        self.assertEqual(req["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])
        self.assertIn("Rshort inn out", body)
        self.assertEqual({m["name"] for m in req["measurements"]},
                         {"v_init", "v_ofs", "v_final", "v_peak", "t_lo_cross", "t_hi_cross"})

    def test_underdamped_overshoot_matches_analytic(self):
        for zeta in (0.3, 0.5, 0.7):
            with self.subTest(zeta=zeta):
                t, v = synthetic_step(zeta=zeta)
                m = pvt.analyze_waveform(t, v, 1.8)
                want = 100 * math.exp(-math.pi * zeta / math.sqrt(1 - zeta ** 2))
                self.assertAlmostEqual(m["overshoot_pct"], want, delta=0.3)
                self.assertGreater(m["settle_1pct_s"], 0)
                self.assertLess(m["settle_1pct_s"], pvt.STEP_T_STOP_S)

    def test_settling_time_is_the_last_exit_from_the_band(self):
        t, v = synthetic_step(zeta=0.5)
        m = pvt.analyze_waveform(t, v, 1.8)
        centre = 0.5 * 1.8 + pvt.STEP_HALF_V
        last_out = max(ti for ti, x in zip(t, v) if abs(x - centre) > pvt.STEP_TOL_V)
        self.assertAlmostEqual(m["settle_1pct_s"], last_out - pvt.STEP_EDGE_MID_S, delta=1e-9)

    def test_static_offset_is_not_counted_as_overshoot_or_settling_error(self):
        a = pvt.analyze_waveform(*synthetic_step(zeta=0.5), 1.8)
        b = pvt.analyze_waveform(*synthetic_step(zeta=0.5, v_ofs=-0.3e-3), 1.8)
        self.assertAlmostEqual(a["overshoot_pct"], b["overshoot_pct"], delta=0.15)
        self.assertAlmostEqual(a["settle_1pct_s"], b["settle_1pct_s"], delta=2e-9)

    def test_overdamped_has_zero_overshoot_as_a_real_measurement(self):
        m = pvt.analyze_waveform(*synthetic_step(zeta=1.0), 1.8)
        self.assertEqual(m["overshoot_pct"], 0.0)
        self.assertGreater(m["settle_1pct_s"], 0)

    def test_non_settling_runs_fail_rather_than_report_zero(self):
        # undamped ringing never enters the band; a very slow pole is still outside it at the window end
        for kw in ({"zeta": 0.001}, {"zeta": 1.0, "wn": 2 * math.pi * 0.2e6}):
            with self.subTest(**kw):
                with self.assertRaises(sh.HarnessError):
                    pvt.analyze_waveform(*synthetic_step(**kw), 1.8)
        with self.assertRaisesRegex(sh.HarnessError, "non-settling"):  # slow pole: window ends outside the band
            pvt.analyze_waveform(*synthetic_step(zeta=1.0, wn=2 * math.pi * 0.2e6), 1.8)

    def test_failed_measurements_are_errors_not_zeros(self):
        good = {"v_init": 0.88, "v_ofs": 0.0, "v_final": 0.92, "v_peak": 0.9216, "t_lo_cross": 2.1e-7, "t_hi_cross": 2.3e-7}
        self.assertGreater(pvt.step_metrics(good, 1.8)["overshoot_pct"], 0)
        for key in ("v_init", "v_ofs", "v_final", "v_peak", "t_lo_cross"):
            with self.subTest(missing=key):
                with self.assertRaisesRegex(sh.HarnessError, "missing"):
                    pvt.step_metrics({k: v for k, v in good.items() if k != key}, 1.8)
        with self.assertRaisesRegex(sh.HarnessError, "non-finite"):
            pvt.step_metrics(dict(good, v_peak=float("nan")), 1.8)
        with self.assertRaisesRegex(sh.HarnessError, "step not seen"):
            pvt.step_metrics(dict(good, v_final=0.88), 1.8)
        with self.assertRaisesRegex(sh.HarnessError, "inconsistent"):
            pvt.step_metrics({k: v for k, v in good.items() if k != "t_hi_cross"} | {"v_peak": 0.95}, 1.8)
        with self.assertRaisesRegex(sh.HarnessError, "tran_step"):
            pvt.tran_step_row("tt", 27.0, {"values": {}, "status": "error", "runtime_s": 1.0})

    def test_row_matches_fieldnames(self):
        good = {"v_init": 0.88, "v_ofs": 0.0, "v_final": 0.92, "v_peak": 0.9216, "t_lo_cross": 2.1e-7, "t_hi_cross": 2.3e-7}
        row = pvt.tran_step_row("tt", 27.0, {"values": good, "status": "pass", "runtime_s": 2.0})
        self.assertEqual(set(row), set(pvt.FIELDNAMES["tran_step"]))
        self.assertAlmostEqual(row["overshoot_pct"], 4.0, places=6)

    def test_pm_to_overshoot_known_points(self):
        self.assertAlmostEqual(pvt.pm_to_overshoot_pct(65.24), 100 * math.exp(-math.pi * 0.7 / math.sqrt(1 - 0.49)), delta=0.15)
        self.assertAlmostEqual(pvt.pm_to_overshoot_pct(60.0), 8.8, delta=0.3)
        self.assertEqual(pvt.pm_to_overshoot_pct(80.0), 0.0)
        self.assertGreater(pvt.pm_to_overshoot_pct(40.0), pvt.pm_to_overshoot_pct(60.0))

    def test_pm_overshoot_table_flags_disagreement_and_missing_reference(self):
        pm = 60.0
        want = pvt.pm_to_overshoot_pct(pm)
        ac = [{"corner": "tt", "temp_c": "27.0", "phase_margin_deg": str(pm)},
              {"corner": "ss", "temp_c": "27.0", "phase_margin_deg": str(pm)}]
        step = [{"corner": "tt", "temp_c": 27.0, "overshoot_pct": want + 1.0, "settle_1pct_ns": 30.0},
                {"corner": "ss", "temp_c": 27.0, "overshoot_pct": want + 12.0, "settle_1pct_ns": 30.0},
                {"corner": "ff", "temp_c": 27.0, "overshoot_pct": 1.0, "settle_1pct_ns": 30.0}]
        tab = pvt.pm_overshoot_table(ac, step)
        self.assertEqual([r["agrees"] for r in tab], [True, False, None])
        summ = pvt.pm_overshoot_summary(tab)
        self.assertEqual(summ["points_disagreeing"], ["ss/27C"])
        self.assertEqual(summ["points_with_ac_reference"], 2)


class CartesianSupplyTests(unittest.TestCase):
    """Issue #110: opt-in independent-supply mode; paired stays the default."""

    CORNERS = list(pvt.DEFAULT_CORNERS)
    TEMPS = [-40.0, 27.0, 125.0]

    def test_paired_is_default_and_reproduces_historical_tuples(self):
        self.assertEqual(pvt.DEFAULT_SUPPLY_MODE, "paired")
        pts = pvt.supply_points(self.CORNERS, self.TEMPS)
        self.assertEqual(len(pts), 15)
        self.assertEqual({(c, t) for c, t, _ in pts}, {(c, t) for c in self.CORNERS for t in self.TEMPS})
        for c, _t, v in pts:
            self.assertEqual(v, pvt.VDD_BY_CORNER[c])
        self.assertEqual(pvt.parse_args([]).supply_mode, "paired")

    def test_paired_request_exclusions_unchanged(self):
        vdds, ex = pvt.vdd_pairing(self.CORNERS)
        self.assertEqual(vdds, [1.62, 1.8, 1.98])
        self.assertEqual(len(ex), 10)
        self.assertEqual(ex, pvt.vdd_pairing(self.CORNERS, "paired")[1])
        req, _b, tag = klt_request("cmrr", "mid")
        self.assertEqual(tag, "cmrr-mid")
        self.assertEqual(len(req["exclude"]), 10)

    def test_cartesian_emits_45_unique_tuples_per_analysis(self):
        pts = pvt.supply_points(self.CORNERS, self.TEMPS, "cartesian")
        self.assertEqual(len(pts), 45)
        self.assertEqual(len(set(pts)), 45)
        self.assertEqual({v for _c, _t, v in pts}, {1.62, 1.8, 1.98})
        # every process sees both supply extremes at every temperature
        for c in self.CORNERS:
            for t in self.TEMPS:
                self.assertEqual({v for cc, tt, v in pts if (cc, tt) == (c, t)}, {1.62, 1.8, 1.98})

    def test_cartesian_subsets(self):
        pts = pvt.supply_points(["ss", "ff"], [27.0], "cartesian", [1.98, 1.62])
        self.assertEqual(pts, [("ss", 27.0, 1.62), ("ss", 27.0, 1.98), ("ff", 27.0, 1.62), ("ff", 27.0, 1.98)])
        with self.assertRaises(ValueError):
            pvt.supply_values(self.CORNERS, "cartesian", [])
        with self.assertRaises(ValueError):
            pvt.supply_values(self.CORNERS, "bogus")

    def test_cartesian_request_has_all_supplies_and_no_exclusions(self):
        with tempfile.TemporaryDirectory() as d:
            path, tag = pvt.build_klt_request("cmrr", "mid", None, FakeKltPdk(), self.CORNERS, self.TEMPS,
                                              Path(d), "batch", "cartesian", None)
            req = json.loads(path.read_text())
        self.assertEqual(tag, "cmrr-mid")
        self.assertEqual(req["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])
        self.assertNotIn("exclude", req)

    def test_supply_values_normalize_before_deduplication(self):
        supplies = ["1.9800004", 1.62, 1.98]
        self.assertEqual(pvt.supply_values(["tt"], "cartesian", supplies), [1.62, 1.98])
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "nonfinite"):
                pvt.supply_values(["tt"], "cartesian", [bad])
        self.assertEqual(pvt.supply_values(["tt"], "paired", supplies), [1.8])

    def test_cartesian_icmr_requests_are_per_process_and_supply(self):
        with tempfile.TemporaryDirectory() as d:
            tags = set()
            for v in (1.62, 1.8, 1.98):
                path, tag = pvt.build_klt_request("icmr", None, v, FakeKltPdk(), ["tt"], self.TEMPS,
                                                  Path(d), "batch", "cartesian", None)
                tags.add(tag)
                req = json.loads(path.read_text())
                self.assertEqual(req["corners"]["supply_v"]["vdd"], [v])
                meas = {m["name"]: m["spice"] for m in req["measurements"]}
                self.assertIn(f"at={0.5 * v:g}", meas["vid_mid_v"])
        self.assertEqual(tags, {"icmr-tt-1.62V", "icmr-tt-1.8V", "icmr-tt-1.98V"})

    def test_corner_values_do_not_collide_across_supplies(self):
        rep = {"corners": [
            {"process": "tt", "temperature_c": 27, "supply_v": {"vdd": v}, "status": "pass",
             "runtime_s": 1.0, "measurements": [{"name": "a", "value": v}]} for v in (1.62, 1.8, 1.98)]}
        got = pvt._corner_values(rep, by_supply=True)
        self.assertEqual(len(got), 3)
        self.assertEqual([got[("tt", 27.0, v)]["values"]["a"] for v in (1.62, 1.8, 1.98)], [1.62, 1.8, 1.98])
        with self.assertRaisesRegex(pvt.HarnessError, "duplicate klt report unit"):
            pvt._corner_values(rep)  # supply-blind keying collides: rejected, never overwritten

    def test_corner_values_reject_duplicate_normalized_points_in_both_orders(self):
        def unit(corner, temp, status):
            return {"process": corner, "temperature_c": temp, "supply_v": {"vdd": 1.8},
                    "status": status, "measurements": []}
        fail, ok = unit("tt", 27, "fail"), unit(" tt ", 27.0000004, "pass")  # same point at 6 decimals
        for units in ([fail, ok], [ok, fail]):
            for by_supply in (False, True):
                with self.subTest(order=[u["status"] for u in units], by_supply=by_supply):
                    with self.assertRaisesRegex(pvt.HarnessError, "duplicate klt report unit 2"):
                        pvt._corner_values({"corners": units}, by_supply=by_supply)

    def test_klt_vs_python_agreement_normalizes_keys_and_rejects_zero_matches(self):
        def report(corner, temp):
            return {"corner_count": 1, "measurements": [], "corners": [
                {"process": corner, "temperature_c": temp, "measurements": [
                    {"name": "sr_fall_v_per_us", "value": 11.0}]}]}
        rows = {"tran_sr": [{"corner": "tt", "temp_c": 27.0, "sr_fall_v_per_us": 11.0}]}
        # whitespace/precision drift in the report still matches the normalized row
        drift = pvt.spec_row_grading([("t", report(" tt ", "27.0000004"))], rows)
        chk = drift["klt_vs_python"][0]
        self.assertEqual(chk["points"], 1)
        self.assertTrue(chk["agrees"])
        # a report whose points match no row proves nothing: must not agree
        none = pvt.spec_row_grading([("t", report("ss", -40.0))], rows)
        chk = none["klt_vs_python"][0]
        self.assertEqual(chk["points"], 0)
        self.assertFalse(chk["agrees"])
        self.assertFalse(none["klt_vs_python_agrees"])

    def test_rows_use_actual_point_voltage(self):
        vals = {"gbw_hz": 1e7}
        for label, _f in pvt.CMRR_SPOTS:
            vals[f"adm_{label}_db"], vals[f"acm_{label}_db"] = 70.0, -3.0
        row = pvt.cmrr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0}, "mid", 1.98)
        self.assertEqual(row["vdd_v"], 1.98)
        self.assertAlmostEqual(row["vcm_v"], 0.99)
        row = pvt.cmrr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0}, "mid")
        self.assertEqual(row["vdd_v"], 1.8)  # default still the paired voltage

    def test_report_unit_keys_preserve_omitted_supply(self):
        report = {"corners": [{"process": " tt ", "temperature_c": "27.0000004"}]}
        self.assertEqual(list(pvt._corner_values(report)), [("tt", 27.0)])
        self.assertEqual(list(pvt._corner_values(report, by_supply=True)), [("tt", 27.0, None)])

    # -- klt_vs_python join across supplies (issue #425) ------------------------
    @staticmethod
    def _unit(process, temp, vdd, **values):
        unit = {"process": process, "temperature_c": temp, "status": "pass",
                "measurements": [{"name": k, "value": v} for k, v in values.items()]}
        if vdd is not None:
            unit["supply_v"] = {"vdd": vdd}
        return unit

    @staticmethod
    def _envelope(tag, *units):
        return (tag, {"status": "pass", "corner_count": len(units), "measurements": [], "corners": list(units)})

    @staticmethod
    def _slew_rows(python_by_vdd):
        """Python tran_sr rows, vdd -> sr_fall_v_per_us, all at tt/27C."""
        return {"tran_sr": [{"corner": "tt", "temp_c": 27.0, "vdd_v": v, "sr_fall_v_per_us": val}
                            for v, val in python_by_vdd.items()]}

    def _slew_check(self, klt_by_vdd, python_by_vdd, **grading):
        """Grade one tran-sr envelope of sr_fall_v_per_us cards (vdd -> klt value, tt/27C)
        against Python rows (vdd -> row value); returns the single check."""
        report = self._envelope("tran-sr", *(self._unit("tt", 27.0, v, sr_fall_v_per_us=val)
                                             for v, val in klt_by_vdd.items()))
        [chk] = pvt.spec_row_grading([report], self._slew_rows(python_by_vdd), **grading)["klt_vs_python"]
        return chk

    CARTESIAN = {"supply_mode": "cartesian", "supplies": [1.62, 1.98]}

    def test_klt_vs_python_cartesian_join_grades_each_supply_against_its_own_row(self):
        """Issue #425: two supplies at one (corner, temp) whose cards match their rows exactly
        used to report a 67 % delta -- the last tt/27C card overwrote the first and was
        compared against every supply's row. Both orders must grade both points."""
        match = {1.62: 10.0, 1.98: 30.0}
        for klt in (match, dict(reversed(list(match.items())))):
            with self.subTest(report_order=list(klt)):
                chk = self._slew_check(klt, match, **self.CARTESIAN)
                self.assertEqual((chk["points"], chk["max_rel_delta"], chk["at"]), (2, 0.0, None))
                self.assertIs(chk["agrees"], True)
        self.assertIs(pvt.spec_row_grading(
            [self._envelope("tran-sr", *(self._unit("tt", 27.0, v, sr_fall_v_per_us=val) for v, val in match.items()))],
            self._slew_rows(match), **self.CARTESIAN)["klt_vs_python_agrees"], True)
        # one perturbed Python row: the discrepancy is 2/12 and names ITS supply
        chk = self._slew_check(match, {1.62: 12.0, 1.98: 30.0}, **self.CARTESIAN)
        self.assertEqual(chk["points"], 2)
        self.assertAlmostEqual(chk["max_rel_delta"], 1 / 6)
        self.assertEqual(chk["at"], "tt/27C/1.62V")
        self.assertIs(chk["agrees"], False)
        out = pvt.spec_row_grading(
            [self._envelope("tran-sr", *(self._unit("tt", 27.0, v, sr_fall_v_per_us=val) for v, val in match.items()))],
            self._slew_rows({1.62: 12.0, 1.98: 30.0}), **self.CARTESIAN)
        self.assertIs(out["klt_vs_python_agrees"], False)

    def test_klt_vs_python_cartesian_join_normalizes_supply_on_both_sides(self):
        """Whitespace / 6-decimal drift in the report and the row key the same point;
        a supply is never inferred (1.98 V card vs 1.62 V row is no match)."""
        report = self._envelope("tran-sr", self._unit(" tt ", "27.0000004", 1.62000004, sr_fall_v_per_us=10.0),
                                self._unit("tt", 27.0, "1.98", sr_fall_v_per_us=30.0))
        results = self._slew_rows({1.62: 10.0, 1.98000049: 30.0})
        results["tran_sr"][0].update(corner=" tt ", temp_c="27.0000001")
        [chk] = pvt.spec_row_grading([report], results, **self.CARTESIAN)["klt_vs_python"]
        self.assertEqual((chk["points"], chk["max_rel_delta"], chk["at"]), (2, 0.0, None))
        self.assertIs(chk["agrees"], True)
        # a report unit that omits its VDD (None sentinel) cannot match a concrete row supply
        [chk] = pvt.spec_row_grading(
            [self._envelope("tran-sr", self._unit("tt", 27.0, None, sr_fall_v_per_us=10.0))],
            self._slew_rows({1.62: 10.0}), **self.CARTESIAN)["klt_vs_python"]
        self.assertEqual((chk["points"], chk["max_rel_delta"], chk["at"]), (0, 0.0, None))
        self.assertIs(chk["agrees"], False)

    def test_klt_vs_python_rejects_two_values_at_one_normalized_point(self):
        """Two cards for one checked measurement at one normalized point may conflict; report
        order is no basis for picking one (the _corner_values rule), across envelopes too."""
        a, b = (self._unit(" tt ", "27.0000004", 1.62000004, sr_fall_v_per_us=10.0),
                self._unit("tt", 27.0, 1.62, sr_fall_v_per_us=12.0))
        rows = self._slew_rows({1.62: 10.0})
        for units in ((a, b), (b, a)):
            for envelopes in ([self._envelope("tran-sr", *units)],
                              [self._envelope("tran-sr", units[0]), self._envelope("tran-sr-2", units[1])]):
                with self.subTest(order=[u["measurements"][0]["value"] for u in units], envelopes=len(envelopes)):
                    with self.assertRaisesRegex(pvt.HarnessError,
                                                r"klt_vs_python\[sr_fall_v_per_us\]: duplicate.*\('tt', 27\.0, 1\.62\)"):
                        pvt.spec_row_grading(envelopes, rows, **self.CARTESIAN)
        # supply-blind (paired) keying collides on the corner/temp alone
        with self.assertRaisesRegex(pvt.HarnessError, r"duplicate.*\('tt', 27\.0\)"):
            pvt.spec_row_grading([self._envelope("tran-sr", self._unit("tt", 27.0, 1.8, sr_fall_v_per_us=10.0),
                                                  self._unit("tt", 27.0, 1.8, sr_fall_v_per_us=12.0))], rows)

    def test_klt_vs_python_distinct_measurements_at_one_point_may_span_envelopes(self):
        """phase_margin_deg (ac) and pq_w (ac-iq companion) sit at the same point in
        different envelopes, and both slew cards share one unit: none of that is a duplicate."""
        for grading in ({}, self.CARTESIAN):
            with self.subTest(grading=grading):
                out = pvt.spec_row_grading(
                    [self._envelope("ac", self._unit("tt", 27.0, 1.62, phase_margin_deg=60.0)),
                     self._envelope("ac-iq", self._unit("tt", 27.0, 1.62, pq_w=2e-4)),
                     self._envelope("tran-sr", self._unit("tt", 27.0, 1.62, sr_rise_v_per_us=8.0, sr_fall_v_per_us=6.48))],
                    {"ac": [{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.62, "phase_margin_deg": 60.0, "pq_w": 2e-4}],
                     "tran_sr": [{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.62,
                                  "sr_rise_v_per_us": 8.0, "sr_fall_v_per_us": 6.48}]}, **grading)
                self.assertEqual({c["measurement"]: (c["points"], c["agrees"]) for c in out["klt_vs_python"]},
                                 {"phase_margin_deg": (1, True), "pq_w": (1, True),
                                  "sr_rise_v_per_us": (1, True), "sr_fall_v_per_us": (1, True)})
                self.assertIs(out["klt_vs_python_agrees"], True)

    def test_klt_vs_python_cmrr_joins_on_the_common_mode_bias(self):
        """Issue #361: the mid and window CMRR requests measure the same (process,
        temperature, supply) points, so each param card joins its Python column
        (adm - acm) on the bias too; a bias-blind join would be a duplicate."""
        klt = {"mid": {1.62: 55.1104, 1.98: 58.0}, "window": {1.62: 70.5, 1.98: 72.25}}
        py = {"mid": {1.62: 55.1104, 1.98: 58.0}, "window": {1.62: 70.5, 1.98: 72.2499}}

        def envelopes(by_bias):
            return [self._envelope(f"cmrr-{bias}", *(self._unit("tt", 27.0, v, cmrr_1hz_db=val)
                                                     for v, val in points.items()))
                    for bias, points in by_bias.items()]

        def rows(by_bias):
            return {"cmrr": [{"corner": "tt", "temp_c": 27.0, "vdd_v": v, "cm_point": bias, "cmrr_1hz_db": val}
                             for bias, points in by_bias.items() for v, val in points.items()]}

        out = pvt.spec_row_grading(envelopes(klt), rows(py), **self.CARTESIAN)
        [chk] = out["klt_vs_python"]
        self.assertEqual(chk["measurement"], "cmrr_1hz_db")
        self.assertEqual((chk["points"], chk["at"]), (4, "tt/27C/1.98V/window"))
        self.assertAlmostEqual(chk["max_rel_delta"], 1e-4 / 72.25)  # print precision only
        self.assertIs(chk["agrees"], True)
        self.assertIs(out["klt_vs_python_agrees"], True)
        # a real disagreement at one bias fails the campaign's check and names that bias
        off = {**py, "mid": {v: val - 1.0 for v, val in py["mid"].items()}}
        out = pvt.spec_row_grading(envelopes(klt), rows(off), **self.CARTESIAN)
        [chk] = out["klt_vs_python"]
        self.assertEqual((chk["points"], chk["at"]), (4, "tt/27C/1.62V/mid"))
        self.assertAlmostEqual(chk["max_rel_delta"], 1.0 / 55.1104)
        self.assertIs(chk["agrees"], False)
        self.assertIs(out["klt_vs_python_agrees"], False)
        # two cards for one bias at one point still may not conflict
        unit = self._unit("tt", 27.0, 1.62, cmrr_1hz_db=55.1104)
        with self.assertRaisesRegex(pvt.HarnessError, r"klt_vs_python\[cmrr_1hz_db\]: duplicate.*'mid'\)"):
            pvt.spec_row_grading([self._envelope("cmrr-mid", unit), self._envelope("cmrr-mid", unit)],
                                 rows(py), **self.CARTESIAN)

    def test_klt_vs_python_skips_null_cards_and_keeps_zero_match_disagreeing(self):
        """A null card carries no value: it is skipped, is no duplicate of a real card at
        the same point, and a check left with no match must not agree."""
        chk = self._slew_check({1.62: None, 1.98: 30.0}, {1.62: 99.0, 1.98: 30.0}, **self.CARTESIAN)
        self.assertEqual((chk["points"], chk["max_rel_delta"], chk["at"]), (1, 0.0, None))
        self.assertIs(chk["agrees"], True)
        report = self._envelope("tran-sr", self._unit("tt", 27.0, 1.62, sr_fall_v_per_us=None),
                                self._unit("tt", 27.0, 1.62, sr_fall_v_per_us=10.0))
        [chk] = pvt.spec_row_grading([report], self._slew_rows({1.62: 10.0}), **self.CARTESIAN)["klt_vs_python"]
        self.assertEqual((chk["points"], chk["max_rel_delta"]), (1, 0.0))
        # a Python column that is None is skipped the same way
        chk = self._slew_check({1.62: 10.0, 1.98: 30.0}, {1.62: None, 1.98: 30.0}, **self.CARTESIAN)
        self.assertEqual((chk["points"], chk["agrees"]), (1, True))
        out = pvt.spec_row_grading(
            [self._envelope("tran-sr", self._unit("tt", 27.0, 1.62, sr_fall_v_per_us=None))],
            self._slew_rows({1.62: 10.0}), **self.CARTESIAN)
        self.assertEqual(out["klt_vs_python"], [])
        self.assertIsNone(out["klt_vs_python_agrees"])

    def test_klt_vs_python_label_carries_the_supply_only_on_a_multi_supply_axis(self):
        """Paired (one VDD per corner) and single-supply cartesian campaigns keep their
        committed `corner/tempC` worst-point label; only a multi-supply axis needs the
        voltage, with or without an explicit --supplies."""
        cases = [({"supply_mode": "paired"}, "tt/27C"),
                 ({"supply_mode": "paired", "supplies": [1.62, 1.8, 1.98]}, "tt/27C"),
                 ({"supply_mode": "cartesian", "supplies": [1.8]}, "tt/27C"),
                 ({"supply_mode": "cartesian", "supplies": [1.62, 1.98]}, "tt/27C/1.8V"),
                 ({"supply_mode": "cartesian"}, "tt/27C/1.8V")]  # default axis 1.62/1.8/1.98
        for grading, at in cases:
            with self.subTest(grading=grading):
                chk = self._slew_check({1.8: 10.0}, {1.8: 12.0}, **grading)
                self.assertEqual((chk["points"], chk["at"]), (1, at))
                self.assertAlmostEqual(chk["max_rel_delta"], 1 / 6)
                self.assertIs(chk["agrees"], False)

    def test_committed_paired_grading_block_replays_unchanged(self):
        """The committed paired record's klt_vs_python block -- nonzero print-precision
        deltas labelled `corner/tempC` -- is reproduced exactly by the supply-aware
        grader, with its recorded supply mode and with the paired default."""
        rec_id = "20261113-150556-60489db-8101bf"
        rec = json.loads((RECORDS / f"{rec_id}.json").read_text())
        self.assertEqual(rec["matrix"]["supply_mode"], "paired")
        prefix = f"{rec_id}-"
        reports = [(p.name[len(prefix):-len(".klt.json")], json.loads(p.read_text()))
                   for p in sorted((REPO / "manifests" / "envelopes").glob(f"{prefix}*.klt.json"))]
        self.assertEqual(len(reports), 9)
        results = {}
        for analysis in ("ac", "tran_sr"):
            with (RECORDS / f"{rec_id}-{analysis.replace('_', '-')}.csv").open() as f:
                results[analysis] = [{k: (v if k == "corner" or v == "" else float(v)) for k, v in r.items()}
                                     for r in csv.DictReader(f)]
        committed = rec["spec_row_grading"]
        self.assertTrue(any(c["max_rel_delta"] for c in committed["klt_vs_python"]))  # labels are exercised
        for grading in ({}, {"supply_mode": "paired", "supplies": rec["matrix"]["supplies_v"]}):
            with self.subTest(grading=grading):
                out = pvt.spec_row_grading(reports, results, **grading)
                self.assertEqual(out["klt_vs_python"], committed["klt_vs_python"])
                self.assertEqual(out["klt_vs_python_agrees"], committed["klt_vs_python_agrees"])
        self.assertTrue(all(c["at"].count("/") == 1 for c in committed["klt_vs_python"]))

    def test_committed_cmrr_envelopes_replay_and_match_the_csv_differences(self):
        """Issue #361: the committed CMRR campaign's two envelopes grade exactly
        DR-008's two spots at the 45 Cartesian tuples each, every unit is at or
        above the floor, each `param=` card equals the CSV's Adm - Acm at its
        point, and recomputing the record's grading block reproduces it. DR-008's
        ratification PR dropped the declared gap and cited both envelopes on
        item 5, each pinned to the envelope's own provenance input hash."""
        rec_id = "20261223-182940-d9e5d466-9f43a0"
        rec = json.loads((RECORDS / f"{rec_id}.json").read_text())
        self.assertEqual((rec["errors"], rec["matrix"]["supply_mode"], rec["matrix"]["supplies_v"]),
                         ([], "cartesian", [1.62, 1.8, 1.98]))
        prefix = f"{rec_id}-"
        reports = [(p.name[len(prefix):-len(".klt.json")], json.loads(p.read_text()))
                   for p in sorted((REPO / "manifests" / "envelopes").glob(f"{prefix}*.klt.json"))]
        self.assertEqual([tag for tag, _ in reports], ["cmrr-mid", "cmrr-window"])
        with (RECORDS / f"{rec_id}-cmrr.csv").open() as f:
            rows = [{k: (v if k in ("corner", "cm_point") or v == "" else float(v)) for k, v in r.items()}
                    for r in csv.DictReader(f)]
        self.assertEqual(len(rows), 90)
        grid = set(pvt.supply_points(list(pvt.DEFAULT_CORNERS), list(pvt.DEFAULT_TEMPS_C), "cartesian"))
        for bias in ("mid", "window"):
            self.assertEqual({(r["corner"], r["temp_c"], r["vdd_v"]) for r in rows if r["cm_point"] == bias}, grid)
        for _tag, report in reports:
            graded = [m for m in report["measurements"] if m.get("spec_row")]
            self.assertEqual({m["name"] for m in graded}, {"cmrr_1hz_db", "cmrr_1khz_db"})
            self.assertEqual((report["corner_count"], report["passed"], report["failed"], report["errored"]),
                             (45, 45, 0, 0))
            for m in graded:
                self.assertEqual((m["limits"], m["spec_row"], m["status"]),
                                 ({"min": pvt.SPEC_CMRR_MIN_DB}, "cmrr", "pass"))
                self.assertGreaterEqual(m["worst_case"]["value"], pvt.SPEC_CMRR_MIN_DB)
        out = pvt.spec_row_grading(reports, {"cmrr": rows}, supply_mode="cartesian",
                                   supplies=rec["matrix"]["supplies_v"])
        self.assertEqual(out["klt_vs_python"], rec["spec_row_grading"]["klt_vs_python"])
        self.assertIs(out["klt_vs_python_agrees"], True)
        self.assertEqual({c["measurement"]: c["points"] for c in out["klt_vs_python"]},
                         {"cmrr_1hz_db": 90, "cmrr_1khz_db": 90})
        self.assertEqual(out["rows"]["cmrr"]["status"], "pass")
        self.assertEqual(out["rows"]["cmrr"]["binding"]["corner_id"], "fs/1.620V/-40C")
        self.assertNotIn("cmrr", out["ungraded_rows"])
        self.assertFalse(out["all_graded_rows_present"])  # the other seven graded rows are not this campaign's
        manifest = json.loads((REPO / "manifests" / "sky130-opamp.json").read_text())
        row = next(r for r in manifest["spec_rows"]["5"] if r["id"] == "cmrr")
        self.assertEqual((row["id"], "ratified" in row, "gap" in row), ("cmrr", False, False))  # the ratification PR dropped the gap
        cites = [c for c in manifest["evidence"]["5"] if c.get("rows") == ["cmrr"]]
        self.assertEqual([c["file"] for c in cites],
                         [f"manifests/envelopes/{p.name}"
                          for p in sorted((REPO / "manifests" / "envelopes").glob(f"{prefix}*.klt.json"))])
        for cite, (_tag, report) in zip(cites, reports):
            # the envelope's own pin, never the file's sha256: a file hash grades the citation stale_evidence
            self.assertEqual(cite["content_hash"], report["provenance"]["input"]["content_hash"])

    def test_manifest_and_signoff_record_grade_cmrr_as_ratified_and_met(self):
        """Issue #361: DR-008's ratification PR cites the two CMRR envelopes on
        item 5 and drops the declared gap, so the committed record grades the row
        from the envelopes themselves: pass at 50 dB, binding at the mid-rail
        FS / -40 C / 1.62 V tuple."""
        manifest = json.loads((REPO / "manifests" / "sky130-opamp.json").read_text())
        signoff = json.loads((REPO / "manifests" / "sky130-opamp.signoff.json").read_text())
        item5 = next(it for it in signoff["items"] if it["id"] == 5)
        self.assertEqual(item5["detail"]["row_sources"]["cmrr"], "derived")
        self.assertNotIn("cmrr", [g["id"] for g in item5["detail"]["declared_gaps"]])
        cites = [c for c in item5["citations_graded"] if c["rows"] == ["cmrr"]]
        self.assertEqual([(c["citation"].rsplit("-", 1)[-1], c["status"], c["reason"]) for c in cites],
                         [("mid.klt.json", "met", None), ("window.klt.json", "met", None)])
        self.assertEqual([c["content_hash"] for c in cites],
                         [c["content_hash"] for c in manifest["evidence"]["5"] if c.get("rows") == ["cmrr"]])
        table = next(r for r in signoff["spec_rows"] if (r["item"], r["id"]) == (5, "cmrr"))
        self.assertEqual((table["state"], table["gap"], table["verdict"], table["limits"], table["unit"]),
                         ("graded", None, "pass", {"min": pvt.SPEC_CMRR_MIN_DB}, "dB"))
        self.assertEqual(table["worst"]["corner_id"], "fs/1.620V/-40C")
        self.assertAlmostEqual(table["worst"]["value"], 51.3674, places=6)
        self.assertAlmostEqual(table["worst"]["margin"], 51.3674 - pvt.SPEC_CMRR_MIN_DB, places=6)
        self.assertEqual(sorted((s["file"].rsplit("/", 1)[-1], s["measurement"]) for s in table["sources"]),
                         sorted((f"20261223-182940-d9e5d466-9f43a0-cmrr-{bias}.klt.json", f"cmrr_{spot}_db")
                                for bias in ("mid", "window") for spot in pvt.CMRR_GRADED_SPOTS))
        # the ratification moves cmrr alone: item 5 stays unmet on the same three failing rows
        self.assertEqual((item5["status"], item5["detail"]["failed_rows"]),
                         ("unmet", ["output_swing", "quiescent_power", "slew_rate"]))
        pinned = next(g for g in item5["detail"]["declared_gaps"] if g["id"] == "item5_pinned_reproduction")
        self.assertTrue(pinned["gap"].startswith(
            "open_loop_dc_gain, gbw_cl2pf, phase_margin, slew_rate, input_common_mode_range, "
            "quiescent_power, output_swing, cmrr: evidence executed on open_pdks f6eeac7d / ngspice 47"))

    def test_nominal_cmrr_pass_leaves_matching_evidence_open(self):
        signoff = json.loads((REPO / "manifests" / "sky130-opamp.signoff.json").read_text())
        cmrr = {row["item"]: row for row in signoff["spec_rows"] if row["id"] == "cmrr"}
        self.assertEqual(set(cmrr), {5, 6})
        self.assertEqual(cmrr[5]["verdict"], "pass")
        self.assertIsNone(cmrr[5]["yield"])
        mismatch = cmrr[6]
        self.assertEqual(mismatch["state"], "gap")
        self.assertIn("mismatch", mismatch["gap"])
        self.assertIsNone(mismatch["limits"])
        self.assertIsNone(mismatch["verdict"])
        self.assertIsNone(mismatch["yield"])
        self.assertEqual(mismatch["sources"], [])
        item6 = next(it for it in signoff["items"] if it["id"] == 6)
        self.assertEqual(item6["status"], "unmet")

    def test_pm_overshoot_table_distinguishes_supplies(self):
        ac = [{"corner": "tt", "temp_c": "27", "vdd_v": v, "phase_margin_deg": pm}
              for v, pm in (("1.62", "50"), ("1.98", "70"))]
        step = [{"corner": "tt", "temp_c": 27.0, "vdd_v": v,
                 "overshoot_pct": pvt.pm_to_overshoot_pct(pm), "settle_1pct_ns": 1.0}
                for v, pm in ((1.62, 50.0), (1.98, 70.0))]
        tab = pvt.pm_overshoot_table(ac, step)
        self.assertEqual([r["agrees"] for r in tab], [True, True])
        self.assertEqual([r["vdd_v"] for r in tab], [1.62, 1.98])

    def test_cli_defaults_and_flags(self):
        a = pvt.parse_args(["--supply-mode", "cartesian", "--supplies", "1.62,1.98"])
        self.assertEqual((a.supply_mode, a.supplies), ("cartesian", "1.62,1.98"))
        self.assertEqual(pvt.parse_args([]).supplies, "1.62,1.8,1.98")

    def _run_cmrr_campaign(self, mode, drop=None):
        names = ["gbw_hz"] + [f"{p}_{label}_db" for label, _f in pvt.CMRR_SPOTS for p in ("adm", "acm")]

        def fake_klt(req_path, out_dir, backend):
            req = json.loads(Path(req_path).read_text())
            excl = {(e["process"], e["supply_v"]["vdd"]) for e in req.get("exclude", [])}
            units = []
            for c in req["corners"]["process"]:
                for t in req["corners"]["temperature_c"]:
                    for v in req["corners"]["supply_v"]["vdd"]:
                        if (c, v) in excl or (c, t, v) == drop:
                            continue
                        units.append({"process": c, "temperature_c": t, "supply_v": {"vdd": v},
                                      "status": "pass", "runtime_s": 1.0, "diagnostics": [],
                                      "measurements": [{"name": n, "value": 1.0} for n in names]})
            return {"status": "pass", "corner_count": len(units), "corners": units, "environment": {}}

        real = pvt.run_klt_sim
        pvt.run_klt_sim = fake_klt
        results, errors, jobs = {"cmrr": []}, [], []
        try:
            with tempfile.TemporaryDirectory() as d:
                snap, logs = Path(d) / "snap", Path(d) / "logs"
                snap.mkdir()
                logs.mkdir()
                pvt.run_klt_analyses(["cmrr"], FakeKltPdk(), self.CORNERS, self.TEMPS, "batch",
                                     Path(d) / "req", logs, snap, results, errors, jobs, [], mode, None)
        finally:
            pvt.run_klt_sim = real
        return results["cmrr"], errors

    def test_aggregation_completeness_cartesian(self):
        rows, errors = self._run_cmrr_campaign("cartesian")
        self.assertEqual(errors, [])
        for cm in pvt.CMRR_CM_POINTS:
            keys = [(r["corner"], r["temp_c"], r["vdd_v"]) for r in rows if r["cm_point"] == cm]
            self.assertEqual(len(keys), 45)
            self.assertEqual(set(keys), set(pvt.supply_points(self.CORNERS, self.TEMPS, "cartesian")))

    def test_aggregation_reports_missing_point_explicitly(self):
        rows, errors = self._run_cmrr_campaign("cartesian", drop=("ss", -40.0, 1.62))
        self.assertEqual(len(rows), 2 * 44)
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("ss-" in e and "1.62V" in e and "not in the klt response" in e for e in errors))

    def test_aggregation_paired_unchanged(self):
        rows, errors = self._run_cmrr_campaign("paired")
        self.assertEqual(errors, [])
        self.assertEqual(len(rows) // len(pvt.CMRR_CM_POINTS), 15)
        self.assertTrue(all(r["vdd_v"] == pvt.VDD_BY_CORNER[r["corner"]] for r in rows))


def native_slope_band(vin, vout, anchor):
    """klt's `slope_band` reduction of a sweep as the runner reports it: central-
    difference slopes AT the solver's points, the largest in-band run containing
    the anchor, edges = the outermost in-band points (klayout-tools
    sim_slope_band.py)."""
    n = len(vin)
    slope = ([(vout[1] - vout[0]) / (vin[1] - vin[0])]
             + [(vout[i + 1] - vout[i - 1]) / (vin[i + 1] - vin[i - 1]) for i in range(1, n - 1)]
             + [(vout[-1] - vout[-2]) / (vin[-1] - vin[-2])])
    mid = min(range(n), key=lambda i: abs(vin[i] - anchor))
    lo = hi = mid
    while lo > 0 and pvt.SWING_SLOPE_MIN <= slope[lo - 1] <= pvt.SWING_SLOPE_MAX:
        lo -= 1
    while hi < n - 1 and pvt.SWING_SLOPE_MIN <= slope[hi + 1] <= pvt.SWING_SLOPE_MAX:
        hi += 1
    return {"swing_lo_v": vout[lo], "swing_hi_v": vout[hi], "swing_vpp_v": vout[hi] - vout[lo]}


class FleetAnalysisTests(unittest.TestCase):
    """Issue #77: ac / tran_sr / dc_swing as klt (fleet) requests. Simulator-free:
    run_klt_sim is mocked and subprocess.run is armed to fail the test."""

    CORNERS = list(pvt.DEFAULT_CORNERS)
    TEMPS = [-40.0, 27.0, 125.0]
    AC_NAMES = ["gain_dc_db", "gbw_hz", "phase_at_gbw_rad"]

    # -- request construction ------------------------------------------------
    def test_bodies_are_klt_bodies_without_placeholders_or_solver_overrides(self):
        for a in pvt.FLEET_ANALYSES:
            with self.subTest(analysis=a):
                req, body, tag = klt_request(a)
                live = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("*")) + "\n"
                self.assertNotRegex(live, r"\{[A-Za-z_]")
                for forbidden in (".control", ".end\n", ".lib", ".temp", "wrdata"):
                    self.assertNotIn(forbidden, live)
                # DR-006: no tolerance override in the body or the request
                self.assertNotRegex(live + json.dumps(req), r"(?i)reltol|abstol|vntol|\.options?\s+(?!scale)")
                self.assertIn('.include "opamp_core.spice"', live)
                self.assertEqual(req["backend"], "batch")

    def test_request_shapes(self):
        ac, _b, tag = klt_request("ac")
        self.assertEqual((tag, ac["analysis"]), ("ac", {"kind": "ac", "args": "dec 20 1 1g"}))
        iq, _b, tag = klt_request("ac_iq")
        self.assertEqual((tag, iq["analysis"]["kind"]), ("ac-iq", "dc"))
        self.assertEqual([m["name"] for m in iq["measurements"]], ["i_vdd_a", "vdd_v", "iq_a", "pq_w"])
        # `.meas` cards only, except the dc-swing slope_band entries (klt >= 0.10.0);
        # no expr / analysis_steps anywhere
        for r in (ac, iq, klt_request("tran_sr")[0], klt_request("dc_swing")[0]):
            self.assertNotIn("analysis_steps", r)
            self.assertTrue(all("expr" not in m for m in r["measurements"]))
        for r in (ac, iq, klt_request("tran_sr")[0]):
            self.assertTrue(all("spice" in m for m in r["measurements"]))
        sr, _b, tag = klt_request("tran_sr")
        self.assertEqual((tag, sr["analysis"]), ("tran-sr", {"kind": "tran", "args": "2n 2.2u"}))
        self.assertEqual({m["name"] for m in sr["measurements"]},
                         {"t20_rise", "t80_rise", "t80_fall", "t20_fall", "v20_level_v", "v80_level_v",
                          "sr_rise_v_per_us", "sr_fall_v_per_us"})
        dc, body, tag = klt_request("dc_swing")
        self.assertEqual((tag, dc["analysis"]["kind"]), ("dc-swing", "dc"))
        self.assertTrue(dc["options"]["waveforms"])
        self.assertTrue(dc["options"]["keep_artifacts"])
        self.assertNotIn("waveforms", klt_request("tran_sr")[0]["options"])
        self.assertAlmostEqual(float(dc["analysis"]["args"].split()[-1]), 1 / 360, places=10)
        end = float(dc["analysis"]["args"].split()[2])
        self.assertTrue(1.0 < end < 1.0 + 1 / 360)  # reaches the k=360 (VDD) point, adds no 361st

    def test_paired_five_by_three_matrix_and_supply_pairing(self):
        for a in pvt.FLEET_ANALYSES:
            req, _b, _t = klt_request(a, temps=self.TEMPS)
            self.assertEqual(req["corners"]["temperature_c"], self.TEMPS)
            keep = {(c, v) for c in req["corners"]["process"] for v in req["corners"]["supply_v"]["vdd"]}
            for ex in req["exclude"]:
                keep.discard((ex["process"], ex["supply_v"]["vdd"]))
            self.assertEqual(keep, {(c, pvt.VDD_BY_CORNER[c]) for c in self.CORNERS}, a)

    def test_cartesian_request_has_no_exclusions(self):
        for a in pvt.FLEET_ANALYSES:
            with tempfile.TemporaryDirectory() as d:
                path, _tag = pvt.build_klt_request(a, None, None, FakeKltPdk(), self.CORNERS, self.TEMPS,
                                                   Path(d), "batch", "cartesian", None)
                req = json.loads(path.read_text())
            self.assertNotIn("exclude", req)
            self.assertEqual(req["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])

    def test_selected_netlist_is_what_the_request_includes(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as r:
            cand = Path(d) / "cand.spice"
            cand.write_text("* candidate\nM1 out inp vss vss sky130_fd_pr__nfet_01v8 w=1 l=1\n")
            pvt.build_klt_request("ac", None, None, FakeKltPdk(), ["tt"], [27.0], Path(r), "batch",
                                  config=pvt.CampaignConfig(dut_path=cand))
            self.assertEqual((Path(r) / pvt.dut_identity.SNAPSHOT_NAME).read_text(), cand.read_text())
            # a default request stages the live design netlist, not the candidate above
            with tempfile.TemporaryDirectory() as r2:
                pvt.build_klt_request("ac", None, None, FakeKltPdk(), ["tt"], [27.0], Path(r2), "batch")
                self.assertEqual((Path(r2) / pvt.dut_identity.SNAPSHOT_NAME).read_bytes(),
                                 pvt.DESIGN_NETLIST.read_bytes())

    # -- row builders --------------------------------------------------------
    def test_ac_row_matches_local_definitions(self):
        vals = {"gain_dc_db": 90.0, "gbw_hz": 1e7, "phase_at_gbw_rad": math.radians(-110.0)}
        iq = {"values": {"i_vdd_a": -6e-5}, "status": "pass", "runtime_s": 1.0}
        row = pvt.ac_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 3.0}, None, iq)
        self.assertEqual(set(row), set(pvt.FIELDNAMES["ac"]))
        self.assertAlmostEqual(row["phase_margin_deg"], 70.0)
        self.assertAlmostEqual(row["vcm_v"], 0.9)
        self.assertAlmostEqual(row["iq_a"], 6e-5)
        self.assertAlmostEqual(row["pq_w"], 6e-5 * 1.8)
        self.assertAlmostEqual(row["elapsed_s"], 4.0)
        for k in self.AC_NAMES:
            bad = {x: y for x, y in vals.items() if x != k}
            with self.assertRaises(sh.HarnessError):
                pvt.ac_row("tt", 27.0, {"values": bad, "status": "pass", "runtime_s": 1.0}, None, iq)
        with self.assertRaises(sh.HarnessError):  # NaN is not a passing number
            pvt.ac_row("tt", 27.0, {"values": dict(vals, gbw_hz=float("nan")), "status": "pass", "runtime_s": 1.0},
                       None, iq)
        info = {"values": vals, "status": "pass", "runtime_s": 1.0}
        with self.assertRaises(sh.HarnessError):  # no Iq companion unit
            pvt.ac_row("tt", 27.0, info, None, None)
        with self.assertRaises(sh.HarnessError):  # Iq companion without its measurement
            pvt.ac_row("tt", 27.0, info, None, {"values": {}, "status": "pass", "runtime_s": 1.0})

    def test_tran_sr_row_matches_local_definition(self):
        vals = {"t20_rise": 1e-7, "t80_rise": 1.5e-7, "t80_fall": 5e-7, "t20_fall": 5.6e-7}
        row = pvt.tran_sr_row("ff", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.0})
        self.assertEqual(set(row), set(pvt.FIELDNAMES["tran_sr"]))
        span = 0.4 * 1.98
        self.assertAlmostEqual(row["sr_rise_v_per_us"], 0.6 * span / 5e-8 / 1e6)
        self.assertAlmostEqual(row["sr_fall_v_per_us"], 0.6 * span / 6e-8 / 1e6)
        self.assertAlmostEqual(row["v_low_v"], 0.3 * 1.98)
        with self.assertRaises(sh.HarnessError):
            pvt.tran_sr_row("ff", 27.0, {"values": dict(vals, t80_fall=None), "status": "pass", "runtime_s": 1.0})
        with self.assertRaises(sh.HarnessError):  # crossings out of order
            pvt.tran_sr_row("ff", 27.0, {"values": dict(vals, t80_rise=5e-8), "status": "pass", "runtime_s": 1.0})

    @staticmethod
    def follower_sweep(vdd, lo=0.15, hi=0.2):
        n = pvt.SWING_POINTS
        vin = [vdd * k / n for k in range(n + 1)]
        vout = [min(max(v, lo), vdd - hi) for v in vin]
        return vin, vout

    @staticmethod
    def write_waveform(path, vin, vout):
        path.write_text(json.dumps({
            "plotname": "DC transfer characteristic",
            "variables": [{"index": 0, "name": "v(sw)"}, {"index": 1, "name": "v(inp)"}, {"index": 2, "name": "v(out)"}],
            "points": [[a / 1.8, a, b] for a, b in zip(vin, vout)]}))
        return str(path)

    def test_dc_swing_row_from_waveform_equals_shared_rule(self):
        vin, vout = self.follower_sweep(1.8)
        with tempfile.TemporaryDirectory() as d:
            wf = self.write_waveform(Path(d) / "w.json", vin, vout)
            info = {"artifacts": {"waveform": wf}, "status": "pass", "runtime_s": 2.0, "values": {}}
            row = pvt.dc_swing_row("tt", 27.0, info)
        self.assertEqual(set(row), set(pvt.FIELDNAMES["dc_swing"]))
        ref = pvt.swing_row("tt", 27.0, 1.8, vin, vout)
        for k, v in ref.items():
            self.assertEqual(row[k], v)
        self.assertAlmostEqual(row["vout_min_v"], 0.15, delta=1.8 / 360)
        self.assertAlmostEqual(row["vout_max_v"], 1.6, delta=1.8 / 360)

    def test_dc_swing_failures_are_errors(self):
        vin, vout = self.follower_sweep(1.8)
        with tempfile.TemporaryDirectory() as d:
            ok = self.write_waveform(Path(d) / "w.json", vin, vout)
            short = self.write_waveform(Path(d) / "s.json", vin[:20], vout[:20])
            trunc = self.write_waveform(Path(d) / "t.json", vin[:250], vout[:250])
            junk = Path(d) / "j.json"
            junk.write_text("{not json")
            nan_vout = self.write_waveform(Path(d) / "nan.json", vin, vout[:100] + [float("nan")] + vout[101:])
            no_vout = write_wave(Path(d) / "no_vout.json", {"v(sw)": [a / 1.8 for a in vin], "v(inp)": vin})
            wrong_supply = ok
            for label, wf in (("missing", str(Path(d) / "none.json")), ("none", None), ("short", short),
                              ("junk", str(junk))):
                with self.subTest(label), self.assertRaises(sh.HarnessError):
                    pvt.dc_swing_row("tt", 27.0, {"artifacts": {"waveform": wf}, "status": "pass", "runtime_s": 1.0})
            with self.assertRaisesRegex(sh.HarnessError, "non-finite waveform values"):
                pvt.dc_swing_row("tt", 27.0, {"artifacts": {"waveform": nan_vout}, "status": "pass", "runtime_s": 1.0})
            with self.assertRaisesRegex(sh.HarnessError, r"waveform lacks v\(out\)"):
                pvt.dc_swing_row("tt", 27.0, {"artifacts": {"waveform": no_vout}, "status": "pass", "runtime_s": 1.0})
            with self.assertRaises(sh.HarnessError):  # sweep does not reach this corner's VDD
                pvt.dc_swing_row("ff", 27.0, {"artifacts": {"waveform": trunc}, "status": "pass", "runtime_s": 1.0})
            with self.assertRaises(sh.HarnessError):  # 1.8 V sweep presented as the 1.98 V corner
                pvt.dc_swing_row("ff", 27.0, {"artifacts": {"waveform": wrong_supply}, "status": "pass", "runtime_s": 1.0})

    # -- campaigns against mocked responses ---------------------------------
    def _fake_klt(self, d, calls=None, mutate=None, env=None):
        """A run_klt_sim stand-in answering from the request (see _campaign)."""
        d = Path(d)
        calls = [] if calls is None else calls

        def fake_klt(req_path, out_dir, bk):
            Path(out_dir).mkdir(parents=True, exist_ok=True)  # klt creates its outdir
            req = json.loads(Path(req_path).read_text())
            calls.append((req, bk))
            kind = req["netlist"].split("-body")[0]  # ac / ac-iq / tran-sr / dc-swing / icmr-<corner>[-<VDD>V]
            kind = "icmr" if kind.startswith("icmr") else \
                {"ac": "ac", "ac-iq": "ac_iq", "tran-sr": "tran_sr", "dc-swing": "dc_swing"}[kind]
            excl = {(e["process"], e["supply_v"]["vdd"]) for e in req.get("exclude", [])}
            units = []
            for c in req["corners"]["process"]:
                for t in req["corners"]["temperature_c"]:
                    for v in req["corners"]["supply_v"]["vdd"]:
                        if (c, v) in excl:
                            continue
                        unit = {"process": c, "temperature_c": t, "supply_v": {"vdd": v}, "status": "pass",
                                "runtime_s": 1.5, "diagnostics": [], "artifacts": {},
                                "measurements": self._measurements(kind, v)}
                        if kind == "dc_swing":
                            vin, vout = self.follower_sweep(v)
                            unit["artifacts"]["waveform"] = self.write_waveform(
                                d / f"wf-{c}-{t:g}-{v:g}.json", vin, vout)
                        if mutate:
                            unit = mutate(kind, unit)
                            if unit is None:
                                continue
                        units.append(unit)
            return {"status": "pass", "corner_count": len(units), "corners": units,
                    "environment": {"remote": {"provider": "aws-batch-fleet", "job_id": "j"}} if env is None else env}
        return fake_klt

    def _campaign(self, analyses, mode="paired", mutate=None, backend="batch", env=None, tmp=None):
        """Run run_klt_analyses with a mocked fleet. `mutate(analysis, unit)` may edit/return None to drop."""
        d = Path(tmp)
        calls = []
        fake_klt = self._fake_klt(d, calls, mutate, env)
        results, errors, jobs = {a: [] for a in analyses}, [], []
        snap, logs = d / "snap", d / "logs"
        snap.mkdir()
        logs.mkdir()
        real = pvt.run_klt_sim
        pvt.run_klt_sim = fake_klt
        try:
            pvt.run_klt_analyses(analyses, FakeKltPdk(), self.CORNERS, self.TEMPS, backend, d / "req", logs, snap,
                                 results, errors, jobs, [], mode, None)
        finally:
            pvt.run_klt_sim = real
        return results, errors, jobs, calls

    @staticmethod
    def _measurements(kind, vdd):
        if kind == "ac":
            vals = {"gain_dc_db": 90.0, "gbw_hz": 1e7, "phase_at_gbw_rad": math.radians(-110.0)}
        elif kind == "ac_iq":
            vals = {"i_vdd_a": -6e-5}
        elif kind == "tran_sr":
            vals = {"t20_rise": 1e-7, "t80_rise": 1.5e-7, "t80_fall": 5e-7, "t20_fall": 5.6e-7}
        elif kind == "icmr":
            vals = {"vid_mid_v": 1e-4, "vout_mid_v": 0.5 * vdd, "iq_mid_a": -6e-5, "k_mid": 1e-3}
            for label in pvt.ICMR_CMRR_FLOORS_DB:
                vals[f"lo_{label}"], vals[f"hi_{label}"] = 0.6, 1.3
        else:  # dc_swing: the `.meas` card and the native twin of the fake follower sweep
            vin, vout = FleetAnalysisTests.follower_sweep(vdd)
            vals = {"vout_mid_v": 0.5 * vdd, **native_slope_band(vin, vout, 0.5 * vdd)}
        return [{"name": k, "value": v} for k, v in vals.items()]

    def _armed(self):
        """Fail the test if anything tries to start a local simulator subprocess."""
        import subprocess
        from unittest import mock

        def boom(*a, **k):
            raise AssertionError(f"local subprocess invoked: {a[:1]}")
        return mock.patch.object(subprocess, "run", boom)

    def test_paired_campaign_accounts_for_all_45_units_without_local_sim(self):
        with tempfile.TemporaryDirectory() as d, self._armed(), \
                mock.patch.object(pvt, "buffer_edge_headroom") as headroom:
            results, errors, jobs, calls = self._campaign(list(pvt.DEFAULT_ANALYSES), tmp=d)
        self.assertEqual(errors, [])
        self.assertEqual({a: len(r) for a, r in results.items()}, {a: 15 for a in pvt.FLEET_ANALYSES})
        self.assertEqual(sum(len(r) for r in results.values()), 45)
        self.assertEqual(headroom.call_count, 0)
        self.assertEqual(len(calls), 4)  # ac-iq (Iq companion), ac, tran-sr, dc-swing
        self.assertTrue(all(bk == "batch" for _r, bk in calls))
        for a, rows in results.items():
            self.assertEqual({(r["corner"], r["temp_c"], r["vdd_v"]) for r in rows},
                             set(pvt.supply_points(self.CORNERS, self.TEMPS)), a)
            self.assertTrue(all(set(r) == set(pvt.FIELDNAMES[a]) for r in rows))
        self.assertTrue(all(j["remote"]["job_id"] == "j" for j in jobs))  # remote provenance kept

    def test_slew_report_lookup_uses_the_requested_point_identity(self):
        self.CORNERS, self.TEMPS = ["tt"], [27.0000004]
        for mode in ("paired", "cartesian"):
            def mutate(kind, unit, mode=mode):
                vdd = unit["supply_v"]["vdd"]
                unit.update(process=" tt ", temperature_c="27.0000001", runtime_s=vdd)
                if mode == "paired" or vdd == 1.98:
                    del unit["supply_v"]
                return unit

            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                results, errors, _, _ = self._campaign(["tran_sr"], mode, mutate, tmp=d)
                expected = [1.8] if mode == "paired" else [1.62, 1.8]
                self.assertEqual([(r["vdd_v"], r["elapsed_s"]) for r in results["tran_sr"]],
                                 [(v, v) for v in expected])
                self.assertEqual(errors, [] if mode == "paired" else
                                 ["tran-sr-tt-27C-1.98V: not in the klt response"])

    def test_malformed_report_identity_is_reported(self):
        self.CORNERS, self.TEMPS = ["tt"], [27.0]
        for fields, reason in (({"process": " "}, "empty corner"),
                               ({"temperature_c": "inf"}, "nonfinite")):
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as d:
                results, errors, _, _ = self._campaign(
                    ["tran_sr"], mutate=lambda kind, unit, fields=fields: dict(unit, **fields), tmp=d)
                self.assertEqual(results["tran_sr"], [])
                self.assertRegex(errors[0], f"malformed.*{reason}")

    def test_cartesian_result_keys_unique_for_several_supplies(self):
        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, _j, calls = self._campaign(list(pvt.FLEET_ANALYSES), "cartesian", tmp=d)
        self.assertEqual(errors, [])
        for a, rows in results.items():
            keys = [(r["corner"], r["temp_c"], r["vdd_v"]) for r in rows]
            self.assertEqual(len(keys), 45, a)
            self.assertEqual(len(set(keys)), 45, a)
            self.assertEqual({v for _c, _t, v in keys}, {1.62, 1.8, 1.98})
        # several supplies at the SAME process/temperature stay distinct rows
        tt27 = [r["vdd_v"] for r in results["tran_sr"] if (r["corner"], r["temp_c"]) == ("tt", 27.0)]
        self.assertEqual(sorted(tt27), [1.62, 1.8, 1.98])

    def test_icmr_plan_is_one_process_per_request_in_both_supply_modes(self):
        """The planner never groups a VDD's processes into one icmr request (the
        fleet's 9-unit tt/sf/fs 1.8 V request stalled; see run_klt_analyses):
        paired = one request per process at its tied VDD, cartesian = one per
        (process, supply). A request built from a single corner (KltBenchTests)
        cannot see a regression in this grouping."""
        supplies = pvt.supply_values(self.CORNERS, "cartesian")
        for mode, expected in (("paired", {(c, pvt.VDD_BY_CORNER[c]) for c in self.CORNERS}),
                               ("cartesian", {(c, v) for c in self.CORNERS for v in supplies})):
            with self.subTest(supply_mode=mode), tempfile.TemporaryDirectory() as d, self._armed():
                results, errors, _jobs, calls = self._campaign(["icmr"], mode, tmp=d)
            self.assertEqual(errors, [])
            self.assertEqual(len(calls), len(expected))  # 5 paired / 15 cartesian requests
            self.assertEqual({(c, v) for req, _bk in calls for c in req["corners"]["process"]
                              for v in req["corners"]["supply_v"]["vdd"]}, expected)  # each pair once
            for req, _bk in calls:
                self.assertEqual(len(req["corners"]["process"]), 1)  # one process per request, never a VDD group
                self.assertEqual(len(req["corners"]["supply_v"]["vdd"]), 1)
                self.assertEqual(req["corners"]["temperature_c"], self.TEMPS)
            self.assertEqual(len(results["icmr"]), len(expected) * len(self.TEMPS))  # 15 / 45 points
            self.assertEqual({(r["corner"], r["temp_c"], r["vdd_v"]) for r in results["icmr"]},
                             set(pvt.supply_points(self.CORNERS, self.TEMPS, mode)))

    def test_missing_metric_and_missing_unit_are_failures_not_zeros(self):
        def mutate(kind, u):
            if kind == "ac_iq":
                return u
            if (u["process"], u["temperature_c"]) == ("ss", -40.0):
                return None  # unit absent from the response
            if (u["process"], u["temperature_c"]) == ("tt", 27.0):
                u["measurements"] = u["measurements"][:-1]  # partial output
            return u

        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, _j, _c = self._campaign(["ac", "tran_sr"], mutate=mutate, tmp=d)
        for a in ("ac", "tran_sr"):
            self.assertEqual(len(results[a]), 13, a)
        self.assertEqual(len(errors), 4)
        self.assertEqual(sum("not in the klt response" in e for e in errors), 2)
        self.assertEqual(sum("missing measurements" in e for e in errors), 2)

    def test_failed_timeout_units_and_missing_waveform_count_as_failures(self):
        def mutate(kind, u):
            if u["process"] == "ff" and u["temperature_c"] == 125.0:
                u["status"] = "error"
                u["diagnostics"] = [{"severity": "error", "code": "timeout", "message": "corner timed out"}]
            if u["process"] == "sf":
                u["artifacts"] = {"waveform": None}
            return u

        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, _j, _c = self._campaign(["dc_swing"], mutate=mutate, tmp=d)
        self.assertEqual(len(results["dc_swing"]), 15 - 1 - 3)
        self.assertEqual(len(errors), 4)
        self.assertTrue(any("timeout" in e for e in errors))
        self.assertEqual(sum("missing waveform" in e for e in errors), 3)

    def test_dc_swing_response_without_native_swing_is_refused(self):
        """Every dc_swing request carries the slope_band entries that grade
        output_swing, so a response without them graded nothing: a failed request
        (issue #358), never a campaign that quietly skipped the row."""
        def strip_native(kind, u):
            if kind == "dc_swing":
                u["measurements"] = [m for m in u["measurements"] if m["name"] == "vout_mid_v"]
            return u

        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, jobs, _c = self._campaign(["dc_swing"], mutate=strip_native, tmp=d)
        self.assertEqual(results["dc_swing"], [])
        self.assertEqual(errors, ["dc-swing: response carries no native slope_band swing, so output_swing "
                                  "was not graded"])
        self.assertEqual(len(jobs), 1)  # the refused response is still kept as evidence

    def test_dc_swing_campaign_records_the_graded_row_and_the_convention_check(self):
        """A dc_swing campaign's record carries output_swing as a graded row with
        klt's own verdict, and joins every native swing to swing_row()'s CSV row
        in sweep steps (issue #358)."""
        def with_rollup(fake):
            def run(req_path, out_dir, backend):
                report = fake(req_path, out_dir, backend)
                rollup = []  # klt's own worst cases over the fake follower sweep
                bounds = ({"max": 0.072}, {"min": 1.464}, {"min": 1.392})
                for name, limits, worst in zip(pvt.SWING_NATIVE_COLUMNS, bounds, (0.15, 1.42, 1.27)):
                    bound = limits.get("max", limits.get("min"))
                    rollup.append({"name": name, "unit": "V", "spec_row": "output_swing", "limits": limits,
                                   "status": "fail", "worst_case": {"corner_id": "ss/1.620V/-40C", "value": worst,
                                                                    "margin": worst - bound}})
                report["measurements"] = rollup
                return report
            return run

        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "repo"
            rc = self._run_fleet_main(root, ["--analyses", "dc_swing", "--backend", "batch"],
                                      with_rollup(self._fake_klt(d)))
            self.assertEqual(rc, 0)
            rec = json.loads(next((root / "records").glob("*.json")).read_text())
        grading = rec["spec_row_grading"]
        self.assertEqual(sorted(grading["rows"]), ["output_swing"])
        self.assertEqual(grading["ungraded_rows"], pvt.ITEM5_UNGRADED_ROWS)
        self.assertFalse(grading["all_graded_rows_present"])  # only one of the seven rows ran
        self.assertEqual(grading["rows"]["output_swing"]["binding"]["measurement"], "swing_vpp_v")
        conv = grading["swing_convention"]
        self.assertEqual((conv["points"], conv["agrees"]), (15, True))
        self.assertLessEqual(conv["max_edge_delta_steps"], pvt.SWING_CONVENTION_TOL_STEPS)
        self.assertEqual(sorted(e["corner"] for e in conv["table"]), sorted(list(self.CORNERS) * 3))

    def test_non_ok_status_without_diagnostics_is_a_failure(self):
        def mutate(kind, u):
            if u["process"] == "tt":
                u["status"] = "error"
            return u

        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, _j, _c = self._campaign(["tran_sr"], mutate=mutate, tmp=d)
        self.assertEqual(len(results["tran_sr"]), 12)
        self.assertEqual(len(errors), 3)

    def test_batch_response_without_remote_provenance_is_refused(self):
        with tempfile.TemporaryDirectory() as d, self._armed():
            results, errors, _j, _c = self._campaign(["ac"], env={}, tmp=d)
        self.assertEqual(results["ac"], [])
        self.assertEqual(len(errors), 2)  # the ac request and its ac-iq companion
        self.assertTrue(all("no environment.remote" in e for e in errors))

    def test_capacity_refusal_is_retried_then_reported_never_run_locally(self):
        import contextlib
        import io

        attempts = []

        def refuse(req_path, out_dir, bk):
            attempts.append(bk)
            raise sh.HarnessError("batch backend failed: ... exceeds BATCH_MAX_CONCURRENT_INSTANCES=8")

        saved = (pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S)
        pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = refuse, 2, 0
        try:
            with tempfile.TemporaryDirectory() as d, self._armed():
                dd = Path(d)
                (dd / "snap").mkdir()
                (dd / "logs").mkdir()
                results, errors, jobs = {"ac": []}, [], []
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    pvt.run_klt_analyses(["ac"], FakeKltPdk(), self.CORNERS, self.TEMPS, "batch", dd / "req",
                                         dd / "logs", dd / "snap", results, errors, jobs, [])
        finally:
            pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = saved
        self.assertEqual(attempts, ["batch"] * 6)  # ac-iq and ac, 1 try + 2 retries each
        self.assertEqual(results["ac"], [])
        self.assertIn("BATCH_MAX_CONCURRENT_INSTANCES", errors[0])
        # every wait is announced (issue #395): tag + retry count + duration, both requests
        self.assertEqual(err.getvalue().count("fleet at capacity"), 4)
        self.assertIn("ac-iq: fleet at capacity, retry 1/2 in 0s", err.getvalue())
        self.assertIn("ac: fleet at capacity, retry 2/2 in 0s", err.getvalue())

    def test_shared_vcpu_budget_refusal_is_retried_like_the_concurrency_cap(self):
        """The fleet's shared vCPU budget refuses a submit exactly like its
        concurrency cap: klt's own capacity wait is exhausted and the job never
        ran. klt's `batch_no_capacity` code follows its long explanation, past
        the 500-character excerpt a KltSimError's message carries, so the whole
        saved stderr is read (first observed 2026-12-23 on the #361 campaign)."""
        import contextlib
        import io

        attempts = []
        stderr = ('klt sim: batch job klt-sim-09f36a9845b6: submitted\n{\n  "error": {\n    "message": "batch backend '
                  'failed: batch-fleet-provision.sh launch failed (exit 75): error: 64 vCPU already running + 192 '
                  'vCPU in flight + 1 instance(s) of up to 32 vCPU exceeds BATCH_MAX_VCPU=224' + ' ' * 600 +
                  '",\n    "code": "batch_no_capacity"\n  }\n}')

        def refuse(req_path, out_dir, bk):
            attempts.append(bk)
            raise sh.KltSimError(f"klt sim exit 1: no JSON report on stdout ({stderr[:500]})",
                                 ["klt", "sim"], 1, stderr)

        saved = (pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S)
        pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = refuse, 1, 0
        try:
            with tempfile.TemporaryDirectory() as d, self._armed():
                dd = Path(d)
                (dd / "snap").mkdir()
                (dd / "logs").mkdir()
                results, errors, jobs = {"ac": []}, [], []
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    pvt.run_klt_analyses(["ac"], FakeKltPdk(), self.CORNERS, self.TEMPS, "batch", dd / "req",
                                         dd / "logs", dd / "snap", results, errors, jobs, [])
        finally:
            pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = saved
        self.assertEqual(attempts, ["batch"] * 4)  # ac-iq and ac, 1 try + 1 retry each
        self.assertEqual(err.getvalue().count("fleet at capacity"), 2)
        self.assertEqual(len(errors), 2)
        self.assertEqual(results["ac"], [])

    def test_capacity_refusal_is_recognized_from_either_ceiling_only(self):
        vcpu = sh.KltSimError("klt sim exit 1: no JSON report on stdout", ["klt", "sim"], 1,
                              "launch failed (exit 75): ... exceeds BATCH_MAX_VCPU=224 ...")
        self.assertTrue(pvt.is_capacity_refusal(vcpu))
        self.assertTrue(pvt.is_capacity_refusal(sh.HarnessError("... exceeds BATCH_MAX_CONCURRENT_INSTANCES=8")))
        self.assertFalse(pvt.is_capacity_refusal(sh.HarnessError("klt sim died for an unrelated reason")))
        credentials = sh.KltSimError("klt sim exit 1: no JSON report on stdout", ["klt", "sim"], 1,
                                     "launch failed (exit 1): ... No credentials found in credential_source")
        self.assertFalse(pvt.is_capacity_refusal(credentials))  # not a capacity refusal: reported at once

    def _submit_with(self, fail):
        """Run one ac campaign (two requests) against a failing run_klt_sim;
        return (attempts, errors, stderr text)."""
        import contextlib
        import io

        attempts = []
        saved = (pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S)
        pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = \
            (lambda req_path, out_dir, bk: fail(req_path, out_dir, bk, attempts)), 2, 0
        try:
            with tempfile.TemporaryDirectory() as d, self._armed():
                dd = Path(d)
                (dd / "snap").mkdir()
                (dd / "logs").mkdir()
                results, errors, jobs = {"ac": []}, [], []
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    pvt.run_klt_analyses(["ac"], FakeKltPdk(), self.CORNERS, self.TEMPS, "batch", dd / "req",
                                         dd / "logs", dd / "snap", results, errors, jobs, [])
        finally:
            pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = saved
        return attempts, errors, err.getvalue()

    BLIP = ('batch backend failed: aws s3 cp (job.json) failed (exit 255): aws: [ERROR]: Error when retrieving '
            'credentials from Ec2InstanceMetadata: No credentials found in credential_source referenced in '
            'profile batch-runner-submit')

    def test_credential_blip_before_launch_is_retried_until_the_fleet_accepts(self):
        """2am#9953 on the dispatch host: a submit the worker's credential blip killed
        before anything launched spent nothing, so it is resubmitted like a capacity
        refusal (first observed 2026-12-23 on the #361 campaign, three times)."""
        seen = {}

        def fail(req_path, out_dir, bk, attempts):
            attempts.append(bk)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            seen[Path(req_path).name] = seen.get(Path(req_path).name, 0) + 1
            if Path(req_path).name.startswith("ac-iq") and seen[Path(req_path).name] < 3:
                raise sh.KltSimError(f"klt sim exit 1: no JSON report on stdout ({self.BLIP[:500]})",
                                     ["klt", "sim"], 1, self.BLIP)
            return {"status": "pass", "corner_count": 0, "corners": [], "environment": {"remote": {"job_id": "j"}}}
        attempts, errors, err = self._submit_with(fail)
        self.assertEqual(attempts, ["batch"] * 4)  # ac-iq: blip, blip, then accepted; ac: accepted first time
        self.assertEqual(err.count("credential blip before launch"), 2)
        self.assertIn("ac-iq: credential blip before launch, retry 2/2 in 0s", err)
        self.assertNotIn("fleet at capacity", err)
        # the accepted (corner-less) report is what the campaign then grades, not a submit failure
        self.assertTrue(errors and all("not in the klt response" in e for e in errors))

    def test_credential_blip_after_a_launched_job_is_never_resubmitted(self):
        """klt writes batch-receipt.json once the fleet has launched the job: a failure
        with that receipt present would launch the same job twice, so it is reported."""
        def fail(req_path, out_dir, bk, attempts):
            attempts.append(bk)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / "batch-receipt.json").write_text("{}")
            raise sh.KltSimError("klt sim exit 1: no JSON report on stdout", ["klt", "sim"], 1, self.BLIP)
        attempts, errors, err = self._submit_with(fail)
        self.assertEqual(attempts, ["batch"] * 2)  # one attempt per request, no retries
        self.assertEqual(len(errors), 2)
        self.assertNotIn("retry", err)
        # ...and the blip is no capacity refusal
        self.assertFalse(pvt.is_capacity_refusal(sh.HarnessError(self.BLIP)))

    def test_unrelated_submit_error_surfaces_on_first_attempt(self):
        import contextlib
        import io

        attempts = []

        def fail(req_path, out_dir, bk):
            attempts.append(bk)
            raise sh.HarnessError("klt sim died for an unrelated reason")

        saved = (pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S)
        pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = fail, 2, 0
        try:
            with tempfile.TemporaryDirectory() as d, self._armed():
                dd = Path(d)
                (dd / "snap").mkdir()
                (dd / "logs").mkdir()
                results, errors, jobs = {"ac": []}, [], []
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    pvt.run_klt_analyses(["ac"], FakeKltPdk(), self.CORNERS, self.TEMPS, "batch", dd / "req",
                                         dd / "logs", dd / "snap", results, errors, jobs, [])
        finally:
            pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = saved
        self.assertEqual(attempts, ["batch"] * 2)  # one attempt per request, no retries
        self.assertEqual(results["ac"], [])
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("unrelated reason" in e for e in errors))
        self.assertNotIn("fleet at capacity", err.getvalue())

    def test_cli_fleet_and_netlist_flags(self):
        # issue #163: the default backend depends on $KLT_SIM_BACKEND -- pin it unset
        with klt_backend_env(None):
            a = pvt.parse_args([])
            self.assertEqual((a.fleet, a.netlist, a.backend), (False, None, "batch"))
            a = pvt.parse_args(["--fleet", "--netlist", "/x/cand.spice"])
            self.assertEqual((a.fleet, a.netlist), (True, "/x/cand.spice"))

    def _run_fleet_main(self, root, argv, run_klt):
        from contextlib import ExitStack

        class Pdk:
            matches_pin, variant, root, installed_commit = True, "sky130A", Path("/pdk"), "abc"
            pin = {"open_pdks_commit": "abc"}
            own_pin = {"rc_corner": {"choice": "typical"}}

        with ExitStack() as stack:
            for patch in fake_artifact_patches(root):
                stack.enter_context(patch)
            stack.enter_context(self._armed())
            stack.enter_context(mock.patch.multiple(
                pvt, REPO_ROOT=root, RECORDS_DIR=root / "records", SNAPSHOT_DIR=root / "snaps",
                resolve_pdk=Pdk, klt_available=lambda: "/bin/klt", klt_version=lambda: "klt-test",
                git_sha=lambda _r: "abc1234", run_klt_sim=run_klt,
            ))
            return pvt.main(argv)

    def test_each_campaign_grades_only_its_own_slew_measurement(self):
        argv = ["--analyses", "tran_sr", "--corners", "tt", "--temps", "27", "--backend", "batch"]
        with tempfile.TemporaryDirectory() as d:
            fake_klt = self._fake_klt(d)
            for status in ("fail", "pass"):
                def graded_report(req_path, out_dir, backend, status=status):
                    report = fake_klt(req_path, out_dir, backend)
                    report["status"] = report["corners"][0]["status"] = status
                    report["measurements"] = [
                        {"name": "sr_rise_v_per_us", "spec_row": "slew_rate", "status": status},
                    ]
                    return report

                with self.subTest(status=status):
                    root = Path(d) / status
                    self.assertEqual(self._run_fleet_main(root, argv, graded_report), 0)
                    record = json.loads(next((root / "records").glob("*.json")).read_text())
                    self.assertEqual(len(record["klt_jobs"]), 1)
                    self.assertEqual(record["matrix"]["n_runs"], 1)
                    row = record["spec_row_grading"]["rows"]["slew_rate"]
                    self.assertEqual((row["graded_measurement_points"], row["status"]), (1, status))

    @staticmethod
    def _slew_card(vdd):
        """The sr_fall_v_per_us card klt grades for the mocked tran-sr crossings: exactly
        the value tran_sr_row() computes from them, so the two paths agree."""
        vals = {m["name"]: m["value"] for m in FleetAnalysisTests._measurements("tran_sr", vdd)}
        return pvt.tran_sr_row("tt", 27.0, {"values": vals, "status": "pass", "runtime_s": 1.5}, vdd)["sr_fall_v_per_us"]

    def test_campaign_grading_joins_by_supply_and_names_the_worst_supply(self):
        """Issue #425: main() hands spec_row_grading the campaign's supply mode and axis.
        A multi-supply cartesian run grades each supply of one (corner, temp) against its
        own row (the supply-blind join reported a 67 % delta on exact agreement) and names
        a worst point with its voltage; one supply per corner keeps the `corner/tempC` label."""
        def with_slew_card(scale_by_vdd):
            def mutate(kind, unit):
                vdd = unit["supply_v"]["vdd"]
                unit["measurements"].append(
                    {"name": "sr_fall_v_per_us", "value": self._slew_card(vdd) * scale_by_vdd.get(vdd, 1.0)})
                return unit
            return mutate

        base = ["--analyses", "tran_sr", "--corners", "tt", "--temps", "27", "--backend", "batch"]
        cases = [  # (argv tail, klt card scaled by vdd, expected (points, max_rel_delta, at))
            (["--supply-mode", "cartesian", "--supplies", "1.62,1.98"], {}, (2, 0.0, None)),
            (["--supply-mode", "cartesian", "--supplies", "1.98,1.62"], {}, (2, 0.0, None)),
            (["--supply-mode", "cartesian", "--supplies", "1.62,1.98"], {1.62: 1.2}, (2, 1 / 6, "tt/27C/1.62V")),
            (["--supply-mode", "cartesian", "--supplies", "1.62,1.98"], {1.98: 1.2}, (2, 1 / 6, "tt/27C/1.98V")),
            (["--supply-mode", "cartesian", "--supplies", "1.800001,1.800002"], {1.800001: 1.2},
             (2, 1 / 6, "tt/27C/1.800001V")),
            (["--supply-mode", "cartesian", "--supplies", "1.800001,1.800002"], {1.800002: 1.2},
             (2, 1 / 6, "tt/27C/1.800002V")),
            (["--supply-mode", "cartesian", "--supplies", "1.8"], {1.8: 1.2}, (1, 1 / 6, "tt/27C")),
            (["--supply-mode", "cartesian"], {1.62: 1.2}, (3, 1 / 6, "tt/27C/1.62V")),  # default axis 1.62/1.8/1.98
            (["--supply-mode", "paired"], {1.8: 1.2}, (1, 1 / 6, "tt/27C")),
        ]
        for tail, scale, (points, delta, at) in cases:
            with self.subTest(argv=tail, scale=scale), tempfile.TemporaryDirectory() as d:
                root = Path(d) / "repo"
                rc = self._run_fleet_main(root, base + tail, self._fake_klt(d, mutate=with_slew_card(scale)))
                self.assertEqual(rc, 0)
                rec = json.loads(next((root / "records").glob("*.json")).read_text())
                self.assertEqual(rec["errors"], [])
                [chk] = rec["spec_row_grading"]["klt_vs_python"]
                self.assertEqual(chk["measurement"], "sr_fall_v_per_us")
                self.assertEqual((chk["points"], chk["at"]), (points, at))
                self.assertAlmostEqual(chk["max_rel_delta"], delta)
                self.assertIs(chk["agrees"], delta == 0)
                self.assertIs(rec["spec_row_grading"]["klt_vs_python_agrees"], delta == 0)

    def test_end_to_end_fleet_record_with_selected_netlist(self):
        """main(): the default invocation (--netlist, no --fleet) writes a 45-unit
        record via klt sim, snapshots the INPUT netlist, leaves the canonical
        design untouched and never starts a local simulator (issue #278)."""
        import hashlib

        canon = pvt.DESIGN_NETLIST
        canon_hash = hashlib.sha256(canon.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "repo"
            (root / "cand").mkdir(parents=True)
            cand = root / "cand" / "candidate.spice"
            cand.write_text("* candidate netlist, not the canonical design\n")
            records = root / "records"
            rc = self._run_fleet_main(root, ["--netlist", str(cand), "--backend", "batch"], self._fake_klt(d))
            self.assertEqual(rc, 0)
            rec = json.loads(next(records.glob("*.json")).read_text())
            self.assertEqual(rec["matrix"]["n_failed"], 0)
            self.assertEqual(rec["matrix"]["n_runs"], 45)
            self.assertEqual(rec["matrix"]["execution"]["klt_analyses"], list(pvt.FLEET_ANALYSES))
            self.assertEqual(rec["matrix"]["execution"]["local_ngspice_analyses"], [])
            self.assertIs(rec["matrix"]["execution"]["fleet_flag"], False)
            self.assertEqual(rec["matrix"]["execution"]["backend"], "batch")
            self.assertEqual(rec["matrix"]["execution"]["solver_settings"]["policy"], "DR-006")
            self.assertEqual(rec["tools"]["ngspice"], "not invoked (klt/fleet execution)")
            self.assertEqual(rec["dut"]["sha256"], "sha256:" + hashlib.sha256(cand.read_bytes()).hexdigest())
            self.assertEqual((root / rec["dut"]["snapshot_path"]).read_bytes(), cand.read_bytes())
            self.assertTrue(all(j["remote"] and j["backend"] == "batch" for j in rec["klt_jobs"]))
            for a in pvt.FLEET_ANALYSES:
                self.assertEqual(len(list(csv.DictReader((records / Path(rec["links"][f"{a}_csv"]).name).open()))), 15)
        self.assertEqual(hashlib.sha256(canon.read_bytes()).hexdigest(), canon_hash)


def fixcm_sweep(vdd=1.8, a0=2000.0, lo=0.1, hi=None, vos=0.0, n=pvt.SWING_POINTS, proxies=True):
    """Synthetic fixed-CM sweep that obeys the body's equations exactly: an
    amplifier out = c + h*tanh(a0*(vid+vos)/h) (rails lo/hi, analytic local gain
    a0*(1 - tanh^2)) closed by the tanh servo vid = C*tanh(KS*(set-out)/C),
    set = VDD*k/n. Solved per point by bisection; returns waveform columns."""
    hi = vdd - 0.1 if hi is None else hi
    c, h = 0.5 * (lo + hi), 0.5 * (hi - lo)
    clamp, ks, g = pvt.FIXCM_VID_CLAMP_V, pvt.FIXCM_KS, pvt.FIXCM_G
    vcm = pvt.FIXCM_VCM_FRAC * vdd
    cols = {k: [] for k in ("v(sw)", "v(set)", "v(out)", "v(e)", "v(inp)", "v(inn)", "v(vdd)", "v(cm)",
                            "v(xdut.d1)", "v(xdut.d2)", "v(xdut.tail)", "i(vdd)")}
    for k in range(n + 1):
        sw = k / n
        st = vdd * sw
        a, b = -1.0, vdd + 1.0  # residual out - F(servo(out)) increases with out
        for _ in range(200):
            m = 0.5 * (a + b)
            vid = clamp * math.tanh(ks * (st - m) / clamp)
            if m - (c + h * math.tanh(a0 * (vid + vos) / h)) > 0:
                b = m
            else:
                a = m
        out = 0.5 * (a + b)
        vid = clamp * math.tanh(ks * (st - out) / clamp)
        e = g * vid
        for key, val in (("v(sw)", sw), ("v(set)", st), ("v(out)", out), ("v(e)", e),
                         ("v(inp)", vcm + e / (2 * g)), ("v(inn)", vcm - e / (2 * g)), ("v(vdd)", vdd),
                         ("v(cm)", vcm), ("v(xdut.d1)", vdd - 1.0), ("v(xdut.d2)", vdd - 1.0 - 0.1 * (out - vcm)),
                         ("v(xdut.tail)", 0.2), ("i(vdd)", -6e-5 - 1e-6 * out)):
            cols[key].append(val)
    if not proxies:
        for key in pvt.FIXCM_PROXY_NODES:
            cols.pop(key)
    return cols


def write_wave(path, cols):
    names = list(cols)
    path.write_text(json.dumps({"plotname": "DC transfer characteristic",
                                "variables": [{"index": i, "name": nm} for i, nm in enumerate(names)],
                                "points": [list(p) for p in zip(*(cols[nm] for nm in names))]}))
    return str(path)


def analytic_edge(vdd, a0, floor_db, lo=0.1, hi=None):
    hi = vdd - 0.1 if hi is None else hi
    c, h = 0.5 * (lo + hi), 0.5 * (hi - lo)
    x = math.sqrt(1.0 - 10 ** (floor_db / 20.0) / a0)  # a0*(1-x^2) = floor
    return c - h * x, c + h * x


class SwingFixcmTests(unittest.TestCase):
    """Issue #181: fixed-input-common-mode output-swing diagnostic. Simulator-free."""

    STEP = 1.8 / pvt.SWING_POINTS

    # -- request / deck rendering -------------------------------------------
    def test_request_and_body_rendering(self):
        req, body, tag = klt_request("swing_fixcm", temps=(-40.0, 27.0, 125.0))
        self.assertEqual(tag, "swing-fixcm")
        self.assertEqual(pvt.body_template("swing_fixcm").name, "opamp_swing_fixcm.spice.tmpl")
        self.assertEqual(req["analysis"], klt_request("dc_swing")[0]["analysis"])  # same 0..VDD grid as dc_swing
        self.assertTrue(req["options"]["waveforms"] and req["options"]["keep_artifacts"])
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(req["batch"]["runner_version_check"], "warn")  # the --batch-runner-check default
        self.assertTrue(all("spice" in m and "expr" not in m for m in req["measurements"]))  # klt 0.5.0 runner
        keep = {(c, v) for c in req["corners"]["process"] for v in req["corners"]["supply_v"]["vdd"]}
        for ex in req["exclude"]:
            keep.discard((ex["process"], ex["supply_v"]["vdd"]))
        self.assertEqual(keep, {(c, pvt.VDD_BY_CORNER[c]) for c in pvt.DEFAULT_CORNERS})
        live = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("*")) + "\n"
        self.assertNotRegex(body, r"\{[A-Za-z_]")  # comments too: every placeholder rendered
        for forbidden in (".control", ".end\n", ".lib", ".temp", "wrdata"):
            self.assertNotIn(forbidden, live)
        self.assertNotRegex(live + json.dumps(req), r"(?i)reltol|abstol|vntol|\.options?\s+(?!scale)")  # DR-006
        self.assertIn('.include "opamp_core.spice"', live)
        # symmetric drive about a FIXED common mode; servo scaled by G, clamped by tanh
        self.assertIn("Bcm cm 0 V = 0.5*v(vdd)", live)
        self.assertIn("Binp inp 0 V = v(cm) + v(e)/(2*100)", live)
        self.assertIn("Binn inn 0 V = v(cm) - v(e)/(2*100)", live)
        self.assertIn("Be e 0 V = 25*tanh(1*100*(v(set) - v(out))/25)", live)
        self.assertIn("Bset set 0 V = v(vdd)*v(sw)", live)

    def test_cartesian_request_carries_every_supply(self):
        with tempfile.TemporaryDirectory() as d:
            path, _t = pvt.build_klt_request("swing_fixcm", None, None, FakeKltPdk(), ["tt"], [27.0], Path(d),
                                             "batch", "cartesian", None)
            req = json.loads(path.read_text())
        self.assertNotIn("exclude", req)
        self.assertEqual(req["corners"]["supply_v"]["vdd"], [1.62, 1.8, 1.98])

    def test_opt_in_and_schema(self):
        self.assertIn("swing_fixcm", pvt.KLT_ANALYSES)
        self.assertNotIn("swing_fixcm", pvt.DEFAULT_ANALYSES)
        self.assertEqual(pvt.FIXCM_PRIMARY, "12db")
        self.assertAlmostEqual(pvt.FIXCM_GAIN_FLOORS_DB["12db"], 20 * math.log10(4))  # follower slope 0.8
        self.assertAlmostEqual(4 / (1 + 4), 0.8)
        self.assertLess(pvt.FIXCM_VID_VALID_V, pvt.FIXCM_VID_CLAMP_V)
        self.assertEqual(len(pvt.FIELDNAMES["swing_fixcm"]), len(set(pvt.FIELDNAMES["swing_fixcm"])))

    # -- boundary extraction -------------------------------------------------
    def test_edges_match_the_analytic_gain_floors(self):
        vdd, a0 = 1.8, 2000.0
        row = pvt.fixcm_extract(vdd, fixcm_sweep(vdd, a0))
        self.assertEqual((row["low_stop"], row["high_stop"]), ("gain_floor", "gain_floor"))
        self.assertAlmostEqual(row["gain_mid_db"], 20 * math.log10(a0), delta=0.05)
        self.assertAlmostEqual(row["vcm_v"], 0.9)
        for label, floor in pvt.FIXCM_GAIN_FLOORS_DB.items():
            sfx = "" if label == pvt.FIXCM_PRIMARY else f"_{label}"
            lo, hi = analytic_edge(vdd, a0, floor)
            with self.subTest(floor=label):
                self.assertAlmostEqual(row[f"out_low_v{sfx}"], lo, delta=self.STEP)
                self.assertAlmostEqual(row[f"out_high_v{sfx}"], hi, delta=self.STEP)
                self.assertAlmostEqual(row[f"out_width_v{sfx}"], row[f"out_high_v{sfx}"] - row[f"out_low_v{sfx}"])
        # wider floors nest: 60 dB inside 40 dB inside 12 dB
        self.assertLess(row["out_low_v"], row["out_low_v_40db"])
        self.assertLess(row["out_low_v_40db"], row["out_low_v_60db"])
        self.assertGreater(row["out_high_v"], row["out_high_v_40db"])
        # required differential input at the edges, signed, small-signal
        self.assertLess(row["vid_low_v"], 0)
        self.assertGreater(row["vid_high_v"], 0)
        self.assertLess(max(abs(row["vid_low_v"]), abs(row["vid_high_v"])), pvt.FIXCM_VID_VALID_V)
        self.assertEqual(row["n_invalid_points"] >= 0, True)

    def test_input_offset_is_reported_not_mistaken_for_a_limit(self):
        row = pvt.fixcm_extract(1.8, fixcm_sweep(1.8, 2000.0, vos=2e-3))
        self.assertAlmostEqual(row["vid_mid_v"], -2e-3, delta=1e-4)
        lo, hi = analytic_edge(1.8, 2000.0, pvt.FIXCM_GAIN_FLOORS_DB["12db"])
        self.assertAlmostEqual(row["out_high_v"], hi, delta=self.STEP)

    def test_gain_held_to_the_sweep_end_is_a_rail_edge(self):
        # amplifier rails beyond 0..VDD: the gain never falls below 12 dB inside the sweep
        row = pvt.fixcm_extract(1.8, fixcm_sweep(1.8, 2000.0, lo=-0.5, hi=2.3))
        self.assertEqual((row["low_stop"], row["high_stop"]), ("sweep_end", "sweep_end"))
        self.assertAlmostEqual(row["out_low_v"], 0.0, delta=1e-3)
        self.assertAlmostEqual(row["out_high_v"], 1.8, delta=1e-3)

    def test_mid_gain_below_a_secondary_floor_reports_nan_not_a_width(self):
        row = pvt.fixcm_extract(1.8, fixcm_sweep(1.8, 300.0))  # 49.5 dB: no 60 dB interval exists
        self.assertTrue(math.isnan(row["out_width_v_60db"]))
        self.assertFalse(math.isnan(row["out_width_v_40db"]))

    def test_headroom_proxies_are_derived_from_saved_nodes(self):
        row = pvt.fixcm_extract(1.8, fixcm_sweep(1.8))
        self.assertAlmostEqual(row["m6_vsg_mid_v"], 1.0, delta=1e-3)  # VDD - v(d2) at out ~ Vcm
        self.assertAlmostEqual(row["m2_vds_mid_v"], 1.8 - 1.0 - 0.2, delta=1e-3)
        self.assertAlmostEqual(row["tail_high_v"], 0.2)
        self.assertGreater(row["m6_vsg_high_v"], row["m6_vsg_mid_v"])  # the synthetic d2 falls as out rises
        self.assertAlmostEqual(row["iq_mid_a"], 6e-5 + 0.9e-6, delta=1e-8)
        bare = pvt.fixcm_extract(1.8, fixcm_sweep(1.8, proxies=False))  # node names absent (candidate netlist)
        self.assertTrue(all(math.isnan(bare[k]) for k in bare if k.startswith(("m6_", "m2_", "tail_", "m3_", "iq_"))))
        self.assertEqual(bare["out_low_v"], row["out_low_v"])

    # -- malformed / incomplete data -----------------------------------------
    def test_malformed_and_incomplete_waveforms_fail_the_unit(self):
        good = fixcm_sweep(1.8)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cases = {"missing file": str(d / "none.json"), "no artifact": None}
            junk = d / "junk.json"
            junk.write_text("{not json")
            cases["junk"] = str(junk)
            cases["short"] = write_wave(d / "short.json", {k: v[:40] for k, v in good.items()})
            cases["no v(e)"] = write_wave(d / "noe.json", {k: v for k, v in good.items() if k != "v(e)"})
            nan = dict(good, **{"v(out)": good["v(out)"][:100] + [float("nan")] + good["v(out)"][101:]})
            cases["nan"] = write_wave(d / "nan.json", nan)
            cases["truncated sweep"] = write_wave(d / "trunc.json", {k: v[:300] for k, v in good.items()})
            cm = dict(good, **{"v(inp)": [x + 1e-3 for x in good["v(inp)"]]})
            cases["cm not held"] = write_wave(d / "cm.json", cm)
            inc = dict(good, **{"v(e)": [x * 1.01 for x in good["v(e)"]]})
            cases["vid inconsistent"] = write_wave(d / "inc.json", inc)
            for label, wf in cases.items():
                with self.subTest(label), self.assertRaises(sh.HarnessError):
                    pvt.swing_fixcm_row("tt", 27.0, {"artifacts": {"waveform": wf}, "status": "pass", "runtime_s": 1.0})
            ok = write_wave(d / "ok.json", good)
            with self.assertRaises(sh.HarnessError):  # a 1.8 V sweep presented as the 1.98 V ff corner
                pvt.swing_fixcm_row("ff", 27.0, {"artifacts": {"waveform": ok}, "status": "pass", "runtime_s": 1.0})
            row = pvt.swing_fixcm_row("tt", 27.0, {"artifacts": {"waveform": ok}, "status": "pass", "runtime_s": 2.0})
        self.assertEqual(set(row), set(pvt.FIELDNAMES["swing_fixcm"]))
        self.assertEqual(row["elapsed_s"], 2.0)

    # -- invalid operating interval ------------------------------------------
    def test_invalid_operating_interval_is_a_failure_not_a_limit(self):
        with self.assertRaisesRegex(sh.HarnessError, "invalid operating interval"):
            pvt.fixcm_extract(1.8, fixcm_sweep(1.8, a0=2.0))  # no point anywhere reaches the primary floor
        with self.assertRaisesRegex(sh.HarnessError, "invalid operating interval"):
            pvt.fixcm_extract(1.8, fixcm_sweep(1.8, vos=0.08))  # mid needs |vid| > the small-signal bound
        glitch = fixcm_sweep(1.8)
        m = min(range(len(glitch["v(out)"])), key=lambda i: abs(glitch["v(out)"][i] - 0.9))
        glitch["v(out)"][m + 1] = glitch["v(out)"][m - 1] - 0.01  # non-monotonic at mid-supply
        with self.assertRaisesRegex(sh.HarnessError, "invalid operating interval"):
            pvt.fixcm_extract(1.8, glitch)

    def test_edge_reached_at_an_invalid_point_fails_instead_of_reporting_a_limit(self):
        w = fixcm_sweep(1.8)
        i = min(range(len(w["v(out)"])), key=lambda k: abs(w["v(out)"][k] - 1.3))  # deep in the high-gain region
        w["v(out)"][i] = w["v(out)"][i - 2]  # convergence glitch: out not increasing
        with self.assertRaisesRegex(sh.HarnessError, "high edge not measurable"):
            pvt.fixcm_extract(1.8, w)

    # -- comparison ----------------------------------------------------------
    @staticmethod
    def rows(f_lo, f_hi, b_lo, b_hi, i_lo=0.7, i_hi=1.2, vdd=1.62, corner="ss", temp=-40.0):
        k = {"corner": corner, "temp_c": temp, "vdd_v": vdd}
        fix = dict(k, vcm_v=0.5 * vdd, out_low_v=f_lo, out_high_v=f_hi, out_width_v=f_hi - f_lo,
                   low_stop="gain_floor", high_stop="gain_floor", vid_low_v=-1e-3, vid_high_v=2e-3)
        buf = dict(k, vout_min_v=b_lo, vout_max_v=b_hi, vpp_v=b_hi - b_lo)
        icmr = dict(k, icmr_low_v=i_lo, icmr_high_v=i_hi)
        return fix, buf, icmr

    def test_attribution_rules(self):
        fix, buf, icmr = self.rows(0.01, 1.59, 0.254, 1.203, 0.717, 1.169)
        c = pvt.swing_fixcm_comparison([fix], [buf], [icmr])
        r = c["table"][0]
        self.assertEqual((r["low"]["attribution"], r["high"]["attribution"]), ("input_cm", "input_cm"))
        self.assertTrue(r["vcm_inside_icmr"] and r["low"]["conclusive"] and r["high"]["conclusive"])
        self.assertEqual((r["low"]["buffer_edge_cm_outside_icmr"], r["high"]["buffer_edge_cm_outside_icmr"]),
                         (True, True))
        self.assertEqual(c["summary"], {"low: input_cm": 1, "high: input_cm": 1})
        # edges agreeing within tolerance -> output stage; a fixed-CM edge inside the buffer's -> inconsistent
        fix, buf, icmr = self.rows(0.25, 1.15, 0.254, 1.203)
        r = pvt.swing_fixcm_comparison([fix], [buf], [icmr])["table"][0]
        self.assertEqual((r["low"]["attribution"], r["high"]["attribution"]), ("output_stage", "inconsistent"))
        self.assertFalse(r["high"]["conclusive"])

    def test_attribution_without_icmr_or_with_vcm_outside_is_inconclusive(self):
        fix, buf, icmr = self.rows(0.01, 1.59, 0.254, 1.203, i_lo=0.85, i_hi=1.2)  # Vcm 0.81 outside
        r = pvt.swing_fixcm_comparison([fix], [buf], [icmr])["table"][0]
        self.assertFalse(r["vcm_inside_icmr"])
        self.assertFalse(r["low"]["conclusive"] or r["high"]["conclusive"])
        r = pvt.swing_fixcm_comparison([fix], [buf], None)["table"][0]
        self.assertIsNone(r["vcm_inside_icmr"])
        self.assertFalse(r["low"]["conclusive"])

    def test_unmatched_points_are_listed_not_compared(self):
        fix, buf, _i = self.rows(0.01, 1.59, 0.254, 1.203)
        c = pvt.swing_fixcm_comparison([fix], [dict(buf, temp_c=27.0)], [])
        self.assertEqual((c["points"], len(c["unmatched"])), (0, 1))
        self.assertEqual(pvt.swing_fixcm_comparison([fix], None, None)["points"], 0)

    # -- dc_swing is unchanged -----------------------------------------------
    def test_dc_swing_rule_and_schema_unchanged(self):
        self.assertEqual(pvt.FIELDNAMES["dc_swing"],
                         ["corner", "temp_c", "vdd_v", "vout_min_v", "vout_max_v", "vpp_v",
                          "vpp_pct_of_vdd", "sweep_vout_min_v", "sweep_vout_max_v", "elapsed_s"])
        self.assertEqual(pvt.DEFAULT_ANALYSES, ("ac", "tran_sr", "dc_swing"))
        rec = "20261010-103340-ba1dfa8-0241c1"  # committed fleet baseline: recompute from its own waveform
        wf = RECORDS / f"{rec}-logs" / "klt-dc-swing" / "ss_1p620V_n40C" / "waveform.raw.json"
        if not wf.is_file():
            self.skipTest("baseline waveform artifact not present")
        want = next(r for r in csv.DictReader((RECORDS / f"{rec}-dc-swing.csv").open())
                    if (r["corner"], r["temp_c"]) == ("ss", "-40.0"))
        got = pvt.dc_swing_row("ss", -40.0, {"artifacts": {"waveform": str(wf)}, "status": "pass", "runtime_s": 0})
        for k in ("vout_min_v", "vout_max_v", "vpp_v"):
            self.assertEqual(repr(got[k]), want[k], k)
        hr = pvt.buffer_edge_headroom({"artifacts": {"waveform": str(wf)}}, got)
        self.assertEqual(hr["low"]["vout_v"], got["vout_min_v"])
        self.assertEqual(hr["high"]["vout_v"], got["vout_max_v"])

    # -- campaign against a mocked fleet -------------------------------------
    def _fake_klt(self, d, mutate=None, env=None):
        d = Path(d)

        def fake(req_path, out_dir, bk):
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            req = json.loads(Path(req_path).read_text())
            kind = req["netlist"].split("-body")[0]
            excl = {(e["process"], e["supply_v"]["vdd"]) for e in req.get("exclude", [])}
            units = []
            for c in req["corners"]["process"]:
                for t in req["corners"]["temperature_c"]:
                    for v in req["corners"]["supply_v"]["vdd"]:
                        if (c, v) in excl:
                            continue
                        if kind == "swing-fixcm":
                            wave = fixcm_sweep(v, n=60)
                            meas = [{"name": "vout_mid_v", "value": 0.5 * v}]
                        else:  # dc-swing: a follower clipped 0.25 V from each rail
                            vin = [v * k / pvt.SWING_POINTS for k in range(pvt.SWING_POINTS + 1)]
                            vout = [min(max(x, 0.25), v - 0.25) for x in vin]
                            wave = {"v(inp)": vin, "v(out)": vout}
                            meas = [{"name": n, "value": x} for n, x in
                                    {"vout_mid_v": 0.5 * v, **native_slope_band(vin, vout, 0.5 * v)}.items()]
                        unit = {"process": c, "temperature_c": t, "supply_v": {"vdd": v}, "status": "pass",
                                "runtime_s": 1.0, "diagnostics": [], "measurements": meas,
                                "artifacts": {"waveform": write_wave(d / f"{kind}-{c}-{t:g}-{v:g}.json", wave)}}
                        if mutate:
                            unit = mutate(kind, unit)
                            if unit is None:
                                continue
                        units.append(unit)
            return {"status": "pass", "corner_count": len(units), "corners": units,
                    "environment": {"remote": {"job_id": f"j-{kind}"}} if env is None else env}
        return fake

    def _campaign(self, d, analyses, **kw):
        from unittest import mock
        d = Path(d)
        (d / "snap").mkdir()
        (d / "logs").mkdir()
        results, errors, jobs = {a: [] for a in analyses}, [], []
        with mock.patch.object(pvt, "run_klt_sim", self._fake_klt(d, **kw)), \
                FleetAnalysisTests._armed(self):
            pvt.run_klt_analyses(analyses, FakeKltPdk(), list(pvt.DEFAULT_CORNERS), [-40.0, 27.0, 125.0], "batch",
                                 d / "req", d / "logs", d / "snap", results, errors, jobs, [])
        return results, errors, jobs

    def test_campaign_rows_and_buffer_headroom_without_local_sim(self):
        # the synthetic fixcm sweep has only 61 points: relax the completeness floor for this mock
        from unittest import mock
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "SWING_POINTS", 60):
            results, errors, jobs = self._campaign(d, ["swing_fixcm"])
        self.assertEqual(errors, [])
        self.assertEqual(len(results["swing_fixcm"]), 15)
        self.assertTrue(all(set(r) == set(pvt.FIELDNAMES["swing_fixcm"]) for r in results["swing_fixcm"]))
        self.assertEqual([j["remote"]["job_id"] for j in jobs], ["j-swing-fixcm"])

    def test_buffer_headroom_failure_preserves_dc_swing_rows(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "SWING_POINTS", 60), \
                mock.patch.object(pvt, "buffer_edge_headroom", side_effect=sh.HarnessError("unavailable")) as headroom:
            results, errors, _jobs = self._campaign(d, ["dc_swing", "swing_fixcm"])
        self.assertEqual(headroom.call_count, 15)
        self.assertEqual(errors, [])
        self.assertEqual(len(results["dc_swing"]), 15)

    def test_campaign_failures_are_errors_and_no_remote_is_refused(self):
        from unittest import mock

        def mutate(kind, u):
            if u["process"] == "ss" and u["temperature_c"] == -40.0:
                return None  # absent unit
            if u["process"] == "tt":
                u["artifacts"] = {"waveform": None}  # missing waveform
            if u["process"] == "ff" and u["temperature_c"] == 125.0:
                u["status"] = "error"
                u["diagnostics"] = [{"severity": "error", "code": "timeout", "message": "corner timed out"}]
            return u

        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "SWING_POINTS", 60):
            results, errors, _j = self._campaign(d, ["swing_fixcm"], mutate=mutate)
        self.assertEqual(len(results["swing_fixcm"]), 15 - 1 - 3 - 1)
        self.assertEqual(len(errors), 5)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "SWING_POINTS", 60):
            results, errors, _j = self._campaign(d, ["swing_fixcm"], env={})
        self.assertEqual(results["swing_fixcm"], [])
        self.assertTrue(errors and all("no environment.remote" in e for e in errors))

    def test_end_to_end_record_carries_settings_and_same_campaign_comparison(self):
        from unittest import mock

        class Pdk:
            matches_pin, variant, root, installed_commit = True, "sky130A", Path("/pdk"), "abc"
            pin = {"open_pdks_commit": "abc"}
            own_pin = {"rc_corner": {"choice": "typical"}}

        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "repo"
            root.mkdir()
            records, snaps = root / "records", root / "snaps"
            patches = [
                *fake_artifact_patches(root), mock.patch.object(pvt, "REPO_ROOT", root), mock.patch.object(pvt, "RECORDS_DIR", records),
                mock.patch.object(pvt, "SNAPSHOT_DIR", snaps), mock.patch.object(pvt, "resolve_pdk", lambda: Pdk()),
                mock.patch.object(pvt, "klt_available", lambda: "/bin/klt"),
                mock.patch.object(pvt, "klt_version", lambda: "klt-test"),
                mock.patch.object(pvt, "git_sha", lambda _r: "abc1234"),
                mock.patch.object(pvt, "run_klt_sim", self._fake_klt(Path(d))),
                mock.patch.object(pvt, "SWING_POINTS", 60),
            ]
            cand = root / "dut.spice"
            cand.write_text("* dut\n")
            with FleetAnalysisTests._armed(self):
                for p in patches:
                    p.start()
                try:
                    rc = pvt.main(["--backend", "batch", "--analyses", "dc_swing,swing_fixcm",
                                   "--temps=-40,27.0000004,125", "--netlist", str(cand)])
                finally:
                    mock.patch.stopall()
            self.assertEqual(rc, 0)
            rec = json.loads(next(records.glob("*.json")).read_text())
            rows = list(csv.DictReader((records / Path(rec["links"]["swing_fixcm_csv"]).name).open()))
        self.assertEqual(rec["matrix"]["n_runs"], 30)
        self.assertEqual(rec["matrix"]["swing_fixcm"]["primary_floor"], "12db")
        self.assertEqual(rec["matrix"]["swing_fixcm"]["vcm_frac_of_vdd"], 0.5)
        self.assertEqual(rec["matrix"]["swing_fixcm"]["solver_settings"]["policy"], "DR-006")
        self.assertEqual(len(rows), 15)
        self.assertEqual(list(rows[0]), pvt.FIELDNAMES["swing_fixcm"])
        cmp_ = rec["swing_fixcm_comparison"]
        self.assertEqual((cmp_["points"], cmp_["unmatched"]), (15, []))
        # the mocked follower clips 0.25 V from each rail, the mocked output stage only 0.1 V from it
        self.assertEqual(cmp_["summary"], {"low: input_cm (inconclusive)": 15, "high: input_cm (inconclusive)": 15})
        for point in cmp_["table"]:
            for side in ("low", "high"):
                edge = point[side]
                self.assertEqual(edge["buffer_headroom"]["vout_v"], edge["buffer_edge_v"])
            self.assertIn(point["temp_c"], rec["matrix"]["temps_c"])


class EffectiveBackendTests(unittest.TestCase):
    """Issue #163: the backend is resolved once per invocation as an explicit
    --backend > nonempty $KLT_SIM_BACKEND > batch; empty/unset env falls back."""

    def backend(self, argv, env=None):
        with klt_backend_env(env):
            return pvt.parse_args(argv).backend

    def test_unset_env_falls_back_to_batch(self):
        self.assertEqual(self.backend([]), pvt.DEFAULT_KLT_BACKEND)

    def test_empty_env_falls_back_to_batch(self):
        self.assertEqual(self.backend([], env=""), pvt.DEFAULT_KLT_BACKEND)

    def test_env_selects_local_without_the_cli_flag(self):
        self.assertEqual(self.backend([], env="local"), "local")

    def test_cli_beats_env_in_both_directions(self):
        self.assertEqual(self.backend(["--backend", "batch"], env="local"), "batch")
        self.assertEqual(self.backend(["--backend", "local"], env="batch"), "local")

    def test_check_env_reports_the_effective_backend_and_precedence(self):
        import contextlib
        import io
        from unittest import mock

        out = io.StringIO()
        with klt_backend_env("batch"), \
                mock.patch.object(pvt, "report_tool_status", lambda: 0), \
                mock.patch.object(pvt, "report_pdk", lambda resolve, corners, label: (0, None)), \
                mock.patch.object(pvt, "klt_available", lambda: "/bin/klt"), \
                mock.patch.object(pvt, "klt_version", lambda: "klt-test"), \
                contextlib.redirect_stdout(out):
            rc = pvt.main(["--check-env", "--backend", "local"])  # CLI wins over the batch env
        self.assertEqual(rc, 0)
        text = out.getvalue()
        self.assertIn("klt sim backend: local", text)
        self.assertIn("KLT_SIM_BACKEND='batch'", text)
        self.assertIn("--backend", text)

    def test_check_env_fails_when_klt_is_missing(self):
        import contextlib
        import io
        from unittest import mock

        out = io.StringIO()
        with mock.patch.object(pvt, "report_tool_status", lambda: 0), \
                mock.patch.object(pvt, "report_pdk", lambda resolve, corners, label: (0, None)), \
                mock.patch.object(pvt, "klt_available", lambda: None), \
                contextlib.redirect_stdout(out):
            rc = pvt.check_env()
        self.assertNotEqual(rc, 0)  # klt is required for every analysis now (issue #278)
        self.assertIn("klt     : MISSING", out.getvalue())


class PreValidationTests(unittest.TestCase):
    """Analysis-name and supply-tuple validation errors exit non-zero before
    any tool/PDK check, klt probe, record/snapshot allocation or klt
    submission. Every later stage is armed to fail the test."""

    def refuse(self, argv, env=None):
        import contextlib
        import io
        from unittest import mock

        def fail(stage):
            def _fail(*a, **k):
                raise AssertionError(f"{stage} reached despite the refusal")
            return _fail

        with tempfile.TemporaryDirectory() as d:
            records, snaps = Path(d) / "records", Path(d) / "snaps"
            records.mkdir()
            snaps.mkdir()
            err = io.StringIO()
            with klt_backend_env(env), \
                    mock.patch.object(pvt, "resolve_pdk", fail("PDK resolution")), \
                    mock.patch.object(pvt, "klt_available", fail("klt probe")), \
                    mock.patch.object(pvt, "allocate_record_id", fail("record allocation")), \
                    mock.patch.object(pvt, "run_klt_sim", fail("klt submission")), \
                    mock.patch.object(pvt, "RECORDS_DIR", records), \
                    mock.patch.object(pvt, "SNAPSHOT_DIR", snaps), \
                    contextlib.redirect_stderr(err):
                rc = pvt.main(list(argv))
            self.assertEqual(list(records.iterdir()), [], "refusal wrote record files")
            self.assertEqual(list(snaps.iterdir()), [], "refusal wrote snapshots")
        self.assertNotEqual(rc, 0)
        return err.getvalue()

    def test_unknown_analysis_still_reports_the_pre_guard_error(self):
        err = self.refuse(["--corners", "tt", "--temps", "27", "--analyses", "ac,bogus"])
        self.assertIn("unknown analysis 'bogus'", err)

    def test_duplicate_supply_tuple_still_reports_the_pre_guard_error(self):
        err = self.refuse(["--corners", "tt,tt", "--temps", "27", "--analyses", "ac"])
        self.assertIn("duplicate (process, temperature, supply) tuple", err)

    def test_requested_temperatures_must_form_distinct_finite_keys(self):
        for temps, message in (("27,27.0000004", "duplicate"), ("nan", "nonfinite")):
            with self.subTest(temps=temps):
                self.assertIn(message, self.refuse(["--corners", "tt", "--temps", temps]))


class DefaultKltDispatchTests(unittest.TestCase):
    """Issue #278: without --fleet, the default analyses dispatch ac,tran_sr,dc_swing
    through `klt sim` on the resolved backend; --fleet stays accepted as a no-op."""

    class Pdk(FakePdk):
        variant = "sky130A"
        matches_pin, root, installed_commit = True, Path("/pdk"), "abc"
        pin = {"open_pdks_commit": "abc"}
        own_pin = {"rc_corner": {"choice": "typical"}}

    def run_main(self, argv, env=None, icmr_rows=(), *, root=None):
        """main() to completion against a mocked klt campaign and temporary
        record/snapshot dirs; returns (rc, record, klt_campaigns, configs, snapshot)."""
        import contextlib
        import io
        from unittest import mock

        klt_campaigns, configs = [], []

        def fake_klt_campaign(analyses, pdk, corners, temps, backend, req_dir, log_dir,
                              snapshot_run_dir, results, errors, klt_jobs, klt_reports,
                              supply_mode=pvt.DEFAULT_SUPPLY_MODE, supplies=None, *, config):
            klt_campaigns.append((list(analyses), backend))
            configs.append(config)
            klt_jobs.append({"remote": {"job_id": f"j-{len(klt_campaigns)}"}, "backend": backend})
            if "icmr" in results:
                results["icmr"].extend(icmr_rows)
            return {}

        with tempfile.TemporaryDirectory() as d:
            if root is None:
                root = Path(d) / "repo"
            records, snaps = root / "records", root / "snaps"
            records.mkdir(parents=True)
            snaps.mkdir(parents=True)
            out = io.StringIO()
            patches = [
                *fake_artifact_patches(root), mock.patch.object(pvt, "REPO_ROOT", root),
                mock.patch.object(pvt, "RECORDS_DIR", records),
                mock.patch.object(pvt, "SNAPSHOT_DIR", snaps),
                mock.patch.object(pvt, "resolve_pdk", lambda: self.Pdk()),
                mock.patch.object(pvt, "klt_available", lambda: "/bin/klt"),
                mock.patch.object(pvt, "klt_version", lambda: "klt-test"),
                mock.patch.object(pvt, "git_sha", lambda _r: "abc1234"),
                mock.patch.object(pvt, "run_klt_analyses", fake_klt_campaign),
            ]
            with klt_backend_env(env):
                for p in patches:
                    p.start()
                try:
                    with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
                        rc = pvt.main(list(argv))
                finally:
                    mock.patch.stopall()
            recs = list(records.glob("*.json"))
            rec = json.loads(recs[0].read_text()) if recs else None
            snapshot = root / rec["dut"]["snapshot_path"] if rec else None
        return rc, rec, klt_campaigns, configs, snapshot

    def test_icmr_presence_uses_normalized_keys_in_grid_order(self):
        # Narrow ICMR windows exercise the second phase without a simulation.
        point = {"corner": "tt", "temp_c": 27.0, "icmr_low_v": 0.89, "icmr_high_v": 0.90}
        rows = [dict(point, temp_c=27.0000004, vdd_v=1.80000051), dict(point, corner=" tt ", vdd_v=1.98000049),
                dict(point, temp_c=float("inf"), vdd_v=1.62)]
        args = ["--analyses", "icmr,tran_sr_icmr", "--corners", "tt", "--temps", "27.0000004",
                "--supply-mode", "cartesian", "--supplies", "1.80000049,1.98,1.62"]
        rc, rec, *_ = self.run_main(args, icmr_rows=rows)
        self.assertEqual(rc, 1)
        self.assertEqual(len(rec["errors"]), 2)
        self.assertRegex(rec["errors"][0], "malformed icmr row 3.*nonfinite")
        self.assertEqual(rec["errors"][1], "tran_sr_icmr: no icmr row (failed or absent) for "
                         "tt/27C/1.62V, tt/27C/1.8V -- skipped")

    def test_icmr_slew_report_lookup_normalizes_requested_temperature(self):
        submitted = {}

        def report(req_path, out_dir, backend):
            corners = json.loads(req_path.read_text())["corners"]
            [vdd] = corners["supply_v"]["vdd"]
            submitted[vdd] = corners["temperature_c"]
            wave = write_wave(out_dir.parent / f"wave-{vdd}.json", follower_wave(0.7, 1.2, vdd=vdd))
            unit = {"process": " tt ", "temperature_c": 27.0, "status": "pass",
                    "artifacts": {"waveform": wave}}
            if vdd != 1.98:
                unit["supply_v"] = {"vdd": vdd}
            return {"corners": [unit]}

        rows = [{"corner": "tt", "temp_c": 27.0000004, "vdd_v": v, "icmr_low_v": 0.6, "icmr_high_v": 1.4}
                for v in (1.62, 1.8, 1.98)]
        rows[0].update(icmr_low_v=0.89, icmr_high_v=0.90)  # unusable step still produces a CSV row
        args = ["--analyses", "icmr,tran_sr_icmr", "--backend", "local", "--corners", "tt",
                "--temps", "27.0000004", "--supply-mode", "cartesian"]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "run_klt_sim", report):
            root = Path(d)
            rc, rec, *_ = self.run_main(args, icmr_rows=rows, root=root)
            csv_path = root / "records" / Path(rec["links"]["tran_sr_icmr_csv"]).name
            with csv_path.open(newline="") as f:
                slew_rows = list(csv.DictReader(f))
        self.assertEqual(rc, 1)
        self.assertEqual(rec["tran_sr_icmr_summary"]["points"], 2)
        self.assertEqual(rec["errors"], ["tran-sr-icmr-tt-27C-1.98V: not in the klt response"])
        temps = rec["matrix"]["temps_c"]
        self.assertEqual(temps, [27.0000004])
        self.assertEqual(submitted, {1.8: temps, 1.98: temps})
        self.assertEqual([(float(r["vdd_v"]), int(r["step_usable"]), float(r["temp_c"])) for r in slew_rows],
                         [(1.62, 0, temps[0]), (1.8, 1, temps[0])])

    def test_default_invocation_dispatches_fleet_analyses_via_klt(self):
        rc, rec, klt, _c, _s = self.run_main([])
        self.assertEqual(rc, 0)
        self.assertEqual(klt, [(["ac", "tran_sr", "dc_swing"], "batch")])
        self.assertEqual(rec["matrix"]["execution"]["klt_analyses"], ["ac", "tran_sr", "dc_swing"])
        self.assertEqual(rec["matrix"]["execution"]["local_ngspice_analyses"], [])
        self.assertIs(rec["matrix"]["execution"]["fleet_flag"], False)
        self.assertEqual(rec["matrix"]["execution"]["backend"], "batch")
        self.assertEqual(rec["tools"]["ngspice"], "not invoked (klt/fleet execution)")

    def test_fleet_flag_is_an_accepted_no_op(self):
        rc, rec, klt, _c, _s = self.run_main(["--fleet", "--backend", "batch"])
        self.assertEqual(rc, 0)
        self.assertEqual(klt, [(["ac", "tran_sr", "dc_swing"], "batch")])
        self.assertEqual(rec["matrix"]["execution"]["local_ngspice_analyses"], [])
        self.assertIs(rec["matrix"]["execution"]["fleet_flag"], True)

    def test_backend_local_routes_the_same_analyses_locally_via_klt(self):
        rc, rec, klt, _c, _s = self.run_main(["--backend", "local", "--corners", "tt", "--temps", "27"])
        self.assertEqual(rc, 0)
        self.assertEqual(klt, [(["ac", "tran_sr", "dc_swing"], "local")])
        self.assertEqual(rec["matrix"]["execution"]["backend"], "local")

    def test_missing_klt_fails_before_any_work(self):
        import contextlib
        import io
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            records, snaps = Path(d) / "records", Path(d) / "snaps"
            records.mkdir()
            snaps.mkdir()
            err = io.StringIO()
            with mock.patch.object(pvt, "klt_available", lambda: None), \
                    mock.patch.object(pvt, "RECORDS_DIR", records), \
                    mock.patch.object(pvt, "SNAPSHOT_DIR", snaps), \
                    contextlib.redirect_stderr(err):
                rc = pvt.main([])
            self.assertNotEqual(rc, 0)
            self.assertIn("klt not found on PATH", err.getvalue())
            self.assertEqual(list(records.iterdir()), [], "run wrote record files")
            self.assertEqual(list(snaps.iterdir()), [], "run wrote snapshots")

    def test_campaign_options_travel_in_one_frozen_config(self):
        """Issue #428: main() hands the campaign its CLI options and the captured DUT
        snapshot as one immutable config instead of writing them to module state."""
        cand_bytes = b"* candidate netlist, not the canonical design\n"
        with tempfile.TemporaryDirectory() as d:
            cand = Path(d) / "cand.spice"
            cand.write_bytes(cand_bytes)
            rc, rec, _klt, configs, snapshot = self.run_main(
                ["--netlist", str(cand), "--timeout-s", "42", "--batch-runner-check", "enforce"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(configs), 1)
        cfg = configs[0]
        self.assertIsInstance(cfg, pvt.CampaignConfig)
        self.assertEqual(cfg.dut_path, snapshot)  # the snapshot, never the live --netlist file
        self.assertEqual(snapshot.name, pvt.dut_identity.SNAPSHOT_NAME)
        self.assertEqual(rec["dut"]["sha256"], "sha256:" + hashlib.sha256(cand_bytes).hexdigest())
        self.assertEqual((cfg.timeout_s, cfg.runner_version_check, cfg.export_envelope_dir),
                         (42, "enforce", None))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            cfg.timeout_s = 1200

    def test_refused_or_non_default_main_leaves_nothing_behind(self):
        """The reproduced leak: a main() refused on --export-envelopes used to latch the
        rejected path and its other options into module state."""
        with self.assertRaises(sh.HarnessError):
            pvt.main(["--timeout-s", "42", "--batch-runner-check", "enforce",
                      "--export-envelopes", "/tmp/outside-repo"])
        rc, _rec, _klt, configs, snapshot = self.run_main([])
        self.assertEqual(rc, 0)
        self.assertEqual(configs, [pvt.CampaignConfig(dut_path=snapshot)])
        swing, _body, _tag = klt_request("dc_swing")
        self.assertEqual([m["name"] for m in swing["measurements"]],
                         ["vout_mid_v", "swing_lo_v", "swing_hi_v", "swing_vpp_v"])
        self.assertEqual((swing["options"]["timeout_s"], swing["batch"]["runner_version_check"]), (1200, "warn"))
        with tempfile.TemporaryDirectory() as d:
            rel = pvt.write_klt_response(Path(d), "ac", {"status": "pass"})
            self.assertEqual(rel, f"{pvt.STAGE_REL}/{Path(d).name}/klt-ac-response.json")
            self.assertTrue((Path(d) / "klt-ac-response.json").is_file())


def follower_wave(lo, hi, sr=15e6, k=1e8, vdd=1.8, t_stop=2.2e-6, dt=2e-9, offset=0.0, sr_fall=None,
                  freeze_after_rise=False, tail=0.3, pair=0.2, proxies=True):
    """Synthetic unity-buffer step response: dv/dt = clamp(k*(vin - v + offset), -sr_fall, +sr) with the
    standard 200 ns / 1 ns / 1 us pulse. Large `sr` relative to k*step gives pure linear settling."""
    sr_fall = sr if sr_fall is None else sr_fall
    t0, te, pw = pvt.ICMR_SR_T_DELAY_S, pvt.ICMR_SR_T_EDGE_S, pvt.ICMR_SR_T_PW_S

    def vin(x):
        if x < t0:
            return lo
        if x < t0 + te:
            return lo + (hi - lo) * (x - t0) / te
        if x < t0 + te + pw:
            return hi
        if x < t0 + 2 * te + pw:
            return hi - (hi - lo) * (x - t0 - te - pw) / te
        return lo

    n = int(round(t_stop / dt))
    sub = 20
    ts, vs, ivs = [], [], []
    v = lo
    for i in range(n + 1):
        x = i * dt
        ts.append(x)
        vs.append(v)
        ivs.append(-(5e-6 + 55e-6 + 2e-12 * 0.0))
        for _ in range(sub):
            if freeze_after_rise and x > t0 + te + pw:
                break
            r = k * (vin(x) - v + offset)
            r = max(-sr_fall, min(sr, r))
            v += r * dt / sub
            x += dt / sub
    cols = {"time": ts, "v(out)": vs, "v(inp)": [vin(x) for x in ts], "i(vdd)": ivs}
    if proxies:
        cols.update({"v(xdut.d1)": [vdd - 0.9] * len(ts), "v(xdut.d2)": [vdd - 0.9] * len(ts),
                     "v(xdut.tail)": [tail] * len(ts)})
        cols["v(xdut.d1)"] = [tail + pair] * len(ts)
        cols["v(xdut.d2)"] = [tail + pair] * len(ts)
    return cols


class IcmrAwareSlewTests(unittest.TestCase):
    """Issue #185: ICMR-aware unity-buffer slew diagnostic. Simulator-free."""

    VDD = 1.62

    def step(self, low=0.7168, high=1.1686):
        return pvt.select_icmr_step(self.VDD, low, high)

    # -- amplitude selection -------------------------------------------------
    def test_step_is_standard_stimulus_clipped_to_guarded_window(self):
        s = self.step()
        self.assertTrue(s["usable"])
        self.assertAlmostEqual(s["v_low_v"], 0.7168 + pvt.ICMR_SR_GUARD_V)
        self.assertAlmostEqual(s["v_high_v"], 1.1686 - pvt.ICMR_SR_GUARD_V)
        self.assertFalse(s["same_as_standard"])
        self.assertAlmostEqual(s["std_below_icmr_v"], 0.7168 - 0.3 * self.VDD)
        self.assertEqual(s["std_above_icmr_v"], 0.0)
        self.assertFalse(s["std_inside_icmr"])
        self.assertLessEqual(s["v_high_v"] - s["v_low_v"], 0.4 * self.VDD)

    def test_wide_window_reproduces_the_standard_step(self):
        s = pvt.select_icmr_step(1.8, 0.3, 1.5)
        self.assertTrue(s["usable"] and s["same_as_standard"] and s["std_inside_icmr"])
        self.assertAlmostEqual(s["v_low_v"], 0.54)
        self.assertAlmostEqual(s["v_high_v"], 1.26)

    def test_step_never_leaves_the_guarded_window(self):
        for lo, hi in ((0.6, 1.3), (0.9, 1.5), (0.55, 1.2)):
            s = pvt.select_icmr_step(1.8, lo, hi)
            self.assertTrue(s["usable"])
            self.assertGreaterEqual(s["v_low_v"], lo + pvt.ICMR_SR_GUARD_V - 1e-12)
            self.assertLessEqual(s["v_high_v"], hi - pvt.ICMR_SR_GUARD_V + 1e-12)

    def test_no_useful_step_is_reported_not_clamped(self):
        for lo, hi in ((0.888, 1.024), (0.9, 0.95), (1.0, 0.8), (float("nan"), 1.0)):
            with self.subTest(lo=lo, hi=hi):
                s = pvt.select_icmr_step(1.8, lo, hi)
                self.assertFalse(s["usable"])
                self.assertTrue(s["reason"])
                self.assertTrue(math.isnan(s["v_low_v"]))
        row = pvt.icmr_sr_unusable_row(pvt.select_icmr_step(1.8, 0.888, 1.024), 20.0, 11.0)
        self.assertEqual(row["verdict"], "no_useful_step")
        self.assertEqual(row["step_usable"], 0)
        self.assertTrue(math.isnan(row["fall_sr_claim_v_per_us"]))

    # -- valid slewing --------------------------------------------------------
    def test_slewing_step_yields_a_claim_and_attribution(self):
        s = self.step()
        wave = follower_wave(s["v_low_v"], s["v_high_v"], sr=15e6, sr_fall=14e6, vdd=self.VDD)
        row = pvt.icmr_sr_extract(self.VDD, s, wave, std_fall=11.0, std_rise=20.0)
        self.assertEqual((row["rise_class"], row["fall_class"]), ("slew_limited", "slew_limited"))
        self.assertAlmostEqual(row["fall_sr_peak_v_per_us"], 14.0, delta=0.5)  # the imposed rate
        self.assertLessEqual(row["fall_sr_claim_v_per_us"], row["fall_sr_peak_v_per_us"])  # 20-80 % average
        self.assertGreater(row["fall_sr_claim_v_per_us"], 0.8 * 14.0)
        self.assertAlmostEqual(row["fall_i_load_peak_ua"], 2e-12 * 14e6 * 1e6, delta=2.0)
        self.assertEqual(row["verdict"], "input_range_contributes")
        self.assertAlmostEqual(row["fall_sr_ratio_to_std"], row["fall_sr_claim_v_per_us"] / 11.0)
        self.assertEqual(row["fall_input_headroom_loss"], 0)
        self.assertEqual(set(row) | {"corner", "temp_c", "vdd_v", "elapsed_s"}, set(pvt.FIELDNAMES["tran_sr_icmr"]))

    def test_comparable_slew_is_no_input_range_effect(self):
        s = self.step()
        wave = follower_wave(s["v_low_v"], s["v_high_v"], sr=15e6, sr_fall=11.2e6, vdd=self.VDD)
        row = pvt.icmr_sr_extract(self.VDD, s, wave, std_fall=11.0)
        self.assertEqual(row["verdict"], "no_input_range_effect")

    def test_headroom_loss_proxy_flags_collapsed_tail(self):
        s = self.step()
        wave = follower_wave(s["v_low_v"], s["v_high_v"], vdd=self.VDD, tail=0.05)
        row = pvt.icmr_sr_extract(self.VDD, s, wave, std_fall=11.0)
        self.assertEqual(row["fall_input_headroom_loss"], 1)
        bare = pvt.icmr_sr_extract(self.VDD, s, follower_wave(s["v_low_v"], s["v_high_v"], vdd=self.VDD,
                                                              proxies=False), std_fall=11.0)
        self.assertEqual(bare["fall_input_headroom_loss"], "")
        self.assertTrue(math.isnan(bare["fall_tail_min_v"]))

    # -- invalid measurements never become slew claims ------------------------
    def test_linear_settling_is_not_a_slew_claim(self):
        s = self.step()
        wave = follower_wave(s["v_low_v"], s["v_high_v"], sr=1e9, k=3e7, vdd=self.VDD)  # never rate-limited
        row = pvt.icmr_sr_extract(self.VDD, s, wave, std_fall=11.0)
        self.assertEqual(row["fall_class"], "linear")
        self.assertTrue(math.isnan(row["fall_sr_claim_v_per_us"]))
        self.assertEqual(row["verdict"], "inconclusive")  # a faster linear edge must not read as improved slew
        self.assertGreater(row["fall_sr_avg_v_per_us"], 0)  # the measured average stays visible, unclaimed

    def test_missing_crossing_unsettled_and_unreached_are_invalid(self):
        s = self.step()
        base = follower_wave(s["v_low_v"], s["v_high_v"], vdd=self.VDD)
        t, v = base["time"], list(base["v(out)"])
        # output stuck: no step reached on either edge
        stuck = dict(base, **{"v(out)": [s["v_low_v"]] * len(t)})
        e = pvt.icmr_sr_edge(stuck, s["v_low_v"], s["v_high_v"], pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)
        self.assertEqual(e["class"], "invalid")
        self.assertIn("not reached", e["reason"])
        self.assertTrue(math.isnan(e["sr_claim"]) and math.isnan(e["sr_avg"]))
        # too slow: still moving at the end of the region
        slow = follower_wave(s["v_low_v"], s["v_high_v"], sr=0.2e6, sr_fall=0.2e6, vdd=self.VDD)
        row = pvt.icmr_sr_extract(self.VDD, s, slow, std_fall=11.0)
        self.assertEqual(row["fall_class"], "invalid")
        self.assertEqual(row["verdict"], "inconclusive")
        self.assertTrue(math.isnan(row["fall_sr_claim_v_per_us"]))
        # settled endpoint within tolerance but the 20 % crossing is jumped by a single sample
        jump = dict(base, **{"time": [0.0, 1e-9, 1.0e-6, 1.1e-6, 1.2e-6, 1.201e-6, 1.202e-6, 1.5e-6, 2.0e-6, 2.2e-6],
                             "v(out)": [s["v_low_v"], s["v_low_v"], s["v_high_v"], s["v_high_v"], s["v_high_v"],
                              s["v_high_v"], s["v_low_v"], s["v_low_v"], s["v_low_v"], s["v_low_v"]],
                             "v(inp)": [0.0] * 10, "i(vdd)": [-6e-5] * 10})
        e = pvt.icmr_sr_edge({**jump, **{k: [0.3] * 10 for k in pvt.ICMR_SR_PROXY_NODES}}, s["v_low_v"],
                             s["v_high_v"], pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)
        self.assertIn(e["class"], ("slew_limited", "inconclusive", "linear", "invalid"))  # structurally handled
        # outright non-finite / short / non-monotonic axes
        for bad in ({**base, "time": t[:5], "v(out)": v[:5]}, {**base, "time": t[::-1]}):
            with self.subTest():
                e = pvt.icmr_sr_edge(bad, s["v_low_v"], s["v_high_v"], pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)
                self.assertEqual(e["class"], "invalid")
        nanw = dict(base, **{"v(out)": [float("nan")] * len(t)})
        self.assertEqual(pvt.icmr_sr_edge(nanw, 0.8, 1.1, pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)["class"],
                         "invalid")

    def test_missing_20_80_crossing_is_invalid(self):
        # reaches its endpoint with a coarse sample after the 80 % level was passed in the SAME sample
        # interval as the 20 % level only if monotonic -- craft a non-monotonic dip below the 20 % level
        t = [i * 2e-9 for i in range(1101)]
        lo, hi = 0.8, 1.1
        v = [lo if x < 210e-9 else hi for x in t]  # instantaneous jump: crossings coincide
        w = {"time": t, "v(out)": v, "v(inp)": v, "i(vdd)": [-6e-5] * len(t)}
        e = pvt.icmr_sr_edge(w, lo, hi, pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)
        self.assertNotEqual(e["class"], "slew_limited") if e["class"] == "invalid" else None
        # level never present in the observation region -> missing crossing
        v2 = [hi] * len(t)
        w2 = dict(w, **{"v(out)": v2})
        e2 = pvt.icmr_sr_edge(w2, lo, hi, pvt.ICMR_SR_T_DELAY_S, 1.201e-6, self.VDD)
        self.assertEqual(e2["class"], "invalid")

    def test_unusable_or_missing_reference_never_asserts_attribution(self):
        s = self.step()
        wave = follower_wave(s["v_low_v"], s["v_high_v"], sr=15e6, vdd=self.VDD)
        self.assertEqual(pvt.icmr_sr_extract(self.VDD, s, wave)["verdict"], "no_standard_reference")
        wide = pvt.select_icmr_step(1.8, 0.3, 1.5)
        w = follower_wave(wide["v_low_v"], wide["v_high_v"], sr=15e6, vdd=1.8)
        self.assertEqual(pvt.icmr_sr_extract(1.8, wide, w, std_fall=11.0)["verdict"], "standard_inside_icmr")

    # -- wiring ---------------------------------------------------------------
    def test_request_is_single_unit_with_literal_levels_and_waveforms(self):
        s = self.step()
        req, body, tag = klt_request("tran_sr_icmr", None, self.VDD, ["ss"], (-40.0,), step=s)
        self.assertEqual(tag, "tran-sr-icmr-ss--40C-1.62V")
        self.assertEqual(req["corners"], {"process": ["ss"], "supply_v": {"vdd": [1.62]}, "temperature_c": [-40.0]})
        self.assertTrue(req["options"]["waveforms"])
        self.assertEqual(req["analysis"], {"kind": "tran", "args": pvt.SR_TRAN_ARGS})
        live = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("*"))
        self.assertNotRegex(live, r"\{[A-Za-z_]")
        self.assertIn(f"pulse({s['v_low_v']:.6f} {s['v_high_v']:.6f} 200n 1n 1n 1u 2u)", live)
        self.assertEqual(pvt.body_template("tran_sr_icmr").name, "opamp_tran_sr_icmr.spice.tmpl")
        with self.assertRaises(sh.HarnessError):  # an unusable point never gets a request
            klt_request("tran_sr_icmr", None, self.VDD, ["ss"], (-40.0,),
                        step=pvt.select_icmr_step(1.62, 0.888, 0.95))
        with self.assertRaises(AssertionError):  # nor does a point with no planned step
            klt_request("tran_sr_icmr", None, self.VDD, ["ss"], (-40.0,))

    def test_opt_in_and_standard_analysis_untouched(self):
        self.assertIn("tran_sr_icmr", pvt.KLT_ANALYSES)
        self.assertNotIn("tran_sr_icmr", pvt.DEFAULT_ANALYSES)
        self.assertEqual(pvt.FIELDNAMES["tran_sr"][-3:], ["sr_rise_v_per_us", "sr_fall_v_per_us", "elapsed_s"])
        self.assertEqual(len(pvt.FIELDNAMES["tran_sr_icmr"]), len(set(pvt.FIELDNAMES["tran_sr_icmr"])))
        self.assertEqual(pvt.ICMR_SR_CL_F, float(pvt.CL_F.replace("p", "e-12")))
        self.assertEqual(pvt.ICMR_SR_IBIAS_A, float(pvt.IBIAS_A.replace("u", "e-6")))

    def test_row_from_waveform_artifact_and_failures(self):
        s = self.step()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wf = write_wave(d / "w.json", follower_wave(s["v_low_v"], s["v_high_v"], sr=15e6, vdd=self.VDD))
            row = pvt.tran_sr_icmr_row("ss", -40.0, {"artifacts": {"waveform": wf}, "runtime_s": 3.0},
                                       self.VDD, s, 20.0, 11.0)
            self.assertEqual(set(row), set(pvt.FIELDNAMES["tran_sr_icmr"]))
            with self.assertRaises(sh.HarnessError):
                pvt.tran_sr_icmr_row("ss", -40.0, {"artifacts": {}}, self.VDD, s, 20.0, 11.0)
        summ = pvt.tran_sr_icmr_summary([row])
        self.assertEqual(summ["points"], 1)

    # -- submission (issue #395: capacity waits logged like the main loop) ---
    def _run_icmr_pass(self, run_klt):
        """run_tran_sr_icmr over one usable TT point: run_klt_sim mocked, CAPACITY_* pinned, stderr captured."""
        import contextlib
        import io

        saved = (pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S)
        pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = run_klt, 2, 0
        err = io.StringIO()
        try:
            with tempfile.TemporaryDirectory() as d:
                dd = Path(d)
                (dd / "snap").mkdir()
                (dd / "logs").mkdir()
                results, errors, jobs = {"tran_sr_icmr": []}, [], []
                icmr_rows = [{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.8,
                              "icmr_low_v": 0.3, "icmr_high_v": 1.5}]  # wide window: a usable step
                with contextlib.redirect_stderr(err):
                    pvt.run_tran_sr_icmr(FakeKltPdk(), ["tt"], "batch", dd / "req", dd / "logs",
                                         dd / "snap", results, errors, jobs, [], "paired", None, icmr_rows, [])
        finally:
            pvt.run_klt_sim, pvt.CAPACITY_RETRIES, pvt.CAPACITY_WAIT_S = saved
        return results, errors, err.getvalue()

    def test_capacity_refusal_waits_are_logged_and_final_error_reported(self):
        attempts = []

        def refuse(req_path, out_dir, bk):
            attempts.append(bk)
            raise sh.HarnessError("batch backend failed: ... exceeds BATCH_MAX_CONCURRENT_INSTANCES=8")

        results, errors, err = self._run_icmr_pass(refuse)
        self.assertEqual(attempts, ["batch"] * 3)  # 1 try + 2 capacity retries, all on the fleet
        self.assertEqual(results["tran_sr_icmr"], [])
        self.assertEqual(len(errors), 1)
        self.assertIn("BATCH_MAX_CONCURRENT_INSTANCES", errors[0])
        # issue #395: every wait is announced -- tag, retry count, wait duration
        self.assertEqual(err.count("fleet at capacity"), 2)
        self.assertIn("tran-sr-icmr-tt-27C-1.8V: fleet at capacity, retry 1/2 in 0s", err)
        self.assertIn("tran-sr-icmr-tt-27C-1.8V: fleet at capacity, retry 2/2 in 0s", err)

    def test_unrelated_submit_error_surfaces_on_first_attempt(self):
        attempts = []

        def fail(req_path, out_dir, bk):
            attempts.append(bk)
            raise sh.HarnessError("klt sim died for an unrelated reason")

        results, errors, err = self._run_icmr_pass(fail)
        self.assertEqual(attempts, ["batch"])  # no retry on a non-capacity error
        self.assertEqual(results["tran_sr_icmr"], [])
        self.assertEqual(len(errors), 1)
        self.assertIn("unrelated reason", errors[0])
        self.assertNotIn("fleet at capacity", err)


class KltJobRecordTests(unittest.TestCase):
    """Issue #530: the main pass (run_klt_analyses) and the in-ICMR slew pass
    (run_tran_sr_icmr) persist every accepted `klt sim` response and its
    campaign job entry through one writer, so one campaign's klt_jobs share a
    single nine-field shape and response-path rule. Simulator-free: run_klt_sim
    is mocked and a local simulator subprocess fails the test."""

    TAGS = {"tran_sr": "tran-sr", "tran_sr_icmr": "tran-sr-icmr-tt-27C-1.8V"}
    VARYING = ("tag", "request", "response")  # what tells one pass's entry from the other's
    REMOTE = {"provider": "aws-batch-fleet", "job_id": "klt-sim-000000000000"}
    WARNING = {"code": "nonconvergence", "severity": "warning", "message": "gmin stepping failed"}
    COUNTS = {"by_code": {"nonconvergence": 1}, "by_severity": {"warning": 1}, "corners_with_diagnostics": 1}
    WALL_S = 12.3  # every mocked submit is reported as 12.34 s, rounded to the recorded 0.1 s

    class Pdk(FakePdk):
        variant = "sky130A"
        matches_pin, root, installed_commit = True, Path("/pdk"), "abc"
        pin = {"open_pdks_commit": "abc"}
        own_pin = {"rc_corner": {"choice": "typical"}}

    def _fleet(self, d, reports=None, edit=None):
        """A mocked `klt sim` answering both passes' requests: one passing unit
        per requested point (measurements by request kind, a synthetic waveform
        for the in-ICMR slew deck), run on the fleet. Each report is kept in
        `reports` by tag; `edit(tag, report)` may alter it (a rejected
        response) or raise (a failed submit)."""
        kinds = (("tran-sr-icmr-", "tran_sr_icmr"), ("icmr-", "icmr"), ("tran-sr-", "tran_sr"))

        def run_klt_sim(req_path, _out_dir, _backend):
            req = json.loads(Path(req_path).read_text())
            name = Path(req["netlist"]).name
            kind = next(k for prefix, k in kinds if name.startswith(prefix))
            units = []
            for c in req["corners"]["process"]:
                for t in req["corners"]["temperature_c"]:
                    for v in req["corners"]["supply_v"]["vdd"]:
                        unit = {"process": c, "temperature_c": t, "supply_v": {"vdd": v}, "status": "pass",
                                "runtime_s": 1.5, "diagnostics": [dict(self.WARNING)], "artifacts": {},
                                "measurements": FleetAnalysisTests._measurements(kind, v)}
                        if kind == "tran_sr_icmr":
                            wave = write_wave(Path(d) / f"{name}-wave.json", follower_wave(0.7, 1.2, vdd=v))
                            unit["artifacts"]["waveform"] = wave
                        units.append(unit)
            tag = name[:-len("-body.spice")]
            report = {"status": "pass", "corner_count": len(units), "corners": units,
                      "environment": {"remote": dict(self.REMOTE)},
                      "diagnostic_counts": json.loads(json.dumps(self.COUNTS))}
            if reports is not None:
                reports[tag] = json.loads(json.dumps(report))
            return edit(tag, report) if edit else report
        return run_klt_sim

    def _pass(self, which, d, config=None, log_dir=None, **fleet):
        """One pass against the mocked fleet under `d`; returns (jobs, errors, rows, graded)."""
        import contextlib
        import io

        d = Path(d)
        d.mkdir(parents=True, exist_ok=True)
        log_dir = log_dir or d / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (d / "req").mkdir()
        (d / "snap").mkdir()
        rows, jobs, errors, graded = {which: []}, [], [], []
        icmr_rows = [{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.8, "icmr_low_v": 0.6, "icmr_high_v": 1.3}]
        real, config = pvt._timed_klt_submit, config or pvt.CampaignConfig()

        def timed(req_path, tag, log_dir, backend):
            report, _wall, exc = real(req_path, tag, log_dir, backend)
            return report, self.WALL_S + 0.04, exc

        with mock.patch.object(pvt, "run_klt_sim", self._fleet(d, **fleet)), \
                mock.patch.object(pvt, "_timed_klt_submit", timed), FleetAnalysisTests._armed(self), \
                contextlib.redirect_stderr(io.StringIO()):
            if which == "tran_sr":
                pvt.run_klt_analyses(["tran_sr"], FakeKltPdk(), ["tt"], [27.0], "batch", d / "req", log_dir,
                                     d / "snap", rows, errors, jobs, graded, config=config)
            else:
                pvt.run_tran_sr_icmr(FakeKltPdk(), ["tt"], "batch", d / "req", log_dir, d / "snap", rows,
                                     errors, jobs, graded, "paired", None, icmr_rows, [], config=config)
        return jobs, errors, rows[which], graded

    def _entry(self, tag, response, **override):
        """The job entry both passes must write for the mocked single-unit report."""
        entry = {"tag": tag, "backend": "batch", "status": "pass", "corner_count": 1, "wall_s": self.WALL_S,
                 "remote": dict(self.REMOTE), "diagnostic_counts": json.loads(json.dumps(self.COUNTS)),
                 "request": f"sim/opamp-characterization/netlist-snapshots/snap/{tag}-request.json",
                 "response": response}
        entry.update(override)
        return entry

    def test_one_private_function_writes_every_response_and_job_entry(self):
        """The response write and the job entry each have exactly one call site in
        the runner, in the same private function, and both passes call it."""
        import ast

        def own_calls(fn):
            def walk(node):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                        continue
                    yield child
                    yield from walk(child)
            return [n for n in walk(fn) if isinstance(n, ast.Call)]

        def callee(call):
            func = call.func
            if isinstance(func, ast.Name):
                return func.id, None
            return getattr(func, "attr", None), getattr(getattr(func, "value", None), "id", None)

        functions = {n.name: n for n in ast.parse((EXP / "bin" / "pvt_sweep.py").read_text()).body
                     if isinstance(n, ast.FunctionDef)}
        calls = {name: [callee(c) for c in own_calls(fn)] for name, fn in functions.items()}
        writes = sorted(name for name, cs in calls.items() if ("write_klt_response", None) in cs)
        appends = sorted(name for name, cs in calls.items() if ("append", "klt_jobs") in cs)
        self.assertEqual(writes, ["_record_klt_job"])
        self.assertEqual(appends, writes)
        callers = sorted(name for name, cs in calls.items() if ("_record_klt_job", None) in cs)
        self.assertEqual(callers, ["run_klt_analyses", "run_tran_sr_icmr"])

    def test_both_passes_record_the_same_nine_fields_for_the_same_report(self):
        reports, entries = {}, {}
        for which, tag in self.TAGS.items():
            with self.subTest(pass_name=which), tempfile.TemporaryDirectory() as d:
                jobs, errors, rows, graded = self._pass(which, d, reports=reports)
                self.assertEqual(errors, [])
                self.assertEqual(jobs, [self._entry(tag, f"{pvt.STAGE_REL}/logs/klt-{tag}-response.json")])
                self.assertEqual(json.loads((Path(d) / "logs" / f"klt-{tag}-response.json").read_text()),
                                 reports[tag])
                self.assertEqual([(r["corner"], r["temp_c"], r["vdd_v"]) for r in rows], [("tt", 27.0, 1.8)])
                self.assertEqual([t for t, _r in graded], [tag])
                entries[which] = jobs[0]
        main, in_icmr = entries["tran_sr"], entries["tran_sr_icmr"]
        self.assertEqual(list(main), list(in_icmr))
        self.assertEqual(len(main), 9)
        self.assertEqual({k: v for k, v in main.items() if k not in self.VARYING},
                         {k: v for k, v in in_icmr.items() if k not in self.VARYING})

    def test_an_exported_envelope_is_recorded_by_its_committed_path_in_both_passes(self):
        record_id = "20261217-000000-abc1234-000000"
        reports = {}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = pvt.CampaignConfig(export_envelope_dir=root / "manifests" / "envelopes")
            with mock.patch.object(pvt, "REPO_ROOT", root):
                for which, tag in self.TAGS.items():
                    with self.subTest(pass_name=which):
                        log_dir = root / ".stage" / f"{pvt.ARTIFACT_BENCH}-{record_id}"
                        jobs, errors, _rows, _graded = self._pass(which, root / which, config=config,
                                                                  log_dir=log_dir, reports=reports)
                        response = f"manifests/envelopes/{record_id}-{tag}.klt.json"
                        self.assertEqual(errors, [])
                        self.assertEqual(jobs, [self._entry(tag, response)])
                        self.assertEqual((root / response).read_text(), json.dumps(reports[tag], indent=2) + "\n")
                        self.assertEqual(list(log_dir.glob("klt-*-response.json")), [])  # never into both

    def test_a_rejected_response_is_still_recorded_but_never_graded(self):
        no_provenance = "batch response carries no environment.remote provenance -- refusing"
        cases = [  # (fleet answer, job-entry override, reported error)
            ({"status": "error", "corner_count": 0, "corners": [], "error": {"message": "ngspice exited 1"}},
             {"status": "error", "corner_count": 0}, "klt error: ngspice exited 1"),
            ({"environment": {}}, {"remote": None}, no_provenance),
            (sh.HarnessError("klt sim died"), None, "klt sim died"),
        ]
        for which, tag in self.TAGS.items():
            for answer, override, message in cases:
                with self.subTest(pass_name=which, answer=message), tempfile.TemporaryDirectory() as d:
                    def edit(tag, report, answer=answer):
                        if isinstance(answer, BaseException):
                            raise answer
                        report.update(answer)
                        return report
                    jobs, errors, rows, graded = self._pass(which, d, edit=edit)
                    response = f"{pvt.STAGE_REL}/logs/klt-{tag}-response.json"
                    self.assertEqual(errors, [f"{tag}: {message}"])
                    self.assertEqual((rows, graded), ([], []))
                    if override is None:  # a failed submit carries no response to persist
                        self.assertEqual((jobs, list((Path(d) / "logs").iterdir())), ([], []))
                    else:
                        self.assertEqual(jobs, [self._entry(tag, response, **override)])
                        self.assertTrue((Path(d) / "logs" / f"klt-{tag}-response.json").is_file())

    def test_one_campaign_records_its_main_pass_jobs_before_the_in_icmr_pass(self):
        import contextlib
        import io
        from contextlib import ExitStack

        argv = ["--analyses", "icmr,tran_sr_icmr", "--corners", "tt", "--temps", "27", "--backend", "batch",
                "--export-envelopes", "manifests/envelopes"]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "records").mkdir()
            (root / "snaps").mkdir()
            with ExitStack() as stack:
                for patch in [*fake_artifact_patches(root), FleetAnalysisTests._armed(self), mock.patch.multiple(
                        pvt, REPO_ROOT=root, RECORDS_DIR=root / "records", SNAPSHOT_DIR=root / "snaps",
                        resolve_pdk=self.Pdk, klt_available=lambda: "/bin/klt", klt_version=lambda: "klt-test",
                        git_sha=lambda _r: "abc1234", run_klt_sim=self._fleet(root))]:
                    stack.enter_context(patch)
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    rc = pvt.main(argv)
            rec = json.loads(next((root / "records").glob("*.json")).read_text())
            responses = [(job["response"], (root / job["response"]).is_file()) for job in rec["klt_jobs"]]
        tags = ["icmr-tt", self.TAGS["tran_sr_icmr"]]
        self.assertEqual((rc, rec["errors"]), (0, []))
        self.assertEqual([job["tag"] for job in rec["klt_jobs"]], tags)
        self.assertEqual(list(rec["klt_jobs"][1]), list(rec["klt_jobs"][0]))
        prefix = f"manifests/envelopes/{rec['record_id']}-"
        self.assertEqual(responses, [(f"{prefix}{tag}.klt.json", True) for tag in tags])


class DiagnosticSiblingModuleTests(unittest.TestCase):
    """Issue #432: the three opt-in diagnostics (tran_step, swing_fixcm, tran_sr_icmr)
    are private sibling modules of pvt_sweep.py whose public names the runner
    re-exports, so `pvt.X` keeps resolving for the tests and for the
    spec_from_file_location loaders. The runner keeps the waveform loader, the
    row folds that read waveform artifacts and every `klt sim` submission, and
    hands the siblings the few runner-side values they need (AC-reference join
    key, sweep grid, standard stimulus fractions): a sibling that imported the
    runner would be a cycle, and a sibling that *copied* a runner constant
    would miss a runner-side override."""

    SIBLING_FUNCTIONS = {
        "_pvt_tran_step": ("tran_step_measurements", "step_metrics", "analyze_waveform", "pm_to_overshoot_pct",
                           "tran_step_row", "pm_overshoot_summary"),
        "_pvt_swing_fixcm": ("fixcm_body_subs", "swing_fixcm_measurements", "fixcm_proxy_columns", "fixcm_extract",
                             "swing_fixcm_comparison"),
        "_pvt_tran_sr_icmr": ("icmr_sr_edge", "icmr_sr_verdict", "icmr_sr_extract", "icmr_sr_unusable_row",
                              "tran_sr_icmr_summary"),
    }
    SIBLING_CONSTANTS = {
        "_pvt_tran_step": ("STEP_V", "STEP_PM_TOL_PP"),
        "_pvt_swing_fixcm": ("FIXCM_PRIMARY", "FIXCM_GAIN_FLOORS_DB", "FIXCM_PROXY_NODES"),
        "_pvt_tran_sr_icmr": ("ICMR_SR_GUARD_V", "ICMR_SR_CLASSES", "ICMR_SR_PROXY_NODES"),
    }
    RUNNER_OWNED = ("load_wave", "swing_fixcm_row", "buffer_edge_headroom", "tran_sr_icmr_row", "_icmr_rows_for_slew",
                    "run_tran_sr_icmr", "run_klt_analyses", "_timed_klt_submit", "_record_klt_job")

    def _sibling(self, name):
        import sys
        mod = sys.modules.get(name)
        return mod if mod is not None else _paths.load_module(name, EXP / "bin" / f"{name}.py")

    def test_diagnostic_names_are_reexported_from_the_siblings(self):
        for name, funcs in self.SIBLING_FUNCTIONS.items():
            mod = self._sibling(name)
            for fn in funcs:
                with self.subTest(module=name, name=fn):
                    self.assertIs(getattr(pvt, fn), getattr(mod, fn))
                    self.assertEqual(getattr(pvt, fn).__module__, name)
            for const in self.SIBLING_CONSTANTS[name]:
                with self.subTest(module=name, name=const):
                    self.assertIs(getattr(pvt, const), getattr(mod, const))

    def test_no_sibling_imports_the_runner(self):
        import ast
        for name in self.SIBLING_FUNCTIONS:
            tree = ast.parse((EXP / "bin" / f"{name}.py").read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse(any(a.name == "pvt_sweep" for a in node.names), name)
                elif isinstance(node, ast.ImportFrom):
                    self.assertNotEqual((node.module or "").split(".")[0], "pvt_sweep", name)
            self.assertTrue(all(fn.__module__ == name for fn in (getattr(self._sibling(name), f) for f in self.SIBLING_FUNCTIONS[name])))

    def test_runner_keeps_waveform_io_and_every_klt_submission(self):
        for fn in self.RUNNER_OWNED:
            with self.subTest(name=fn):
                self.assertEqual(getattr(pvt, fn).__module__, pvt.__name__)

    def test_runner_side_values_reach_the_siblings_live(self):
        with mock.patch.object(pvt, "SWING_POINTS", 60):
            sweep = pvt.fixcm_settings()["sweep"]
        self.assertEqual(sweep, f"Vsw 0 {pvt.SWING_END:.8g} {1.0 / 60:.12g} (v(set) = VDD*v(sw))")
        self.assertNotIn(f"{1.0 / 360:.12g}", sweep)  # a copy of the production constant would land here
        with mock.patch.object(pvt, "SR_FRAC_LOW", 0.4), mock.patch.object(pvt, "SR_FRAC_HIGH", 0.6):
            s = pvt.select_icmr_step(1.8, 0.0, 1.8)
            plan = pvt.plan_icmr_steps([{"corner": "tt", "temp_c": 27.0, "vdd_v": 1.8, "icmr_low_v": 0.0,
                                         "icmr_high_v": 1.8}])
        for got, want in ((s["std_low_v"], 0.72), (s["std_high_v"], 1.08),
                          (plan[("tt", 27.0, 1.8)]["std_low_v"], 0.72), (plan[("tt", 27.0, 1.8)]["std_high_v"], 1.08)):
            self.assertAlmostEqual(got, want)
        with mock.patch.object(pvt, "SOLVER_SETTINGS", {"policy": "TEST"}):
            self.assertEqual(pvt.tran_sr_icmr_settings()["solver_settings"], {"policy": "TEST"})
            self.assertEqual(pvt.fixcm_settings()["solver_settings"], {"policy": "TEST"})


class AcIqReconciliationTests(unittest.TestCase):
    REC_ID = "20261113-150556-60489db-8101bf"

    def test_committed_ac_iq_envelope_replays_csv_bench_and_signoff(self):
        env_path = REPO / "manifests" / "envelopes" / f"{self.REC_ID}-ac-iq.klt.json"
        env = json.loads(env_path.read_text())
        rec = json.loads((RECORDS / f"{self.REC_ID}.json").read_text())
        snap = EXP / "netlist-snapshots" / self.REC_ID
        signoff = json.loads((REPO / "manifests" / "sky130-opamp.signoff.json").read_text())

        self.assertEqual((snap / "ac-iq-body.spice").read_text(), (snap / "ac-body.spice").read_text())
        body = (snap / "ac-iq-body.spice").read_text()
        self.assertIn("Cload out 0 2p", body)
        self.assertIn("Vss vss 0 dc 0", body)
        self.assertIn("Iref vdd ibias dc 5u", body)
        self.assertEqual((rec["matrix"]["cl_f"], rec["matrix"]["ibias_a"]), ("2p", "5u"))

        req = json.loads((snap / "ac-iq-request.json").read_text())
        req_meas = {m["name"]: m for m in req["measurements"]}
        self.assertEqual(req_meas["iq_a"]["limits"], {"max": pvt.SPEC_IQ_MAX_A})
        self.assertEqual(req_meas["iq_a"]["spec_row"], "quiescent_power")
        self.assertNotIn("limits", req_meas["pq_w"])

        ac_by_key = {}
        with (RECORDS / f"{self.REC_ID}-ac.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                key = (row["corner"], float(row["temp_c"]), float(row["vdd_v"]))
                self.assertNotIn(key, ac_by_key, f"duplicate AC CSV corner {key}")
                ac_by_key[key] = row
        iq_by_key = {}
        for unit in env["corners"]:
            key = (unit["process"], float(unit["temperature_c"]), float(unit["supply_v"]["vdd"]))
            self.assertNotIn(key, iq_by_key, f"duplicate AC-Iq envelope corner {key}")
            iq_by_key[key] = unit
        self.assertEqual(len(ac_by_key), 15)
        self.assertEqual(set(iq_by_key), set(ac_by_key))

        passed, failed = [], []
        by_cid = {}
        for key, unit in iq_by_key.items():
            ms = {m["name"]: m for m in unit["measurements"]}
            row = ac_by_key[key]
            i_vdd = ms["i_vdd_a"]["value"]
            vdd = ms["vdd_v"]["value"]
            iq_env = ms["iq_a"]["value"]
            pq_env = ms["pq_w"]["value"]
            self.assertLess(i_vdd, 0.0)
            self.assertAlmostEqual(-i_vdd, iq_env, places=12)
            self.assertAlmostEqual(-i_vdd, float(row["iq_a"]), places=12)
            self.assertAlmostEqual(-i_vdd * vdd, float(row["pq_w"]), places=12)
            self.assertLessEqual(abs(pq_env - float(row["pq_w"])) / float(row["pq_w"]), pvt.KLT_VS_PYTHON_REL_TOL)
            expected_status = "pass" if iq_env <= pvt.SPEC_IQ_MAX_A else "fail"
            self.assertEqual(unit["status"], expected_status)
            self.assertEqual(ms["iq_a"]["status"], expected_status)
            (passed if expected_status == "pass" else failed).append(unit["corner_id"])
            by_cid[unit["corner_id"]] = (iq_env, float(row["pq_w"]), expected_status)

        self.assertEqual((len(passed), len(failed)), (2, 13))
        self.assertEqual(env["metrics"]["sim__corner__failed_count"], len(failed))
        self.assertEqual((env["status"], env["passed"], env["failed"]), ("fail", 2, 13))
        self.assertEqual(by_cid["ss/1.620V/-40C"][2], "pass")
        self.assertAlmostEqual(by_cid["ss/1.620V/-40C"][0], 6.42433e-5, places=10)
        self.assertEqual(by_cid["tt/1.800V/27C"][2], "fail")
        self.assertAlmostEqual(by_cid["tt/1.800V/27C"][0], 6.57449e-5, places=10)
        self.assertEqual(by_cid["ss/1.620V/125C"][2], "fail")
        self.assertLess(by_cid["ss/1.620V/125C"][1], 117.0e-6)
        self.assertEqual(by_cid["ff/1.980V/125C"][2], "fail")
        self.assertAlmostEqual(by_cid["ff/1.980V/125C"][0], 6.66284e-5, places=10)
        self.assertAlmostEqual(by_cid["ff/1.980V/125C"][1], 131.924232e-6, places=10)

        item5 = next(it for it in signoff["items"] if it["id"] == 5)
        citation = env_path.relative_to(REPO).as_posix()
        ac_iq_cit = next(c for c in item5["citations_graded"] if c["citation"] == citation)
        self.assertEqual((ac_iq_cit["status"], ac_iq_cit["reason"], ac_iq_cit["rows"]),
                         ("unmet", "check_failed", ["quiescent_power"]))
        self.assertIn(ac_iq_cit["citation"], item5["detail"]["failed_citations"])
        self.assertIn("quiescent_power", item5["detail"]["failed_rows"])

    def test_missing_ac_iq_companion_fails_without_zero_current_row(self):
        ac_unit = {
            "values": {"gain_dc_db": 65.8, "gbw_hz": 2.25e7, "phase_at_gbw_rad": math.radians(-114.6)},
            "status": "pass",
            "runtime_s": 1.0,
        }
        for bad_iq in (
            None,
            {"values": {}, "status": "pass", "runtime_s": 1.0},
            {"values": {"i_vdd_a": float("nan")}, "status": "pass", "runtime_s": 1.0},
        ):
            with self.subTest(bad_iq=bad_iq), self.assertRaises(sh.HarnessError):
                pvt.ac_row("tt", 27.0, ac_unit, 1.8, bad_iq)

        def fake_klt(req_path, _out_dir, _bk):
            req = json.loads(Path(req_path).read_text())
            is_iq = req["netlist"].startswith("ac-iq")
            units = []
            for corner, temp, vdd in (("ss", -40.0, 1.62), ("tt", 27.0, 1.8)):
                if is_iq and corner == "tt":
                    continue
                meas = ([{"name": "i_vdd_a", "value": -6.42433e-5}] if is_iq else [
                    {"name": "gain_dc_db", "value": 66.0},
                    {"name": "gbw_hz", "value": 2.2e7},
                    {"name": "phase_at_gbw_rad", "value": math.radians(-114.0)},
                ])
                units.append({
                    "process": corner, "temperature_c": temp, "supply_v": {"vdd": vdd},
                    "status": "pass", "runtime_s": 1.0, "diagnostics": [], "measurements": meas,
                })
            return {"status": "pass", "corner_count": len(units), "corners": units,
                    "environment": {"remote": {"job_id": "test"}}}

        with tempfile.TemporaryDirectory() as d, mock.patch.object(pvt, "run_klt_sim", fake_klt):
            dd = Path(d)
            (dd / "snap").mkdir()
            (dd / "logs").mkdir()
            results, errors, jobs = {"ac": []}, [], []
            pvt.run_klt_analyses(["ac"], FakeKltPdk(), ["ss", "tt"], [-40.0, 27.0], "batch",
                                 dd / "req", dd / "logs", dd / "snap", results, errors, jobs, [])
        self.assertEqual([(r["corner"], r["temp_c"]) for r in results["ac"]], [("ss", -40.0)])
        self.assertGreater(results["ac"][0]["iq_a"], 0.0)
        self.assertTrue(any("missing Iq companion unit" in e and "tt-27C" in e for e in errors))


class OutputSwingEnvelopeTests(unittest.TestCase):
    """The committed output-swing evidence (issue #358): the request snapshot,
    the cited envelope, the record and the signoff record agree."""

    REC_ID = "20261223-184343-56ebede1-329804"
    BASE_ID = "20261113-150556-60489db-8101bf"  # the campaign of record for the other six graded rows
    LIMITS = {"swing_lo_v": {"max": pvt.SPEC_SWING_LOW_MAX_V}, "swing_hi_v": {"min": pvt.SPEC_SWING_HIGH_MIN_V},
              "swing_vpp_v": {"min": pvt.SPEC_SWING_VPP_MIN_V}}

    def setUp(self):
        self.snap = EXP / "netlist-snapshots" / self.REC_ID
        self.env = json.loads((REPO / "manifests" / "envelopes" / f"{self.REC_ID}-dc-swing.klt.json").read_text())
        self.rec = json.loads((RECORDS / f"{self.REC_ID}.json").read_text())

    def test_request_snapshot_grades_the_ratified_row_on_a_matching_runner(self):
        req = json.loads((self.snap / "dc-swing-request.json").read_text())
        self.assertEqual(req["measurements"], pvt.swing_measurements())
        self.assertEqual(req["batch"], {"runner_version_check": "enforce", "capacity_wait_s": 600})
        self.assertIn("Bmid inp_mid 0 V = v(inp) - 0.5*v(vdd)", (self.snap / "dc-swing-body.spice").read_text())
        job, = self.rec["klt_jobs"]
        remote = job["remote"]
        self.assertEqual(job["response"], f"manifests/envelopes/{self.REC_ID}-dc-swing.klt.json")
        self.assertEqual((remote["runner_klt_version"], remote["client_klt_version"], remote["runner_compatibility"]),
                         ("0.10.0", "0.10.9", "match"))
        self.assertEqual(remote["runner_request_features"],
                         {"required": ["slope_band"], "missing": [], "status": "supported"})
        self.assertEqual((self.rec["errors"], self.rec["matrix"]["n_failed"]), ([], 0))
        # the harness revision is a pushed, clean commit: neither marker is appended
        self.assertEqual(self.rec["git"]["sha"], "56ebede1")
        base = json.loads((RECORDS / f"{self.BASE_ID}.json").read_text())
        self.assertEqual(self.rec["dut"]["sha256"], base["dut"]["sha256"])  # one DUT for all nine citations

    def test_envelope_carries_limits_and_spec_row_at_every_corner(self):
        self.assertEqual((self.env["corner_count"], self.env["passed"], self.env["failed"], self.env["errored"]),
                         (15, 3, 12, 0))
        rollup = {m["name"]: m for m in self.env["measurements"]}
        self.assertEqual(sorted(rollup), ["swing_hi_v", "swing_lo_v", "swing_vpp_v", "vout_mid_v"])
        self.assertIsNone(rollup["vout_mid_v"]["limits"])  # the sanity card stays ungraded
        for name, limits in self.LIMITS.items():
            self.assertEqual((rollup[name]["limits"], rollup[name]["spec_row"], rollup[name]["status"]),
                             (limits, "output_swing", "fail"), name)
        worst = {name: rollup[name]["worst_case"] for name in self.LIMITS}
        self.assertEqual(worst["swing_lo_v"], {"corner_id": "fs/1.800V/-40C", "value": 0.276276806454689,
                                               "margin": -0.204276806454689})
        self.assertEqual(worst["swing_hi_v"], {"corner_id": "ss/1.620V/-40C", "value": 1.202946043924207,
                                               "margin": -0.26105395607579296})
        # the ratified row's own binding corner: 0.943 Vpp against the 1.392 Vpp span
        self.assertEqual(worst["swing_vpp_v"], {"corner_id": "ss/1.620V/-40C", "value": 0.9431173421308399,
                                                "margin": -0.44888265786916004})
        self.assertEqual(sorted(c["corner_id"] for c in self.env["corners"] if c["status"] == "pass"),
                         ["ff/1.980V/125C", "sf/1.800V/125C", "tt/1.800V/125C"])
        reports = {"swing_lo_v": "y_lo", "swing_hi_v": "y_hi", "swing_vpp_v": "y_span"}
        for c in self.env["corners"]:
            by = {m["name"]: m for m in c["measurements"]}
            self.assertEqual(sorted(by), sorted(rollup), c["corner_id"])
            for name, report in reports.items():
                bound = self.LIMITS[name]
                met = by[name]["value"] <= bound["max"] if "max" in bound else by[name]["value"] >= bound["min"]
                self.assertEqual((by[name]["unit"], by[name]["status"]), ("V", "pass" if met else "fail"),
                                 (c["corner_id"], name))
                band = by[name]["slope_band"]
                self.assertEqual((band["x"], band["y"], band["anchor"], band["report"]),
                                 ("v(inp_mid)", "v(out)", 0.0, report), c["corner_id"])
                self.assertEqual((band["min_slope"], band["max_slope"]), (pvt.SWING_SLOPE_MIN, pvt.SWING_SLOPE_MAX))
                # the run ends where the slope leaves the band, never at a sweep end
                self.assertEqual((band["edge_lo_at"], band["edge_hi_at"]), ("band", "band"), c["corner_id"])
                self.assertAlmostEqual(by[name]["value"], band[report], places=12)
            self.assertAlmostEqual(by["swing_vpp_v"]["value"], by["swing_hi_v"]["value"] - by["swing_lo_v"]["value"],
                                   places=12)
            self.assertEqual(c["status"], "pass" if all(m["status"] == "pass" for m in c["measurements"]) else "fail",
                             c["corner_id"])

    def test_csv_reproduces_the_campaign_of_record_and_the_record_joins_both_rules(self):
        def rows(record_id):
            with (RECORDS / f"{record_id}-dc-swing.csv").open(newline="") as f:
                return [{k: v for k, v in r.items() if k != "elapsed_s"} for r in csv.DictReader(f)]
        # same DUT and fleet toolchain: swing_row()'s reduction is bit-for-bit the earlier campaign's
        self.assertEqual(rows(self.REC_ID), rows(self.BASE_ID))
        grading = self.rec["spec_row_grading"]
        self.assertEqual(sorted(grading["rows"]), ["output_swing"])  # a dc_swing-only campaign
        self.assertFalse(grading["all_graded_rows_present"])
        # the gap reasons are the harness's free text at the record's revision; the row set is what counts
        # this record predates DR-008's ratification, so it lists cmrr as ungraded too
        self.assertEqual(sorted(grading["ungraded_rows"]), sorted((*pvt.ITEM5_UNGRADED_ROWS, "cmrr")))
        row = grading["rows"]["output_swing"]
        self.assertEqual((row["status"], row["graded_measurement_points"]), ("fail", 45))
        self.assertEqual(row["binding"],
                         {"envelope": "dc-swing", "measurement": "swing_vpp_v", "corner_id": "ss/1.620V/-40C",
                          "value": 0.9431173421308399, "margin": -0.44888265786916004, "unit": "V"})
        conv = grading["swing_convention"]
        self.assertEqual((conv["tolerance_steps"], conv["points"], conv["agrees"]),
                         (pvt.SWING_CONVENTION_TOL_STEPS, 15, True))
        self.assertLessEqual(conv["max_edge_delta_steps"], pvt.SWING_CONVENTION_TOL_STEPS)
        # the native run lies inside swing_row()'s at every corner: low edge never lower, high edge never higher
        self.assertTrue(all(e["swing_lo_v"] >= 0 and e["swing_hi_v"] <= 0 and e["swing_vpp_v"] <= 0
                            for e in conv["table"]))
        replay = pvt.spec_row_grading([("dc-swing", self.env)], {"dc_swing": [
            dict(r, temp_c=float(r["temp_c"]), vdd_v=float(r["vdd_v"]),
                 **{k: float(r[k]) for k in ("vout_min_v", "vout_max_v", "vpp_v")}) for r in rows(self.REC_ID)]})
        self.assertEqual(replay["swing_convention"], conv)  # the committed block is what the harness recomputes
        self.assertEqual(replay["rows"]["output_swing"], row)

    def test_manifest_and_signoff_record_grade_the_row_as_failed_not_gap(self):
        manifest = json.loads((REPO / "manifests" / "sky130-opamp.json").read_text())
        [cite] = [c for c in manifest["evidence"]["5"] if c.get("rows") == ["output_swing"]]
        self.assertEqual(cite["file"], f"manifests/envelopes/{self.REC_ID}-dc-swing.klt.json")
        self.assertEqual(cite["content_hash"], self.env["provenance"]["input"]["content_hash"])
        self.assertEqual([r for r in manifest["spec_rows"]["5"] if r["id"] == "output_swing"],
                         [{"id": "output_swing"}])
        signoff = json.loads((REPO / "manifests" / "sky130-opamp.signoff.json").read_text())
        item5 = next(it for it in signoff["items"] if it["id"] == 5)
        self.assertEqual(item5["detail"]["failed_rows"], ["output_swing", "quiescent_power", "slew_rate"])
        self.assertEqual([g["id"] for g in item5["detail"]["declared_gaps"]],
                         ["item5_pinned_reproduction", "input_referred_noise", "psrr", "input_referred_offset", "area"])
        self.assertEqual(item5["detail"]["uncovered_rows"], [])
        citation = next(c for c in item5["citations_graded"] if c["citation"] == cite["file"])
        self.assertEqual((citation["rows"], citation["status"], citation["reason"]),
                         (["output_swing"], "unmet", "check_failed"))
        table = next(r for r in signoff["spec_rows"] if r["id"] == "output_swing")
        self.assertEqual((table["state"], table["verdict"], table["gap"]), ("graded", "fail", None))
        self.assertEqual(sorted(s["measurement"] for s in table["sources"]), sorted(self.LIMITS))
        # klt's row table binds on the smallest RELATIVE margin: the low edge, not the span
        self.assertEqual(table["worst"], {"corner_id": "fs/1.800V/-40C", "value": 0.276276806454689,
                                          "margin": -0.204276806454689,
                                          "relative_margin": -0.204276806454689 / pvt.SPEC_SWING_LOW_MAX_V})
        self.assertEqual(len(item5["citations_graded"]), 11)  # nine of campaign 20261113 / dc-swing, plus the two CMRR envelopes of issue #361


if __name__ == "__main__":
    unittest.main()
