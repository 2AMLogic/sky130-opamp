#!/usr/bin/env python3
"""Untrimmed input offset over process, temperature and supply (issue #614).

Same open-loop offset bench as `offset_probe.py` (bench/offset_dc.cir), rendered
once against a hash-bound DUT snapshot with the input common mode at 0.96 V.
The output crossing stays at a fixed 0.9 V at every supply.

  run      submit one `klt sim` mismatch Monte Carlo request per
           (process corner, temperature), each covering all three supplies
  control  the same request with a few samples and no `ngspice_init`, to show
           that the compatibility mode used by `run` does not move the result
  report   recompute the per-condition table from the committed klt reports

Usage:
  offset_pvt.py run     --label NAME [--backend B] [--jobs 4] [--only tt:-40,...]
                        [--deadline-min M]
  offset_pvt.py control --label NAME [--backend B]
  offset_pvt.py report  --label NAME [--write]

`run` is resumable: a (corner, temperature) that already has a record with
samples under --label is skipped, and the original snapshot is reused. Each
attempt is a new append-only record. Stdlib only; never launches ngspice.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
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
INIT = ["set ngbehavior=hsa"]   # model-load speed-up; checked by `control`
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


def open_dut(label: str) -> tuple[Path, dict]:
    """Capture the DUT once per label; later invocations reuse that snapshot."""
    snap = op.RECORDS / f"dut-{label}"
    plan = snap / op.PLAN_NAME
    if plan.is_file():
        dut = json.loads(plan.read_text())["dut"]
        _, problems = dut_identity.verify_record_dut({"dut": dut}, op.REPO)
        if problems:
            raise op.ProbeError("; ".join(problems))
        return snap, dut
    snap.mkdir(parents=True)
    dut = dut_identity.capture_dut(op.DESIGN_NETLIST, snap, op.REPO)
    write_new(snap / BENCH_NAME, render_bench(op.BENCH_TEMPLATE.read_text()))
    write_new(plan, json.dumps({"campaign": label, "vcm_v": VCM, "vref_v": VREF, "n": N, "seed": SEED,
                                "processes": PROCESSES, "temperatures_c": TEMPS, "supplies_v": VDDS,
                                "dut": dut}, indent=2) + "\n")
    return snap, dut


def build_request(process: str, temp: float, n: int, netlist: str, init: bool = True) -> dict:
    req = op.build_request("offset", True, {"n": n, "seed": SEED}, corner=process,
                           keep_artifacts=False, netlist=netlist, temperature_c=temp)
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
    if init:
        req["options"]["ngspice_init"] = list(INIT)
    req["batch"]["job_timeout_s"] = 3600
    return req


def extract(payload: dict, process: str, temp: float, n: int) -> dict[float, list[dict]]:
    """{vdd: n entries in sample order}. An entry is ok only if the sample was
    returned once, matches the requested corner and witnesses, has every
    measurement, and brackets VREF. Otherwise it carries a reason and no offset."""
    echo = (payload.get("environment") or {}).get("monte_carlo") or {}
    echo_ok = echo.get("n") == n and echo.get("seed") == SEED and echo.get("vary") == "mismatch"
    found: dict[tuple[float, int], list[dict]] = {}
    for c in payload.get("corners") or []:
        key = ((c.get("supply_v") or {}).get("vdd"), (c.get("monte_carlo") or {}).get("sample_index"))
        found.setdefault(key, []).append(c)
    out: dict[float, list[dict]] = {}
    for vdd in VDDS:
        out[vdd] = []
        for i in range(n):
            hits = found.get((vdd, i), [])
            s = {"sample_index": i, "ok": False, "reason": None}
            out[vdd].append(s)
            if len(hits) != 1:
                s["reason"] = "requested but not returned" if not hits else "returned more than once"
                continue
            c = hits[0]
            s["seed"] = c["monte_carlo"].get("seed")
            vals = {m.get("name"): m.get("value") for m in c.get("measurements") or []}
            missing = [k for k in ("vos_inp", "out_lo", "out_hi", "w_vdd", "w_vcm", "w_temp")
                       if not op._num(vals.get(k))]
            if not echo_ok:
                s["reason"] = "monte_carlo echo mismatch"
            elif c.get("process") != f"{process}_mm" or c.get("temperature_c") != temp:
                s["reason"] = "corner process/temperature differs from request"
            elif c.get("status") != "pass":
                s["reason"] = f"corner status {c.get('status')!r}"
            elif missing:
                s["reason"] = f"missing/non-finite measurement(s): {missing}"
            elif any(abs(vals[k] - want) > WITNESS_TOL
                     for k, want in (("w_vdd", vdd), ("w_vcm", VCM), ("w_temp", temp))):
                s["reason"] = "simulated VDD/common mode/temperature differs from request"
            elif not vals["out_lo"] < VREF < vals["out_hi"]:
                s["reason"] = "output does not bracket VREF (censored)"
            else:
                s.update(ok=True, vos_v=vals["vos_inp"] - VCM)
    return out


def summaries(label: str, kind: str) -> list[dict]:
    """Attempt summaries of `label`, oldest first."""
    out = []
    for p in sorted(op.RECORDS.glob(f"offset-pvt-{kind}-{label}-*.summary.json")) + \
            sorted(op.RECORDS.glob(f"*-offset-pvt-{kind}-{label}-*.summary.json")):
        out.append(json.loads(p.read_text()))
    return out


def has_samples(meta: dict) -> bool:
    return bool(meta.get("n_returned"))


def submit(req: dict, label: str, kind: str, meta: dict, backend: str | None) -> dict:
    """One attempt: request, klt report (compact JSON) and summary records."""
    rid = allocate_record_id(op.RECORDS, f"offset-pvt-{kind}-{label}-{meta['process']}"
                                         f"-t{int(meta['temperature_c'])}")
    req_path = op.RECORDS / f"{rid}.request.json"
    write_new(req_path, json.dumps(req, indent=2) + "\n")
    with tempfile.TemporaryDirectory(prefix="offset-pvt-") as outdir:
        cmd, rc, payload, err = op.run_klt(req_path, Path(outdir), backend)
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
    snap, dut = open_dut(a.label)
    netlist = op.snapshot_netlist(snap).replace(op.RENDERED_BENCH, BENCH_NAME)
    done = {(m["process"], m["temperature_c"]) for m in summaries(a.label, "mc") if has_samples(m)}
    todo = [(p, t) for p in PROCESSES for t in TEMPS]
    if a.only:
        want = {(x.split(":")[0], float(x.split(":")[1])) for x in a.only.split(",")}
        todo = [c for c in todo if c in want]
    todo = [c for c in todo if c not in done]
    stop = time.monotonic() + a.deadline_min * 60

    def one(cond):
        process, temp = cond
        while time.monotonic() < stop:
            req = build_request(process, temp, N, netlist)
            meta = submit(copy.deepcopy(req), a.label, "mc",
                          {"process": process, "temperature_c": temp, "dut": dut}, a.backend)
            if has_samples(meta):
                return True
            time.sleep(60)
        return False

    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        results = list(pool.map(one, todo))
    return 0 if all(results) else 1


def control(a) -> int:
    snap, dut = open_dut(a.label)
    netlist = op.snapshot_netlist(snap).replace(op.RENDERED_BENCH, BENCH_NAME)
    process, temp = CONTROL_COND
    req = build_request(process, temp, CONTROL_N, netlist, init=False)
    meta = submit(req, a.label, "control", {"process": process, "temperature_c": temp, "dut": dut}, a.backend)
    return 0 if has_samples(meta) else 1


def _payload(meta: dict) -> dict:
    return json.loads((op.RECORDS / f"{meta['record_id']}.klt.json").read_text())


def build_report(label: str) -> dict:
    """Per-condition statistics from the committed records. A bound is claimed
    for a condition only with all N samples ok, and overall only if every
    condition has one."""
    attempts = summaries(label, "mc")
    state, sha, problems = dut_identity.common_dut([(m["record_id"], m) for m in attempts], op.REPO)
    if problems or state != dut_identity.VERIFIED:
        raise op.ProbeError("DUT provenance check failed: " + "; ".join(problems or ["no records"]))
    used = {}
    for m in attempts:            # first attempt that returned samples; never pick by result
        if has_samples(m):
            used.setdefault((m["process"], m["temperature_c"]), m)
    conditions, samples = [], {}
    for p in PROCESSES:
        for t in TEMPS:
            meta = used.get((p, t))
            payload = _payload(meta) if meta else {}
            if meta:
                closure = payload["environment"].get("netlist_closure") or []
                if sha.split(":")[-1] not in [e.get("sha256") for e in closure]:
                    raise op.ProbeError(f"{meta['record_id']}: DUT hash absent from the netlist closure")
            for vdd, ss in extract(payload, p, t, N).items():
                agg = op.aggregate(ss, N)
                bound = agg["mean_abs_plus_3sigma_v"] if agg["n_failed"] == 0 else None
                agg["mean_abs_plus_3sigma_v"] = bound
                conditions.append({"process": p, "temperature_c": t, "vdd_v": vdd,
                                   "record_id": meta and meta["record_id"], **agg})
                samples[(p, t, vdd)] = ss
    bounds = [c for c in conditions if c["mean_abs_plus_3sigma_v"] is not None]
    worst = max(bounds, key=lambda c: c["mean_abs_plus_3sigma_v"]) if len(bounds) == len(conditions) else None

    control_block = None
    for meta in summaries(label, "control"):
        if not has_samples(meta):
            continue
        ref = samples.get((meta["process"], meta["temperature_c"], 1.80))
        diffs = []
        for vdd, ss in extract(_payload(meta), meta["process"], meta["temperature_c"], CONTROL_N).items():
            for s in ss:
                r = samples[(meta["process"], meta["temperature_c"], vdd)][s["sample_index"]]
                if s["ok"] and r["ok"] and s["seed"] == r["seed"]:
                    diffs.append(abs(s["vos_v"] - r["vos_v"]))
        n_want = CONTROL_N * len(VDDS)
        control_block = {"record_id": meta["record_id"], "n_compared": len(diffs), "n_expected": n_want,
                         "max_abs_diff_v": max(diffs) if diffs else None,
                         "pass": bool(ref) and len(diffs) == n_want and max(diffs) <= CONTROL_TOL_V}
        break

    remotes = [m.get("remote") or {} for m in used.values()]
    return {"campaign": label, "dut_sha256": sha, "vcm_v": VCM, "vref_v": VREF, "n_per_condition": N,
            "seed": SEED, "sweep_v": [SWEEP_LO, SWEEP_HI, op.SWEEP_STEP],
            "runner_klt_versions": sorted({str(r.get("runner_klt_version")) for r in remotes}),
            "client_klt_versions": sorted({str(m.get("client_klt_version")) for m in used.values()}),
            "ngspice_versions": sorted({str(m.get("engine_version")) for m in used.values()}),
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
            p.add_argument("--backend")
        if name == "run":
            p.add_argument("--jobs", type=int, default=4)
            p.add_argument("--only", help="comma list of corner:temperature, e.g. tt:-40,ss:125")
            p.add_argument("--deadline-min", type=float, default=90, help="stop submitting after this long")
        if name == "report":
            p.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
