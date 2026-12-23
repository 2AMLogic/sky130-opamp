#!/usr/bin/env python3
"""PE1-first continuation of the #196 paired offset-drift screen (B2/B3/B4).

Runs the amendment ``records/offset-drift-plan-196-amendment.json`` as the
operator approved it on 2026-12-06, under the campaign decision record
``records/offset-drift-campaign-196.json``. The amendment's first stop rule is
enforced from that record: no step starts without a decision naming the
amendment's sha256, the ceilings used and the capacity gate (G0) result.

  PE1  probe, n=1     -40 C / 1.62 V   replays accepted B1 sample 20261085/0
  B2   batch, n=100   -40 C / 1.98 V
  B3   batch, n=100   125 C / 1.62 V
  B4   batch, n=100   125 C / 1.98 V

  offset_drift_continue.py run    [--backend batch] [--dry-run] [--headroom-wait-s N]
  offset_drift_continue.py report [--write]

Reference and DUT come from the ORIGINAL run (ledger label ``drift196``): the
accepted B0_ref batch is the reference of every residual and every request is
built from the existing ``dut-drift196/`` snapshot. Nothing is captured anew.
A changed amendment, canonical netlist, bench, DUT, runner, engine or models
library is a stop, never a re-baseline. The continuation keeps its own
append-only ledger (label ``drift196c``); the original plan, its ledger and its
records are read, never written.

Each request is the accepted B1 request with only the corner values changed
(n=1 for PE1), plus the host-rule submit-side capacity wait. The pinned client
(klt 0.7.0) has no ``--wait-for-capacity`` and its request-level wait covers a
Spot-pool refusal only, so the driver itself reads the fleet's headroom
(read-only ``status --json`` and ``admission``) immediately before every
submission and submits nothing while there is no room for one instance. The
read-only check consumes nothing; a refused, failed or interrupted submission
consumes one attempt.

Outcome (`report` exit code): VERDICTS_ISSUED 0 | VERDICTS_PARTIAL 2 |
CAPABILITY_GAP_NO_VERDICT 1 | NO_CONDITION_MEASURED 1 | HEADROOM_UNAVAILABLE 1 |
INCOMPLETE / NOT_RUN 1. A pairing-evidence failure stops the campaign; the
verdict of the affected condition is withheld, never issued. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import offset_drift as od  # noqa: E402
import offset_probe as op  # noqa: E402
import dut_identity  # noqa: E402
import spice_harness as sh  # noqa: E402
from _drift_stats import paired_stats  # noqa: E402
from spice_harness import allocate_record_id, write_new  # noqa: E402

RECORDS, REPO = od.RECORDS, od.REPO
AMENDMENT_PATH = RECORDS / "offset-drift-plan-196-amendment.json"
CAMPAIGN_PATH = RECORDS / "offset-drift-campaign-196.json"
PROBE = "PE1_env_replay"          # the amendment's step name for the PE1 pairing probe
STEPS = (PROBE, "B2", "B3", "B4")
BATCHES = ("B2", "B3", "B4")
SEED_KEYS = ("seed", "process_seed", "mismatch_seed")
REFERENCE_KEYS = {"B0_ref_accepted": "B0_ref", "P0_replay_accepted": "P0_replay", "B1_accepted": "B1"}
MAX_RUNNING_INSTANCES = 8          # amendment: fewer than eight instances running at submission time
FLEET_PROFILE = "batch-runner-submit"
HEADROOM_POLL_S = 15.0
VERDICT_OUTCOMES = ("VERDICTS_ISSUED", "VERDICTS_PARTIAL")
CAPACITY_MARKERS = ("already running", "no capacity", "capacity_refused", "inventory_unavailable", "exceeds")


def exit_code(outcome: str) -> int:
    """0 only for a complete run; 2 for a partial one; 1 for everything else."""
    return {"VERDICTS_ISSUED": 0, "VERDICTS_PARTIAL": 2}.get(outcome, 1)


def _sha(path: Path) -> str:
    path = Path(path)
    return dut_identity.sha256_file(path) if path.is_file() else "<missing>"


# --------------------------------------------------------------- the plan ----

def load_amendment(path: Path = AMENDMENT_PATH) -> dict:
    amd = json.loads(Path(path).read_text())
    for k in ("pinned_identities", "conditions", "proposed_steps", "sample_ids", "budget_ceilings", "screen"):
        if k not in amd:
            raise od.DriftError(f"amendment {path} lacks {k!r}")
    return amd


def load_campaign(path: Path = CAMPAIGN_PATH) -> dict:
    camp = json.loads(Path(path).read_text())
    for k in ("amendment", "ceilings", "g0", "label", "sequence", "reference", "client"):
        if k not in camp:
            raise od.DriftError(f"campaign decision {path} lacks {k!r}")
    return camp


def pinned_provenance(amd: dict) -> dict:
    p = amd["pinned_identities"]
    bare = lambda v: str(v).removeprefix("sha256:")   # klt reports hashes bare; the amendment writes "sha256:<hex>"
    return {"runner_klt_version": p["runner"]["runner_klt_version"],
            "engine_version": str(p["engine"]["version"]),
            "models_lib_sha256": bare(p["models"]["models_lib_sha256"]),
            "netlist_sha256": bare(p["dut"]["bench_netlist_sha256"])}


def provenance_problems(prov: dict, pinned: dict) -> list[str]:
    """Ways a job's echoed provenance differs from, or fails to report, the pins."""
    out = []
    for k, want in pinned.items():
        got = (prov or {}).get(k)
        if got is None:
            out.append(f"{k} missing from the report's provenance")
        elif str(got) != str(want):
            out.append(f"{k} {got!r} differs from the pinned {want!r}")
    return out


