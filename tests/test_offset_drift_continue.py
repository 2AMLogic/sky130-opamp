"""Simulator-free tests for sim/offset-capability/bin/offset_drift_continue.py
(issue #196): the PE1-first continuation of the offset-drift screen, under the
amendment's pins and under the operator's version acceptance of 2026-12-25."""
import contextlib
import copy
import io
import json
import math
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _paths
import dut_identity
from _paths import REPO

BIN = REPO / "sim" / "offset-capability" / "bin"
op = _paths.load_module("offset_probe", BIN / "offset_probe.py")
od = _paths.load_module("offset_drift", BIN / "offset_drift.py")
oc = _paths.load_module("offset_drift_continue", BIN / "offset_drift_continue.py")

# The operator's 2026-12-06 ruling names this revision of the amendment.
OPERATOR_SHA = "sha256:3f177e4781e48eea73a4ec918e244f93e4725a0ee40ee65fb215d58fcaed8dfc"
AMD = oc.load_amendment()
CAMP = oc.load_campaign()
ORIG = od.load_plan()
PINNED = oc.pinned_provenance(AMD)                 # the original image: runner 0.5.0, ngspice 46
ACC = oc.load_acceptance()                         # the operator's 2026-12-25 ruling, as committed
ACCEPTED = oc.continuation_provenance(AMD, ACC)    # the continuation jobs: runner 0.10.0, ngspice 47
SEED = AMD["sample_ids"]["seed"]
IDS = [f"{SEED}/{i}" for i in range(100)]
REFERENCE_RECORDS = [v["record_id"] for v in AMD["pinned_identities"]["reference_records"].values()]
LABEL = CAMP["label"]
PROBE = "PE1_env_replay"            # the amendment's name for the PE1 probe
PE1_RECORD = ACC["accepted_pe1"]["record_id"]      # the exact replay the ruling accepted
OK_HEADROOM = {"ok": True, "observed_at": "2026-12-23T14:00:00Z", "instance_count": 6, "instance_cap": 50,
               "vcpus_in_use": 96, "vcpus_reserved": 96, "vcpu_budget": 224,
               "admission_status": "admitted", "admission_reason": None}
NO_HEADROOM = dict(OK_HEADROOM, ok=False, instance_count=9, admission_status="capacity_refused",
                   admission_reason="9 instance(s) already running + 1 requested exceeds ...")


SNAPSHOT = ("dut-drift196/opamp_core.spice", "dut-drift196/offset_dc.spice")
SHALLOW = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=REPO, capture_output=True,
                         text=True).stdout.strip() == "true"


def seed_original(tmp):
    """The accepted original B0_ref / P0 / B1 records and the DUT snapshot, copied into a temp ledger."""
    for rid in REFERENCE_RECORDS:
        for ext in ("request.json", "summary.json", "klt.json"):
            shutil.copy(oc.RECORDS / f"{rid}.{ext}", Path(tmp) / f"{rid}.{ext}")
    for rel in SNAPSHOT:
        (Path(tmp) / rel).parent.mkdir(exist_ok=True)
        shutil.copy(oc.RECORDS / rel, Path(tmp) / rel)


def seed_records(tmp, record_ids):
    """Copy attempts (request, report and summary) into a temp ledger."""
    for rid in record_ids:
        for ext in ("request.json", "summary.json", "klt.json"):
            shutil.copy(oc.RECORDS / f"{rid}.{ext}", Path(tmp) / f"{rid}.{ext}")


def seed_pe1(tmp):
    """The recorded PE1 attempt (the exact replay the ruling accepted), copied into the temp ledger."""
    seed_records(tmp, [PE1_RECORD])


def seeded_names(with_pe1=False):
    return sorted([f"{rid}.{ext}" for rid in REFERENCE_RECORDS + ([PE1_RECORD] if with_pe1 else [])
                   for ext in ("request.json", "summary.json", "klt.json")] + list(SNAPSHOT))


class FakeFleet:
    """Stands in for `klt sim` on the pinned client: PE1 returns the accepted B1
    sample, a batch returns REF's realization plus ``drift_fn``, with REF's seeds.
    ``runner``, ``engine`` and ``dut`` are what the fleet image reports."""

    def __init__(self, records, ref, drift_fn=lambda i, T, V: 0.0, runner=PINNED["runner_klt_version"],
                 engine=PINNED["engine_version"],
                 dut=dut_identity.sha256_file(oc.RECORDS / SNAPSHOT[0]).removeprefix("sha256:")):
        self.records, self.ref, self.drift_fn, self.runner = Path(records), ref, drift_fn, runner
        self.engine, self.dut = engine, dut
        self.calls, self.n = [], 0
        self.fail_calls = set()        # 1-based call numbers returning no report
        self.mutators = []             # callables(payload, req, n) -> payload

    def payload(self, req):
        mc = req["monte_carlo"]
        T, V, n = req["corners"]["temperature_c"][0], req["corners"]["supply_v"]["vdd"][0], mc["n"]
        ref, b1 = self.ref["accepted"]["B0_ref"]["samples"], self.ref["accepted"]["B1"]["samples"]
        corners = []
        for i in range(n):
            sid = f"{mc['seed']}/{i}"
            r = ref[sid]
            vos = b1[sid]["vos_v"] if (T, V) == (-40.0, 1.62) else r["vos_v"] + self.drift_fn(i, T, V)
            corners.append({
                "corner_id": f"tt_mm/{V:.3f}V/{T:g}C/mc{i}", "process": "tt_mm", "supply_v": {"vdd": V},
                "temperature_c": T, "status": "pass",
                "measurements": [{"name": "vos_inp", "value": op.VCM + vos},
                                 {"name": "out_lo", "value": 0.0}, {"name": "out_hi", "value": 1.8}],
                "monte_carlo": {"sample_index": i, "seed": r["seed"], "process_seed": r["process_seed"],
                                "mismatch_seed": r["mismatch_seed"]}})
        return {"status": "pass", "corners": corners,
                "environment": {"monte_carlo": {"n": n, "seed": mc["seed"], "vary": "mismatch"},
                                "engine": "ngspice", "engine_version": self.engine,
                                "models_lib_sha256": PINNED["models_lib_sha256"],
                                "netlist_sha256": PINNED["netlist_sha256"],
                                "netlist_closure": [
                                    {"path": "sim/offset-capability/records/dut-drift196/offset_dc.spice",
                                     "sha256": PINNED["netlist_sha256"]},
                                    {"path": "sim/offset-capability/records/dut-drift196/opamp_core.spice",
                                     "sha256": self.dut}],
                                "remote": {"job_id": f"job{self.n}", "runner_klt_version": self.runner}}}

    def __call__(self, req, label, backend, extra):
        self.n += 1
        self.calls.append((req, extra["drift"]["step"], extra["drift"]["attempt"], extra.get("headroom")))
        rid = f"r{self.n:03d}-{label}"
        payload = None if self.n in self.fail_calls else self.payload(req)
        for m in self.mutators:
            if payload is not None:
                payload = m(payload, req, self.n)
        (self.records / f"{rid}.klt.json").write_text(json.dumps(payload) + "\n")
        meta = {"record_id": rid, "bench": "offset", **extra, "exit_code": 0 if payload else 1,
                "stderr": "" if payload else "batch backend failed: 9 instance(s) already running + 1 "
                                          "requested exceeds BATCH_MAX_CONCURRENT_INSTANCES=8"}
        (self.records / f"{rid}.summary.json").write_text(json.dumps(meta))


class Clock:
    """Advances only when the driver sleeps, so a bounded wait is instant."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def preflight(tmp, acceptance=None):
    """Without a version-acceptance record: the amendment's pins apply."""
    return oc.preflight(AMD, CAMP, records=Path(tmp), acceptance=acceptance)


def run_plan(fleet, tmp, headroom=lambda: dict(OK_HEADROOM), acceptance=None, log=None, **kw):
    pre = preflight(tmp, acceptance)
    clock = Clock()
    return oc.execute(pre["plan"], CAMP, pre["reference"], LABEL, None, submit=fleet, records=Path(tmp),
                      log=log or (lambda *_: None), headroom=headroom, sleep=clock.sleep, clock=clock, **kw)


def _indepsample(i, T, V):
    """A condition sample drawn independently of REF (realizations NOT held constant)."""
    import random
    return random.Random(i * 31 + int(T) * 7 + int(V * 100)).gauss(0, 8.6e-3)


# ------------------------------------------------------------ committed plan --

