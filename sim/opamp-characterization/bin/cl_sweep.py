#!/usr/bin/env python3
"""opamp_core capacitive-load stability sweep in unity feedback (issue #613).

    python3 sim/opamp-characterization/bin/cl_sweep.py

Characterization only: the ratified 2 pF signoff bench (pvt_sweep.py `ac`) is
unchanged. It submits one `klt sim` request (5 MOS corners x
-40/27/125 C x 1.62/1.80/1.98 V, batch fleet) of
../testbench/opamp_cl_unity.spice.tmpl, which holds every load at once, plus one
control request that is pvt_sweep's own `ac` request at 2 pF over the same grid. Writes an append-only
record under ../records/<id>.clload.json with <id>-clload*.csv; raw responses
and complex AC vectors go to the fleet artifact store.

Loop gain: double (voltage + current) injection in the closed unity-gain loop,
see the testbench header. Crossover: |T| = 1, located by linear
interpolation of 20 log10|T| against log10(f). Phase margin: 180 deg + the
phase of T at crossover, unwrapped continuously from the lowest frequency. A
single sample exactly on |T| = 1 counts once if |T| passes through it. A point
with no crossing, several crossings, a tangency or plateau at |T| = 1 or an
invalid low-frequency loop gain is flagged, never counts as meeting the
benchmark and is left out of the per-load extrema and load trends. So is a point whose
vectors are missing or do not cover the whole requested frequency grid. A batch
response without fleet provenance is recorded but never graded.
"""

from __future__ import annotations

import cmath
import csv
import json
import math
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

BIN_DIR = Path(__file__).resolve().parent
if str(BIN_DIR) not in sys.path:
    sys.path.insert(0, str(BIN_DIR))
import pvt_sweep as p  # noqa: E402  -- also puts sim/lib on sys.path
from corners import DEFAULT_CORNERS, DEFAULT_TEMPS_C  # noqa: E402

LOADS = ("2p", "2.1p", "2.2p", "2.3p", "2.4p", "2.5p", "2.6p", "2.8p", "3p", "4p", "5p",
         "10p", "20p", "50p", "100p", "200p", "500p")
CORNERS = list(DEFAULT_CORNERS)
TEMPS = list(DEFAULT_TEMPS_C)
SUPPLIES = list(p.CARTESIAN_SUPPLIES_V)
UNITY_AC_ARGS = "dec 50 1 1g"
UNITY_AC_FREQS = tuple(10 ** (k / 50) for k in range(9 * 50 + 1))  # the grid UNITY_AC_ARGS requests
PM_BENCHMARK_DEG = 60.0
UNITY_TOL_DB = 1e-9  # a sample this close to 0 dB is on |T| = 1
CONTROL_REFERENCE = "20261011-194651-046fe81-86146b"
FIELDS = ["cl", "cl_f", "corner", "temp_c", "vdd_v", "status", "n_crossings", "crossover_hz",
          "phase_margin_deg", "loop_gain_1hz_db", "meets_60deg"]


def load_farads(cl: str) -> float:
    return float(cl[:-1]) * {"p": 1e-12, "n": 1e-9}[cl[-1]]


def _unity_contacts(db: list[float]) -> list[tuple[int, float, bool]]:
    """Every contact with |T| = 1 as (sample index, fraction of the step to the
    next sample, clean traversal), in frequency order."""
    side = [0 if abs(d) <= UNITY_TOL_DB else (1 if d > 0 else -1) for d in db]
    contacts, last = [], None
    for j, s in enumerate(side):
        if not s:
            continue
        if last is not None:
            on_unity = j - last - 1
            flipped = side[last] != s
            if on_unity:  # a lone traversing sample is clean; a tangency or plateau is not
                contacts.append((last + 1, 0.0, flipped and on_unity == 1))
            elif flipped:
                contacts.append((last, db[last] / (db[last] - db[j]), True))
        last = j
    if last is not None and last < len(db) - 1:  # trace ends on |T| = 1
        contacts.append((last + 1, 0.0, False))
    return contacts