def as_plan(amd: dict, camp: dict, orig: dict) -> dict:
    """The amendment's runnable steps in the shape offset_drift's plan-driven
    helpers read (step_table / build_step_request / resolve_steps / budget_ok).
    PE1's condition key resolves against the original plan, which defines C1."""
    conds = {**orig["conditions"], **amd["conditions"]}
    seed = amd["sample_ids"]["seed"]
    seq = []
    for s in amd["proposed_steps"]:
        if s["kind"] == "gate":
            continue
        key = s["condition"].split()[0]
        if key not in conds:
            raise od.DriftError(f"amendment step {s['step']}: unknown condition {key!r}")
        seq.append({"step": s["step"], "kind": s["kind"], "condition": key, "n": s["n"], "seed": seed})
    c = camp["ceilings"]
    return {"sequence": seq, "conditions": conds,
            "budget": {"max_attempts_per_logical_batch": c["max_attempts_per_step"],
                       "max_attempts_probe": c["max_attempts_probe"], "max_requests": c["max_requests"]},
            "max_sample_runs": c["max_sample_runs_including_retries"]}


def load_reference(amd: dict, orig: dict, label: str, records: Path | None = None) -> dict:
    """The original run's accepted B0_ref / P0_replay / B1 attempts, checked
    against the amendment's pins (record id, job id, file hashes, provenance)."""
    records = Path(records) if records else RECORDS
    problems, accepted = [], {}
    pinned = pinned_provenance(amd)
    res = od.resolve_steps(orig, od.load_ledger(label, records), records)
    for pin_name, key in REFERENCE_KEYS.items():
        pin = amd["pinned_identities"]["reference_records"].get(pin_name) or {}
        acc = res[key]["accepted"]
        if not (pin and acc):
            problems.append(f"original {label} {key}: no accepted attempt in the ledger")
            continue
        if acc["record_id"] != pin.get("record_id"):
            problems.append(f"original {key}: accepted attempt {acc['record_id']} is not the pinned {pin.get('record_id')}")
        if acc["provenance"].get("job_id") != pin.get("job_id"):
            problems.append(f"original {key}: job {acc['provenance'].get('job_id')!r} is not the "
                            f"pinned {pin.get('job_id')!r}")
        for kind in ("request", "summary"):
            got = _sha(records / f"{acc['record_id']}.{kind}.json")
            if got != pin.get(f"{kind}_sha256"):
                problems.append(f"original {key}: {kind} record hashes to {got}, the amendment pins "
                                f"{pin.get(f'{kind}_sha256')}")
        problems += [f"original {key}: {p}" for p in provenance_problems(acc["provenance"], pinned)]
        accepted[key] = acc
    steps = od.step_table(orig)
    ids = [od.sample_id(steps["B0_ref"]["seed"], i) for i in range(steps["B0_ref"]["n"])]
    ref, sigma = accepted.get("B0_ref"), None
    if ref:
        rv = [s["vos_v"] * 1e3 for s in ref["samples"].values() if s["ok"]]
        if len(rv) >= 2:
            m = math.fsum(rv) / len(rv)
            sigma = math.sqrt(math.fsum((v - m) ** 2 for v in rv) / (len(rv) - 1))
    b1_stats = None
    if ref and "B1" in accepted:
        st, sc = orig["statistics"], orig["screen"]
        b1_stats = paired_stats(ref["samples"], accepted["B1"]["samples"], ids, confidence=st["confidence_level"],
                                min_pairs=st["minimum_valid_pairs"], screen_mv=sc["sigma_screen_mv"])
    return {"label": label, "accepted": accepted, "ids": ids, "ref_sigma_mv": sigma, "b1_stats": b1_stats,
            "pinned": pinned, "problems": problems}


