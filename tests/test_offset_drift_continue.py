"""Simulator-free tests for sim/offset-capability/bin/offset_drift_continue.py
(issue #196): the PE1-first continuation of the offset-drift screen."""
import contextlib
import copy
import io
import json
import math
import shutil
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
PINNED = oc.pinned_provenance(AMD)
SEED = AMD["sample_ids"]["seed"]
IDS = [f"{SEED}/{i}" for i in range(100)]
REFERENCE_RECORDS = [v["record_id"] for v in AMD["pinned_identities"]["reference_records"].values()]
LABEL = CAMP["label"]
PROBE = "PE1_env_replay"            # the amendment's name for the PE1 probe
OK_HEADROOM = {"ok": True, "observed_at": "2026-12-23T14:00:00Z", "instance_count": 6, "instance_cap": 50,
               "vcpus_in_use": 96, "vcpus_reserved": 96, "vcpu_budget": 224,
               "admission_status": "admitted", "admission_reason": None}
NO_HEADROOM = dict(OK_HEADROOM, ok=False, instance_count=9, admission_status="capacity_refused",
                   admission_reason="9 instance(s) already running + 1 requested exceeds ...")


SNAPSHOT = ("dut-drift196/opamp_core.spice", "dut-drift196/offset_dc.spice")


def seed_original(tmp):
    """The accepted original B0_ref / P0 / B1 records and the DUT snapshot, copied into a temp ledger."""
    for rid in REFERENCE_RECORDS:
        for ext in ("request.json", "summary.json", "klt.json"):
            shutil.copy(oc.RECORDS / f"{rid}.{ext}", Path(tmp) / f"{rid}.{ext}")
    for rel in SNAPSHOT:
        (Path(tmp) / rel).parent.mkdir(exist_ok=True)
        shutil.copy(oc.RECORDS / rel, Path(tmp) / rel)


def seeded_names():
    return sorted([f"{rid}.{ext}" for rid in REFERENCE_RECORDS for ext in ("request.json", "summary.json", "klt.json")]
                  + list(SNAPSHOT))


class FakeFleet:
    """Stands in for `klt sim` on the pinned client: PE1 returns the accepted B1
    sample, a batch returns REF's realization plus ``drift_fn``, with REF's seeds."""

    def __init__(self, records, ref, drift_fn=lambda i, T, V: 0.0, runner=PINNED["runner_klt_version"]):
        self.records, self.ref, self.drift_fn, self.runner = Path(records), ref, drift_fn, runner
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
                                "engine": "ngspice", "engine_version": PINNED["engine_version"],
                                "models_lib_sha256": PINNED["models_lib_sha256"],
                                "netlist_sha256": PINNED["netlist_sha256"],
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


def preflight(tmp):
    return oc.preflight(AMD, CAMP, records=Path(tmp))


def run_plan(fleet, tmp, headroom=lambda: dict(OK_HEADROOM), **kw):
    pre = preflight(tmp)
    clock = Clock()
    return oc.execute(pre["plan"], CAMP, pre["reference"], LABEL, None, submit=fleet, records=Path(tmp),
                      log=lambda *_: None, headroom=headroom, sleep=clock.sleep, clock=clock, **kw)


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
        self.assertTrue(any("amendment" in p for p in oc.preflight(AMD, camp, records=oc.RECORDS)["problems"]))
        camp = copy.deepcopy(CAMP)
        camp["ceilings"]["max_requests"] = 9
        self.assertTrue(any("max_requests" in p for p in oc.preflight(AMD, camp, records=oc.RECORDS)["problems"]))
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for rel in SNAPSHOT:
                (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(oc.RECORDS / rel, tmp / rel)
            tmp.joinpath("dut-drift196", "offset_dc.spice").write_text(".include opamp_core.spice\n")
            probs = oc.preflight(AMD, CAMP, records=tmp, repo=tmp)["problems"]
            self.assertTrue(any("bench netlist" in p for p in probs), probs)
            self.assertFalse(any("DUT snapshot" in p for p in probs), probs)


class CommittedContinuation(unittest.TestCase):
    """The committed continuation ledger (one PE1 attempt, 2026-12-23) recomputes to
    the recorded capability gap: exact replay on a changed fleet image."""

    def test_committed_ledger_is_the_pe1_capability_gap(self):
        pre = preflight(oc.RECORDS)
        rep = oc.continuation_report(pre["plan"], CAMP, pre["reference"], LABEL, oc.RECORDS)
        committed = json.loads((oc.RECORDS / "20261223-135839-drift-drift196c-933b68.drift.json").read_text())
        self.assertEqual(rep, {k: committed[k] for k in rep})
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
        self.assertTrue(oc.is_capacity_refusal({"stderr": "9 instance(s) already running + 1 requested exceeds "
                                                          "BATCH_MAX_CONCURRENT_INSTANCES=8"}))
        self.assertFalse(oc.is_capacity_refusal({"stderr": "klt sim exit 1: no JSON report on stdout"}))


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
        pre = oc.preflight(AMD, camp, records=Path(self.tmp.name))      # a tighter ceiling than the amendment's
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
        with mock.patch.object(oc, "RECORDS", Path(self.tmp.name)), contextlib.redirect_stdout(io.StringIO()) as out:
            code = oc.main(["report"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["outcome"], "VERDICTS_PARTIAL")
        for o, want in (("VERDICTS_ISSUED", 0), ("VERDICTS_PARTIAL", 2), ("CAPABILITY_GAP_NO_VERDICT", 1),
                        ("NO_CONDITION_MEASURED", 1), ("HEADROOM_UNAVAILABLE", 1), ("INCOMPLETE", 1),
                        ("NOT_RUN", 1)):
            self.assertEqual(oc.exit_code(o), want)

    def test_run_cli_refuses_a_foreign_client_before_any_submission(self):
        pre = self.tmp.name
        for version, wait, headroom in (("klt 0.10.11.dev670+ge2af956e0845", None, None),
                                        ("klt 0.7.0+gfc35718e4add", "0", lambda: dict(NO_HEADROOM))):
            with mock.patch.object(oc, "RECORDS", Path(pre)), \
                    mock.patch.object(oc.sh, "klt_version", lambda v=version: v), \
                    mock.patch.object(oc, "default_submit") as submit, \
                    mock.patch.object(oc, "fleet_headroom", headroom or oc.fleet_headroom), \
                    contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                argv = ["run", "--backend", "batch"] + ([] if wait is None else ["--headroom-wait-s", wait])
                self.assertEqual(oc.main(argv), 1)
            submit.assert_not_called()
            self.assertIn("PREFLIGHT REFUSED" if wait is None else "no fleet headroom",
                          out.getvalue() + err.getvalue())


if __name__ == "__main__":
    unittest.main()
