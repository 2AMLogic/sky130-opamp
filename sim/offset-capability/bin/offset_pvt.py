#!/usr/bin/env python3
"""Untrimmed input offset over process, temperature and supply (issue #614).

Same open-loop offset bench as `offset_probe.py` (bench/offset_dc.cir), rendered
once against a hash-bound DUT snapshot with the input common mode at 0.96 V.
The output crossing stays at a fixed 0.9 V at every supply.

  run      submit one `klt sim` mismatch Monte Carlo request per
           (process corner, temperature), each covering all three supplies
  control  the same request with a few samples, to show that a separate
           submission reproduces the same samples from the same seed
  report   recompute the per-condition table from the committed klt reports

Usage:
  offset_pvt.py run     --label NAME [--backend batch] [--jobs 4] [--only tt:-40,...]
                        [--deadline-min M]
  offset_pvt.py control --label NAME [--backend batch]
  offset_pvt.py report  --label NAME [--write]

`run` is resumable: a (corner, temperature) that already has a record with
samples under --label is skipped after verifying its request and snapshot. Run
and control explicitly submit to batch. Report publishes an overall result only
for a complete grid with a passing independent control. Records are append-only.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offset_probe as op  # noqa: E402  -- also puts sim/lib on sys.path
import dut_identity  # noqa: E402
from spice_harness import allocate_record_id, klt_version, write_new  # noqa: E402

VCM = 0.96                      # input common mode, V(inn)
VREF = op.VREF                  # 0.9 V output crossing; does not scale with VDD
SWEEP_LO, SWEEP_HI = -0.06, 0.06  # twice the #85 bracket
PROCESSES = ("tt", "ss", "ff")
TEMPS = (-40.0, 27.0, 125.0)
VDDS = (1.62, 1.80, 1.98)
N = 300
SEED = 20261229
CONTROL_N = 4
CONTROL_COND = ("tt", 27.0)
WITNESS_TOL = 1e-6              # V (and degC for the temper witness)
CONTROL_TOL_V = op.CONTROL_TOL_V
BENCH_NAME = "offset_pvt.spice"
VINN_LINE = "Vinn inn 0 dc 0.9"


def render_bench(template: str) -> str:
    """The #85 bench with common mode VCM, the DUT include pointed at the
    snapshot, and a temperature witness (`temper` read back as a voltage)."""
    if template.count(VINN_LINE) != 1:
        raise op.ProbeError(f"bench template must contain {VINN_LINE!r} exactly once")
    text = template.replace(VINN_LINE, f"Vinn inn 0 dc {VCM}")
    return dut_identity.render_dut_include(text).rstrip("\n") + "\nBtemp temp_w 0 v=temper\n"


def build_request(process: str, temp: float, n: int, netlist: str) -> dict:
    req = op.build_request("offset", True, {"n": n, "seed": SEED}, corner=process,
                           keep_artifacts=False, netlist=netlist, temperature_c=temp)
    req["backend"] = "batch"
    req["corners"]["supply_v"] = {"vdd": list(VDDS)}
    req["analysis"]["args"] = f"Vd {SWEEP_LO} {SWEEP_HI} {op.SWEEP_STEP:g}"
    meas = [
        ("vos_inp", f"find v(inp) when v(out)={VREF} rise=1"),
        ("out_lo", f"find v(out) at={SWEEP_LO}"),
        ("out_hi", f"find v(out) at={SWEEP_HI - op.SWEEP_STEP:.6f}"),
        ("w_vdd", "find v(vdd) at=0"),
        ("w_vcm", "find v(inn) at=0"),
        ("w_temp", "find v(temp_w) at=0"),
    ]
    req["measurements"] = [{"name": k, "spice": f".meas dc {k} {v}", "unit": "V"} for k, v in meas]
    req["batch"]["job_timeout_s"] = 3600
    return req


@dataclass
class Campaign:
    netlist: str
    dut: dict
    # First attempt with actual returns, selected in record order before grading.
    used: dict
    same_control_setup: bool


def load_plan(label: str, netlist: str, for_submission: bool, *, allow_create: bool) -> dict:
    """Create once on submission, then verify the recorded setup before reuse."""
    bench_path = op.RECORDS / netlist
    snap = bench_path.parent
    path = snap / op.PLAN_NAME
    grid = {"campaign": label, "vcm_v": VCM, "vref_v": VREF, "n": N, "seed": SEED,
            "processes": list(PROCESSES), "temperatures_c": list(TEMPS), "supplies_v": list(VDDS)}
    reference = build_request(*CONTROL_COND, N, netlist)
    if not path.is_file():
        if not allow_create:
            raise op.ProbeError(f"no campaign plan for {label!r}")
        bench = render_bench(op.BENCH_TEMPLATE.read_text())
        snap.mkdir(parents=True)
        dut = dut_identity.capture_dut(op.DESIGN_NETLIST, snap, op.REPO)
        write_new(snap / BENCH_NAME, bench)
        plan = {**grid, "dut": dut, "bench_sha256": dut_identity.sha256_file(snap / BENCH_NAME),
                "reference_request": reference, "control_n": CONTROL_N}
        write_new(path, json.dumps(plan, indent=2) + "\n")
    plan = json.loads(path.read_text())
    if any(plan.get(k) != v for k, v in grid.items()):
        raise op.ProbeError(f"{path}: incompatible campaign label or grid")
    dut = plan["dut"]
    expected_snapshot = (snap / dut_identity.SNAPSHOT_NAME).relative_to(op.REPO).as_posix()
    if dut.get("snapshot_path") != expected_snapshot:
        raise op.ProbeError(f"{path}: DUT snapshot belongs to a different campaign")
    _, problems = dut_identity.verify_record_dut(plan, op.REPO)
    if problems:
        raise op.ProbeError("; ".join(problems))
    if "reference_request" in plan and (
        plan["reference_request"] != reference or plan["control_n"] != CONTROL_N
        or plan["bench_sha256"] != dut_identity.sha256_file(bench_path)
    ):
        raise op.ProbeError(f"{path}: incompatible request or bench")
    if for_submission and (snap / BENCH_NAME).read_text() != render_bench(op.BENCH_TEMPLATE.read_text()):
        raise op.ProbeError(f"{path}: bench has changed; use a new campaign label")

    return plan


def measured_attempt(rid, process, temp, dut, expected_closure, init):
    summary_path = op.RECORDS / f"{rid}.summary.json"
    if not summary_path.is_file():  # interrupted before a report was collected
        return None
    meta = json.loads(summary_path.read_text())
    if (meta["record_id"], meta["process"], meta["temperature_c"], meta["dut"]) != (rid, process, temp, dut):
        raise op.ProbeError(f"{rid}: summary does not match the campaign request")
    payload = json.loads((op.RECORDS / f"{rid}.klt.json").read_text()) or {}
    corners = payload.get("corners") or []
    if meta["n_returned"] != len(corners):
        raise op.ProbeError(f"{rid}: summary count disagrees with actual returns")
    if not corners:
        return None

    env = payload["environment"]
    staged = {e["path"]: e["sha256"] for e in env.get("netlist_closure") or []}
    worker = {e["sha256"] for e in (env.get("remote") or {}).get("runner_netlist_closure") or []}
    if (env.get("backend", {}).get("resolved") != "batch"
            or staged != expected_closure or worker != set(expected_closure.values())):
        raise op.ProbeError(f"{rid}: report does not verify the campaign's fleet bench and DUT")
    observed = (env.get("ngspice_init") or {}).get("observed") or {}
    if (not observed or (observed["source"] == "request") != bool(init)
            or (init and observed["lines"][-len(init):] != init)):
        raise op.ProbeError(f"{rid}: worker ngspice initialization differs from request")
    return {**meta, "payload": payload}


def campaign_ids(label):
    """Match the full ID. Labels can contain process names or glob punctuation."""
    pattern = re.compile(r"\d{8}-\d{6}-offset-pvt-(mc|control)-" + re.escape(label)
                         + r"-([^-]+)-t(-?\d+)-[0-9a-f]{6}")
    ids = {p.name.rsplit(".", 2)[0] for p in op.RECORDS.glob("*-offset-pvt-*.*.json")}
    return [match for rid in sorted(ids) if (match := pattern.fullmatch(rid))]


def read_campaign(label: str, *, for_submission: bool = False) -> Campaign:
    if not label or Path(label).name != label or label in (".", ".."):
        raise op.ProbeError("campaign label must be a single filename component")
    netlist = f"dut-{label}/{BENCH_NAME}"
    attempts = campaign_ids(label)
    plan = load_plan(label, netlist, for_submission, allow_create=for_submission and not attempts)
    dut = plan["dut"]
    bench = op.RECORDS / netlist
    closure = {bench.relative_to(op.REPO).as_posix(): dut_identity.sha256_file(bench).removeprefix("sha256:"),
               dut["snapshot_path"]: dut["sha256"].removeprefix("sha256:")}
    used, init_by_kind, worker_init = {}, {}, {}
    for match in attempts:
        rid = match.group()
        kind, process, temperature = match.groups()
        temp = float(temperature)
        if (process not in PROCESSES or temp not in TEMPS
                or (kind == "control" and (process, temp) != CONTROL_COND)):
            raise op.ProbeError(f"{rid}: condition outside campaign plan")
        req = json.loads((op.RECORDS / f"{rid}.request.json").read_text())
        expected = build_request(process, temp, N if kind == "mc" else CONTROL_N, netlist)
        # The original plans predate reference_request. Replay their recorded
        # initialization, including the superseded grid's different control.
        # For submission every saved request must match today's setup exactly.
        if "reference_request" not in plan:
            # Earlier requests selected batch externally. measured_attempt checks
            # the resolved backend on each returned report, including the control.
            req.setdefault("backend", "batch")
            if not for_submission and "ngspice_init" in req["options"]:
                expected["options"]["ngspice_init"] = req["options"]["ngspice_init"]
        init = req["options"].get("ngspice_init")
        if req != expected or init_by_kind.setdefault(kind, init) != init:
            raise op.ProbeError(f"{rid}: incompatible simulation request for campaign {label!r}")
        meta = measured_attempt(rid, process, temp, dut, closure, init)
        if meta:
            lines = meta["payload"]["environment"]["ngspice_init"]["observed"]["lines"]
            if worker_init.setdefault(kind, lines) != lines:
                raise op.ProbeError(f"{rid}: worker ngspice initialization changed during the campaign")
            used.setdefault((kind, process, temp), meta)
    same_control_setup = (init_by_kind.get("mc") == init_by_kind.get("control")
                          and worker_init.get("mc") == worker_init.get("control"))
    return Campaign(netlist, dut, used, same_control_setup)


def extract(payload: dict, process: str, temp: float, n: int) -> dict[float, list[dict]]:
    """Actual returns by supply. Keep unexpected and duplicate indices as failures."""
    echo = (payload.get("environment") or {}).get("monte_carlo") or {}
    echo_ok = echo.get("n") == n and echo.get("seed") == SEED and echo.get("vary") == "mismatch"
    out = {vdd: [] for vdd in VDDS}
    seen = {}
    for c in payload.get("corners") or []:
        vdd = (c.get("supply_v") or {}).get("vdd")
        if not op._num(vdd) or vdd not in out:
            raise op.ProbeError(f"returned sample has unrequested supply {vdd!r}")
        mc = c.get("monte_carlo") or {}
        i = mc.get("sample_index")
        s = {"sample_index": i, "seed": mc.get("seed"), "ok": False, "reason": None}
        out[vdd].append(s)
        if type(i) is not int or not 0 <= i < n:
            s["reason"] = "unexpected sample index"
            continue
        if (vdd, i) in seen:
            prior = seen[vdd, i]
            prior.pop("vos_v", None)
            prior.update(ok=False, reason="returned more than once")
            s["reason"] = prior["reason"]
            continue
        seen[vdd, i] = s
        vals = {m.get("name"): m.get("value") for m in c.get("measurements") or []}
        missing = [k for k in ("vos_inp", "out_lo", "out_hi", "w_vdd", "w_vcm", "w_temp")
                   if not op._num(vals.get(k))]
        if not echo_ok:
            s["reason"] = "monte_carlo echo mismatch"
        elif c.get("process") != f"{process}_mm" or c.get("temperature_c") != temp:
            s["reason"] = "corner process/temperature differs from request"
        elif type(s["seed"]) is not int:
            s["reason"] = "missing or invalid sample seed"
        elif c.get("status") != "pass":
            s["reason"] = f"corner status {c.get('status')!r}"
        elif missing:
            s["reason"] = f"missing/non-finite measurement(s): {missing}"
        elif any(abs(vals[k] - want) > WITNESS_TOL
                 for k, want in (("w_vdd", vdd), ("w_vcm", VCM), ("w_temp", temp))):
            s["reason"] = "simulated VDD/common mode/temperature differs from request"
        elif not vals["out_lo"] < VREF < vals["out_hi"]:
            s["reason"] = "output does not bracket VREF (censored)"
        elif not vals["w_vcm"] + SWEEP_LO <= vals["vos_inp"] <= vals["w_vcm"] + SWEEP_HI:
            s["reason"] = "measured crossing outside input sweep"
        else:
            s.update(ok=True, vos_v=vals["vos_inp"] - vals["w_vcm"])
    return out


def aggregate(samples: list[dict], n: int) -> dict:
    """Count unusable returns and missing requested identities separately."""
    agg = op.aggregate(samples, n)
    indices = {s["sample_index"] for s in samples
               if type(s["sample_index"]) is int and 0 <= s["sample_index"] < n}
    missing = n - len(indices)
    if missing:
        agg["failure_reasons"]["requested but not returned"] = missing
    agg["n_failed"] = len(samples) - agg["n_ok"] + missing
    if agg["n_failed"]:
        agg["mean_abs_plus_3sigma_v"] = None
    return agg


def submit(req: dict, label: str, kind: str, meta: dict) -> dict:
    """One attempt: request, klt report (compact JSON) and summary records."""
    rid = allocate_record_id(op.RECORDS, f"offset-pvt-{kind}-{label}-{meta['process']}"
                                         f"-t{int(meta['temperature_c'])}")
    req_path = op.RECORDS / f"{rid}.request.json"
    write_new(req_path, json.dumps(req, indent=2) + "\n")
    with tempfile.TemporaryDirectory(prefix="offset-pvt-") as outdir:
        cmd, rc, payload, err = op.run_klt(req_path, Path(outdir), "batch")
    write_new(op.RECORDS / f"{rid}.klt.json",
              json.dumps(payload, separators=(",", ":")) + "\n" if payload else "null\n")
    env = (payload or {}).get("environment") or {}
    meta = {"record_id": rid, **meta, "exit_code": rc, "command": cmd, "stderr": err[-3000:],
            "client_klt_version": klt_version(), "remote": env.get("remote"),
            "engine_version": env.get("engine_version"),
            "n_returned": len((payload or {}).get("corners") or []),
            "error": (payload or {}).get("error")}
    write_new(op.RECORDS / f"{rid}.summary.json", json.dumps(meta, indent=2) + "\n")
    print(json.dumps({k: meta[k] for k in ("record_id", "exit_code", "n_returned")}
                     | {"error": str((meta["error"] or {}).get("code", ""))}), flush=True)
    return meta


def run(a) -> int:
    campaign = read_campaign(a.label, for_submission=True)
    todo = [(p, t) for p in PROCESSES for t in TEMPS]
    if a.only:
        want = {(p, float(t)) for p, t in (x.split(":") for x in a.only.split(","))}
        if want - set(todo):
            raise op.ProbeError(f"conditions outside campaign grid: {sorted(want - set(todo))}")
        todo = [c for c in todo if c in want]
    todo = [c for c in todo if ("mc", *c) not in campaign.used]
    stop = time.monotonic() + a.deadline_min * 60

    def one(cond):
        process, temp = cond
        while time.monotonic() < stop:
            req = build_request(process, temp, N, campaign.netlist)
            meta = submit(req, a.label, "mc",
                          {"process": process, "temperature_c": temp, "dut": campaign.dut})
            if meta["n_returned"]:
                return True
            time.sleep(60)
        return False

    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        results = list(pool.map(one, todo))
    return 0 if all(results) else 1


def control(a) -> int:
    campaign = read_campaign(a.label, for_submission=True)
    process, temp = CONTROL_COND
    req = build_request(process, temp, CONTROL_N, campaign.netlist)
    meta = submit(req, a.label, "control", {"process": process, "temperature_c": temp, "dut": campaign.dut})
    return 0 if meta["n_returned"] else 1


def build_report(label: str) -> dict:
    """Grade the first measured attempt per group, including its independent control."""
    campaign = read_campaign(label)
    conditions, samples = [], {}
    used = []
    for p in PROCESSES:
        for t in TEMPS:
            meta = campaign.used.get(("mc", p, t))
            if meta:
                used.append(meta)
            for vdd, ss in extract(meta["payload"] if meta else {}, p, t, N).items():
                conditions.append({"process": p, "temperature_c": t, "vdd_v": vdd,
                                   "record_id": meta and meta["record_id"], **aggregate(ss, N)})
                samples[p, t, vdd] = {s["sample_index"]: s for s in ss if s["ok"]}

    control_block = None
    meta = campaign.used.get(("control", *CONTROL_COND))
    if meta:
        diffs = []
        control_ok = campaign.same_control_setup
        for vdd, ss in extract(meta["payload"], *CONTROL_COND, CONTROL_N).items():
            control_ok &= aggregate(ss, CONTROL_N)["n_failed"] == 0
            for s in ss:
                if not s["ok"]:
                    continue
                ref = samples[(*CONTROL_COND, vdd)].get(s["sample_index"])
                if ref and s["seed"] == ref["seed"]:
                    diffs.append(abs(s["vos_v"] - ref["vos_v"]))
        n_want = CONTROL_N * len(VDDS)
        control_block = {"record_id": meta["record_id"], "n_compared": len(diffs), "n_expected": n_want,
                         "max_abs_diff_v": max(diffs) if diffs else None,
                         "pass": control_ok and len(diffs) == n_want and max(diffs) <= CONTROL_TOL_V}

    key = "mean_abs_plus_3sigma_v"
    worst = None
    if control_block and control_block["pass"] and all(c[key] is not None for c in conditions):
        worst = max(conditions, key=lambda c: c[key])
    remotes = [m.get("remote") or {} for m in used]
    return {"campaign": label, "dut_sha256": campaign.dut["sha256"], "vcm_v": VCM, "vref_v": VREF,
            "n_per_condition": N,
            "seed": SEED, "sweep_v": [SWEEP_LO, SWEEP_HI, op.SWEEP_STEP],
            "runner_klt_versions": sorted({str(r.get("runner_klt_version")) for r in remotes}),
            "client_klt_versions": sorted({str(m.get("client_klt_version")) for m in used}),
            "ngspice_versions": sorted({str(m.get("engine_version")) for m in used}),
            "conditions": conditions, "worst": worst, "control": control_block}


def table(rep: dict) -> str:
    def mv(x, sign=False):
        return "-" if x is None or not math.isfinite(x) else f"{x * 1e3:{'+' if sign else ''}.3f}"
    rows = ["| corner | T (C) | VDD (V) | requested / ok / failed | mean (mV) | sigma (mV) | abs(mean)+3 sigma (mV) "
            "| min / max (mV) |", "|---|---|---|---|---|---|---|---|"]
    for c in rep["conditions"]:
        rows.append(f"| {c['process']} | {c['temperature_c']:g} | {c['vdd_v']:.2f} | "
                    f"{c['n_requested']} / {c['n_ok']} / {c['n_failed']} | {mv(c['mean_v'], True)} | "
                    f"{mv(c['sigma_v'])} | {mv(c['mean_abs_plus_3sigma_v'])} | "
                    f"{mv(c['min_v'], True)} / {mv(c['max_v'], True)} |")
    return "\n".join(rows)


def report(a) -> int:
    rep = build_report(a.label)
    print(table(rep))
    print(json.dumps({k: v for k, v in rep.items() if k != "conditions"}, indent=2))
    if a.write:
        rid = allocate_record_id(op.RECORDS, f"campaign-{a.label}")
        write_new(op.RECORDS / f"{rid}.pvt.json", json.dumps(rep, indent=2) + "\n")
        print(rid)
    return 0 if rep["worst"] else 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("run", run), ("control", control), ("report", report)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--label", required=True)
        if name != "report":
            p.add_argument("--backend", choices=["batch"], default="batch")
        if name == "run":
            p.add_argument("--jobs", type=int, default=4)
            p.add_argument("--only", help="comma list of corner:temperature, e.g. tt:-40,ss:125")
            p.add_argument("--deadline-min", type=float, default=90, help="stop submitting after this long")
        if name == "report":
            p.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd in ("run", "control") and os.environ.get("KLT_SIM_BACKEND", "batch") != "batch":
        ap.error("offset PVT submissions require KLT_SIM_BACKEND=batch or unset")
    try:
        return a.fn(a)
    except (op.ProbeError, OSError, ValueError) as e:
        ap.exit(1, f"{ap.prog}: {e}\n")


if __name__ == "__main__":
    sys.exit(main())