def analyze_loop_gain(freq: list[float], loop: list[complex]) -> dict:
    """Crossover and phase margin of the loop gain T(f); see the module docstring."""
    out = {"status": "ok", "n_crossings": 0, "crossover_hz": None, "phase_margin_deg": None,
           "loop_gain_1hz_db": None}
    if len(freq) < 2 or len(freq) != len(loop) or not all(cmath.isfinite(t) and abs(t) > 0 for t in loop):
        return {**out, "status": "invalid_data"}
    if not all(math.isfinite(f) and f > 0 for f in freq) or any(a >= b for a, b in zip(freq, freq[1:])):
        return {**out, "status": "invalid_data"}
    db = [20 * math.log10(abs(t)) for t in loop]
    phase = [math.degrees(cmath.phase(loop[0]))]
    for t in loop[1:]:
        raw = math.degrees(cmath.phase(t))
        phase.append(raw - 360 * round((raw - phase[-1]) / 360))
    out["loop_gain_1hz_db"] = db[0]
    contacts = _unity_contacts(db)
    out["n_crossings"] = len(contacts)
    if db[0] <= UNITY_TOL_DB or abs(phase[0]) > 10:
        return {**out, "status": "invalid_low_frequency_loop"}
    if not contacts:
        return {**out, "status": "no_crossing"}
    k, w, _ = contacts[0]
    out["crossover_hz"], margin = freq[k], 180 + phase[k]
    if w:
        out["crossover_hz"] *= (freq[k + 1] / freq[k]) ** w
        margin += w * (phase[k + 1] - phase[k])
    out["phase_margin_deg"] = margin
    if not all(clean for _, _, clean in contacts):
        out["status"] = "ambiguous_unity_contact"
    elif len(contacts) > 1:
        out["status"] = "multiple_crossings"
    return out


def meets(row: dict) -> bool:
    return row["status"] == "ok" and row["phase_margin_deg"] >= PM_BENCHMARK_DEG


def summarize(rows: list[dict], loads: list[str], n_points: int) -> dict:
    """Per-load worst corner, the pass/fail bracket and nonmonotonic points.
    Extrema and trends use only "ok" points: a flagged point's first-crossing
    margin stays in its row but is not a graded margin."""
    per_load = []
    for cl in sorted(loads, key=load_farads):
        sub = [r for r in rows if r["cl"] == cl]
        valid = [r for r in sub if r["status"] == "ok"]
        worst = min(valid, key=lambda r: r["phase_margin_deg"]) if valid else None
        flagged = [r for r in sub if r["status"] != "ok"]
        complete = len(sub) == n_points and not flagged
        per_load.append({
            "cl": cl, "points": len(sub), "expected_points": n_points, "flagged": len(flagged),
            "meeting": sum(meets(r) for r in sub),
            "all_meet": complete and all(meets(r) for r in sub),
            "worst": None if worst is None else {
                k: worst[k] for k in ("corner", "temp_c", "vdd_v", "crossover_hz", "phase_margin_deg", "status")},
            "pm_max_deg": max((r["phase_margin_deg"] for r in valid), default=None),
        })
    largest_pass = first_fail = None
    later_pass = []
    for entry in per_load:
        if entry["all_meet"]:
            largest_pass = entry["cl"]
            if first_fail is not None:
                later_pass.append(largest_pass)
        elif first_fail is None:
            first_fail = entry["cl"]
    nonmonotonic = []
    by_point: dict[tuple, list[dict]] = {}
    for r in rows:
        by_point.setdefault((r["corner"], r["temp_c"], r["vdd_v"]), []).append(r)
    for point, series in by_point.items():
        series.sort(key=lambda r: r["cl_f"])
        for a, b in zip(series, series[1:]):
            if a["status"] == b["status"] == "ok" \
                    and b["phase_margin_deg"] > a["phase_margin_deg"]:
                nonmonotonic.append({"corner": point[0], "temp_c": point[1], "vdd_v": point[2],
                                     "from": a["cl"], "to": b["cl"],
                                     "rise_deg": b["phase_margin_deg"] - a["phase_margin_deg"]})
    return {"benchmark_deg": PM_BENCHMARK_DEG, "per_load": per_load,
            "largest_all_corner_pass": largest_pass,
            "first_load_not_all_passing": first_fail, "passes_above_first_fail": later_pass,
            "nonmonotonic": nonmonotonic}


def tag_of(cl: str) -> str:
    return cl.replace(".", "d")


