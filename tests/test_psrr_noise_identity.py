"""Simulator-free tests: PSRR/noise campaigns bind to one immutable DUT snapshot (#151)."""

import contextlib
import csv
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

import _paths
from _paths import EXP, REPO
import dut_identity as di

m = _paths.load_module("psrr_noise_sweep", EXP / "bin" / "psrr_noise_sweep.py")

LIVE_ORIG = (REPO / di.CURRENT_NETLIST_REL).read_text()


def sha(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fake_payload(kind="noise"):
    measurements = []
    if kind == "noise":
        measurements = [{"name": f"en_k{k:03d}", "value": 20e-9} for k in m.FLOOR_WINDOW_IDX]
        measurements.append({"name": "en_floor", "value": 20e-9})
    return {"status": "pass", "corner_count": 1, "passed": 1, "failed": 0, "errored": 0,
            "corners": [{"process": "tt", "temperature_c": 27.0, "supply_v": {"vdd": 1.8},
                         "status": "pass", "measurements": measurements, "diagnostics": [],
                         "corner_id": "tt/1.800V/27C", "artifacts": {}}],
            "environment": {"engine_version": "fake"}}


def without_artifacts(payload):
    """The response with each corner's artifact references removed."""
    payload = deepcopy(payload)
    for corner in payload["corners"]:
        corner.pop("artifacts", None)
    return payload


def run_validate(root, *flags):
    """(exit status, report) of the configured ``dut_identity.py validate`` command."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = di.main(["validate", "--repo-root", str(root), *flags])
    return rc, buf.getvalue()


class Repo:
    """A temp repo with the live netlist, and the sweep module repointed at it."""

    def __init__(self, test):
        self.tmp = Path(tempfile.mkdtemp(prefix="psrr-id-"))
        test.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.live = self.tmp / di.CURRENT_NETLIST_REL
        self.live.parent.mkdir(parents=True)
        self.live.write_text(LIVE_ORIG)
        self.exp = self.tmp / "sim" / "opamp-characterization"
        self.records = self.exp / "records"
        self.snaps = self.exp / "netlist-snapshots"
        self.records.mkdir(parents=True)
        for name, val in (("REPO_ROOT", self.tmp), ("RECORDS_DIR", self.records),
                          ("SNAPSHOT_DIR", self.snaps), ("DESIGN_NETLIST", self.live)):
            p = mock.patch.object(m, name, val)
            p.start()
            test.addCleanup(p.stop)
        for name, val in (("git_sha", lambda root: "abc1234"), ("klt_version", lambda: "fake")):
            p = mock.patch.object(m, name, val)
            p.start()
            test.addCleanup(p.stop)
        # Issue #240: never reach the real broker or write under the real manifests/ tree.
        stage_root = self.tmp / ".stage"

        def stage_dir(bench, run_id):
            d = stage_root / f"{bench}-{run_id}"
            d.mkdir(parents=True, exist_ok=True)
            return d

        for name, val in (("preflight", lambda: ["klt"]), ("klt_command", lambda: ["klt"]),
                          ("stage_dir", stage_dir),
                          ("store", lambda b, r, s, k: (self.tmp / "manifests" / f"{b}-{r}.manifest.json",
                                                         self.tmp / "x.summary.md"))):
            p = mock.patch.object(m.artifact_store, name, val)
            p.start()
            test.addCleanup(p.stop)
        p = mock.patch.object(m.shutil, "which", lambda t: f"/usr/bin/{t}")
        p.start()
        test.addCleanup(p.stop)

    def campaign(self):
        return self.records.glob("*-psrr-noise.json")


class SubmissionTests(unittest.TestCase):
    def run_sweep(self, repo, fake, extra=(), stderr=None):
        with mock.patch.object(m, "run_klt", fake), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(stderr if stderr is not None else io.StringIO()):
            return m.main(["--backend", "local", "--corners", "tt", "--temps", "27", *extra])

    def test_live_edit_after_capture_cannot_change_any_submitted_bench(self):
        repo = Repo(self)
        seen = []

        def fake(req_path, outdir, backend):
            if not seen:   # mutate the live design after capture, before/while submitting
                repo.live.write_text(LIVE_ORIG + "\n* edited mid-campaign\n")
            req = json.loads(Path(req_path).read_text())
            body = Path(req["netlist"])
            text = body.read_text()
            self.assertIn('.include "opamp_core.spice"', text)
            self.assertNotIn("design/netlist", text)
            seen.append((body.parent, sha(body.parent / "opamp_core.spice")))
            return 0, fake_payload(req["analysis"]["kind"]), ""

        self.assertEqual(self.run_sweep(repo, fake), 0)
        self.assertEqual(len(seen), 3)
        meta_path, = repo.campaign()
        meta = json.loads(meta_path.read_text())
        self.assertEqual({h for _, h in seen}, {meta["dut"]["sha256"]})
        self.assertEqual(len({d for d, _ in seen}), 1)
        self.assertEqual(meta["dut"]["sha256"], "sha256:" + hashlib.sha256(LIVE_ORIG.encode()).hexdigest())
        self.assertNotEqual(sha(repo.live), meta["dut"]["sha256"])
        # requests, bodies, DUT retained with no returned deck artifacts
        snap = repo.tmp / meta["dut"]["snapshot_path"]
        for tag in ("psrr-vdd", "psrr-vss", "noise"):
            self.assertTrue((snap.parent / f"{tag}.spice").is_file())
            self.assertTrue((snap.parent / f"{tag}.request.json").is_file())
        rc, out = run_validate(repo.tmp)
        self.assertEqual(rc, 0, out)                           # historical integrity survives the edit
        self.assertIn(f"{meta_path.name}: OK PSRR/noise DUT snapshot", out)

    def test_envelopes_omit_workstation_paths_and_keep_worker_provenance(self):
        client = "/workstation/bin/ngspice"
        worker = "/fleet/bin/ngspice"
        for host in ("local", "worker", None):
            repo = Repo(self)
            payload = fake_payload()
            env = payload["environment"]
            env["engine_build"] = {"binary_sha256": "a" * 64}
            if host is not None:
                env["engine_host"] = host
            if host == "worker":
                env.update(ngspice_binary=worker, client_ngspice_binary=client,
                           remote={"job_id": "j-1", "worker_environment": {
                               "simulator": {"selected_path": worker, "version_banner": "ngspice-47"},
                               "pdk": {"root": "/fleet/pdk", "stamp_sha256": "b" * 64}}})
            else:
                env["ngspice_binary"] = client
            expected = deepcopy(payload)
            for key in ("ngspice_binary", "client_ngspice_binary"):
                expected["environment"].pop(key, None)
            if host == "worker":
                worker_env = expected["environment"]["remote"]["worker_environment"]
                worker_env["simulator"].update(selected_path=None, selected_path_scope="external")
                worker_env["pdk"].update(root=None, root_scope="external")
            for extra, destination in [(["--export-envelopes", "envelopes"], repo.tmp / "envelopes"),
                                       ([], repo.records)]:
                with self.subTest(host=host, export=bool(extra)):
                    backend = "batch" if host == "worker" else "local"
                    rc = self.run_sweep(repo, lambda *args: (0, payload, ""),
                                        ["--backend", backend, "--benches", "noise", *extra])
                    self.assertEqual(rc, 0)
                    envelope, = destination.glob("*-noise.klt.json")
                    self.assertEqual(json.loads(envelope.read_text()), expected)
                    self.assertNotIn(worker, envelope.read_text())
                    self.assertNotIn("/fleet/pdk", envelope.read_text())
                    if host == "worker":
                        meta_path = sorted(repo.campaign())[-1]
                        remote = json.loads(meta_path.read_text())["benches"]["noise"]["backend_remote"]
                        self.assertIsNone(remote["worker_environment"]["simulator"]["selected_path"])
                        self.assertIsNone(remote["worker_environment"]["pdk"]["root"])

    def test_envelope_references_survive_deletion_of_the_simulation_directory(self):
        for extra in ([], ["--export-envelopes", "envelopes"]):
            with self.subTest(export=bool(extra)):
                repo = Repo(self)
                scratch = Path(tempfile.mkdtemp(prefix="klt-out-"))
                self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
                payload = fake_payload()
                corner = payload["corners"][0]
                (scratch / "corner.cir").write_text("* deck\n")
                (scratch / "ngspice.log").write_text("log\n")
                corner["artifacts"] = {"log": str(scratch / "ngspice.log"), "raw": None,
                                       "waveform": None, "deck": str(scratch / "corner.cir")}
                manifest = repo.tmp / "manifests" / "noise.manifest.json"
                manifest.parent.mkdir(exist_ok=True)

                def store(bench, run_id, stage, klt):
                    manifest.write_text(json.dumps({"entries": [
                        {"name": f"sim/.work/.stage/x/{p.name}", "uri": f"artifact:evidence/r/{p.stem}"}
                        for p in sorted(stage.iterdir())]}))
                    return manifest, repo.tmp / "x.summary.md"

                with mock.patch.object(m.artifact_store, "store", store):
                    rc = self.run_sweep(repo, lambda *args: (0, payload, ""),
                                        ["--benches", "noise", *extra])
                self.assertEqual(rc, 0)
                shutil.rmtree(scratch)
                destination = repo.tmp / "envelopes" if extra else repo.records
                envelope, = destination.glob("*-noise.klt.json")
                refs = json.loads(envelope.read_text())["corners"][0]["artifacts"]
                self.assertEqual(set(refs), {"log", "raw", "waveform", "deck"})
                self.assertIsNone(refs["raw"])
                self.assertEqual(refs["log"], "artifact:evidence/r/noise-tt_1.800V_27C")
                self.assertTrue((repo.tmp / refs["deck"]).is_file(), refs["deck"])
                self.assertFalse(Path(refs["deck"]).is_absolute())
                self.assertNotIn(str(scratch), envelope.read_text())

    def test_noise_response_must_cover_requested_pvt_points_once_in_any_order(self):
        tt = fake_payload()["corners"][0]
        ff = dict(tt, process="ff", supply_v={"vdd": 1.98}, corner_id="ff/1.980V/27C")
        missing_ff = "missing ('ff', 1.98, 27.0)"
        cases = [
            ("reordered", [ff, tt], []),
            ("omitted", [tt], [missing_ff]),
            ("empty", [], [missing_ff, "missing ('tt', 1.8, 27.0)"]),
            ("duplicate", [tt, tt], [missing_ff, "duplicate ('tt', 1.8, 27.0)"]),
            ("wrong supply", [tt, dict(ff, supply_v={"vdd": 1.8})],
             [missing_ff, "unexpected ('ff', 1.8, 27.0)"]),
            ("wrong temperature", [tt, dict(ff, temperature_c=27.25)],
             [missing_ff, "unexpected ('ff', 1.98, 27.25)"]),
            ("missing voltage", [tt, dict(ff, supply_v={})],
             [missing_ff, "corner 2 has incomplete PVT coordinates"]),
        ]
        for case, points, errors in cases:
            for options in ([], ["--allow-errors", "--export-envelopes", "envelopes"]):
                with self.subTest(case=case, options=options):
                    repo = Repo(self)
                    payload = dict(fake_payload(), corners=points, passed=len(points), corner_count=len(points))
                    stderr = io.StringIO()
                    rc = self.run_sweep(repo, lambda *args: (0, payload, ""),
                                        ["--backend", "batch", "--benches", "noise", "--corners", "tt,ff",
                                         *options], stderr=stderr)
                    if errors:
                        self.assertNotEqual(rc, 0)
                        for message in errors:
                            self.assertIn(message, stderr.getvalue())
                        self.assertFalse([p for p in repo.records.iterdir() if p.is_file()])
                        self.assertFalse(list(repo.snaps.glob("*")))
                        self.assertFalse(list((repo.tmp / "envelopes").glob("*")))
                    else:
                        self.assertEqual(rc, 0, stderr.getvalue())
                        meta, = repo.campaign()
                        grade = json.loads(meta.read_text())["benches"]["noise"]
                        self.assertEqual((grade["status"], grade["passed"]), ("pass", 2))

    def test_passing_backend_without_floor_is_a_measurement_error(self):
        repo = Repo(self)
        record = EXP / "records/20261030-050623-0fa5c15-950b9f-noise.klt.json"
        payload = json.loads(record.read_text())

        def submit(*args):
            return 0, payload, ""

        args = ["--backend", "batch", "--benches", "noise", "--corners", "tt,ff,ss,sf,fs",
                "--temps=-40,27,125"]
        self.assertEqual(self.run_sweep(repo, submit, args), 1)
        self.assertFalse(list(repo.campaign()))
        self.assertEqual(self.run_sweep(repo, submit, [*args, "--allow-errors"]), 1)
        meta_path, = repo.campaign()
        bench = json.loads(meta_path.read_text())["benches"]["noise"]
        self.assertEqual((bench["status"], bench["passed"], bench["failed"], bench["errored"]),
                         ("error", 0, 0, 15))
        diagnostic = bench["floor_diagnostic"]
        self.assertEqual(diagnostic["klt_vs_python"]["reported_points"], 0)
        self.assertEqual(diagnostic["comparison"],
                         {"reference_v_rthz": 30e-9, "within": 0, "above": 0, "unverified": 15})
        with (repo.tmp / bench["csv"]).open() as csv_file:
            self.assertEqual([r["status"] for r in csv.DictReader(csv_file)], ["error"] * 15)
        raw = json.loads((repo.tmp / bench["envelope"]).read_text())
        self.assertEqual((raw["status"], raw["passed"], raw["errored"]), ("pass", 15, 0))
        self.assertEqual(without_artifacts(raw)["corners"], without_artifacts(payload)["corners"])

    def test_disagreeing_and_invalid_floors_are_distinct_from_backend_failures(self):
        repo = Repo(self)
        record = REPO / "manifests/envelopes/20261119-030444-02cc663-b6d61e-noise.klt.json"
        payload = json.loads(record.read_text())
        for status, value in [("pass", 1e-9), ("fail", -1e-9)]:
            corner = next(c for c in payload["corners"] if c["status"] == status)
            floor = next(item for item in corner["measurements"] if item["name"] == "en_floor")
            floor["value"] = value
        rc = self.run_sweep(repo, lambda *args: (3, payload, ""),
                            ["--backend", "batch", "--benches", "noise", "--allow-errors",
                             "--corners", "tt,ff,ss,sf,fs", "--temps=-40,27,125"])
        self.assertEqual(rc, 1)
        meta_path, = repo.campaign()
        bench = json.loads(meta_path.read_text())["benches"]["noise"]
        self.assertEqual((bench["status"], bench["passed"], bench["failed"], bench["errored"]),
                         ("error", 3, 10, 2))
        self.assertEqual(bench["floor_diagnostic"]["comparison"],
                         {"reference_v_rthz": 30e-9, "within": 3, "above": 10, "unverified": 2})
        self.assertEqual(without_artifacts(json.loads((repo.tmp / bench["envelope"]).read_text())),
                         without_artifacts(payload))
        with (repo.tmp / bench["csv"]).open() as csv_file:
            statuses = [r["status"] for r in csv.DictReader(csv_file)]
        self.assertEqual((statuses.count("pass"), statuses.count("fail"), statuses.count("error")), (3, 10, 2))

    def test_verified_floor_comparison_does_not_fail_campaign(self):
        repo = Repo(self)
        payload = fake_payload()
        baseline = payload["corners"][0]
        tt = dict(baseline, temperature_c=-40.0, corner_id="tt/1.800V/-40C")
        ss = dict(tt, process="ss", supply_v={"vdd": 1.62}, corner_id="ss/1.620V/-40C")
        for corner, floor in [(tt, 30e-9), (ss, 30.49e-9)]:
            corner["measurements"] = [
                dict(measurement, value=floor) for measurement in baseline["measurements"]
            ]
        payload.update(corner_count=2, passed=2, corners=[tt, ss])
        stderr = io.StringIO()
        rc = self.run_sweep(repo, lambda *args: (0, payload, ""),
                            ["--benches", "noise", "--corners", "tt,ss", "--temps=-40"], stderr=stderr)
        self.assertEqual(rc, 0)
        self.assertIn("(diagnostic): within=1 above=1 unverified=0", stderr.getvalue())
        meta_path, = repo.campaign()
        bench = json.loads(meta_path.read_text())["benches"]["noise"]
        self.assertEqual((bench["status"], bench["passed"], bench["failed"], bench["errored"]),
                         ("pass", 2, 0, 0))
        diagnostic = bench["floor_diagnostic"]
        self.assertTrue(diagnostic["klt_vs_python"]["agrees"])
        self.assertEqual(diagnostic["comparison"],
                         {"reference_v_rthz": 30e-9, "within": 1, "above": 1, "unverified": 0})
        with (repo.tmp / bench["csv"]).open() as csv_file:
            self.assertEqual([(r["status"], r["en_floor_deck_nv_rthz"]) for r in csv.DictReader(csv_file)],
                             [("pass", "30"), ("pass", "30.49")])
        self.assertEqual(without_artifacts(json.loads((repo.tmp / bench["envelope"]).read_text())),
                         without_artifacts(payload))

    def test_failure_writes_no_record_and_no_orphan_snapshot(self):
        repo = Repo(self)
        self.assertEqual(self.run_sweep(repo, lambda *a: (1, None, "boom")), 1)
        self.assertEqual(list(repo.campaign()), [])
        self.assertEqual(list(repo.snaps.glob("*")) if repo.snaps.exists() else [], [])

    def test_export_destination_is_checked_before_submission(self):
        repo = Repo(self)
        destination = repo.tmp / "envelopes.json"
        destination.write_text("existing file")
        submit = mock.Mock()
        rc = self.run_sweep(repo, submit, ["--benches", "noise", "--export-envelopes", destination.name])
        self.assertEqual(rc, 1)
        submit.assert_not_called()
        self.assertEqual(destination.read_text(), "existing file")
        self.assertFalse(list(repo.records.glob("*.json")))
        self.assertFalse(list(repo.snaps.glob("*")))

    def test_late_export_collision_rolls_back_only_this_campaign(self):
        repo = Repo(self)
        destination = repo.tmp / "envelopes"
        destination.mkdir()

        def submit(req_path, outdir, backend):
            # An export target appears after preflight, for the second bench.
            snapshot = Path(json.loads(req_path.read_text())["netlist"]).parent
            rid = snapshot.name.removesuffix("-psrr-noise")
            (destination / f"{rid}-noise.klt.json").write_text("existing envelope")
            return 0, fake_payload(), ""

        rc = self.run_sweep(repo, submit, ["--benches", "psrr_vdd,noise", "--export-envelopes", "envelopes"])
        self.assertEqual(rc, 1)
        existing, = destination.iterdir()
        self.assertEqual(existing.read_text(), "existing envelope")
        self.assertFalse([p for p in repo.records.iterdir() if p.is_file()])
        self.assertFalse(list(repo.snaps.glob("*")))

    def test_partial_envelope_write_discards_campaign(self):
        repo = Repo(self)
        write_new = m.write_new

        def write(path, text):
            if path.name.endswith("-noise.klt.json"):
                path.write_text(text[:10])
                raise OSError("disk full")
            return write_new(path, text)

        with mock.patch.object(m, "write_new", side_effect=write):
            rc = self.run_sweep(repo, lambda *args: (0, fake_payload(), ""),
                                ["--benches", "psrr_vdd,noise", "--export-envelopes", "envelopes"])
        self.assertEqual(rc, 1)
        self.assertFalse(list((repo.tmp / "envelopes").iterdir()))
        self.assertFalse([p for p in repo.records.iterdir() if p.is_file()])
        self.assertFalse(list(repo.snaps.glob("*")))

    def test_dry_run_leaves_records_tree_untouched(self):
        repo = Repo(self)
        called = []
        rc = self.run_sweep(repo, lambda *a: called.append(a), ["--dry-run"])
        self.assertEqual((rc, called), (0, []))
        self.assertEqual(list(repo.campaign()), [])
        self.assertFalse(repo.snaps.exists())


class ValidateTests(unittest.TestCase):
    def good(self):
        repo = Repo(self)
        with mock.patch.object(m, "run_klt", lambda p, o, b: (0, fake_payload(), "")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(m.main(["--backend", "local", "--corners", "tt", "--temps", "27"]), 0)
        meta_path, = repo.campaign()
        meta = json.loads(meta_path.read_text())
        return repo, meta_path, meta, repo.tmp / meta["dut"]["snapshot_path"]

    def check(self, repo):
        out = {}
        for p in di.psrr_noise_records(repo.tmp):
            out[p.name] = di.psrr_noise_problems(p, repo.tmp)
        (_, problems), = out.values()
        return problems

    def test_intact_verifies(self):
        repo, *_ = self.good()
        self.assertEqual(self.check(repo), [])

    def test_corrupt_and_missing_snapshot_rejected(self):
        repo, _, _, snap = self.good()
        snap.write_text("* tampered\n")
        self.assertTrue(any("corrupted" in p for p in self.check(repo)))
        snap.unlink()
        self.assertTrue(any("missing" in p for p in self.check(repo)))

    def test_body_referencing_live_dut_rejected(self):
        repo, _, _, snap = self.good()
        body = snap.parent / "noise.spice"
        body.write_text(body.read_text().replace('"opamp_core.spice"', '"../../../design/netlist/opamp_core.spice"'))
        self.assertTrue(any("noise.spice" in p and "not the DUT snapshot" in p for p in self.check(repo)))

    def test_missing_rendered_body_or_request_rejected(self):
        repo, _, _, snap = self.good()
        (snap.parent / "psrr-vss.spice").unlink()
        self.assertTrue(any("psrr_vss" in p for p in self.check(repo)))
        (snap.parent / "noise.request.json").unlink()
        self.assertTrue(any("bench noise" in p for p in self.check(repo)))

    def test_legacy_record_unverified_not_inferred(self):
        repo, meta_path, meta, _ = self.good()
        del meta["dut"]
        meta_path.write_text(json.dumps(meta))
        self.assertEqual(di.psrr_noise_problems(meta_path, repo.tmp), (di.UNVERIFIED, []))
        for flags, expected in (((), 0), (("--require-verified",), 1)):
            rc, out = run_validate(repo.tmp, *flags)
            self.assertEqual(rc, expected, out)
            self.assertIn(f"{meta_path.name}: UNVERIFIED legacy PSRR/noise record", out)

    def test_validation_record_checks(self):
        repo, _, _, snap = self.good()
        d = snap.parent.parent / "vrid-psrr-noise-validation"
        d.mkdir()
        dut = di.capture_dut(repo.live, d, repo.tmp)
        (d / "noise.spice").write_text('.include "opamp_core.spice"\n')
        (d / "a.request.json").write_text("{}")
        rec = {"record_id": "vrid", "dut": dut,
               "runs": {"a": {"request": {"netlist": "../netlist-snapshots/vrid-psrr-noise-validation/noise.spice"}}}}
        p = repo.records / "vrid-psrr-noise-validation.json"
        p.write_text(json.dumps(rec))
        self.assertEqual(di.psrr_noise_problems(p, repo.tmp), (di.VERIFIED, []))
        rec["runs"]["a"]["request"]["netlist"] = "../testbench/noise.cir"
        p.write_text(json.dumps(rec))
        self.assertTrue(di.psrr_noise_problems(p, repo.tmp)[1])


class CommittedStateTests(unittest.TestCase):
    def test_committed_psrr_noise_records_validate(self):
        rc, out = run_validate(REPO)
        self.assertEqual(rc, 0, out)
        self.assertIn(": OK PSRR/noise DUT snapshot", out)


if __name__ == "__main__":
    unittest.main()