def preflight(amd: dict, camp: dict, orig: dict | None = None, records: Path | None = None,
              repo: Path | None = None) -> dict:
    """Everything that must hold before any step starts (the amendment's stop
    rules 1-3). Returns {"problems": [...], "plan", "reference"}; a non-empty
    `problems` means the continuation is refused, nothing is submitted."""
    records = Path(records) if records else RECORDS
    repo = Path(repo) if repo else REPO
    orig = orig if orig is not None else od.load_plan()
    problems = []
    rel = camp["amendment"]["path"]
    got = _sha(repo / rel)
    if got != camp["amendment"]["sha256"]:
        problems.append(f"amendment {rel} hashes to {got}; the campaign decision names {camp['amendment']['sha256']}")
    bc, c = amd["budget_ceilings"], camp["ceilings"]
    for mine, theirs in (("max_attempts_per_step", "max_attempts_per_condition_batch"),
                         ("max_attempts_probe", "max_attempts_probe"),
                         ("max_requests", "max_requests"), ("max_sample_runs_including_retries",
                                                            "max_sample_runs_including_retries")):
        if c.get(mine) != bc.get(theirs):
            problems.append(f"campaign ceilings.{mine}={c.get(mine)!r} differs from the amendment's "
                            f"{theirs}={bc.get(theirs)!r}")
    for name in ("original_plan", "original_study", "drift_record"):
        p = amd["pinned_identities"][name]
        if _sha(repo / p["path"]) != p["sha256"]:
            problems.append(f"{name} {p['path']} no longer hashes to the amendment's pin")
    d = amd["pinned_identities"]["dut"]
    snap = records / Path(d["snapshot_dir"]).name
    for what, path, want in (("DUT snapshot", snap / dut_identity.SNAPSHOT_NAME, d["opamp_core_sha256"]),
                             ("bench netlist", records / d["bench_netlist"], d["bench_netlist_sha256"]),
                             ("canonical design netlist", repo / orig["dut"]["source_path"], d["opamp_core_sha256"])):
        got = _sha(path)
        if got != want:
            problems.append(f"{what} hashes to {got}; the amendment pins {want}")
    plan = as_plan(amd, camp, orig)
    if [s["step"] for s in plan["sequence"]] != list(camp["sequence"]):
        problems.append(f"campaign sequence {camp['sequence']} is not the amendment's "
                        f"{[s['step'] for s in plan['sequence']]}")
    ref = load_reference(amd, orig, camp["reference"]["label"], records)
    problems += ref["problems"]
    ref["dut"] = {"source_path": orig["dut"]["source_path"],
                  "snapshot_path": f"{d['snapshot_dir']}/{dut_identity.SNAPSHOT_NAME}",
                  "sha256": d["opamp_core_sha256"]}
    ref["netlist"] = d["bench_netlist"]
    return {"problems": problems, "plan": plan, "reference": ref}


def client_problems(version: str | None, camp: dict) -> list[str]:
    """The run must go through the client that produced the accepted jobs."""
    want = camp["client"]["public_version"]
    public = ((version or "").strip().split() or [""])[-1].split("+", 1)[0]
    if public == want:
        return []
    return [f"client {version!r} is not the pinned klt {want}: run through "
            f"KLT_CMD='{camp['client']['command']}' (the host klt is not changed)"]


# ------------------------------------------------------------- execution ----