class CommittedRecords(unittest.TestCase):
    def test_amendment_is_the_revision_the_operator_approved(self):
        self.assertEqual(dut_identity.sha256_file(oc.AMENDMENT_PATH), OPERATOR_SHA)
        self.assertEqual(CAMP["amendment"]["sha256"], OPERATOR_SHA)

    def test_campaign_ceilings_are_the_amendment_ceilings(self):
        bc, c = AMD["budget_ceilings"], CAMP["ceilings"]
        self.assertEqual(c["max_attempts_per_step"], bc["max_attempts_per_condition_batch"])
        self.assertEqual(c["max_attempts_probe"], bc["max_attempts_probe"])
        self.assertEqual(c["max_requests"], bc["max_requests"])
        self.assertEqual(c["max_sample_runs_including_retries"], bc["max_sample_runs_including_retries"])
        self.assertEqual((c["max_requests"], c["max_sample_runs_including_retries"]), (8, 602))
        self.assertEqual(CAMP["sequence"], [PROBE, "B2", "B3", "B4"])
        self.assertEqual(CAMP["g0"]["result"], "headroom for one more 16-vCPU instance")
        self.assertLess(CAMP["g0"]["running_instances"], CAMP["g0"]["required_below"])

    def test_preflight_passes_on_the_committed_tree(self):
        pre = preflight(oc.RECORDS)
        self.assertEqual(pre["problems"], [])
        plan = pre["plan"]
        self.assertEqual([s["step"] for s in plan["sequence"]], [PROBE, "B2", "B3", "B4"])
        self.assertEqual([s["n"] for s in plan["sequence"]], [1, 100, 100, 100])
        self.assertEqual(plan["budget"], {"max_attempts_per_logical_batch": 2, "max_attempts_probe": 2,
                                          "max_requests": 8})
        conds = {s["step"]: (plan["conditions"][s["condition"]]["temperature_c"],
                             plan["conditions"][s["condition"]]["vdd_v"]) for s in plan["sequence"]}
        self.assertEqual(conds, {PROBE: (-40.0, 1.62), "B2": (-40.0, 1.98), "B3": (125.0, 1.62),
                                 "B4": (125.0, 1.98)})
        self.assertEqual(pre["reference"]["netlist"], "dut-drift196/offset_dc.spice")
        self.assertEqual(pre["reference"]["dut"]["sha256"], ORIG["dut"]["sha256"])

    def test_reference_is_the_accepted_original_jobs_at_the_pinned_provenance(self):
        ref = oc.load_reference(AMD, ORIG, "drift196", oc.RECORDS)
        self.assertEqual(ref["problems"], [])
        for key, pin in (("B0_ref", "B0_ref_accepted"), ("P0_replay", "P0_replay_accepted"), ("B1", "B1_accepted")):
            acc = ref["accepted"][key]
            self.assertEqual(acc["record_id"], AMD["pinned_identities"]["reference_records"][pin]["record_id"])
            self.assertEqual(acc["provenance"]["job_id"], AMD["pinned_identities"]["reference_records"][pin]["job_id"])
        self.assertEqual(oc.provenance_problems(ref["accepted"]["B1"]["provenance"], PINNED), [])
        self.assertAlmostEqual(ref["ref_sigma_mv"], 7.560, places=3)
        self.assertEqual(ref["b1_stats"]["verdict"], "FAIL_SCREEN")
        self.assertAlmostEqual(ref["b1_stats"]["sigma_mv"], 1.006, places=3)
        self.assertEqual([round(x, 3) for x in ref["b1_stats"]["sigma_ci_mv"]], [0.883, 1.169])

    def test_requests_are_the_accepted_b1_request_except_the_corner(self):
        b1 = json.loads((oc.RECORDS / f"{REFERENCE_RECORDS[2]}.request.json").read_text())
        pre = preflight(oc.RECORDS)
        reqs = {s["step"]: od.build_step_request(pre["plan"], s, pre["reference"]["netlist"])
                for s in pre["plan"]["sequence"]}
        for name, req in reqs.items():
            # identical to the accepted B1 request outside the corner and the sample count
            self.assertEqual({k: v for k, v in req.items() if k not in ("batch", "corners", "monte_carlo")},
                             {k: v for k, v in b1.items() if k not in ("batch", "corners", "monte_carlo")}, name)
            # the one submit-side addition: the host-rule capacity wait, stripped before upload
            self.assertEqual(req["batch"], {**b1["batch"], "capacity_wait_s": op.BATCH_CAPACITY_WAIT_S}, name)
            self.assertEqual({k: v for k, v in req["monte_carlo"].items() if k != "n"},
                         {k: v for k, v in b1["monte_carlo"].items() if k != "n"})
            self.assertEqual({k: v for k, v in req["corners"].items() if k not in ("supply_v", "temperature_c")},
                             {"process": ["tt_mm"]})
        for name in ("B2", "B3", "B4"):
            self.assertEqual({k: v for k, v in reqs[name].items() if k != "corners"},
                             {k: v for k, v in reqs["B2"].items() if k != "corners"})
        self.assertEqual(reqs[PROBE]["monte_carlo"]["n"], 1)
        self.assertEqual(reqs[PROBE]["corners"], b1["corners"])
        self.assertEqual({n: (r["corners"]["temperature_c"], r["corners"]["supply_v"]) for n, r in reqs.items()},
                         {PROBE: ([-40.0], {"vdd": [1.62]}), "B2": ([-40.0], {"vdd": [1.98]}),
                          "B3": ([125.0], {"vdd": [1.62]}), "B4": ([125.0], {"vdd": [1.98]})})

    def test_preflight_refuses_a_changed_amendment_or_live_design(self):
        camp = copy.deepcopy(CAMP)
        camp["amendment"]["sha256"] = "sha256:" + "0" * 64
        probs = oc.preflight(AMD, camp, records=oc.RECORDS, acceptance=None)["problems"]
        self.assertTrue(any("amendment" in p for p in probs), probs)
        camp = copy.deepcopy(CAMP)
        camp["ceilings"]["max_requests"] = 9
        probs = oc.preflight(AMD, camp, records=oc.RECORDS, acceptance=None)["problems"]
        self.assertTrue(any("max_requests" in p for p in probs), probs)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for rel in SNAPSHOT:
                (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(oc.RECORDS / rel, tmp / rel)
            tmp.joinpath("dut-drift196", "offset_dc.spice").write_text(".include opamp_core.spice\n")
            probs = oc.preflight(AMD, CAMP, records=tmp, repo=tmp, acceptance=None)["problems"]
            self.assertTrue(any("bench netlist" in p for p in probs), probs)
            self.assertFalse(any("DUT snapshot" in p for p in probs), probs)


class CommittedContinuation(unittest.TestCase):
    """The committed continuation ledger, recomputed from the raw records."""

    COMMITTED_GAP = "20261223-135839-drift-drift196c-933b68.drift.json"
    B2_REFUSED = ("20261225-202229-offset-drift196c-B2-448cb6", "20261225-202310-offset-drift196c-B2-r2-1443c2")
    FINAL_RECORD = "20261225-214523-drift-drift196c-7076d2.drift.json"
    RESULT_RECORD = "offset-drift-continuation-196-20261225.md"
    HEADROOM_STOPS = ("20261225-204254-drift-drift196c-0f9ded", "20261225-205835-drift-drift196c-a704d3",
                      "20261225-211427-drift-drift196c-ed4a2c", "20261225-212941-drift-drift196c-8627e1",
                      "20261225-214523-drift-drift196c-7076d2")

    def _as_committed(self, rep, committed):
        """The recomputed report restricted to the keys of the record written on
        2026-12-23, before `dut_sha256` was echoed from the netlist closure.
        `label`, `dut`, `stopped_at` and `stop_reason` are added by the `run`
        path, not by the report itself."""
        rep = copy.deepcopy(rep)
        for p in rep["provenance"].values():
            p.pop("dut_sha256", None)
        self.assertEqual(set(committed) - set(rep), {"label", "dut", "stopped_at", "stop_reason"})
        self.assertEqual(committed["stop_reason"], "provenance_pinned")
        mine = {k: rep[k] for k in committed if k in rep}
        self.assertEqual(mine, {k: committed[k] for k in mine})

    def test_without_a_ruling_the_recorded_pe1_is_the_committed_capability_gap(self):
        with tempfile.TemporaryDirectory() as tmp:          # the ledger as it stood on 2026-12-23: PE1 only
            seed_original(tmp)
            seed_pe1(tmp)
            pre = preflight(tmp)                            # no version-acceptance record
            rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(tmp))
        committed = json.loads((oc.RECORDS / self.COMMITTED_GAP).read_text())
        self._as_committed(rep, committed)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual(rep["pairing_evidence"]["failed_items"], ["pe1_replay", "provenance_pinned"])
        self.assertTrue(rep["pe1"]["seed_equal"])
        self.assertEqual(rep["pe1"]["vos_diff_uv"], 0.0)
        self.assertEqual(rep["pe1"]["provenance_problems"], [
            "runner_klt_version '0.10.0' differs from the pinned '0.5.0'",
            "engine_version '47' differs from the pinned '46'"])
        self.assertEqual(rep["step_status"], {"PE1_env_replay": "ACCEPTED", "B2": "PENDING", "B3": "PENDING",
                                              "B4": "PENDING"})
        self.assertEqual((rep["accounting"]["requests_submitted"], rep["accounting"]["sample_runs"]), (1, 1))
        self.assertEqual(rep["conditions_measured"], [])
        self.assertIsNone(rep["verdicts"])
        hr = rep["accounting"]["attempts"]["PE1_env_replay"][0]["headroom"]
        self.assertEqual((hr["instance_count"], hr["admission_status"]), (6, "admitted"))
        self.assertEqual(rep["b1"]["verdict"], "FAIL_SCREEN")
        self.assertIsNone(rep["version_acceptance"])
        self.assertEqual(rep["provenance_pins"], {"reference_records": PINNED, "continuation_jobs": PINNED})
        self.assertEqual(rep["provenance"]["PE1_env_replay"]["dut_sha256"],
                         AMD["pinned_identities"]["dut"]["opamp_core_sha256"].removeprefix("sha256:"))
        self.assertTrue(oc.is_capacity_refusal({"stderr": "9 instance(s) already running + 1 requested exceeds "
                                                          "BATCH_MAX_CONCURRENT_INSTANCES=8"}))
        self.assertFalse(oc.is_capacity_refusal({"stderr": "klt sim exit 1: no JSON report on stdout"}))

    def test_under_the_ruling_the_recorded_pe1_is_accepted(self):
        pre = preflight(oc.RECORDS, ACC)
        self.assertEqual(pre["problems"], [])
        rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, oc.RECORDS)
        self.assertTrue(rep["pe1"]["ok"])
        self.assertEqual(rep["pe1"]["provenance_problems"], [])
        self.assertEqual((rep["pe1"]["record_id"], rep["pe1"]["job_id"]),
                         (PE1_RECORD, ACC["accepted_pe1"]["job_id"]))
        self.assertEqual(rep["pairing_evidence"]["failed_items"], [])
        self.assertEqual(rep["accounting"]["attempts"]["PE1_env_replay"][0]["record_id"], PE1_RECORD)
        self.assertEqual(rep["provenance_pins"], {"reference_records": PINNED, "continuation_jobs": ACCEPTED})
        va = rep["version_acceptance"]
        self.assertEqual(va["record"], oc.ACCEPTANCE_PATH.name)
        self.assertEqual(va["change"], {"runner_klt_version": {"from": "0.5.0", "to": "0.10.0"},
                                        "engine_version": {"from": "46", "to": "47"}})
        self.assertEqual(va["operator_ruling"], ACC["operator_ruling"])
        self.assertIn("does not show that device mismatch draws match", va["limitation"])
        self.assertEqual(rep["b1"]["verdict"], "FAIL_SCREEN")
        self.assertAlmostEqual(rep["b1"]["sigma_mv"], 1.006, places=3)

    def test_b2_s_two_attempts_are_recorded_fleet_capacity_refusals(self):
        """B2 (2026-12-25): both attempts were refused by the fleet's vCPU budget
        before launch, on headroom reads whose preview said ``admitted``."""
        metas = [json.loads((oc.RECORDS / f"{rid}.summary.json").read_text()) for rid in self.B2_REFUSED]
        self.assertEqual([(m["drift"]["step"], m["drift"]["attempt"]) for m in metas], [("B2", 1), ("B2", 2)])
        self.assertEqual(metas[0]["git_sha"], metas[1]["git_sha"])
        self.assertRegex(metas[0]["git_sha"], r"^[0-9a-f]{40}$")
        for m in metas:
            self.assertEqual((m["client_klt_version"], m["exit_code"]), ("klt 0.7.0", 1))
            self.assertEqual(m["drift"]["version_acceptance"], oc.ACCEPTANCE_PATH.name)
            hr = m["headroom"]
            self.assertEqual((hr["problems"], hr["instance_count"], hr["admission_status"]), ([], 7, "admitted"))
            self.assertGreater(hr["vcpus_in_use"] + hr["vcpus_reserved"], hr["vcpu_budget"])
            self.assertIn("exceeds BATCH_MAX_VCPU=224", m["stderr"])
            self.assertIsNone(json.loads((oc.RECORDS / f"{m['record_id']}.klt.json").read_text()))
        first, second = (json.loads((oc.RECORDS / f"{rid}.request.json").read_text()) for rid in self.B2_REFUSED)
        self.assertEqual(first, second)                    # the retry was the identical request
        pre = preflight(oc.RECORDS, ACC)
        rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, oc.RECORDS)
        self.assertEqual(rep["step_status"]["B2"], "FAILED_BATCH")
        self.assertEqual([a["failure_kind"] for a in rep["accounting"]["attempts"]["B2"]],
                         ["capacity_refusal"] * 2)
        self.assertEqual(rep["accounting"]["capacity_refusals"], 2)
        self.assertIn("B2", rep["conditions_not_measured"])
        self.assertFalse(oc.headroom_ok(metas[0]["headroom"]))   # what let them through is now no room
        self.assertFalse(oc.headroom_ok(metas[1]["headroom"]))

    @unittest.skipIf(SHALLOW, "a shallow checkout (the signoff workflow) does not hold the commit the summaries name")
    def test_the_commit_the_b2_summaries_name_holds_the_decision_record(self):
        """The decision record was committed before any submission: the `git_sha`
        both B2 summaries carry already contains it, and it is an ancestor of HEAD."""
        sha = json.loads((oc.RECORDS / f"{self.B2_REFUSED[0]}.summary.json").read_text())["git_sha"]
        rec = subprocess.run(["git", "cat-file", "-e",
                              f"{sha}:sim/offset-capability/records/{oc.ACCEPTANCE_PATH.name}"], cwd=REPO, capture_output=True)
        self.assertEqual(rec.returncode, 0, rec.stderr)
        first = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", str(oc.ACCEPTANCE_PATH)],
                               cwd=REPO, capture_output=True, text=True).stdout.split()
        self.assertEqual(first, [sha])                      # that commit is the one that added the record

    def test_committed_ledger_recomputes_to_the_final_record(self):
        with tempfile.TemporaryDirectory() as tmp:          # the ledger as this PR leaves it: PE1 and B2's two refusals
            seed_original(tmp)
            seed_pe1(tmp)
            seed_records(tmp, self.B2_REFUSED)
            pre = preflight(tmp, ACC)
            self.assertEqual(pre["problems"], [])
            rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(tmp))
        final = json.loads((oc.RECORDS / self.FINAL_RECORD).read_text())
        self.assertEqual(set(final) - set(rep), {"label", "dut", "stopped_at", "stop_reason"})
        self.assertEqual({k: v for k, v in rep.items() if k != "outcome"},
                         {k: final[k] for k in rep if k != "outcome"})
        self.assertEqual((rep["outcome"], final["outcome"], final["exit_code"]),
                         ("INCOMPLETE", "HEADROOM_UNAVAILABLE", 1))      # the run path names the stop it stopped for
        self.assertEqual((final["stopped_at"], final["stop_reason"]), ("B3", "headroom"))
        self.assertEqual(rep["step_status"], {PROBE: "ACCEPTED", "B2": "FAILED_BATCH", "B3": "PENDING", "B4": "PENDING"})
        self.assertEqual(rep["conditions_measured"], [])
        self.assertEqual(rep["conditions_not_measured"], ["B2", "B3", "B4"])
        self.assertIsNone(rep["verdicts"])
        acc = rep["accounting"]
        self.assertEqual((acc["requests_submitted"], acc["max_requests"], acc["sample_runs"], acc["max_sample_runs"],
                          acc["capacity_refusals"], acc["orphan_requests"]), (3, 8, 201, 602, 2, 0))
        self.assertTrue(rep["pe1"]["ok"])
        self.assertEqual(rep["pairing_evidence"]["failed_items"], [])
        self.assertEqual(rep["pairing_evidence"]["unevaluated_items"], ["echoed_seeds_equal", "statistical_sanity_gate"])
        self.assertEqual(rep["verdicts_withheld"], [])
        # B2 cannot come back without a ruling: its two attempts are spent on the live tree too
        live = oc.continuation_report(preflight(oc.RECORDS, ACC)["plan"], CAMP, preflight(oc.RECORDS, ACC)["reference"],
                                      LABEL, oc.RECORDS)
        self.assertEqual(live["step_status"]["B2"], "FAILED_BATCH")
        self.assertEqual(live["accounting"]["capacity_refusals"], 2)
        self.assertIn("B2", live["conditions_not_measured"])

    def test_every_resumable_stop_is_recorded_and_the_result_record_matches(self):
        stops = [json.loads((oc.RECORDS / f"{rid}.drift.json").read_text()) for rid in self.HEADROOM_STOPS]
        self.assertEqual([s["outcome"] for s in stops], ["HEADROOM_UNAVAILABLE"] * 5)
        for s in stops:
            self.assertEqual((s["stopped_at"], s["stop_reason"], s["exit_code"]), ("B3", "headroom", 1))
            self.assertEqual(s["step_status"], {PROBE: "ACCEPTED", "B2": "FAILED_BATCH", "B3": "PENDING", "B4": "PENDING"})
            self.assertEqual((s["accounting"]["requests_submitted"], s["accounting"]["sample_runs"]), (3, 201))
            self.assertTrue(s["version_acceptance"]["accepted_pe1"]["record_id"] == PE1_RECORD)
        text = (oc.RECORDS / self.RESULT_RECORD).read_text()
        self.assertIn(oc.render_tables(stops[-1]), text)             # the record's tables are the committed report's
        for name in self.HEADROOM_STOPS + self.B2_REFUSED:
            self.assertIn(f"{name}", text)
        self.assertIn("Accept the exact replay on klt 0.10.0 and ngspice 47", text)
        self.assertIn(stops[-1]["version_acceptance"]["operator_ruling"]["ruling_comment"], text)
        # the report states the version change and its limit
        self.assertIn("jobs run on the later fleet image (runner klt 0.10.0, ngspice 47)", text)
        self.assertIn("earlier image (runner klt 0.5.0, ngspice 46)", text)
        self.assertIn("draws match across images", text)
        self.assertIn(AMD["pinned_identities"]["dut"]["opamp_core_sha256"].removeprefix("sha256:")[:8], text)
        readme = (REPO / "sim" / "offset-capability" / "README.md").read_text()
        self.assertIn(f"records/{self.RESULT_RECORD})", readme)
        self.assertIn(f"records/{self.FINAL_RECORD})", readme)


