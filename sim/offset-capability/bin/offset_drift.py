#!/usr/bin/env python3
"""Paired offset-drift screen for ideal single-point correction (issue #196).

Executes the plan committed in records/offset-drift-plan-196.json: one
immutable DUT snapshot, the same 100 mismatch sample IDs measured at a
reference condition (TT, 27 C, 1.8 V) and at -40/125 C x 1.62/1.98 V, and the
per-sample residual Vos(condition) - Vos(reference) joined by sample ID.

  offset_drift.py run    --label NAME [--backend NAME] [--dry-run]
  offset_drift.py resume --label NAME [--backend NAME]
  offset_drift.py report --label NAME          # recompute from committed records

Every request goes through `klt sim` (one at a time, as `monte_carlo`
requests; the batch fleet on dispatch hosts). This script never launches
ngspice. The execution state is the committed attempt ledger (one
`*.summary.json` per attempt, tagged with `drift`), so `resume` and `report`
recompute everything from raw records and nothing is rewritten (append-only).

A drift verdict is issued only when the pairing evidence of the plan holds;
otherwise the result is a CAPABILITY GAP and no drift conclusion is drawn.

Report `outcome` (and the exit code of every subcommand):
  VERDICTS_ISSUED               every declared condition measured, evidence held   exit 0
  VERDICTS_PARTIAL              evidence held for the measured conditions, but at
                                least one condition is NOT_MEASURED (its batch hit
                                the attempt cap)                                    exit 2
  NO_CONDITION_MEASURED         reference and probe accepted, every condition batch
                                hit the attempt cap (e.g. fleet-capacity refusals);
                                not a pairing capability gap                         exit 1
  CAPABILITY_GAP_NO_VERDICT     pairing evidence failed or is unevaluable            exit 1
  STOPPED_NO_REFERENCE_OR_PROBE / INCOMPLETE / NOT_RUN                               exit 1

The special-function math and paired-residual statistics live in the sibling
module ``_drift_stats.py`` and are re-exported here. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _drift_stats import (  # noqa: E402, F401
    DriftError,
    _betacf,
    betainc,
    chi2_quantile,
    gammainc,
    paired_stats,
    t_cdf,
    t_quantile,
)
import offset_probe as op  # noqa: E402
from offset_probe import RECORDS, REPO  # noqa: E402
import dut_identity  # noqa: E402
from spice_harness import allocate_record_id, write_new  # noqa: E402

PLAN_PATH = RECORDS / "offset-drift-plan-196.json"
SEED_KEYS = ("seed", "process_seed", "mismatch_seed")
SAMPLE_REPLAY_TOL_V = op.CONTROL_TOL_V   # 40 uV, plan: pairing_evidence
# Pairing-evidence items that can only be evaluated on a measured condition.
CONDITION_DEPENDENT_ITEMS = frozenset({"echoed_seeds_equal", "statistical_sanity_gate"})
VERDICT_OUTCOMES = ("VERDICTS_ISSUED", "VERDICTS_PARTIAL")


def exit_code(outcome: str) -> int:
    """0 only for a complete run; 2 for a partial one; 1 for everything else."""
    return {"VERDICTS_ISSUED": 0, "VERDICTS_PARTIAL": 2}.get(outcome, 1)


# ----------------------------------------------------- response handling ----

def load_plan(path: Path = PLAN_PATH) -> dict:
    plan = json.loads(Path(path).read_text())
    for k in ("sequence", "conditions", "budget", "dut", "seed_and_sample_mapping"):
        if k not in plan:
            raise DriftError(f"plan {path} lacks {k!r}")
    return plan


def step_table(plan: dict) -> dict:
    return {s["step"]: s for s in plan["sequence"]}


def sample_id(seed: int, index: int) -> str:
    return f"{seed}/{index}"


def build_step_request(plan: dict, step: dict, netlist: str) -> dict:
    cond = plan["conditions"][step["condition"]]
    mc = {"n": step["n"], "seed": step["seed"]}
    return op.build_request("offset", True, mc, corner="tt", keep_artifacts=False, netlist=netlist,
                            temperature_c=cond["temperature_c"], vdd=cond["vdd_v"])


def validate_response(payload, step: dict, cond: dict) -> tuple[list[str], dict]:
    """(batch-level problems, ID -> sample) for a klt response.

    Problems make the ATTEMPT unaccepted (plan: attempt_acceptance). Within an
    accepted attempt, a failed sample stays a failed sample. Duplicate and
    out-of-range IDs are batch-level problems (no ID is trusted)."""
    probs: list[str] = []
    if not isinstance(payload, dict) or not isinstance(payload.get("corners"), list):
        return ["response has no corners[]"], {}
    mc = {"n": step["n"], "seed": step["seed"]}
    probs += op.check_echo(payload, mc, cond["process"])
    samples = op.extract_samples(payload, "offset")
    by_id: dict[str, dict] = {}
    for c, s in zip(payload["corners"], samples):
        m = c.get("monte_carlo") if isinstance(c.get("monte_carlo"), dict) else {}
        idx = m.get("sample_index")
        if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < step["n"]:
            probs.append(f"sample with unusable sample_index {idx!r}")
            continue
        sid = sample_id(step["seed"], idx)
        if sid in by_id:
            probs.append(f"duplicate sample id {sid}")
            continue
        T, V = c.get("temperature_c"), (c.get("supply_v") or {}).get("vdd")
        if not (op._num(T) and abs(T - cond["temperature_c"]) < 1e-9):
            probs.append(f"{sid}: temperature echo {T!r} != requested {cond['temperature_c']!r}")
        if not (op._num(V) and abs(V - cond["vdd_v"]) < 1e-9):
            probs.append(f"{sid}: vdd echo {V!r} != requested {cond['vdd_v']!r}")
        rec = {"ok": bool(s["ok"] and op._num(s.get("vos_v"))), "reason": s.get("reason"),
               "seed": m.get("seed"), "process_seed": m.get("process_seed"),
               "mismatch_seed": m.get("mismatch_seed")}
        if rec["ok"]:
            rec["vos_v"] = s["vos_v"]
        elif rec["reason"] is None:
            rec["reason"] = "ok flag without finite vos_v"
        by_id[sid] = rec
    return probs, by_id


def provenance(payload: dict) -> dict:
    env = (payload or {}).get("environment") or {}
    remote = env.get("remote") or {}
    return {"job_id": remote.get("job_id"), "runner_klt_version": remote.get("runner_klt_version"),
            "client_klt_version": remote.get("client_klt_version"),
            "runner_compatibility": remote.get("runner_compatibility"),
            "instance_type": remote.get("instance_type"),
            "engine": env.get("engine"), "engine_version": env.get("engine_version"),
            "models_lib_sha256": env.get("models_lib_sha256"), "netlist_sha256": env.get("netlist_sha256")}


def closure_dut_sha256(payload) -> str | None:
    """The DUT hash a report's ``netlist_closure`` names for the snapshot file,
    or None when it names none."""
    env = payload.get("environment") if isinstance(payload, dict) else None
    for item in (env or {}).get("netlist_closure") or []:
        if isinstance(item, dict) and Path(str(item.get("path", ""))).name == dut_identity.SNAPSHOT_NAME:
            return item.get("sha256")
    return None


# ------------------------------------------------------------- the ledger ----

LEDGER_STEPS = frozenset({"B0_ref", "P0_replay", "B1", "B2", "B3", "B4"})


def load_ledger(label: str, records: Path | None = None, steps: frozenset = LEDGER_STEPS) -> dict[str, list[dict]]:
    """step -> attempt metas (ordered by record id = time), read from committed
    summaries. A request file with NO summary (the run was interrupted while
    the request was in flight) is an orphan attempt: it is counted against the
    caps, as an unaccepted attempt, because it may have reached the backend.
    `steps` is the step-name whitelist of the ledger being read (a separate
    ledger, e.g. a continuation, names its own)."""
    records = Path(records) if records else RECORDS
    led: dict[str, list[dict]] = {}
    seen = set()
    for p in sorted(records.glob("*.summary.json")):
        try:
            meta = json.loads(p.read_text())
        except ValueError:
            continue
        d = meta.get("drift") if isinstance(meta, dict) else None
        if isinstance(d, dict) and d.get("label") == label:
            meta["_path"] = str(p)
            seen.add(meta["record_id"])
            led.setdefault(d["step"], []).append(meta)
    pat = re.compile(rf"^(\d{{8}}-\d{{6}}-offset-{re.escape(label)}-(?P<step>[A-Za-z0-9_]+?)(?:-r\d+)?-[0-9a-f]{{6}})\.request\.json$")
    for p in sorted(records.glob("*.request.json")):
        m = pat.match(p.name)
        if m and m.group(1) not in seen and m.group("step") in steps:
            led.setdefault(m.group("step"), []).append(
                {"record_id": m.group(1), "exit_code": None, "orphan": True,
                 "stderr": "orphan request: no summary record (run interrupted while in flight)",
                 "drift": {"label": label, "step": m.group("step"), "attempt": 0}})
    for v in led.values():
        v.sort(key=lambda m: m["record_id"])
        for i, m in enumerate(v, 1):
            m["drift"]["attempt"] = i
    return led


def evaluate_attempt(meta: dict, step: dict, cond: dict, records: Path | None = None,
                     with_dut_sha256: bool = False) -> dict:
    """Re-read an attempt's raw klt report and judge it. Pure function of the
    committed records, so execution and `report` agree. `with_dut_sha256` adds
    to the provenance of an attempt with recovered samples the DUT hash its
    report's netlist closure names: a driver that pins the DUT opts in, and
    the response is still read once."""
    records = Path(records) if records else RECORDS
    path = records / f"{meta['record_id']}.klt.json"
    payload = None
    if path.is_file():
        try:
            payload = json.loads(path.read_text())
        except ValueError:
            payload = None
    if not isinstance(payload, dict):
        return {"record_id": meta["record_id"], "attempt": meta["drift"]["attempt"], "accepted": False,
                "problems": [f"no usable klt report (exit {meta.get('exit_code')}; "
                             f"{(meta.get('stderr') or '').strip()[-200:]})"], "samples": {}, "provenance": {}}
    probs, by_id = validate_response(payload, step, cond)
    prov = provenance(payload)
    if with_dut_sha256 and by_id:
        prov["dut_sha256"] = closure_dut_sha256(payload)
    return {"record_id": meta["record_id"], "attempt": meta["drift"]["attempt"], "accepted": not probs,
            "problems": probs, "samples": by_id, "provenance": prov}


def resolve_steps(plan: dict, led: dict, records: Path | None = None, with_dut_sha256: bool = False) -> dict:
    """step -> {"attempts": [evaluated...], "accepted": evaluated|None, "status"}."""
    steps = step_table(plan)
    out = {}
    for name, step in steps.items():
        cond = plan["conditions"][step["condition"]]
        ev = [evaluate_attempt(m, step, cond, records, with_dut_sha256) for m in led.get(name, [])]
        acc = next((e for e in ev if e["accepted"]), None)
        cap = plan["budget"]["max_attempts_probe" if step["kind"] == "probe" else "max_attempts_per_logical_batch"]
        status = ("ACCEPTED" if acc else "FAILED_BATCH" if len(ev) >= cap else
                  "PENDING" if not ev else "RETRYING")
        out[name] = {"attempts": ev, "accepted": acc, "status": status}
    return out


def latest_attempt(plan: dict, led: dict, name: str, records: Path | None = None,
                   with_dut_sha256: bool = False) -> dict:
    """The newest attempt of step `name`, judged exactly as `resolve_steps`
    judges it: the last entry of the step's ledger (ordered by record id)
    through the same evaluator, condition and DUT provenance option, i.e.
    `resolve_steps(plan, led, records, with_dut_sha256)[name]["attempts"][-1]`
    without evaluating the attempts of every other step. For a caller that
    has just read the ledger to learn how one submission fared; a submission
    decision, a gate or a report still resolves the whole ledger."""
    step = step_table(plan)[name]
    return evaluate_attempt(led.get(name, [])[-1], step, plan["conditions"][step["condition"]], records, with_dut_sha256)


def seed_comparison(ref_samples: dict, samples: dict) -> tuple[list[str], list[str]]:
    """One batch's echoed seeds against the accepted reference's:
    (differing_ids, ids_without_echoed_seed), each in the batch's own sample
    order. An ID differs when it is in both batches and any of SEED_KEYS is
    not equal; an ID is without an echoed seed when its random or mismatch
    seed is None (a missing process seed alone is not). Only an ID REF
    holds too can differ; the echoed-seed check covers every ID of the
    batch. The one comparison behind the original report's
    ``echoed_seeds_equal`` and the continuation's condition evidence, so a
    correction to the fields or the missing-value rule lands in both."""
    differing = [i for i, s in samples.items()
                 if i in ref_samples and any(s.get(k) != ref_samples[i].get(k) for k in SEED_KEYS)]
    missing = [i for i, s in samples.items() if s.get("seed") is None or s.get("mismatch_seed") is None]
    return differing, missing


def pairing_evidence(plan: dict, res: dict) -> dict:
    """Evaluate the plan's required pairing evidence. Each item is
    ok=True / False / None (None: not yet evaluable because its steps are
    unresolved). Missing evidence is never an implicit pass."""
    steps = step_table(plan)
    items = {}
    ref = (res.get("B0_ref") or {}).get("accepted")
    probe = (res.get("P0_replay") or {}).get("accepted")
    cond_names = [n for n, s in steps.items() if s["kind"] == "batch" and n != "B0_ref"]
    accepted_conds = [n for n in cond_names if res.get(n, {}).get("accepted")]

    # 1. echoed seeds equal to the reference's, per sample ID
    if not ref:
        items["echoed_seeds_equal"] = {"ok": False if res["B0_ref"]["status"] == "FAILED_BATCH" else None,
                                       "detail": "no accepted reference batch"}
    else:
        seed_bad = {}
        for n in accepted_conds:
            bad, missing = seed_comparison(ref["samples"], res[n]["accepted"]["samples"])
            if bad or missing:
                seed_bad[n] = {"differing_ids": bad, "ids_without_echoed_seed": missing}
        items["echoed_seeds_equal"] = {"ok": (not seed_bad) if accepted_conds else None,
                                       "checked_conditions": accepted_conds, "detail": seed_bad or None}

    # 2. replay probe reproduces reference sample 0
    rid = sample_id(steps["B0_ref"]["seed"], 0)
    if ref and probe and rid in probe["samples"] and rid in ref["samples"]:
        a_, b_ = ref["samples"][rid], probe["samples"][rid]
        if a_["ok"] and b_["ok"]:
            diff = b_["vos_v"] - a_["vos_v"]
            items["replay_probe"] = {"ok": a_["seed"] == b_["seed"] and abs(diff) <= SAMPLE_REPLAY_TOL_V,
                                     "sample_id": rid, "vos_diff_uv": diff * 1e6,
                                     "tolerance_uv": SAMPLE_REPLAY_TOL_V * 1e6,
                                     "seed_equal": a_["seed"] == b_["seed"]}
        else:
            items["replay_probe"] = {"ok": False, "sample_id": rid,
                                     "detail": "reference or replay sample failed; replay not verifiable"}
    elif res["P0_replay"]["status"] == "FAILED_BATCH" or res["B0_ref"]["status"] == "FAILED_BATCH":
        items["replay_probe"] = {"ok": False, "detail": "reference batch or replay probe failed after the attempt cap"}
    else:
        items["replay_probe"] = {"ok": None, "detail": "reference batch / replay probe not yet accepted"}

    # 3. runner / engine / model provenance identical across accepted attempts
    keys = ("runner_klt_version", "engine_version", "models_lib_sha256", "netlist_sha256")
    used = {n: r["accepted"]["provenance"] for n, r in res.items() if r.get("accepted")}
    spread = {k: sorted({str(p.get(k)) for p in used.values()}) for k in keys}
    unknown = [n for n, p in used.items() if any(p.get(k) is None for k in keys[:3])]
    items["provenance_identical"] = {
        "ok": (all(len(v) == 1 for v in spread.values()) and not unknown) if used else None,
        "values": spread, "steps_missing_provenance": unknown}
    return {"items": items}


def drift_report(plan: dict, led: dict, records: Path | None = None) -> dict:
    """Everything the study record states, as a pure function of the ledger."""
    res = resolve_steps(plan, led, records)
    steps = step_table(plan)
    stat_cfg = plan["statistics"]
    screen = plan["screen"]["sigma_screen_mv"]
    ev = pairing_evidence(plan, res)
    ref = (res["B0_ref"] or {}).get("accepted")
    ids = [sample_id(steps["B0_ref"]["seed"], i) for i in range(steps["B0_ref"]["n"])]
    conds, sanity = {}, {}
    ref_sigma_mv = None
    if ref:
        rv = [s["vos_v"] * 1e3 for s in ref["samples"].values() if s["ok"]]
        if len(rv) >= 2:
            m = math.fsum(rv) / len(rv)
            ref_sigma_mv = math.sqrt(math.fsum((v - m) ** 2 for v in rv) / (len(rv) - 1))
    for name, step in steps.items():
        if step["kind"] != "batch" or name == "B0_ref":
            continue
        acc = res[name]["accepted"]
        entry = {"condition": plan["conditions"][step["condition"]], "step": name,
                 "status": res[name]["status"], "attempts": len(res[name]["attempts"])}
        if ref and acc:
            st = paired_stats(ref["samples"], acc["samples"], ids, confidence=stat_cfg["confidence_level"],
                              min_pairs=stat_cfg["minimum_valid_pairs"], screen_mv=screen)
            entry["stats"] = st
            if ref_sigma_mv is not None and st["sigma_mv"] is not None:
                sanity[name] = {"ok": st["sigma_mv"] < 0.5 * ref_sigma_mv,
                                "residual_sigma_mv": st["sigma_mv"], "reference_sigma_mv": ref_sigma_mv,
                                "limit_mv": 0.5 * ref_sigma_mv}
        else:
            entry["stats"] = None
            entry["verdict"] = "NOT_MEASURED"
        conds[name] = entry
    ev["items"]["statistical_sanity_gate"] = {
        "ok": all(v["ok"] for v in sanity.values()) if sanity else None, "per_condition": sanity or None}
    items = ev["items"]
    ev["failed_items"] = sorted(k for k, v in items.items() if v["ok"] is False)
    ev["unevaluated_items"] = sorted(k for k, v in items.items() if v["ok"] is None)
    steps_done = {n: r["status"] for n, r in res.items()}
    measured = sorted(n for n, c in conds.items() if c["stats"] is not None)
    not_measured = sorted(n for n, c in conds.items() if c["stats"] is None)
    if steps_done["B0_ref"] == "FAILED_BATCH" or steps_done["P0_replay"] == "FAILED_BATCH":
        outcome = "STOPPED_NO_REFERENCE_OR_PROBE"
    elif ev["failed_items"]:
        outcome = "CAPABILITY_GAP_NO_VERDICT"
    elif all(x == "PENDING" for x in steps_done.values()):
        outcome = "NOT_RUN"
    elif any(x in ("PENDING", "RETRYING") for x in steps_done.values()):
        outcome = "INCOMPLETE"
    elif not measured and set(ev["unevaluated_items"]) <= CONDITION_DEPENDENT_ITEMS:
        # every condition batch hit its cap unaccepted: the condition-dependent
        # evidence is unevaluable for lack of data, not because pairing failed
        outcome = "NO_CONDITION_MEASURED"
    elif ev["unevaluated_items"]:
        outcome = "CAPABILITY_GAP_NO_VERDICT"
    elif not_measured:
        outcome = "VERDICTS_PARTIAL"
    else:
        outcome = "VERDICTS_ISSUED"
    verdicts = ({n: ({"verdict": c["stats"]["verdict"], "reason": c["stats"]["verdict_reason"]}
                     if c.get("stats") else {"verdict": "NOT_MEASURED"}) for n, c in conds.items()}
                if outcome in VERDICT_OUTCOMES else None)
    requests = sum(len(r["attempts"]) for r in res.values())
    return {"plan": str(PLAN_PATH.relative_to(REPO)) if PLAN_PATH.is_absolute() else str(PLAN_PATH),
            "outcome": outcome, "exit_code": exit_code(outcome),
            "conditions_measured": measured, "conditions_not_measured": not_measured,
            "step_status": steps_done, "pairing_evidence": ev,
            "reference": {"n_requested": len(ids), "n_ok": sum(1 for s in (ref or {"samples": {}})["samples"].values() if s["ok"]),
                          "sigma_mv": ref_sigma_mv},
            "conditions": conds, "verdicts": verdicts,
            "accounting": {"requests_submitted": requests, "max_requests": plan["budget"]["max_requests"],
                           "attempts": {n: [{"record_id": a["record_id"], "attempt": a["attempt"],
                                             "accepted": a["accepted"], "problems": a["problems"][:5],
                                             "job_id": a["provenance"].get("job_id")}
                                            for a in r["attempts"]] for n, r in res.items()}},
            "provenance": {n: r["accepted"]["provenance"] for n, r in res.items() if r["accepted"]}}


# ------------------------------------------------------------- execution ----

def default_submit(req: dict, label: str, backend: str | None, extra: dict) -> None:
    op.run_one(req, label, backend, mc=req["monte_carlo"], extra=extra)


def budget_stop(plan: dict, led: dict, step: dict) -> tuple[str, str]:
    """(stop token, why); both empty when the request may proceed."""
    total = sum(len(v) for v in led.values())
    cap = plan["budget"]["max_attempts_probe" if step["kind"] == "probe" else "max_attempts_per_logical_batch"]
    if total >= plan["budget"]["max_requests"]:
        return "request_budget", f"request budget {plan['budget']['max_requests']} exhausted"
    if len(led.get(step["step"], [])) >= cap:
        return "attempt_cap", f"{step['step']}: {cap} attempts used"
    return "", ""


def execute(plan: dict, label: str, snap_dir: Path, dut: dict, backend: str | None = None,
            submit=default_submit, records: Path | None = None, log=lambda m: print(m, flush=True), retry_wait_s: float = 0) -> dict:
    """Run (or resume) the plan sequentially; return the final report dict.

    Retries only whole requests, same IDs, until accepted or the cap. Stops
    as the plan says: no reference/probe -> end; pairing evidence failed ->
    end before the next condition batch (capability gap, no verdict)."""
    netlist = op.snapshot_netlist(snap_dir)
    steps = step_table(plan)
    for name in [s["step"] for s in plan["sequence"]]:
        step = steps[name]
        while True:
            led = load_ledger(label, records)
            res = resolve_steps(plan, led, records)
            if res[name]["accepted"]:
                break
            token, why = budget_stop(plan, led, step)
            if token:
                log(f"STOP {name}: {why}")
                break
            attempt = len(led.get(name, [])) + 1
            if attempt > 1 and retry_wait_s:
                log(f"{name}: attempt {attempt - 1} not accepted; waiting {retry_wait_s}s before the retry")
                time.sleep(retry_wait_s)
            req = build_step_request(plan, step, netlist)
            extra = {"dut": dut, "drift": {"label": label, "step": name, "attempt": attempt,
                                          "condition": step["condition"], "plan": PLAN_PATH.name}}
            submit(req, f"{label}-{name}" + ("" if attempt == 1 else f"-r{attempt}"), backend, extra)
            led = load_ledger(label, records)
            last = latest_attempt(plan, led, name, records)
            log(json.dumps({"step": name, "attempt": attempt, "accepted": last["accepted"],
                            "problems": last["problems"][:3], "job_id": last["provenance"].get("job_id")}))
            if last["accepted"]:
                break
        rep = drift_report(plan, load_ledger(label, records), records)
        if rep["outcome"] in ("STOPPED_NO_REFERENCE_OR_PROBE", "CAPABILITY_GAP_NO_VERDICT"):
            log(f"STOP after {name}: {rep['outcome']} {rep['pairing_evidence']['failed_items']}")
            break
    return drift_report(plan, load_ledger(label, records), records)


def open_snapshot(plan: dict, label: str, resume: bool) -> tuple[Path, dict]:
    snap_dir = RECORDS / f"dut-{label}"
    if resume:
        meta = snap_dir / op.RENDERED_BENCH
        dut_file = snap_dir / dut_identity.SNAPSHOT_NAME
        if not (meta.is_file() and dut_file.is_file()):
            raise DriftError(f"cannot resume {label!r}: no DUT snapshot at {snap_dir}")
        sha = dut_identity.sha256_file(dut_file)
        dut = {"source_path": plan["dut"]["source_path"],
               "snapshot_path": dut_file.resolve().relative_to(REPO).as_posix(), "sha256": sha}
    else:
        RECORDS.mkdir(exist_ok=True)
        dut = op.capture_offset_dut(snap_dir)
    if dut["sha256"] != plan["dut"]["sha256"]:
        raise DriftError(f"DUT hash {dut['sha256']} != plan {plan['dut']['sha256']}: the live design "
                         "changed since the plan was committed; write a new plan, do not edit this one")
    return snap_dir, dut


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "resume", "report"):
        p = sub.add_parser(name)
        p.add_argument("--label", required=True)
        if name != "report":
            p.add_argument("--backend")
            p.add_argument("--retry-wait-s", type=float, default=300,
                           help="wait before a retry (fleet-capacity refusals are common); default 300")
        if name == "run":
            p.add_argument("--dry-run", action="store_true",
                           help="capture the DUT, write (not submit) the six request files")
        if name == "report":
            p.add_argument("--write", action="store_true", help="write the report as a new *.drift.json record")
    a = ap.parse_args(argv)
    plan = load_plan()
    if a.cmd == "report":
        rep = drift_report(plan, load_ledger(a.label))
    else:
        snap_dir, dut = open_snapshot(plan, a.label, a.cmd == "resume")
        if getattr(a, "dry_run", False):
            for s in plan["sequence"]:
                rid = allocate_record_id(RECORDS, f"offset-{a.label}-{s['step']}")
                write_new(RECORDS / f"{rid}.request.json",
                          json.dumps(build_step_request(plan, s, op.snapshot_netlist(snap_dir)), indent=2) + "\n")
                print(rid)
            return 0
        rep = execute(plan, a.label, snap_dir, dut, a.backend, retry_wait_s=a.retry_wait_s)
        rep = {"label": a.label, "dut": dut, **rep}
        a.write = True
    if a.write:
        rid = allocate_record_id(RECORDS, f"drift-{a.label}")
        write_new(RECORDS / f"{rid}.drift.json", json.dumps(rep, indent=2) + "\n")
        print(f"wrote {rid}.drift.json")
    print(json.dumps({"outcome": rep["outcome"], "verdicts": rep["verdicts"],
                      "conditions_not_measured": rep["conditions_not_measured"],
                      "failed_pairing_items": rep["pairing_evidence"]["failed_items"]}, indent=2))
    return exit_code(rep["outcome"])


if __name__ == "__main__":
    sys.exit(main())