def sample_runs(plan: dict, led: dict) -> int:
    """Sample runs consumed: every submitted attempt counts its full n."""
    steps = od.step_table(plan)
    return sum(len(v) * steps[k]["n"] for k, v in led.items() if k in steps)


def budget_state(plan: dict, led: dict, step: dict) -> tuple[bool, str, str]:
    """(may submit, stop token, why). A ceiling reached is a stop token."""
    ok, why = od.budget_ok(plan, led, step)
    if not ok:
        return False, ("request_budget" if "request budget" in why else "attempt_cap"), why
    if sample_runs(plan, led) + step["n"] > plan["max_sample_runs"]:
        return False, "sample_run_budget", f"sample-run budget {plan['max_sample_runs']} exhausted"
    return True, "", ""


def is_capacity_refusal(meta: dict) -> bool:
    text = f"{meta.get('stderr') or ''} {meta.get('payload_error') or ''}".lower()
    return op.is_capacity_error(text) or any(m in text for m in CAPACITY_MARKERS)


def failure_kind(evaluated: dict, meta: dict) -> str:
    if evaluated["accepted"]:
        return "accepted"
    if meta.get("orphan"):
        return "orphan"
    if is_capacity_refusal(meta):
        return "capacity_refusal"
    return "no_report" if not evaluated["samples"] else "unaccepted_response"


def pe1_evidence(plan: dict, res: dict, ref: dict) -> dict:
    """Amendment pairing evidence (2): PE1 reproduces accepted B1 sample 0 with
    equal seeds and |dVos| <= 40 uV, at the pinned provenance."""
    sid = od.sample_id(od.step_table(plan)[PROBE]["seed"], 0)
    pe1 = res[PROBE]["accepted"]
    out = {"sample_id": sid, "tolerance_uv": od.SAMPLE_REPLAY_TOL_V * 1e6, "compared_to": "accepted B1 sample"}
    if not pe1:
        out.update(ok=False if res[PROBE]["status"] == "FAILED_BATCH" else None,
                   detail="PE1 not accepted" + (" after the attempt cap" if res[PROBE]["status"] == "FAILED_BATCH" else ""))
        return out
    out.update(record_id=pe1["record_id"], job_id=pe1["provenance"].get("job_id"))
    a, b = ref["accepted"].get("B1", {}).get("samples", {}).get(sid), pe1["samples"].get(sid)
    if not (a and b and a["ok"] and b["ok"]):
        out.update(ok=False, detail="PE1 or the accepted B1 sample has no finite Vos")
        return out
    seeds_equal = all(b.get(k) is not None and a.get(k) == b.get(k) for k in SEED_KEYS)
    pp = provenance_problems(pe1["provenance"], ref["pinned"])
    diff_v = b["vos_v"] - a["vos_v"]
    out.update(seed_equal=seeds_equal, seeds={k: {"b1": a.get(k), "pe1": b.get(k)} for k in SEED_KEYS},
               accepted_b1_vos_v=a["vos_v"], pe1_vos_v=b["vos_v"], vos_diff_uv=diff_v * 1e6,
               provenance_problems=pp,
               ok=seeds_equal and abs(diff_v) <= od.SAMPLE_REPLAY_TOL_V and not pp)
    return out


def provenance_evidence(res: dict, pinned: dict) -> dict:
    """Amendment pairing evidence (3): every accepted job reports the pinned runner, engine, models and bench."""
    used = [n for n, r in res.items() if r.get("accepted")]
    bad = {n: p for n, p in ((n, provenance_problems(r["accepted"]["provenance"], pinned))
                             for n, r in res.items() if n in used) if p}
    return {"ok": (not bad) if used else None, "steps_checked": used, "problems": bad or None}