def instance_lines(loads: tuple[str, ...]) -> str:
    return "\n".join(f"Xv{t} vdd vss cm out{t} inn{t} loop_v cl={cl}\n"
                     f"Xi{t} vdd vss cm ix{t} iy{t} loop_i cl={cl}"
                     for cl, t in ((cl, tag_of(cl)) for cl in loads))


def tian_loop_gain(out: complex, inn: complex, ix: complex, iy: complex) -> complex:
    """Return ratio from the two injections (template header); a degenerate
    sample gives a non-finite T, which analyze_loop_gain flags."""
    try:
        tv, ti = -out / inn, ix / iy
        return (tv * ti - 1) / (tv + ti + 2)
    except ZeroDivisionError:
        return complex("inf")


def unity_request(pdk, req_dir: Path, config, loads: tuple[str, ...] = LOADS) -> tuple[Path, str]:
    tag = "cl-unity"
    body = req_dir / f"{tag}-body.spice"
    body.write_text(p.render(p.TESTBENCH_DIR / "opamp_cl_unity.spice.tmpl", {
        "OPAMP_NETLIST": p.dut_identity.SNAPSHOT_NAME, "VDD_NOM": SUPPLIES[1], "IBIAS_A": p.IBIAS_A,
        "INSTANCES": instance_lines(loads)}))
    vectors = [f"v({n}{tag_of(cl)})" for cl in loads for n in ("out", "inn", "ix", "iy")]
    first = tag_of(loads[0])
    req = {
        "netlist": body.name, "engine": "ngspice", "backend": "batch",
        "models": {"pdk": pdk.variant, "lib": p.SKY130_LIB},
        "corners": {"process": CORNERS, "supply_v": {"vdd": SUPPLIES}, "temperature_c": TEMPS},
        "analysis": {"kind": "ac", "args": UNITY_AC_ARGS},
        "measurements": [{"name": "vinj_out_1hz_db", "unit": "dB",
                          "spice": f".meas ac vinj_out_1hz_db find vdb(out{first}) at=1"}],
        "options": {"timeout_s": config.timeout_s, "keep_artifacts": True,
                    "complex_vectors": vectors, "save_vectors": vectors},
        "batch": {"runner_version_check": "warn", "capacity_wait_s": p.BATCH_CAPACITY_WAIT_S},
    }
    path = req_dir / f"{tag}-request.json"
    path.write_text(json.dumps(req, indent=2) + "\n")
    return path, tag


def _loop_gain(data: dict, tag: str) -> list[complex]:
    """One load's loop gain from a vector sidecar; raises on an absent or short vector."""
    n_freq = len(data["frequency_hz"])
    vectors = []
    for node in ("out", "inn", "ix", "iy"):
        name = f"v({node}{tag})"
        v = data["data"][name]
        if not len(v["real"]) == len(v["imag"]) == n_freq:
            raise ValueError(f"{name} length differs from the frequency axis")
        vectors.append([complex(a, b) for a, b in zip(v["real"], v["imag"])])
    return [tian_loop_gain(*q) for q in zip(*vectors)]


def _grade_load(data: dict, tag: str) -> dict:
    """analyze_loop_gain, but only for vectors spanning the whole requested grid: a
    truncated trace can hide later crossings and so fake a unique one."""
    freq = data["frequency_hz"]
    if len(freq) != len(UNITY_AC_FREQS) or not all(
            math.isclose(f, e, rel_tol=1e-6) for f, e in zip(freq, UNITY_AC_FREQS)):
        return {"status": "incomplete_frequency_grid", "n_crossings": 0}
    return analyze_loop_gain(freq, _loop_gain(data, tag))


