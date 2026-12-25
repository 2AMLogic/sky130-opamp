#!/usr/bin/env python3
"""Mismatch probe of the class-AB quiescent-current control (issue 360).

`submit` runs one of the two committed 100-sample `klt sim` requests of the
pre-fleet snapshot 20261204-092005-b60f35f7-1afd02 on the batch backend (never
locally), hands the raw outputs to the artifact store and reduces the response
by sample index under PLAN.md's population rules. `report` renders what was
committed. Simulator-free except for the `klt sim` submit itself.

Populations (bias-margin Monte Carlo design, AC servo DC operating point):
tt_mm / 27 C / 1.80 V, seed 360027 and ff_mm / 125 C / 1.98 V, seed 360125,
vary=mismatch, n = 100 each. A sample is successful when its unit status is
pass or fail and every requested measurement is a finite number; a planned
sample index that is absent is missing, one whose returned unit is not
successful is failed; a successful sample whose output is within 0.10 V of
either rail is railed. Median, nearest-rank p95 and maximum are taken over
the successful unrailed samples only.

Retry rule (PLAN.md): one additional request per population, only after a
transient infrastructure refusal that produced zero measurements. A measured
population -- including one with failed or railed samples -- is never
resubmitted, and nothing is replaced by a local run.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIANTS = HERE.parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "sim" / "lib"))
import dut_identity  # noqa: E402
import spice_harness  # noqa: E402

EXP_REL = "sim/opamp-characterization"
PRE_FLEET = "20261204-092005-b60f35f7-1afd02"
PRE_FLEET_DIR = REPO / EXP_REL / "netlist-snapshots" / PRE_FLEET
CANDIDATE = VARIANTS / "class-ab" / "output-stage.spice"
CANDIDATE_SHA = "sha256:9ec99c5c9e85b046df8c66a74997e7fa2c8b83adfa612f3645c8a4bb39d02fa5"
RECORDS = REPO / EXP_REL / "records"

N_PLANNED = 100
RAIL_MARGIN_V = 0.10
MEASUREMENTS = ("i_vdd_a", "vdd_v", "pq_w", "i_sink_a", "vout_v")
STATS = ("i_sink_ua", "pq_uw")
POPULATIONS = {
    "tt": {"request": "mc-tt-request.json", "process": "tt_mm", "temperature_c": 27.0, "vdd_v": 1.8, "seed": 360027},
    "ff": {"request": "mc-ff-request.json", "process": "ff_mm", "temperature_c": 125.0, "vdd_v": 1.98, "seed": 360125},
}
KIND = "class-ab-mc"
FIELDS = ["corner", "temp_c", "vdd_v", "sample", "status", "ok", "i_vdd_ua", "pq_uw", "i_sink_ua", "vout_v", "railed"]

RULES = {
    "successful": "unit status pass or fail and every requested measurement a finite number",
    "failed": "a returned unit that is not successful (error, timeout, non-finite measurement)",
    "missing": "a planned sample index absent from the response",
    "railed": f"successful sample with v(out) within {RAIL_MARGIN_V:g} V of either rail, inclusive",
    "median": "mean of the two central order statistics (the middle one for an odd count)",
    "p95": "nearest rank: x[ceil(0.95 n) - 1] of the sorted successful unrailed samples",
    "maximum": "largest successful unrailed sample",
    "retry": "one additional request per population, only after a transient infrastructure refusal "
             "with zero measurements; no local fallback",
}


class MismatchError(ValueError):
    """The request, response or record state does not follow the plan."""


def _pvt():
    spec = importlib.util.spec_from_file_location("pvt_sweep", REPO / EXP_REL / "bin" / "pvt_sweep.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["pvt_sweep"] = mod
    spec.loader.exec_module(mod)
    return mod


def request_problems(req: dict, pop: dict) -> list[str]:
    """Ways `req` departs from the committed plan for population `pop`."""
    mc, corners, models = req.get("monte_carlo") or {}, req.get("corners") or {}, req.get("models") or {}
    plan = {
        "backend": "batch", "engine": "ngspice",
        "netlist": pop["request"].replace("-request.json", "-body.spice"),
        "models.pdk": "sky130A", "process": [pop["process"]], "vdd": [pop["vdd_v"]],
        "temperature_c": [pop["temperature_c"]], "vary": "mismatch", "analysis.kind": "dc",
    }
    have = {
        "backend": req.get("backend"), "engine": req.get("engine"), "netlist": req.get("netlist"),
        "models.pdk": models.get("pdk"), "process": corners.get("process"),
        "vdd": (corners.get("supply_v") or {}).get("vdd"), "temperature_c": corners.get("temperature_c"),
        "vary": mc.get("vary"), "analysis.kind": (req.get("analysis") or {}).get("kind"),
    }
    problems = [f"request {k}: {have[k]!r} != plan {plan[k]!r}" for k in plan if plan[k] != have[k]]
    if mc.get("n") != N_PLANNED:
        problems.append(f"request monte_carlo.n: {mc.get('n')!r} != plan {N_PLANNED!r}")
    if mc.get("seed") != pop["seed"]:
        problems.append(f"request monte_carlo.seed: {mc.get('seed')!r} != plan {pop['seed']!r}")
    names = [m.get("name") for m in req.get("measurements") or []]
    if sorted(n for n in names if n) != sorted(MEASUREMENTS):
        problems.append(f"request measurements: {names} != plan {sorted(MEASUREMENTS)}")
    return problems


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def nearest_rank(x: list[float], q: float) -> float:
    return x[math.ceil(q * len(x)) - 1]


def reduce_population(report: dict, n: int = N_PLANNED) -> dict:
    """Per-sample rows, counts and order statistics for one Monte Carlo response."""
    rows, seen = [], set()
    for i, c in enumerate(report.get("corners") or [], 1):
        idx = (c.get("monte_carlo") or {}).get("sample_index")
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise MismatchError(f"unit {i}: no monte_carlo sample_index")
        if idx in seen:
            raise MismatchError(f"sample {idx} appears twice in the response")
        if not 0 <= idx < n:
            raise MismatchError(f"sample index {idx} outside the planned 0..{n - 1}")
        seen.add(idx)
        v = {m.get("name"): m.get("value") for m in c.get("measurements") or []}
        ok = c.get("status") in ("pass", "fail") and all(_finite(v.get(k)) for k in MEASUREMENTS)
        row = {"corner": c.get("process"), "temp_c": c.get("temperature_c"), "vdd_v": v.get("vdd_v"),
               "sample": idx, "status": c.get("status"), "ok": ok}
        if ok:
            vout, vdd = float(v["vout_v"]), float(v["vdd_v"])
            row.update(i_vdd_ua=float(v["i_vdd_a"]) * 1e6, pq_uw=float(v["pq_w"]) * 1e6,
                       i_sink_ua=float(v["i_sink_a"]) * 1e6, vout_v=vout,
                       railed=vout <= RAIL_MARGIN_V or vout >= vdd - RAIL_MARGIN_V)
        rows.append(row)
    rows.sort(key=lambda r: r["sample"])
    missing = sorted(set(range(n)) - seen)
    failed = [r["sample"] for r in rows if not r["ok"]]
    good = [r for r in rows if r["ok"]]
    used = [r for r in good if not r["railed"]]
    counts = {"planned": n, "returned": len(rows), "successful": len(good), "failed": len(failed),
              "missing": len(missing), "railed": len(good) - len(used), "successful_unrailed": len(used)}
    stats = {"vout_v": {"min": min((r["vout_v"] for r in used), default=None),
                        "max": max((r["vout_v"] for r in used), default=None)}}
    for col in STATS:
        x = sorted(r[col] for r in used)
        median = (x[len(x) // 2] if len(x) % 2 else (x[len(x) // 2 - 1] + x[len(x) // 2]) / 2) if x else None
        stats[col] = {"n": len(x), "median": median, "p95": nearest_rank(x, 0.95) if x else None,
                      "max": x[-1] if x else None}
    deltas = [abs(r["pq_uw"] + r["i_vdd_ua"] * float(r["vdd_v"])) / r["pq_uw"] for r in used if r["pq_uw"]]
    return {"rows": rows, "counts": counts, "stats": stats, "missing_samples": missing, "failed_samples": failed,
            "pq_card_vs_python_max_rel_delta": max(deltas, default=None)}


def attempts(pop: str, records: Path = RECORDS) -> list[tuple[str, dict]]:
    """(record id, metadata) of every committed population record, oldest first."""
    out = []
    for path in sorted(records.glob(f"*-{KIND}-{pop}.json")):
        meta = json.loads(path.read_text())
        out.append((meta["record_id"], meta))
    return out


def retry_problem(pop: str, retry: bool, records: Path = RECORDS) -> str | None:
    """Why this submission is not allowed, or None. One retry per population,
    only after a single transient infrastructure refusal with zero measurements."""
    prior = attempts(pop, records)
    if not prior:
        return None
    if retry and len(prior) == 1 and prior[0][1].get("outcome") == "infrastructure_refusal":
        return None
    return (f"{pop}: {len(prior)} population record(s) exist ({', '.join(r for r, _ in prior)}); "
            "a measured population is never resubmitted, and --retry needs exactly one earlier "
            "infrastructure refusal")


def finalize(pvt, rid: str, pop: str, report: dict | None, errors: list[str], wall: float, req_path: Path,
             stage: Path, klt_store: list[str], prior: list[str], response_rel: str | None) -> tuple[int, dict]:
    """Reduce, store and record one population; returns (exit code, record)."""
    snapshot = PRE_FLEET_DIR / dut_identity.SNAPSHOT_NAME
    dut_sha = dut_identity.sha256_file(snapshot)
    if dut_sha != CANDIDATE_SHA:
        raise MismatchError(f"{PRE_FLEET}: snapshot hashes to {dut_sha}, not the committed candidate")
    remote = (report or {}).get("environment", {}).get("remote")
    measured = any(c.get("status") in ("pass", "fail") for c in (report or {}).get("corners") or [])
    if report is not None and "error" in report:
        errors.append(f"klt error: {(report['error'].get('message') or '')[:300]}")
    if report is not None and not remote:
        errors.append("batch response carries no environment.remote provenance -- refusing")
    reduction = None
    if report is not None:
        try:
            reduction = reduce_population(report)
        except MismatchError as exc:
            errors.append(str(exc))
        if not measured:
            errors.append("no unit measured")
    if measured:
        outcome = "measured_with_errors" if errors else "measured"
    else:
        outcome = "infrastructure_refusal"
    req = json.loads(req_path.read_text())
    body = PRE_FLEET_DIR / req["netlist"]
    p = POPULATIONS[pop]
    record = {
        "record_id": rid, "kind": KIND, "population": pop, "outcome": outcome,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "git": {"sha": pvt.git_sha(REPO)},
        "dut": {"source_path": CANDIDATE.relative_to(REPO).as_posix(),
                "snapshot_path": snapshot.relative_to(REPO).as_posix(), "sha256": dut_sha},
        "matrix": {"corners": [p["process"]], "temps_c": [p["temperature_c"]], "vdd_v": [p["vdd_v"]],
                   "analyses": ["dc"], "supply_mode": "paired",
                   "monte_carlo": {"n": N_PLANNED, "seed": p["seed"], "vary": "mismatch"},
                   "n_expected_tuples_per_analysis": N_PLANNED,
                   "execution": {"klt_analyses": ["dc"], "local_ngspice_analyses": [], "fleet_flag": True,
                                 "backend": "batch", "solver_settings": pvt.SOLVER_SETTINGS}},
        "request": {"path": req_path.relative_to(REPO).as_posix(), "sha256": dut_identity.sha256_file(req_path),
                    "body": body.relative_to(REPO).as_posix(), "body_sha256": dut_identity.sha256_file(body)},
        "klt_jobs": [{"tag": f"mc-{pop}", "backend": "batch", "status": (report or {}).get("status"),
                      "corner_count": (report or {}).get("corner_count"), "wall_s": round(wall, 1),
                      "remote": remote, "diagnostic_counts": (report or {}).get("diagnostic_counts"),
                      "request": req_path.relative_to(REPO).as_posix(), "response": response_rel}],
        "tools": {"ngspice": "not invoked (klt/fleet execution)", "python": platform.python_version(),
                  "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
                  "klt": pvt.klt_version(), "klt_cmd": " ".join(pvt.KLT_CMD)},
        "rules": RULES, "prior_attempts": prior, "errors": errors,
    }
    if reduction is not None:
        record.update(counts=reduction["counts"], stats=reduction["stats"],
                      missing_samples=reduction["missing_samples"], failed_samples=reduction["failed_samples"],
                      pq_card_vs_python_max_rel_delta=reduction["pq_card_vs_python_max_rel_delta"])
    if any(q.is_file() and q.stat().st_size > 0 for q in stage.rglob("*")):
        manifest, _summary = pvt.artifact_store.store(pvt.ARTIFACT_BENCH, rid, stage, klt_store)
        record["artifacts"] = {"manifest": manifest.relative_to(REPO).as_posix()}
    else:
        record["artifacts"] = None
    if reduction is not None:
        csv_path = RECORDS / f"{rid}-{KIND}-{pop}.csv"
        with open(csv_path, "x", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
            w.writeheader()
            w.writerows(reduction["rows"])
        record["links"] = {"samples_csv": csv_path.relative_to(REPO).as_posix()}
    with open(RECORDS / f"{rid}-{KIND}-{pop}.json", "x") as fh:
        fh.write(json.dumps(record, indent=2) + "\n")
    print(json.dumps({k: record.get(k) for k in ("record_id", "outcome", "errors", "counts", "stats")}))
    return (0 if outcome == "measured" else 1), record


def cmd_submit(a) -> int:
    pop = POPULATIONS[a.population]
    pvt = _pvt()
    try:
        klt_store = pvt.artifact_store.preflight()
    except pvt.artifact_store.ArtifactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    req_path = PRE_FLEET_DIR / pop["request"]
    problems = request_problems(json.loads(req_path.read_text()), pop)
    if dut_identity.sha256_file(PRE_FLEET_DIR / dut_identity.SNAPSHOT_NAME) != CANDIDATE_SHA:
        problems.append(f"{PRE_FLEET}: snapshot is not the committed candidate {CANDIDATE_SHA}")
    problem = retry_problem(a.population, a.retry)
    if problems or problem:
        print("ERROR: " + "; ".join([*problems, *([problem] if problem else [])]), file=sys.stderr)
        return 1
    prior = [rid for rid, _ in attempts(a.population)]
    rid = pvt.allocate_record_id(pvt.RECORDS_DIR, pvt.git_sha(REPO), extra_dirs=[pvt.SNAPSHOT_DIR])
    stage = pvt.artifact_store.stage_dir(pvt.ARTIFACT_BENCH, rid)
    print(f"klt sim mc-{a.population} (batch) ...", file=sys.stderr)
    t0 = time.monotonic()
    report, errors = None, []
    try:
        report = spice_harness.klt_sim(req_path, stage / f"klt-mc-{a.population}", "batch").payload
    except spice_harness.KltSimError as exc:
        errors.append(f"klt sim exit {exc.returncode}: {exc}"[:600])
    wall = time.monotonic() - t0
    response_rel = pvt.write_klt_response(stage, f"mc-{a.population}", report) if report is not None else None
    try:
        return finalize(pvt, rid, a.population, report, errors, wall, req_path, stage, klt_store, prior,
                        response_rel)[0]
    except (pvt.artifact_store.ArtifactError, MismatchError, OSError) as exc:
        print(f"ERROR: raw outputs not stored or record not written; stage kept at {stage}: {exc}",
              file=sys.stderr)
        return 1


def cmd_store(a) -> int:
    """Re-run reduce + store + record from a kept stage, after a failed `klt artifact put`."""
    pvt = _pvt()
    klt_store = pvt.artifact_store.preflight()
    stage = pvt.artifact_store.stage_dir(pvt.ARTIFACT_BENCH, a.record_id)
    response = stage / f"klt-mc-{a.population}-response.json"
    if not response.is_file():
        print(f"ERROR: no response envelope under {stage}", file=sys.stderr)
        return 1
    report = json.loads(response.read_text())
    wall = float(((report.get("environment") or {}).get("remote") or {}).get("elapsed_seconds") or 0)
    try:
        return finalize(pvt, a.record_id, a.population, report, [], wall, PRE_FLEET_DIR / POPULATIONS[a.population]["request"],
                        stage, klt_store, [], response.relative_to(REPO).as_posix())[0]
    except (pvt.artifact_store.ArtifactError, MismatchError, OSError) as exc:
        print(f"ERROR: raw outputs not stored or record not written; stage kept at {stage}: {exc}",
              file=sys.stderr)
        return 1


def _stat_cell(s: dict) -> str:
    return (f"{s['median']:.2f} / {s['p95']:.2f} / {s['max']:.2f}" if s["median"] is not None else "unmeasured")


def summary_line(meta: dict) -> str:
    c, s, m = meta["counts"], meta["stats"], meta["matrix"]
    point = f"{m['corners'][0]}/{m['temps_c'][0]:g}C/{m['vdd_v'][0]:g}V"
    return (f"{meta['record_id']} {point} seed {m['monte_carlo']['seed']}: successful {c['successful']}, "
            f"failed {c['failed']}, missing {c['missing']}, railed {c['railed']}; "
            f"sink uA median / p95 / max {_stat_cell(s['i_sink_ua'])}; power uW {_stat_cell(s['pq_uw'])}")


def cmd_report(_a) -> int:
    code = 0
    for pop in POPULATIONS:
        found = attempts(pop)
        if not found:
            print(f"{pop}: no committed population record")
            code = 1
        for _, meta in found:
            print(summary_line(meta) if "counts" in meta else
                  f"{meta['record_id']} {pop}: {meta['outcome']} ({'; '.join(meta['errors'])[:200]})")
    return code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("submit")
    q.add_argument("--population", required=True, choices=sorted(POPULATIONS))
    q.add_argument("--retry", action="store_true")
    q.set_defaults(fn=cmd_submit)
    q = sub.add_parser("store")
    q.add_argument("--population", required=True, choices=sorted(POPULATIONS))
    q.add_argument("--record-id", required=True)
    q.set_defaults(fn=cmd_store)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