def condition_entries(plan: dict, res: dict, ref: dict, orig: dict) -> dict:
    """Per condition: paired statistics against the original REF, and the
    amendment's per-condition pairing evidence (1) echoed seeds and (4) the
    statistical sanity gate."""
    steps = od.step_table(plan)
    ref_acc = ref["accepted"].get("B0_ref")
    st_cfg, screen = orig["statistics"], orig["screen"]["sigma_screen_mv"]
    out = {}
    for name in BATCHES:
        step, r = steps[name], res[name]
        acc = r["accepted"]
        entry = {"condition": plan["conditions"][step["condition"]], "step": name,
                 "status": r["status"], "attempts": len(r["attempts"])}
        if ref_acc and acc:
            st = paired_stats(ref_acc["samples"], acc["samples"], ref["ids"], confidence=st_cfg["confidence_level"],
                              min_pairs=st_cfg["minimum_valid_pairs"], screen_mv=screen)
            bad = [i for i, s in acc["samples"].items()
                   if i in ref_acc["samples"] and any(s.get(k) != ref_acc["samples"][i].get(k) for k in SEED_KEYS)]
            missing = [i for i, s in acc["samples"].items() if s.get("seed") is None or s.get("mismatch_seed") is None]
            limit = 0.5 * ref["ref_sigma_mv"] if ref["ref_sigma_mv"] is not None else None
            entry["stats"] = st
            entry["evidence"] = {
                "echoed_seeds_equal": not bad and not missing, "differing_ids": bad,
                "ids_without_echoed_seed": missing,
                "statistical_sanity_gate": {
                    "ok": st["sigma_mv"] is not None and limit is not None and st["sigma_mv"] < limit,
                    "residual_sigma_mv": st["sigma_mv"], "reference_sigma_mv": ref["ref_sigma_mv"],
                    "limit_mv": limit},
                "coverage": {"requested": st["n_requested"], "returned": st["n_returned"],
                             "valid_pairs": st["n_valid_pairs"], "failed_condition_samples": st["n_failed_condition"],
                             "failed_reference_samples_invalidating_pairs": st["n_failed_reference"],
                             "dropped_by_id": st["dropped"]}}
        else:
            entry["stats"] = entry["evidence"] = None
        out[name] = entry
    return out