def unity_rows(report: dict, errors: list[str], loads: tuple[str, ...] = LOADS) -> list[dict]:
    units = p._corner_values(report, by_supply=True)
    rows = {cl: [] for cl in loads}
    bad_artifact = (OSError, ValueError, KeyError, TypeError)
    for corner, temp, vdd in p.supply_points(CORNERS, TEMPS, "cartesian", SUPPLIES):
        info = units.get(p._report_key(corner, temp, vdd, by_supply=True))
        sidecar = (info or {}).get("artifacts", {}).get("complex_vectors")
        data, unit_status, unit_detail = None, "sim_error", ""
        if info is not None and info["status"] == "pass" and sidecar:
            try:
                data = json.loads(Path(sidecar).read_text())
            except bad_artifact as exc:
                unit_status, unit_detail = "missing_vectors", f"{type(exc).__name__}: {exc}"
        for cl in loads:
            row = dict.fromkeys(FIELDS)
            row.update(cl=cl, cl_f=load_farads(cl), corner=corner, temp_c=temp, vdd_v=vdd)
            detail = unit_detail
            if data is None:
                row.update(status=unit_status, n_crossings=0)
            else:
                try:
                    row.update(_grade_load(data, tag_of(cl)))
                except bad_artifact as exc:
                    row.update(status="missing_vectors", n_crossings=0)
                    detail = f"{type(exc).__name__}: {exc}"
            row["meets_60deg"] = meets(row)
            if row["status"] != "ok":
                errors.append(f"{cl} {corner}/{temp:g}C/{vdd:g}V: {row['status']}" + (f" ({detail})" if detail else ""))
            rows[cl].append(row)
    return [r for cl in loads for r in rows[cl]]