class ResumedContinuation(unittest.TestCase):
    """Verify the four recorded December 26 B3 headroom stops."""

    STOPS = ("20261226-040054-drift-drift196c-e72ee1", "20261226-041715-drift-drift196c-976ab1",
             "20261226-043233-drift-drift196c-c84dc1", "20261226-044810-drift-drift196c-1b88e0")
    DRIVER_LOGS = {
        "20261226-034543-drift-drift196c-a00cf2.driver.log": (24,),
        "20261226-040132-drift-drift196c-47cc47.driver.log": (23, 22, 23),
    }
    RESULT_RECORD = "offset-drift-continuation-196-20261226.md"
    NO_ROOM = re.compile(r"^(?:STOP B3 attempt 1: no fleet headroom within 900s|B3 attempt 1: no fleet headroom) "
                         r"\((\d+) instance\(s\) running, admission '([^']*)'; (\d+) vCPU in use \+ (\d+) reserved of a "
                         r"(\d+) budget: no room for one more 16-vCPU instance\)")

    def reads(self):
        """Match each logged B3 stop to the result file written in that stretch."""
        observations = []
        written = []
        for name, counts in self.DRIVER_LOGS.items():
            path = oc.RECORDS / name
            text = path.read_text()
            token = name.split("-")[-1].split(".")[0]
            self.assertTrue(dut_identity.sha256_file(path).removeprefix("sha256:").startswith(token), name)
            self.assertNotIn('"accepted":', text)
            preamble, *stretches = text.split("STOP B2: B2: 2 attempts used\n")
            self.assertNotIn("no fleet headroom", preamble)
            self.assertEqual(len(stretches), len(counts), name)
            for stretch, count in zip(stretches, counts):
                lines = [line for line in stretch.splitlines() if "no fleet headroom" in line]
                self.assertEqual(len(lines), count, name)
                self.assertEqual([line for line in lines if line.startswith("STOP ")], [lines[-1]])
                self.assertTrue(lines[-1].startswith("STOP B3 attempt 1: no fleet headroom within 900s "))
                results = re.findall(r"(?m)^wrote (\S+\.drift\.json)$", stretch)
                self.assertEqual(len(results), 1, name)
                self.assertLess(stretch.index(lines[-1]), stretch.index(f"wrote {results[0]}"))
                written.extend(results)
                for line in lines:
                    match = self.NO_ROOM.match(line)
                    self.assertIsNotNone(match, line)
                    observations.append((int(match[1]), int(match[3]), int(match[4]), int(match[5]), match[2]))
        self.assertEqual(written, [f"{rid}.drift.json" for rid in self.STOPS])
        return observations

    def assert_historical_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed_original(tmp)
            seed_pe1(tmp)
            seed_records(tmp, CommittedContinuation.B2_REFUSED)
            pre = preflight(tmp, ACC)
            self.assertEqual(pre["problems"], [])
            rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(tmp))
        final = json.loads((oc.RECORDS / f"{self.STOPS[-1]}.drift.json").read_text())
        self.assertEqual(set(final) - set(rep), {"label", "dut", "stopped_at", "stop_reason"})
        self.assertEqual({k: v for k, v in rep.items() if k != "outcome"},
                         {k: final[k] for k in rep if k != "outcome"})
        self.assertEqual((rep["outcome"], final["outcome"], final["exit_code"], final["stopped_at"], final["stop_reason"]),
                         ("INCOMPLETE", "HEADROOM_UNAVAILABLE", 1, "B3", "headroom"))
        self.assertEqual(rep["step_status"], {PROBE: "ACCEPTED", "B2": "FAILED_BATCH", "B3": "PENDING", "B4": "PENDING"})
        self.assertEqual((rep["conditions_not_measured"], rep["verdicts"], rep["verdicts_withheld"]), (["B2", "B3", "B4"], None, []))
        acc = rep["accounting"]
        self.assertEqual((acc["requests_submitted"], acc["max_requests"], acc["sample_runs"], acc["max_sample_runs"],
                          acc["capacity_refusals"], acc["orphan_requests"]), (3, 8, 201, 602, 2, 0))
        self.assertEqual({step: [attempt["record_id"] for attempt in attempts]
                          for step, attempts in acc["attempts"].items()},
                         {PROBE: [PE1_RECORD], "B2": list(CommittedContinuation.B2_REFUSED), "B3": [], "B4": []})
        self.assertEqual(list(rep["provenance"]), [PROBE])
        self.assertEqual(rep["provenance_pins"]["continuation_jobs"], ACCEPTED)
        self.assertEqual(rep["b1"]["verdict"], "FAIL_SCREEN")
        self.assertAlmostEqual(rep["b1"]["sigma_mv"], 1.006, places=3)

    def test_pinned_attempts_recompute_the_four_historical_stops(self):
        self.assert_historical_report()
        digest = dut_identity.sha256_file(oc.RECORDS / f"{self.STOPS[-1]}.drift.json")
        for rid in self.STOPS[:-1] + CommittedContinuation.HEADROOM_STOPS:
            self.assertEqual(dut_identity.sha256_file(oc.RECORDS / f"{rid}.drift.json"), digest, rid)

    def test_later_same_day_evidence_preserves_the_historical_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            seed_original(records)
            seed_pe1(records)
            seed_records(records, CommittedContinuation.B2_REFUSED)
            stops = [f"{rid}.drift.json" for rid in self.STOPS]
            for name in [*self.DRIVER_LOGS, *stops]:
                shutil.copy(oc.RECORDS / name, records / name)
            shutil.copy(records / stops[-1],
                        records / "20261226-050000-drift-drift196c-abcdef.drift.json")
            (records / "20261226-unrelated-run-artifacts").mkdir()

            fleet = FakeFleet(records, preflight(records, ACC)["reference"],
                              runner=ACCEPTED["runner_klt_version"], engine=ACCEPTED["engine_version"])
            live = run_plan(fleet, records, acceptance=ACC)
            self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [("B3", 1), ("B4", 1)])
            self.assertEqual((live["accounting"]["requests_submitted"], live["accounting"]["sample_runs"]), (5, 401))
            with mock.patch.object(oc, "RECORDS", records):
                self.assert_historical_report()
                self.assertEqual(len(self.reads()), 92)

    def test_the_driver_logs_show_no_room_and_no_submission(self):
        reads = self.reads()
        n, used, reserved, budget = ([r[i] for r in reads] for i in range(4))
        self.assertEqual(len(reads), 92)
        self.assertEqual({b for b in budget}, {224})
        self.assertEqual({r[4] for r in reads}, {"admitted"})
        self.assertEqual((min(n), max(n)), (2, 8))
        self.assertEqual((min(used), max(used)), (32, 128))
        self.assertEqual((min(reserved), max(reserved)), (96, 1600))
        self.assertTrue(all(u + r + oc.ONE_INSTANCE_VCPU > b for u, r, b in zip(used, reserved, budget)))   # no room on any read
        self.assertFalse(any(oc.headroom_ok({"observed_at": "x", "instance_count": i, "vcpus_in_use": u, "vcpus_reserved": r,
                                             "vcpu_budget": b, "admission_status": "admitted", "problems": []})
                             for i, u, r, b, _ in reads))
        self.assertEqual(sum(1 for i in n if i < oc.MAX_RUNNING_INSTANCES), 86)      # the instance count alone: room 86 times

    def test_the_result_record_and_readme_carry_the_recomputed_tables_and_the_log_counts(self):
        reads = self.reads()
        n = len(reads)
        rng = lambda i: f"{min(r[i] for r in reads)}–{max(r[i] for r in reads)}"
        below = sum(1 for r in reads if r[0] < oc.MAX_RUNNING_INSTANCES)
        final = json.loads((oc.RECORDS / f"{self.STOPS[-1]}.drift.json").read_text())
        text = (oc.RECORDS / self.RESULT_RECORD).read_text()
        self.assertIn(oc.render_tables(final), text)                 # the record's tables are the committed report's
        for rid in self.STOPS:
            self.assertIn(f"[`{rid}.drift.json`]({rid}.drift.json)", text)
        for name in self.DRIVER_LOGS:
            self.assertIn(f"[`{name}`]({name})", text)
        # the counts the record states are the ones its logs hold
        self.assertIn(f"below eight in {below} of the {n} reads", text)
        self.assertIn(f"| Instances running | {rng(0)} | fewer than 8 (met in {below} of {n} reads) |", text)
        self.assertIn(f"| vCPU in use | {rng(1)} | |", text)
        self.assertIn(f"| vCPU reserved (in flight and waiting launches) | {rng(2)} | |", text)
        self.assertIn(f"against a budget of 224 | **{min(r[1] + r[2] for r in reads)}–{max(r[1] + r[2] for r in reads)}** | "
                      f"at most 208: **met in 0 of {n} reads** |", text)
        self.assertIn(final["version_acceptance"]["operator_ruling"]["ruling_comment"], text)
        # the report states the version change and its limit
        self.assertIn("jobs run on the later fleet image (runner klt 0.10.0, ngspice 47)", text)
        self.assertIn("earlier image (runner klt 0.5.0, ngspice 46)", text)
        self.assertIn("draws match across images", text)
        readme = (REPO / "sim" / "offset-capability" / "README.md").read_text()
        self.assertIn(f"records/{self.RESULT_RECORD})", readme)
        self.assertIn(f"records/{self.STOPS[-1]}.drift.json)", readme)
        self.assertIn(f"below eight in {below} of the {n} reads", readme)