def continuation_report(plan: dict, camp: dict, ref: dict, label: str, records: Path | None = None,
                        orig: dict | None = None) -> dict:
    """Everything the continuation states, as a pure function of its ledger."""
    orig = orig if orig is not None else od.load_plan()
    led = od.load_ledger(label, records, frozenset(STEPS))
    res = od.resolve_steps(plan, led, records)
    pe1 = pe1_evidence(plan, res, ref)
    prov = provenance_evidence(res, ref["pinned"])
    conds = condition_entries(plan, res, ref, orig)
    measured = [n for n in BATCHES if conds[n]["evidence"]]

    def per_item(key):
        seen = {n: c["evidence"][key] for n, c in conds.items() if c["evidence"]}
        if key == "statistical_sanity_gate":
            seen = {n: v["ok"] for n, v in seen.items()}
        return {"ok": all(seen.values()) if seen else None, "per_condition": seen or None}

    items = {"pe1_replay": pe1, "provenance_pinned": prov,
             "echoed_seeds_equal": per_item("echoed_seeds_equal"),
             "statistical_sanity_gate": per_item("statistical_sanity_gate")}
    failed = sorted(k for k, v in items.items() if v["ok"] is False)
    unevaluated = sorted(k for k, v in items.items() if v["ok"] is None)
    evidence_holds = pe1["ok"] is True and prov["ok"] is True
    verdicts, withheld = None, []
    if measured:
        verdicts = {}
        for n, c in conds.items():
            ev = c["evidence"]
            if not ev:
                verdicts[n] = {"verdict": "NOT_MEASURED"}
            elif evidence_holds and ev["echoed_seeds_equal"] and ev["statistical_sanity_gate"]["ok"]:
                verdicts[n] = {"verdict": c["stats"]["verdict"], "reason": c["stats"]["verdict_reason"]}
            else:
                verdicts[n] = None            # CAPABILITY GAP for this condition: no drift verdict
                withheld.append(n)
    steps_done = {n: r["status"] for n, r in res.items()}
    if failed:
        outcome = "CAPABILITY_GAP_NO_VERDICT"
    elif all(x == "PENDING" for x in steps_done.values()):
        outcome = "NOT_RUN"
    elif any(x in ("PENDING", "RETRYING") for x in steps_done.values()):
        outcome = "INCOMPLETE"
    elif not measured:
        outcome = "NO_CONDITION_MEASURED"
    elif unevaluated:
        outcome = "CAPABILITY_GAP_NO_VERDICT"
    elif len(measured) < len(BATCHES):
        outcome = "VERDICTS_PARTIAL"
    else:
        outcome = "VERDICTS_ISSUED"
    steps = od.step_table(plan)
    attempts = {}
    for n, r in res.items():
        attempts[n] = []
        for ev, meta in zip(r["attempts"], led.get(n, [])):
            hr = meta.get("headroom") or {}
            attempts[n].append({"record_id": ev["record_id"], "attempt": ev["attempt"], "accepted": ev["accepted"],
                                "failure_kind": failure_kind(ev, meta), "problems": ev["problems"][:5],
                                "job_id": ev["provenance"].get("job_id"),
                                "headroom": {k: hr.get(k) for k in ("observed_at", "instance_count", "admission_status")}})
    n_attempts = sum(len(v) for v in attempts.values())
    b1 = ref["b1_stats"]
    return {"plan": camp["amendment"]["path"], "amendment_sha256": camp["amendment"]["sha256"],
            "operator_ruling": camp["operator_ruling"], "g0": camp["g0"], "ceilings": camp["ceilings"],
            "outcome": outcome, "exit_code": exit_code(outcome),
            "conditions_measured": measured,
            "conditions_not_measured": [n for n in BATCHES if n not in measured],
            "step_status": steps_done, "pe1": pe1,
            "pairing_evidence": {"items": items, "failed_items": failed, "unevaluated_items": unevaluated},
            "reference": {"label": ref["label"], "record_id": (ref["accepted"].get("B0_ref") or {}).get("record_id"),
                          "job_id": ((ref["accepted"].get("B0_ref") or {}).get("provenance") or {}).get("job_id"),
                          "n_requested": len(ref["ids"]), "sigma_mv": ref["ref_sigma_mv"]},
            "b1": None if b1 is None else {
                "verdict": b1["verdict"], "sigma_mv": b1["sigma_mv"], "sigma_ci_mv": b1["sigma_ci_mv"],
                "mean_mv": b1["mean_mv"], "max_abs_mv": b1["max_abs_mv"], "n_valid_pairs": b1["n_valid_pairs"],
                "conditional_on_pairing": True},
            "conditions": conds, "verdicts": verdicts, "verdicts_withheld": withheld,
            "accounting": {"requests_submitted": n_attempts, "max_requests": plan["budget"]["max_requests"],
                           "sample_runs": sample_runs(plan, led), "max_sample_runs": plan["max_sample_runs"],
                           "capacity_refusals": sum(a["failure_kind"] == "capacity_refusal"
                                                    for v in attempts.values() for a in v),
                           "orphan_requests": sum(a["failure_kind"] == "orphan" for v in attempts.values() for a in v),
                           "attempts": attempts},
            "provenance": {n: r["accepted"]["provenance"] for n, r in res.items() if r["accepted"]}}


def gate_stop(rep: dict) -> str | None:
    """Why no further step may be submitted after the current one."""
    if rep["pe1"]["ok"] is False:
        return "provenance_pinned" if rep["pe1"].get("provenance_problems") else "pe1_replay"
    if rep["pairing_evidence"]["items"]["provenance_pinned"]["ok"] is False:
        return "provenance_pinned"
    failed = rep["pairing_evidence"]["failed_items"]
    return failed[0] if failed else None


# ------------------------------------------------------------ fleet headroom --