def control_rows(report: dict, errors: list[str]) -> list[dict]:
    """Compare usable 2 pF DC-servo measurements with the cited record, including limit misses."""
    ref_path = p.RECORDS_DIR / f"{CONTROL_REFERENCE}-ac.csv"
    with ref_path.open() as f:
        ref = {p._report_key(r["corner"], float(r["temp_c"]), float(r["vdd_v"]), by_supply=True): r
               for r in csv.DictReader(f)}
    units = p._corner_values(report, by_supply=True)
    measurements = ("gbw_hz", "phase_margin_deg")
    rows = []
    for corner, temp, vdd in p.supply_points(CORNERS, TEMPS, "cartesian", SUPPLIES):
        key = p._report_key(corner, temp, vdd, by_supply=True)
        label = f"control {corner}/{temp:g}C/{vdd:g}V"
        unit = units.get(key)
        if unit is None or key not in ref:
            errors.append(f"{label}: missing {'klt response unit' if unit is None else 'reference point'}")
            continue
        status = unit["status"]
        diagnostic = next((d for d in unit["diagnostics"] if d.get("severity") == "error"), None)
        if diagnostic is not None:
            errors.append(f"{label}: {diagnostic.get('code')}: {diagnostic.get('message')}")
            continue
        if status not in ("pass", "fail"):
            errors.append(f"{label}: unusable klt unit status {status!r}")
            continue
        raw = unit["values"]
        nonnumeric = [name for name in measurements
                      if raw.get(name) is not None and type(raw[name]) not in (int, float)]
        if nonnumeric:
            errors.append(f"{label}: nonnumeric measurements {nonnumeric} ({status})")
            continue
        try:
            measured = p._need(raw, label, measurements, status)
        except p.HarnessError as exc:
            errors.append(str(exc))
            continue
        except OverflowError:
            errors.append(f"{label}: out-of-range numeric measurements {measurements} ({status})")
            continue
        if measured["gbw_hz"] <= 0:
            errors.append(f"{label}: gbw_hz must be positive (got {measured['gbw_hz']:g})")
            continue
        rows.append({"corner": corner, "temp_c": temp, "vdd_v": vdd,
                     **measured,
                     "ref_gbw_hz": float(ref[key]["gbw_hz"]),
                     "ref_phase_margin_deg": float(ref[key]["phase_margin_deg"]),
                     "status": status})
        if status == "fail":
            errors.append(f"{label}: failed a control limit")
    return rows


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    pdk = p.resolve_pdk()
    if not pdk.matches_pin:
        print(f"ERROR: installed PDK {pdk.installed_commit} is not the pdk.json pin; set PDK_ROOT", file=sys.stderr)
        return 1
    try:
        klt_store = p.artifact_store.preflight()
    except p.artifact_store.ArtifactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    record_id = p.allocate_record_id(p.RECORDS_DIR, p.git_sha(p.REPO_ROOT), extra_dirs=[p.SNAPSHOT_DIR])
    stage = p.artifact_store.stage_dir(p.ARTIFACT_BENCH, record_id)
    snap = p.SNAPSHOT_DIR / record_id
    p.make_new_dir(snap)
    dut = p.dut_identity.capture_dut(p.DESIGN_NETLIST, snap, p.REPO_ROOT)
    config = p.CampaignConfig(dut_path=p.REPO_ROOT / dut["snapshot_path"])

    errors: list[str] = []
    jobs: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="opamp-cl-") as tmp:
        req_dir = Path(tmp)
        requests = [p.build_klt_request("ac", None, None, pdk, CORNERS, TEMPS, req_dir, "batch",
                                        "cartesian", SUPPLIES, config=config),
                    unity_request(pdk, req_dir, config)]
        for f in sorted(req_dir.iterdir()):
            if f.name != p.dut_identity.SNAPSHOT_NAME:
                shutil.copyfile(f, snap / f.name)
        with ThreadPoolExecutor(max_workers=p.KLT_MAX_PARALLEL_SUBMITS) as pool:
            done = list(pool.map(lambda r: (r, p._timed_klt_submit(r[0], r[1], stage, "batch")), requests))
        reports = {}
        for (req_path, tag), (report, wall, exc) in done:
            if exc is None and "corners" not in report:
                exc = report.get("error") or "missing corners"
            if exc is not None:
                errors.append(f"{tag}: {exc}")
                continue
            env = p._record_klt_job(stage, tag, report, wall, "batch", snap, req_path, jobs, config=config)
            jobs[-1]["environment"] = {k: v for k, v in env.items() if k != "remote"}
            if not env.get("remote"):
                # Not provably a fleet run: keep the envelope and job entry, grade nothing.
                errors.append(f"{tag}: batch response carries no environment.remote provenance -- refusing")
                continue
            reports[tag] = report
            if report.get("status") != "pass":
                errors.append(f"{tag}: report status {report.get('status')}")

        # A response with unusable corner identities loses its own job only; the
        # other job's measurements and the diagnostic record are still written.
        control = []
        if "ac" in reports:
            try:
                control = control_rows(reports["ac"], errors)
            except p.HarnessError as exc:
                errors.append(f"ac: {exc}")
        try:
            rows = unity_rows(reports.get("cl-unity", {}), errors)
        except p.HarnessError as exc:
            errors.append(f"cl-unity: {exc}")
            rows = unity_rows({}, errors)

    try:
        p.artifact_store.store(p.ARTIFACT_BENCH, record_id, stage, klt_store)
    except p.artifact_store.ArtifactError as exc:
        print(f"ERROR: raw outputs not stored; no record written: {exc}", file=sys.stderr)
        return 1

    n_points = len(CORNERS) * len(TEMPS) * len(SUPPLIES)
    write_csv(p.RECORDS_DIR / f"{record_id}-clload.csv", rows, FIELDS)
    if control:
        write_csv(p.RECORDS_DIR / f"{record_id}-clload-control.csv", control, list(control[0]))
    record = {
        "record_id": record_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "git": {"sha": p.git_sha(p.REPO_ROOT)},
        "dut": dut,
        "experiment": "unity-feedback capacitive-load stability (issue #613); characterization, not signoff",
        "grid": {"loads": list(LOADS), "corners": CORNERS, "temps_c": TEMPS, "supplies_v": SUPPLIES,
                 "ibias_a": p.IBIAS_A, "vcm": "VDD/2", "rc_corner": "typical", "ac_args": UNITY_AC_ARGS,
                 "control_ac_args": p.AC_ARGS, "solver_settings": p.SOLVER_SETTINGS,
                 "crossover_method": "|T|=1, T by Middlebrook/Tian double injection; dB linear in log10(f); "
                                     "PM=180+continuously unwrapped phase of T"},
        "pdk": {"variant": pdk.variant, "client_commit": pdk.installed_commit,
                "pinned_commit": pdk.pin["open_pdks_commit"]},
        "tools": {"klt_client": p.klt_version(), "python": sys.version.split()[0]},
        "klt_jobs": jobs,
        "control": {
            "reference_record": CONTROL_REFERENCE, "points": len(control),
            "max_abs_pm_diff_deg": max((abs(r["phase_margin_deg"] - r["ref_phase_margin_deg"])
                                        for r in control), default=None),
            "max_rel_gbw_diff": max((abs(r["gbw_hz"] / r["ref_gbw_hz"] - 1) for r in control), default=None),
        },
        "summary": summarize(rows, list(LOADS), n_points),
        "errors": errors,
    }
    out = p.RECORDS_DIR / f"{record_id}.clload.json"
    with out.open("x") as f:
        f.write(json.dumps(record, indent=2) + "\n")
    print(f"Wrote {out} ({len(errors)} flagged/failed)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