# ------------------------------------------------------ version acceptance --

class VersionAcceptance(unittest.TestCase):
    """The operator's 2026-12-25 ruling: the recorded PE1 replay is accepted on
    klt 0.10.0 / ngspice 47 and B2-B4 run at exactly that provenance."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        seed_original(self.tmp.name)
        seed_pe1(self.tmp.name)

    def fleet_in(self, tmp, **kw):
        """A fake fleet at the accepted versions over a temp ledger holding the
        original records and the recorded PE1 attempt."""
        kw.setdefault("runner", ACCEPTED["runner_klt_version"])
        kw.setdefault("engine", ACCEPTED["engine_version"])
        seed_original(tmp)
        seed_pe1(tmp)
        return FakeFleet(tmp, preflight(tmp, ACC)["reference"], **kw)

    def fleet(self, **kw):
        return self.fleet_in(self.tmp.name, **kw)

    def test_committed_record_names_the_ruling_and_the_change(self):
        r = ACC["operator_ruling"]
        self.assertEqual(r["text"], "Operator ruling, 2026-12-25: Accept the exact replay on klt 0.10.0 and "
                                   "ngspice 47, and state the version change in the record. Continue within "
                                   "the approved limit of 8 requests and 602 sample runs.")
        self.assertEqual(r["ruling_comment"],
                         "https://github.com/2AMLogic/sky130-opamp/issues/196#issuecomment-8069642008")
        self.assertEqual((r["date"], r["author"]), ("2026-12-25", "rjwalters"))
        self.assertEqual(ACC["amendment"]["sha256"], OPERATOR_SHA)
        self.assertEqual(ACC["accepted_change"]["runner_klt_version"], {"from": "0.5.0", "to": "0.10.0"})
        self.assertEqual(ACC["accepted_change"]["engine_version"], {"from": "46", "to": "47"})
        self.assertEqual(ACC["accepted_pe1"]["record_id"], PE1_RECORD)
        self.assertEqual(ACC["accepted_pe1"]["job_id"], "klt-sim-d6b67a1bcddc")

    def test_ceilings_are_unchanged_and_the_ledger_accounting_is_cumulative(self):
        for k in ("max_attempts_per_step", "max_attempts_probe", "max_requests", "max_sample_runs_including_retries"):
            self.assertEqual(ACC["ceilings"][k], CAMP["ceilings"][k], k)
        self.assertEqual((ACC["ceilings"]["max_requests"], ACC["ceilings"]["max_sample_runs_including_retries"]), (8, 602))
        plan = preflight(self.tmp.name, ACC)["plan"]                # the plan the acceptance yields
        self.assertEqual(plan["budget"], {"max_attempts_per_logical_batch": 2, "max_attempts_probe": 2,
                                          "max_requests": 8})
        self.assertEqual(plan["max_sample_runs"], 602)
        led = od.load_ledger(LABEL, Path(self.tmp.name), frozenset(oc.STEPS))
        self.assertEqual(oc.sample_runs(plan, led), 1)              # PE1, already spent, still counted
        worst = {k: [{}, {}] for k in oc.STEPS}                     # two attempts of every step
        self.assertEqual(oc.sample_runs(plan, worst), 2 + 3 * 200)  # 602: PE1's retries included

    def test_record_passes_preflight_and_pe1_is_not_resubmitted(self):
        pre = preflight(self.tmp.name, ACC)
        self.assertEqual(pre["problems"], [])
        self.assertEqual(pre["reference"]["pinned"], PINNED)                 # REF still checked against 0.5.0 / 46
        self.assertEqual(pre["reference"]["continuation_pinned"], ACCEPTED)
        fleet = self.fleet(drift_fn=lambda i, T, V: 5e-5 * math.sin(i) * (T / 100 + (V - 1.8)))
        rep = run_plan(fleet, self.tmp.name, acceptance=ACC)
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [("B2", 1), ("B3", 1), ("B4", 1)])
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        self.assertEqual(rep["exit_code"], 0)
        self.assertTrue(rep["pe1"]["ok"])
        self.assertEqual(rep["pe1"]["record_id"], PE1_RECORD)
        self.assertEqual(rep["conditions_measured"], ["B2", "B3", "B4"])
        self.assertEqual({v["verdict"] for v in rep["verdicts"].values()}, {"PASS_SCREEN"})
        self.assertEqual(rep["pairing_evidence"]["failed_items"] + rep["pairing_evidence"]["unevaluated_items"], [])
        acc = rep["accounting"]
        self.assertEqual((acc["requests_submitted"], acc["sample_runs"]), (4, 301))     # PE1 included
        self.assertEqual((acc["max_requests"], acc["max_sample_runs"]), (8, 602))
        for meta in (json.loads((Path(self.tmp.name) / f"{a['record_id']}.summary.json").read_text())
                     for s in ("B2", "B3", "B4") for a in acc["attempts"][s]):
            self.assertEqual(meta["drift"]["version_acceptance"], oc.ACCEPTANCE_PATH.name)
        self.assertEqual(json.loads((Path(self.tmp.name) / f"{PE1_RECORD}.summary.json").read_text())["drift"]
                         .get("version_acceptance"), None)               # the 2026-12-23 attempt predates the ruling
        # the report recomputes identically from the records
        pre = preflight(self.tmp.name, ACC)
        again = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(self.tmp.name))
        self.assertEqual(json.dumps(rep, sort_keys=True), json.dumps(again, sort_keys=True))
        led = od.load_ledger(LABEL, Path(self.tmp.name), frozenset(oc.STEPS))
        res = od.resolve_steps(pre["plan"], led, Path(self.tmp.name), with_dut_sha256=True)
        self.assertEqual(oc.gate_stop(oc.pairing_evidence(pre["plan"], res, pre["reference"], ORIG)), None)

    def test_b2_b4_job_at_any_other_version_stops_the_campaign(self):
        for runner, engine in (("0.10.9", "47"), ("0.5.0", "46"), ("0.10.0", "46"), ("0.10.0", "48"), ("0.10.0", "44.2")):
            with self.subTest(runner=runner, engine=engine), tempfile.TemporaryDirectory() as t2:
                fleet = self.fleet_in(t2, runner=runner, engine=engine)
                rep = run_plan(fleet, t2, acceptance=ACC)
                self.assertEqual([s for _, s, _, _ in fleet.calls], ["B2"], (runner, engine))
                self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
                self.assertEqual(rep["stop_reason"], "provenance_pinned")
                self.assertIn("provenance_pinned", rep["pairing_evidence"]["failed_items"])
                self.assertEqual(rep["verdicts"]["B2"], None)             # withheld, not failed, not passed
                self.assertIn("B2", rep["verdicts_withheld"])
                self.assertEqual(rep["conditions_not_measured"], ["B3", "B4"])
                self.assertEqual(rep["accounting"]["requests_submitted"], 2)
                self.assertEqual(rep["accounting"]["sample_runs"], 101)

    def test_missing_or_other_hash_in_a_later_job_stops_at_that_step(self):
        env_of = lambda payload: payload["environment"]
        cases = {
            "missing runner": lambda p: env_of(p)["remote"].pop("runner_klt_version"),
            "missing engine": lambda p: env_of(p).pop("engine_version"),
            "other models library": lambda p: env_of(p).update(models_lib_sha256="0" * 64),
            "missing models library": lambda p: env_of(p).pop("models_lib_sha256"),
            "other bench": lambda p: env_of(p).update(netlist_sha256="1" * 64),
            "no DUT in the closure": lambda p: env_of(p).pop("netlist_closure"),
            "other DUT in the closure": lambda p: env_of(p)["netlist_closure"][1].update(sha256="2" * 64),
        }
        for what, mutate in cases.items():
            with self.subTest(what=what), tempfile.TemporaryDirectory() as t2:
                fleet = self.fleet_in(t2)                               # calls are B2, B3, B4: 1, 2, 3

                def break_b3(payload, req, n, m=mutate):
                    if n == 2:
                        m(payload)
                    return payload
                fleet.mutators.append(break_b3)
                rep = run_plan(fleet, t2, acceptance=ACC)
                self.assertEqual([s for _, s, _, _ in fleet.calls], ["B2", "B3"], what)
                self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
                self.assertEqual(rep["stop_reason"], "provenance_pinned", what)
                self.assertIsNone(rep["verdicts"]["B3"], what)
                self.assertIn("B3", rep["verdicts_withheld"], what)
                self.assertIsNotNone(rep["verdicts"]["B2"], what)         # B2 was judged on its own evidence
                self.assertTrue(rep["conditions"]["B3"]["job"]["provenance_problems"], what)
                self.assertEqual(rep["accounting"]["sample_runs"], 201, what)

    def test_reference_records_are_still_checked_against_the_amendment_pins(self):
        rid = REFERENCE_RECORDS[2]                                   # accepted B1
        path = Path(self.tmp.name) / f"{rid}.klt.json"
        payload = json.loads(path.read_text())
        payload["environment"]["remote"]["runner_klt_version"] = "0.10.0"
        path.write_text(json.dumps(payload))
        probs = preflight(self.tmp.name, ACC)["problems"]
        self.assertEqual(probs, ["original B1: runner_klt_version '0.10.0' differs from the pinned '0.5.0'"])
        self.assertEqual(oc.load_reference(AMD, ORIG, "drift196", oc.RECORDS)["problems"], [])

    def test_record_naming_versions_other_than_the_recorded_pe1_is_refused(self):
        acc = copy.deepcopy(ACC)
        acc["required_job_provenance"]["runner_klt_version"] = "0.11.0"
        acc["accepted_change"]["runner_klt_version"]["to"] = "0.11.0"
        acc["operator_ruling"]["text"] = ACC["operator_ruling"]["text"].replace("klt 0.10.0", "klt 0.11.0")
        probs = preflight(self.tmp.name, acc)["problems"]
        self.assertEqual(probs, ["version acceptance: recorded PE1 echoes: runner_klt_version '0.10.0' differs "
                                 "from the pinned '0.11.0'"])
        acc["operator_ruling"]["text"] = "Operator ruling, 2026-12-25: continue."
        self.assertIn("version acceptance: the quoted ruling does not name klt 0.11.0",
                      preflight(self.tmp.name, acc)["problems"])
        acc = copy.deepcopy(ACC)
        acc["accepted_change"]["engine_version"]["from"] = "45"
        self.assertTrue(any("accepted_change.engine_version '45' -> '47' is not the amendment's" in p
                            for p in preflight(self.tmp.name, acc)["problems"]))

    def test_record_with_another_amendment_ceilings_or_pe1_is_refused(self):
        acc = copy.deepcopy(ACC)
        acc["ceilings"]["max_requests"] = 9
        self.assertIn("version acceptance: ceilings.max_requests=9 differs from the campaign's 8",
                      preflight(self.tmp.name, acc)["problems"])
        acc = copy.deepcopy(ACC)
        acc["amendment"]["sha256"] = "sha256:" + "0" * 64
        self.assertIn("version acceptance: names another amendment sha256 than the campaign decision",
                      preflight(self.tmp.name, acc)["problems"])
        acc = copy.deepcopy(ACC)
        acc["required_job_provenance"]["opamp_core_sha256"] = "sha256:" + "3" * 64
        self.assertIn("version acceptance: required_job_provenance.opamp_core_sha256 differs from the amendment's pin",
                      preflight(self.tmp.name, acc)["problems"])
        acc = copy.deepcopy(ACC)
        acc["accepted_pe1"]["record_id"] = "20261223-135704-offset-drift196c-PE1_env_replay-000000"
        acc["accepted_pe1"]["job_id"] = "klt-sim-000000000000"
        probs = preflight(self.tmp.name, acc)["problems"]
        self.assertTrue(any("the ledger's accepted PE1 is" in p for p in probs), probs)
        self.assertTrue(any("is not the pinned 'klt-sim-000000000000'" in p for p in probs), probs)
        acc = copy.deepcopy(ACC)
        acc["accepted_pe1"]["summary_sha256"] = "sha256:" + "4" * 64
        self.assertTrue(any("recorded PE1 summary record hashes to" in p
                            for p in preflight(self.tmp.name, acc)["problems"]))
        acc = copy.deepcopy(ACC)
        acc["operator_ruling"]["ruling_comment"] = "https://github.com/2AMLogic/sky130-opamp/issues/196"
        self.assertTrue(any("is not a comment of issue #196" in p for p in preflight(self.tmp.name, acc)["problems"]))

    def test_record_without_the_recorded_pe1_in_the_ledger_refuses_everything(self):
        with tempfile.TemporaryDirectory() as t2:
            fleet = self.fleet_in(t2)
            for p in Path(t2).glob(f"{PE1_RECORD}.*"):                 # a ledger with no PE1 attempt at all
                p.unlink()
            self.assertEqual(preflight(t2, ACC)["problems"], [
                "version acceptance: the recorded PE1 attempt is not an accepted attempt of the ledger "
                "(PE1 is not resubmitted)"])
            with mock.patch.object(oc, "RECORDS", Path(t2)), \
                    mock.patch.object(oc.sh, "klt_version", lambda: "klt 0.7.0+gfc35718e4add"), \
                    mock.patch.object(oc.op, "run_one") as submit, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(oc.main(["run", "--backend", "batch"]), 1)
            submit.assert_not_called()                                  # nothing submitted, not even PE1
            self.assertIn("PREFLIGHT REFUSED: version acceptance: the recorded PE1 attempt", err.getvalue())

    def test_no_record_leaves_the_amendment_pins_and_still_stops_at_the_recorded_pe1(self):
        self.assertIsNone(oc.load_acceptance(Path(self.tmp.name) / "none.json"))
        self.assertEqual(oc.continuation_provenance(AMD, None), PINNED)
        pre = preflight(self.tmp.name, acceptance=None)
        self.assertEqual(pre["problems"], [])
        self.assertIsNone(pre["reference"]["acceptance"])
        fleet = self.fleet()
        rep = run_plan(fleet, self.tmp.name)                        # the fleet now reports the accepted image
        self.assertEqual(fleet.calls, [])                           # PE1 is already in the ledger: not resubmitted
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual(rep["stop_reason"], "provenance_pinned")
        self.assertEqual(rep["pairing_evidence"]["failed_items"], ["pe1_replay", "provenance_pinned"])
        self.assertIsNone(rep["version_acceptance"])

    def test_report_cli_states_the_accepted_versions_and_renders_the_tables(self):
        fleet = self.fleet()                                         # B2-B4 at the accepted versions
        run_plan(fleet, self.tmp.name, acceptance=ACC)
        with mock.patch.object(oc, "RECORDS", Path(self.tmp.name)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(oc.main(["report", "--tables"]), 0)
        text = out.getvalue()
        summary = json.loads(text[:text.index("\n| Step | Condition")])
        self.assertEqual(summary["outcome"], "VERDICTS_ISSUED")
        self.assertEqual(summary["required_provenance"], ACCEPTED)
        self.assertIn("| B2 | -40 °C / 1.98 V | ACCEPTED | `job1` | 100 of 100 (100 returned) |", text)
        self.assertIn("| B1 (original run) | -40 °C / 1.62 V | measured | `klt-sim-9128edec529b` |", text)
        self.assertIn("| Sample runs (every attempt counts its full n) | **301** | 602 |", text)
        self.assertIn("| Attempts, PE1 / B2 / B3 / B4 | 1 / 1 / 1 / 1 | 2 each |", text)
        self.assertIn("| — | — | none: every returned sample paired |", text)

    def test_headroom_needs_vcpu_room_not_only_an_admitted_preview(self):
        ok = lambda **kw: oc.headroom_ok(dict(OK_HEADROOM, **kw))
        self.assertTrue(ok())                                        # 96 + 96 + 16 of 224: the G0 observation
        self.assertTrue(ok(vcpus_in_use=96, vcpus_reserved=112))     # exactly room for one more instance
        self.assertFalse(ok(vcpus_in_use=96, vcpus_reserved=113))
        # the two reads that preceded B2's refused submissions on 2026-12-25
        self.assertFalse(ok(instance_count=7, vcpus_in_use=112, vcpus_reserved=480))
        self.assertFalse(ok(instance_count=7, vcpus_in_use=112, vcpus_reserved=256))
        for missing in ("vcpus_in_use", "vcpus_reserved", "vcpu_budget"):
            self.assertFalse(oc.headroom_ok({k: v for k, v in OK_HEADROOM.items() if k != missing}), missing)
        self.assertFalse(oc.headroom_ok(dict(OK_HEADROOM, vcpus_reserved=None)))
        self.assertEqual(oc.no_room_reason(dict(OK_HEADROOM, instance_count=7, vcpus_in_use=112, vcpus_reserved=480)),
                         "7 instance(s) running, admission 'admitted'; 112 vCPU in use + 480 reserved of a 224 "
                         "budget: no room for one more 16-vCPU instance")
        self.assertIn("vCPU figures unreadable", oc.no_room_reason(
            {k: v for k, v in OK_HEADROOM.items() if k != "vcpu_budget"}))
        self.assertEqual(oc.no_room_reason(dict(NO_HEADROOM)),
                         "9 instance(s) running, admission 'capacity_refused'")
        self.assertEqual(oc.no_room_reason({"problems": ["status --json exit 1"]}), "status --json exit 1")

    def test_oversubscribed_vcpu_budget_waits_and_consumes_no_attempt(self):
        fleet = self.fleet()
        polls, logs = [], []
        over = dict(OK_HEADROOM, instance_count=7, vcpus_in_use=112, vcpus_reserved=480)   # admitted, no vCPU room

        def headroom():
            polls.append(1)
            return dict(over) if len(polls) < 3 else dict(OK_HEADROOM)
        rep = run_plan(fleet, self.tmp.name, headroom=headroom, poll_s=15, headroom_wait_s=900, log=logs.append,
                       acceptance=ACC)
        self.assertEqual(len(polls), 2 + 3)                          # two reads without room, then one per submission
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [("B2", 1), ("B3", 1), ("B4", 1)])
        self.assertEqual(fleet.calls[0][3]["vcpus_reserved"], 96)    # the submission saw the read with room
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        self.assertEqual((rep["accounting"]["requests_submitted"], rep["accounting"]["capacity_refusals"]), (4, 0))
        self.assertEqual(logs[0], "B2 attempt 1: no fleet headroom (7 instance(s) running, admission 'admitted'; "
                                  "112 vCPU in use + 480 reserved of a 224 budget: no room for one more 16-vCPU "
                                  "instance); re-checking in 15s")
        with tempfile.TemporaryDirectory() as t2:
            f2 = self.fleet_in(t2)
            rep2 = run_plan(f2, t2, headroom=lambda: dict(over), poll_s=100, headroom_wait_s=900, acceptance=ACC)
            self.assertEqual(f2.calls, [])                           # an admitted preview never submits by itself
            self.assertEqual(rep2["outcome"], "HEADROOM_UNAVAILABLE")
            self.assertEqual((rep2["stopped_at"], rep2["stop_reason"]), ("B2", "headroom"))
            self.assertEqual(rep2["accounting"]["requests_submitted"], 1)
            self.assertEqual(sorted(p.relative_to(Path(t2)).as_posix() for p in Path(t2).rglob("*") if p.is_file()),
                             seeded_names(with_pe1=True))


# ----------------------------------------------------------------- driver ----

class Execute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        seed_original(self.tmp.name)

    def fleet(self, **kw):
        return FakeFleet(self.tmp.name, preflight(self.tmp.name)["reference"], **kw)

    def test_pe1_first_then_batches_pass(self):
        fleet = self.fleet(drift_fn=lambda i, T, V: 5e-5 * math.sin(i) * (T / 100 + (V - 1.8)))
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        self.assertEqual(rep["exit_code"], 0)
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls],
                         [(PROBE, 1), ("B2", 1), ("B3", 1), ("B4", 1)])
        self.assertTrue(rep["pe1"]["ok"])
        self.assertEqual(rep["pe1"]["vos_diff_uv"], 0.0)
        self.assertEqual(rep["conditions_measured"], ["B2", "B3", "B4"])
        self.assertEqual({v["verdict"] for v in rep["verdicts"].values()}, {"PASS_SCREEN"})
        self.assertTrue(all(c["stats"]["n_valid_pairs"] == 100 for c in rep["conditions"].values()))
        self.assertEqual(rep["pairing_evidence"]["failed_items"], [])
        self.assertEqual(rep["pairing_evidence"]["unevaluated_items"], [])
        acc = rep["accounting"]
        self.assertEqual((acc["requests_submitted"], acc["sample_runs"]), (4, 301))
        self.assertEqual((acc["max_requests"], acc["max_sample_runs"]), (8, 602))
        self.assertEqual((acc["capacity_refusals"], acc["orphan_requests"]), (0, 0))
        # headroom was read immediately before every submission
        self.assertTrue(all(h["ok"] and h["observed_at"] for _, _, _, h in fleet.calls))
        # B1's conditional verdict is carried unchanged
        self.assertEqual(rep["b1"]["verdict"], "FAIL_SCREEN")
        self.assertAlmostEqual(rep["b1"]["sigma_mv"], 1.006, places=3)
        # the report recomputes identically from the committed records
        pre = preflight(self.tmp.name)
        again = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(self.tmp.name))
        self.assertEqual(json.dumps(rep, sort_keys=True), json.dumps(again, sort_keys=True))

    def test_gate_status_and_budget_checks_share_one_ledger_read(self):
        """The pairing gate, the accepted-step check and the budget check of an
        iteration judge the same attempts: the driver reads the ledger at the
        top of the iteration (the gate adds no read of its own) and again
        after the submission, and once more for the final report. Counted over
        the four accepted-at-first-attempt steps, with the fleet's, the run's
        and the replay's preflight (one read of the original ledger each) and
        the report replay: 17 ledger loads and 37 attempt evaluations, the
        read after a submission judging only the attempt just submitted,
        where a gate that re-read the ledger took 25 and 59 and a full
        resolution after every submission 43. The gate judges the pairing
        evidence alone: one full report is built for the run and one for the
        replay, classifying the four attempts each, where a gate that built
        the report took 9 and 20."""
        loads, evals, reports, kinds = [], [], [], []
        load, evaluate, build, classify = od.load_ledger, od.evaluate_attempt, oc._report_from, oc.failure_kind

        def counting(fn, seen):
            def count(*a, **k):
                seen.append(1)
                return fn(*a, **k)
            return count

        with mock.patch.object(od, "load_ledger", counting(load, loads)), \
                mock.patch.object(od, "evaluate_attempt", counting(evaluate, evals)), \
                mock.patch.object(oc, "_report_from", counting(build, reports)), \
                mock.patch.object(oc, "failure_kind", counting(classify, kinds)):
            fleet = self.fleet(drift_fn=lambda i, T, V: 5e-5 * math.sin(i) * (T / 100 + (V - 1.8)))
            rep = run_plan(fleet, self.tmp.name)
            pre = preflight(self.tmp.name)
            again = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(self.tmp.name))
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [(PROBE, 1), ("B2", 1), ("B3", 1), ("B4", 1)])
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        self.assertEqual(json.dumps(rep, sort_keys=True), json.dumps(again, sort_keys=True))
        self.assertEqual((len(loads), len(evals)), (17, 37))
        self.assertEqual((len(reports), len(kinds)), (2, 8))

    def test_each_response_is_read_once_per_resolution(self):
        """The continuation's DUT hash comes from the response the shared
        evaluator already decoded: a resolution reads each raw report once,
        never again for the hash. Counted as above (four steps accepted at
        the first attempt, the fleet's, the run's and the replay's preflight,
        the report replay): 37 raw response reads for 37 attempt evaluations,
        where the wrapper that reopened every usable response took 77 for 43."""
        reads, evals = [], []
        read_text = Path.read_text

        def counting_read(self, *a, **k):
            if self.name.endswith(".klt.json"):
                reads.append(self.name)
            return read_text(self, *a, **k)

        def counting(fn, seen):
            def count(*a, **k):
                seen.append(1)
                return fn(*a, **k)
            return count

        with mock.patch.object(Path, "read_text", counting_read), \
                mock.patch.object(od, "evaluate_attempt", counting(od.evaluate_attempt, evals)):
            fleet = self.fleet(drift_fn=lambda i, T, V: 5e-5 * math.sin(i) * (T / 100 + (V - 1.8)))
            rep = run_plan(fleet, self.tmp.name)
            pre = preflight(self.tmp.name)
            again = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, Path(self.tmp.name))
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        self.assertEqual(json.dumps(rep, sort_keys=True), json.dumps(again, sort_keys=True))
        self.assertEqual({n: p["dut_sha256"] for n, p in again["provenance"].items()},
                         dict.fromkeys(oc.STEPS, fleet.dut))          # the hash still reaches every accepted job
        self.assertEqual((len(reads), len(evals)), (37, 37))

    def test_pe1_replay_mismatch_stops_before_b2(self):
        fleet = self.fleet()

        def perturb(payload, req, n):
            if req["monte_carlo"]["n"] == 1:
                payload["corners"][0]["measurements"][0]["value"] += 1e-3     # 1 mV, tolerance 40 uV
            return payload
        fleet.mutators.append(perturb)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertIsNone(rep["verdicts"])
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE])
        self.assertFalse(rep["pe1"]["ok"])
        self.assertGreater(abs(rep["pe1"]["vos_diff_uv"]), rep["pe1"]["tolerance_uv"])
        self.assertIn("pe1_replay", rep["pairing_evidence"]["failed_items"])
        self.assertEqual(rep["stop_reason"], "pe1_replay")

    def test_pe1_seed_mismatch_stops_before_b2(self):
        fleet = self.fleet()

        def rescramble(payload, req, n):
            if req["monte_carlo"]["n"] == 1:
                payload["corners"][0]["monte_carlo"]["mismatch_seed"] += 1
            return payload
        fleet.mutators.append(rescramble)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE])
        self.assertFalse(rep["pe1"]["seed_equal"])

    def test_pe1_refused_twice_is_a_capability_gap_not_a_measured_skip(self):
        fleet = self.fleet()
        fleet.fail_calls = {1, 2}
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [(PROBE, 1), (PROBE, 2)])
        self.assertEqual(rep["step_status"][PROBE], "FAILED_BATCH")
        self.assertFalse(rep["pe1"]["ok"])
        self.assertEqual(rep["accounting"]["requests_submitted"], 2)
        self.assertEqual(rep["accounting"]["capacity_refusals"], 2)
        self.assertEqual(rep["accounting"]["sample_runs"], 2)
        self.assertIsNone(rep["verdicts"])

    def test_changed_runner_image_is_a_stop_not_a_rebaseline(self):
        fleet = self.fleet(runner="0.6.0")
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE])
        self.assertIn("provenance_pinned", rep["pairing_evidence"]["failed_items"])
        self.assertIn("runner_klt_version '0.6.0'", " ".join(rep["pe1"]["provenance_problems"]))
        # a runner change appearing only at B2 stops before B3
        with tempfile.TemporaryDirectory() as t2:
            seed_original(t2)
            f2 = FakeFleet(t2, preflight(t2)["reference"])

            def swap(payload, req, n):
                if n >= 2:
                    payload["environment"]["remote"]["runner_klt_version"] = "0.6.0"
                return payload
            f2.mutators.append(swap)
            pre = preflight(t2)
            rep2 = oc.execute(pre["plan"], CAMP, pre["reference"], LABEL, None, submit=f2, records=Path(t2),
                              log=lambda *_: None, headroom=lambda: dict(OK_HEADROOM), sleep=lambda s: None)
            self.assertEqual([s for _, s, _, _ in f2.calls], [PROBE, "B2"])
            self.assertEqual(rep2["outcome"], "CAPABILITY_GAP_NO_VERDICT")
            self.assertIn("B2", rep2["verdicts_withheld"])
            self.assertIsNone(rep2["verdicts"]["B2"])
            self.assertEqual(rep2["verdicts"]["B2"], None)

    def test_failed_batch_stays_not_measured_and_the_rest_still_run(self):
        fleet = self.fleet()
        fleet.fail_calls = {2, 3}                       # B2: both attempts refused
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE, "B2", "B2", "B3", "B4"])
        self.assertEqual(rep["outcome"], "VERDICTS_PARTIAL")
        self.assertEqual(rep["exit_code"], 2)
        self.assertEqual(rep["step_status"]["B2"], "FAILED_BATCH")
        self.assertEqual(rep["verdicts"]["B2"]["verdict"], "NOT_MEASURED")
        self.assertEqual(rep["conditions_not_measured"], ["B2"])
        self.assertEqual(rep["conditions_measured"], ["B3", "B4"])
        reqs = [r for r, s, _, _ in fleet.calls if s == "B2"]
        self.assertTrue(all(r == reqs[0] for r in reqs))              # same request, same IDs
        self.assertEqual(rep["accounting"]["requests_submitted"], 5)
        self.assertEqual(rep["accounting"]["sample_runs"], 401)        # a refused attempt still counts its n
        self.assertEqual(len(rep["accounting"]["attempts"]["B2"]), 2)

    def test_all_batches_refused_is_not_a_capability_gap(self):
        fleet = self.fleet()
        fleet.fail_calls = set(range(2, 9))             # B2, B3, B4: two refused attempts each
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "NO_CONDITION_MEASURED")
        self.assertEqual(rep["exit_code"], 1)
        self.assertEqual(rep["conditions_measured"], [])
        self.assertTrue(rep["pe1"]["ok"])
        self.assertEqual(rep["accounting"]["requests_submitted"], 7)
        self.assertEqual(rep["accounting"]["capacity_refusals"], 6)

    def test_request_ceiling_stops_all_submission(self):
        camp = copy.deepcopy(CAMP)
        camp["ceilings"]["max_requests"] = 3
        fleet = self.fleet()
        fleet.fail_calls = set(range(2, 9))
        pre = oc.preflight(AMD, camp, records=Path(self.tmp.name), acceptance=None)   # a tighter ceiling than the amendment's
        clock = Clock()
        rep = oc.execute(pre["plan"], camp, pre["reference"], LABEL, None, submit=fleet, records=Path(self.tmp.name),
                         log=lambda *_: None, headroom=lambda: dict(OK_HEADROOM), sleep=clock.sleep, clock=clock)
        self.assertEqual(len(fleet.calls), 3)
        self.assertEqual(rep["accounting"]["requests_submitted"], 3)
        self.assertEqual(rep["stop_reason"], "request_budget")

    def test_sample_run_ceiling_admits_exactly_the_approved_worst_case(self):
        camp = copy.deepcopy(CAMP)
        plan = preflight(self.tmp.name)["plan"]
        led = {PROBE: [{}, {}], "B2": [{}, {}], "B3": [{}, {}], "B4": [{}, {}]}
        self.assertEqual(oc.sample_runs(plan, led), 602)
        self.assertEqual(oc.sample_runs(plan, {k: v[:1] for k, v in led.items()}), 301)
        self.assertEqual(plan["max_sample_runs"], 602)

    def test_the_request_stop_token_survives_a_reworded_diagnostic(self):
        plan = preflight(self.tmp.name)["plan"]
        step, led = od.step_table(plan)["B2"], {PROBE: [{}], "B2": [{}], "B3": [{}]}
        plan["budget"]["max_requests"] = 3
        self.assertEqual(od.budget_stop(plan, led, step), ("request_budget", "request budget 3 exhausted"))
        reworded = ("request_budget", "3 requests submitted; the campaign approves no more")
        with mock.patch.object(od, "budget_stop", return_value=reworded):
            self.assertEqual(oc.budget_state(plan, led, step), reworded)

    def test_shared_ceilings_stop_before_the_sample_run_ceiling(self):
        plan = preflight(self.tmp.name)["plan"]
        b2, b3 = od.step_table(plan)["B2"], od.step_table(plan)["B3"]
        partial, full = {PROBE: [{}], "B2": [{}]}, {PROBE: [{}], "B2": [{}, {}]}
        plan["max_sample_runs"] = 200
        self.assertEqual(oc.budget_state(plan, partial, b3),
                         ("sample_run_budget", "sample-run budget 200 exhausted"))
        self.assertEqual(oc.budget_state(plan, full, b2), ("attempt_cap", "B2: 2 attempts used"))
        plan["budget"]["max_requests"] = 3
        self.assertEqual(oc.budget_state(plan, full, b2), ("request_budget", "request budget 3 exhausted"))
        plan["budget"]["max_requests"], plan["max_sample_runs"] = 8, 602
        self.assertEqual(oc.budget_state(plan, full, b3), ("", ""))

    def test_decorrelated_realizations_fail_the_statistical_gate(self):
        fleet = self.fleet(drift_fn=lambda i, T, V: _indepsample(i, T, V))
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE, "B2"])
        self.assertIn("statistical_sanity_gate", rep["pairing_evidence"]["failed_items"])
        gate = rep["conditions"]["B2"]["evidence"]["statistical_sanity_gate"]
        self.assertFalse(gate["ok"])
        self.assertAlmostEqual(gate["limit_mv"], 0.5 * 7.559757823996398, places=9)
        self.assertIsNone(rep["verdicts"]["B2"])

    def test_condition_seed_echo_mismatch_withholds_that_verdict_and_stops(self):
        fleet = self.fleet()

        def scramble(payload, req, n):
            if req["corners"]["temperature_c"][0] == 125.0:
                for c in payload["corners"]:
                    c["monte_carlo"]["seed"] += 1
            return payload
        fleet.mutators.append(scramble)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE, "B2", "B3"])
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual(rep["stop_reason"], "echoed_seeds_equal")
        self.assertEqual(len(rep["conditions"]["B3"]["evidence"]["differing_ids"]), 100)
        self.assertIsNone(rep["verdicts"]["B3"])
        self.assertIsNotNone(rep["verdicts"]["B2"])

    def test_condition_seed_not_echoed_withholds_that_verdict_and_stops(self):
        fleet = self.fleet()

        def silence(payload, req, n):
            if (req["corners"]["temperature_c"][0], req["corners"]["supply_v"]["vdd"][0]) == (-40.0, 1.98):
                for c in payload["corners"][:5]:
                    c["monte_carlo"].pop("mismatch_seed")
            return payload
        fleet.mutators.append(silence)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual([s for _, s, _, _ in fleet.calls], [PROBE, "B2"])
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual(rep["stop_reason"], "echoed_seeds_equal")
        ev = rep["conditions"]["B2"]["evidence"]
        self.assertEqual((ev["differing_ids"], ev["ids_without_echoed_seed"]), (IDS[:5], IDS[:5]))
        self.assertIsNone(rep["verdicts"]["B2"])
        self.assertTrue(rep["pe1"]["ok"])

    def test_condition_seed_lists_are_the_shared_comparisons(self):
        """Each batch's two seed lists are what the one shared comparison
        (issue #589) returns for the original REF and that batch; the PE1
        replay rule does not go through it."""
        fleet = self.fleet()
        run_plan(fleet, self.tmp.name)
        pre = preflight(self.tmp.name)
        res = od.resolve_steps(pre["plan"], od.load_ledger(LABEL, Path(self.tmp.name), frozenset(oc.STEPS)),
                               Path(self.tmp.name), with_dut_sha256=True)
        stub = mock.Mock(return_value=(["x/1"], ["x/2"]))
        with mock.patch.object(od, "seed_comparison", stub):
            pairing = oc.pairing_evidence(pre["plan"], res, pre["reference"], ORIG)
        conds, pe1 = pairing["conditions"], pairing["pe1"]
        self.assertEqual({n: (c["evidence"]["differing_ids"], c["evidence"]["ids_without_echoed_seed"],
                              c["evidence"]["echoed_seeds_equal"]) for n, c in conds.items()},
                         {n: (["x/1"], ["x/2"], False) for n in oc.BATCHES})
        ref = pre["reference"]["accepted"]["B0_ref"]["samples"]
        self.assertEqual(stub.call_args_list, [mock.call(ref, res[n]["accepted"]["samples"]) for n in oc.BATCHES])
        self.assertTrue(pe1["ok"])

    def test_each_accepted_job_is_compared_with_the_pins_once(self):
        """One pairing evaluation compares each accepted job's provenance once
        (issue #612); a PE1 with no usable replay sample still counts in the
        aggregate item while its replay entry reports no provenance."""
        fleet = self.fleet()
        run_plan(fleet, self.tmp.name)
        pre = preflight(self.tmp.name)
        res = od.resolve_steps(pre["plan"], od.load_ledger(LABEL, Path(self.tmp.name), frozenset(oc.STEPS)),
                               Path(self.tmp.name), with_dut_sha256=True)
        with mock.patch.object(oc, "provenance_problems", wraps=oc.provenance_problems) as compare:
            oc.pairing_evidence(pre["plan"], res, pre["reference"], ORIG)
        self.assertEqual(compare.call_count, len(oc.STEPS))
        res[PROBE]["accepted"] = {**res[PROBE]["accepted"], "samples": {},
                                  "provenance": {**res[PROBE]["accepted"]["provenance"], "engine_version": "0"}}
        pairing = oc.pairing_evidence(pre["plan"], res, pre["reference"], ORIG)
        self.assertNotIn("provenance_problems", pairing["pe1"])
        self.assertEqual(list(pairing["items"]["provenance_pinned"]["problems"]), [PROBE])
        self.assertEqual(oc.gate_stop(pairing), "pe1_replay")

    def test_no_headroom_submits_nothing_and_consumes_no_attempt(self):
        fleet = self.fleet()
        polls = []

        def headroom():
            polls.append(1)
            return dict(NO_HEADROOM) if len(polls) < 3 else dict(OK_HEADROOM)
        rep = run_plan(fleet, self.tmp.name, headroom=headroom, poll_s=15, headroom_wait_s=900)
        self.assertEqual(len(polls), 2 + 4)             # two reads without room, then one read per submission
        self.assertEqual(fleet.calls[0][3]["instance_count"], 6)   # the submission saw the admitting read
        self.assertEqual([s for _, s, _, _ in fleet.calls][0], PROBE)
        with tempfile.TemporaryDirectory() as t2:
            seed_original(t2)
            f2 = FakeFleet(t2, preflight(t2)["reference"])
            rep2 = run_plan(f2, t2, headroom=lambda: dict(NO_HEADROOM), poll_s=100, headroom_wait_s=900)
            self.assertEqual(f2.calls, [])
            self.assertEqual(rep2["outcome"], "HEADROOM_UNAVAILABLE")
            self.assertEqual(rep2["exit_code"], 1)
            self.assertEqual(rep2["step_status"], {PROBE: "PENDING", "B2": "PENDING", "B3": "PENDING",
                                                   "B4": "PENDING"})
            self.assertEqual(rep2["accounting"]["requests_submitted"], 0)
            self.assertEqual(sorted(p.relative_to(Path(t2)).as_posix() for p in Path(t2).rglob("*") if p.is_file()),
                             seeded_names())
        # an unreadable check is "no room", never a submit
        self.assertFalse(oc.headroom_ok({"problems": ["status --json exit 1"]}))
        self.assertTrue(oc.headroom_ok(OK_HEADROOM))
        self.assertFalse(oc.headroom_ok(dict(OK_HEADROOM, admission_status="inventory_unavailable")))
        self.assertFalse(oc.headroom_ok(dict(OK_HEADROOM, instance_count=8)))

    def test_resume_does_not_resubmit_and_preserves_attempts(self):
        fleet = self.fleet()
        run_plan(fleet, self.tmp.name)
        fleet2 = self.fleet()
        rep = run_plan(fleet2, self.tmp.name)
        self.assertEqual(fleet2.calls, [])
        self.assertEqual(rep["accounting"]["requests_submitted"], 4)

    def test_orphan_request_counts_against_the_attempt_cap(self):
        rec = Path(self.tmp.name)
        (rec / "20261223-000000-offset-drift196c-PE1_env_replay-aaaaaa.request.json").write_text("{}")   # interrupted
        fleet = self.fleet()
        fleet.fail_calls = {1}
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual([(s, a) for _, s, a, _ in fleet.calls], [(PROBE, 2)])
        self.assertEqual(rep["outcome"], "CAPABILITY_GAP_NO_VERDICT")
        self.assertEqual(rep["step_status"][PROBE], "FAILED_BATCH")
        self.assertEqual(rep["accounting"]["orphan_requests"], 1)
        self.assertEqual(rep["accounting"]["requests_submitted"], 2)

    def test_short_response_is_an_unaccepted_attempt(self):
        fleet = self.fleet()

        def shorten(payload, req, n):
            if (req["corners"]["temperature_c"][0], req["corners"]["supply_v"]["vdd"][0]) == (125.0, 1.62):
                payload["corners"] = payload["corners"][:99]          # one ID absent
            return payload
        fleet.mutators.append(shorten)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "VERDICTS_PARTIAL")
        self.assertEqual(rep["step_status"]["B3"], "FAILED_BATCH")          # both attempts unaccepted
        self.assertEqual(rep["verdicts"]["B3"]["verdict"], "NOT_MEASURED")
        self.assertTrue(any("99 sample(s) returned" in p for a in rep["accounting"]["attempts"]["B3"]
                            for p in a["problems"]))
        self.assertEqual(rep["conditions_measured"], ["B2", "B4"])

    def test_failed_sample_is_listed_and_dropped_never_zero_filled(self):
        fleet = self.fleet(drift_fn=lambda i, T, V: 1e-5)

        def unbracket(payload, req, n):
            if (req["corners"]["temperature_c"][0], req["corners"]["supply_v"]["vdd"][0]) == (125.0, 1.98):
                payload["corners"][3]["measurements"][2]["value"] = 0.5       # out_hi below VREF
            return payload
        fleet.mutators.append(unbracket)
        rep = run_plan(fleet, self.tmp.name)
        self.assertEqual(rep["outcome"], "VERDICTS_ISSUED")
        st = rep["conditions"]["B4"]["stats"]
        self.assertEqual((st["n_requested"], st["n_returned"], st["n_valid_pairs"]), (100, 100, 99))
        self.assertEqual(st["n_failed_condition"], 1)
        self.assertIn("output does not bracket VREF", st["dropped"]["20261085/3"])
        cov = rep["conditions"]["B4"]["evidence"]["coverage"]
        self.assertEqual((cov["valid_pairs"], cov["failed_condition_samples"]), (99, 1))
        self.assertEqual(cov["dropped_by_id"], st["dropped"])
        self.assertAlmostEqual(st["mean_mv"], 0.01, places=9)          # a zero-filled sample would bias it

    def test_dry_run_writes_nothing_and_names_each_request(self):
        pre = preflight(self.tmp.name)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            reqs = oc.dry_run(pre["plan"], pre["reference"])
        self.assertEqual(list(reqs), [PROBE, "B2", "B3", "B4"])
        self.assertEqual(reqs[PROBE]["monte_carlo"]["n"], 1)
        self.assertEqual(sorted(p.relative_to(Path(self.tmp.name)).as_posix() for p in Path(self.tmp.name).rglob("*")
                                if p.is_file()), seeded_names())

    def test_report_cli_exit_code_follows_outcome(self):
        fleet = self.fleet()
        fleet.fail_calls = {2, 3}
        run_plan(fleet, self.tmp.name)
        with mock.patch.object(oc, "RECORDS", Path(self.tmp.name)), \
                mock.patch.object(oc, "load_acceptance", lambda path=None: None), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = oc.main(["report"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["outcome"], "VERDICTS_PARTIAL")
        for o, want in (("VERDICTS_ISSUED", 0), ("VERDICTS_PARTIAL", 2), ("CAPABILITY_GAP_NO_VERDICT", 1),
                        ("NO_CONDITION_MEASURED", 1), ("HEADROOM_UNAVAILABLE", 1), ("INCOMPLETE", 1),
                        ("NOT_RUN", 1)):
            self.assertEqual(od.exit_code(o), want)

    def test_run_cli_refuses_a_foreign_client_before_any_submission(self):
        pre = self.tmp.name
        for version, wait, headroom in (("klt 0.10.11.dev670+ge2af956e0845", None, None),
                                        ("klt 0.7.0+gfc35718e4add", "0", lambda: dict(NO_HEADROOM))):
            with mock.patch.object(oc, "RECORDS", Path(pre)), \
                    mock.patch.object(oc, "load_acceptance", lambda path=None: None), \
                    mock.patch.object(oc.sh, "klt_version", lambda v=version: v), \
                    mock.patch.object(oc.op, "run_one") as submit, \
                    mock.patch.object(oc, "fleet_headroom", headroom or oc.fleet_headroom), \
                    contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                argv = ["run", "--backend", "batch"] + ([] if wait is None else ["--headroom-wait-s", wait])
                self.assertEqual(oc.main(argv), 1)
            submit.assert_not_called()
            self.assertIn("PREFLIGHT REFUSED" if wait is None else "no fleet headroom",
                          out.getvalue() + err.getvalue())


class December29Stop(unittest.TestCase):
    """The December 29 B3 headroom stop reproduces from its committed artifacts."""

    def test_the_stop_record_and_log(self):
        final = oc.RECORDS / "20261229-080634-drift-drift196c-dec869.drift.json"
        self.assertEqual(dut_identity.sha256_file(final),
                         dut_identity.sha256_file(oc.RECORDS / f"{ResumedContinuation.STOPS[-1]}.drift.json"))
        log = oc.RECORDS / "20261229-075018-drift-drift196c-78cbc1.driver.log"
        self.assertTrue(dut_identity.sha256_file(log).removeprefix("sha256:").startswith("78cbc1"))
        text = log.read_text()
        self.assertEqual(len(re.findall(r"(?m)^(?:STOP )?B3 attempt 1: no fleet headroom", text)), 7)
        self.assertNotIn('"accepted":', text)
        self.assertIn(f"wrote {final.name}", text)


if __name__ == "__main__":
    unittest.main()