def _run(argv: list[str], timeout: float) -> tuple[int | None, str, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, "", f"{type(exc).__name__}: {exc}"
    return p.returncode, p.stdout, p.stderr


def headroom_ok(obs: dict, below: int | None = None) -> bool:
    """The amendment's G0 criterion, as a function of one read-only observation:
    a readable inventory with fewer than `below` instances running AND an
    admission that would be admitted. Anything else is no room."""
    below = MAX_RUNNING_INSTANCES if below is None else below
    if obs.get("problems"):
        return False
    n = obs.get("instance_count")
    return (isinstance(n, int) and not isinstance(n, bool) and n < below
            and obs.get("admission_status") == "admitted" and bool(obs.get("observed_at")))


def fleet_headroom(script: str | None = None, profile: str = FLEET_PROFILE, timeout: float = 150.0) -> dict:
    """Read-only fleet inventory (``status --json``) and admission preview
    (``admission --image-profile sim --instances 1``), both through the 2am
    provision script ``$KLT_BATCH_PROVISION_SCRIPT``. Nothing is written,
    launched or reserved; an unreadable answer is reported, never guessed."""
    script = script or os.environ.get("KLT_BATCH_PROVISION_SCRIPT", "")
    obs = {"source": "infra/aws/batch-fleet-provision.sh status --json; admission --image-profile sim --instances 1",
           "profile": profile, "problems": []}
    if not script or not Path(script).is_file():
        obs["problems"].append("fleet provision script unavailable (KLT_BATCH_PROVISION_SCRIPT unset or not a file)")
        return obs
    rc, out, err = _run([script, "status", "--json", "--profile", profile], timeout)
    if rc != 0:
        obs["problems"].append(f"status --json exit {rc}: {(err or out).strip()[-300:]}")
        return obs
    try:
        st = json.loads(out)
    except ValueError:
        obs["problems"].append("status --json printed no JSON document")
        return obs
    for k in ("observed_at", "instance_count", "instance_cap", "vcpus_in_use", "vcpus_reserved", "vcpu_budget"):
        obs[k] = st.get(k)
    rc, out, err = _run([script, "admission", "--image-profile", "sim", "--instances", "1", "--profile", profile], timeout)
    if rc != 0:
        obs["problems"].append(f"admission exit {rc}: {(err or out).strip()[-300:]}")
        return obs
    try:
        adm = json.loads(out)
    except ValueError:
        obs["problems"].append("admission printed no JSON document")
        return obs
    obs.update(admission_status=adm.get("status"), admission_reason=adm.get("reason"),
               admission_observed_at=adm.get("observed_at"),
               admission_instance_types=[t.get("type") for t in adm.get("instance_types") or []])
    return obs


def wait_for_headroom(headroom, wait_s: float, poll_s: float, sleep, clock, log, what: str,
                      below: int | None = None) -> dict | None:
    """Poll the read-only check until there is room for one instance, for at
    most `wait_s`; None means nothing was submitted."""
    started = clock()
    while True:
        obs = headroom()
        if headroom_ok(obs, below):
            return obs
        why = "; ".join(obs.get("problems") or [f"{obs.get('instance_count')} instance(s) running, "
                                                f"admission {obs.get('admission_status')!r}"])
        elapsed = clock() - started
        if elapsed >= wait_s:
            log(f"STOP {what}: no fleet headroom within {wait_s:g}s ({why})")
            return None
        log(f"{what}: no fleet headroom ({why}); re-checking in {poll_s:g}s")
        sleep(poll_s)


# ------------------------------------------------------------------ driver --

def default_submit(req: dict, label: str, backend: str | None, extra: dict) -> None:
    op.run_one(req, label, backend, mc=req["monte_carlo"], extra=extra)


def dry_run(plan: dict, ref: dict) -> dict:
    """The four requests, built exactly as they would be submitted; nothing is written."""
    return {s["step"]: od.build_step_request(plan, s, ref["netlist"]) for s in plan["sequence"]}


def execute(plan: dict, camp: dict, ref: dict, label: str, backend: str | None = None, submit=default_submit,
            records: Path | None = None, log=lambda m: print(m, flush=True), headroom=None,
            headroom_wait_s: float | None = None, poll_s: float = HEADROOM_POLL_S, sleep=time.sleep,
            clock=time.monotonic, orig: dict | None = None) -> dict:
    """Run (or resume) the continuation: PE1 first, then B2, B3, B4, one request
    at a time, each behind a fresh read-only headroom check. Retries a step
    once with the identical request, stops the campaign on a failed pairing
    gate or a reached request/sample-run ceiling, and never runs anything locally."""
    records = Path(records) if records else RECORDS
    headroom = headroom or fleet_headroom
    wait_s = camp["ceilings"]["max_attempt_wait_s"] if headroom_wait_s is None else headroom_wait_s
    below = camp["g0"]["required_below"]
    orig = orig if orig is not None else od.load_plan()
    steps = od.step_table(plan)
    amend_name = Path(camp["amendment"]["path"]).name
    stop = None
    for name in [s["step"] for s in plan["sequence"]]:
        step = steps[name]
        while True:
            led = od.load_ledger(label, records, frozenset(STEPS))
            res = od.resolve_steps(plan, led, records)
            gate = gate_stop(continuation_report(plan, camp, ref, label, records, orig))
            if gate:
                stop = (name, gate)
                break
            if res[name]["accepted"]:
                break
            ok, token, why = budget_state(plan, led, step)
            if not ok:
                log(f"STOP {name}: {why}")
                if token != "attempt_cap":
                    stop = (name, token)
                    break
                break
            attempt = len(led.get(name, [])) + 1
            what = f"{name} attempt {attempt}"
            hr = wait_for_headroom(headroom, wait_s, poll_s, sleep, clock, log, what, below)
            if hr is None:
                stop = (name, "headroom")
                break
            req = od.build_step_request(plan, step, ref["netlist"])
            extra = {"dut": ref["dut"], "headroom": hr,
                     "drift": {"label": label, "step": name, "attempt": attempt, "condition": step["condition"],
                               "plan": amend_name, "reference_label": ref["label"],
                               "reference_record_id": ref["accepted"]["B0_ref"]["record_id"]}}
            submit(req, f"{label}-{name}" + ("" if attempt == 1 else f"-r{attempt}"), backend, extra)
            led = od.load_ledger(label, records, frozenset(STEPS))
            res = od.resolve_steps(plan, led, records)
            last = res[name]["attempts"][-1]
            log(json.dumps({"step": name, "attempt": attempt, "accepted": last["accepted"],
                            "problems": last["problems"][:3], "job_id": last["provenance"].get("job_id")}))
        if stop:
            break
    rep = continuation_report(plan, camp, ref, label, records, orig)
    if stop:
        rep["stopped_at"], rep["stop_reason"] = stop
        if stop[1] == "headroom":
            rep.update(outcome="HEADROOM_UNAVAILABLE", exit_code=exit_code("HEADROOM_UNAVAILABLE"))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "report"):
        p = sub.add_parser(name)
        if name == "run":
            p.add_argument("--backend")
            p.add_argument("--dry-run", action="store_true",
                           help="print the four requests and the preflight result; write and submit nothing")
            p.add_argument("--headroom-wait-s", type=float, default=None,
                           help="longest read-only wait for fleet headroom before one submission "
                                "(default: the campaign record's ceilings.max_attempt_wait_s)")
        else:
            p.add_argument("--write", action="store_true", help="write the report as a new *.drift.json record")
    a = ap.parse_args(argv)
    try:
        amd, camp, orig = load_amendment(), load_campaign(), od.load_plan()
        pre = preflight(amd, camp, orig, records=RECORDS)
    except (od.DriftError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    label = camp["label"]
    problems = list(pre["problems"])
    if a.cmd == "run" and not getattr(a, "dry_run", False):
        problems += client_problems(sh.klt_version(), camp)
    for p in problems:
        print(f"PREFLIGHT REFUSED: {p}", file=sys.stderr)
    if problems:
        return 1
    if a.cmd == "report":
        rep, write = continuation_report(pre["plan"], camp, pre["reference"], label, RECORDS, orig), a.write
    elif a.dry_run:
        for step, req in dry_run(pre["plan"], pre["reference"]).items():
            print(f"== {step}\n{json.dumps(req, indent=2)}")
        return 0
    else:
        rep = execute(pre["plan"], camp, pre["reference"], label, a.backend, records=RECORDS,
                      headroom_wait_s=a.headroom_wait_s, orig=orig)
        rep = {"label": label, "dut": pre["reference"]["dut"], **rep}
        write = True
    if write:
        rid = allocate_record_id(RECORDS, f"drift-{label}")
        write_new(RECORDS / f"{rid}.drift.json", json.dumps(rep, indent=2) + "\n")
        print(f"wrote {rid}.drift.json")
    print(json.dumps({"outcome": rep["outcome"], "verdicts": rep["verdicts"],
                      "conditions_not_measured": rep["conditions_not_measured"],
                      "failed_pairing_items": rep["pairing_evidence"]["failed_items"],
                      "accounting": {k: rep["accounting"][k] for k in
                                     ("requests_submitted", "sample_runs", "capacity_refusals", "orphan_requests")},
                      "stop_reason": rep.get("stop_reason")}, indent=2))
    return exit_code(rep["outcome"])


if __name__ == "__main__":
    sys.exit(main())
