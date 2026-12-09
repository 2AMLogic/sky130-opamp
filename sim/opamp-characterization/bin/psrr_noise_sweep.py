#!/usr/bin/env python3
"""opamp_core PSRR+/PSRR- and input-referred-noise PVT sweep (issue #54).

Cold-start invocation (documented in ../README.md):

    python3 sim/opamp-characterization/bin/psrr_noise_sweep.py

Unlike ../bin/pvt_sweep.py (which drives `ngspice -b` itself, one run at a
time), this runner expresses each bench as a `klt sim` corner-matrix request
and lets `klt sim` pick the backend. On a fleet dispatch host
`$KLT_SIM_BACKEND=batch` sends the 45-corner grids to the Spot batch fleet;
pass `--backend local` for a debug probe on a subset (`--corners ss --temps
125`). This script never hand-parallelises ngspice and never falls back to
a local run if a batch submit fails: it exits non-zero and records nothing.

Three benches (circuit bodies under ../testbench/):

    psrr_vdd   AC 1 on the vdd source, unity-gain buffer  -> PSRR+
    psrr_vss   AC 1 on the vss source, unity-gain buffer  -> PSRR-
    noise      .noise v(out) Vinp, unity-gain buffer      -> input-referred noise

each over the same 5-corner x 3-temperature grid as pvt_sweep.py, with the
same corner->VDD pairing (tt/sf/fs 1.80 V, ss 1.62 V, ff 1.98 V).

Records (append-only; a new timestamped set per run, never overwritten):

    records/<id>-psrr-vdd.csv  records/<id>-psrr-vss.csv  records/<id>-noise.csv
    records/<id>-<bench>.klt.json      klt response with the client executable location omitted
                                       (--export-envelopes DIR selects its destination)
    records/<id>-psrr-noise.json/.md   metadata (backend, remote job ids, pins)
    manifests/artifacts/opamp-psrr-noise-<id>.manifest.json  per-corner ngspice logs, stored in the
                                       fleet artifact store (issue #240); never committed as bytes
    netlist-snapshots/<id>-psrr-noise/ DUT copy (opamp_core.spice), rendered bench bodies and
                                       replayable requests (always), per-corner decks (when returned)

    --check-env       report tool availability and exit
    --dry-run         capture the DUT and write the request files to a scratch dir and exit
    --benches B,B     subset of {psrr_vdd,psrr_vss,noise}
    --corners C,C     subset of {tt,ff,ss,sf,fs}
    --temps T,T       degC (default -40,27,125)
    --backend NAME    forwarded to `klt sim --backend` (default: leave to
                      $KLT_SIM_BACKEND / request / local)
    --label TEXT      free-text label stored in the record (e.g. 'debug probe')
    --export-envelopes DIR   publish the envelope here instead of records/ (repo-relative)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import shutil
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent.parent
sys.path.insert(0, str(REPO_ROOT / "sim" / "lib"))
import artifact_store  # noqa: E402
import dut_identity  # noqa: E402
from corners import (  # noqa: E402  -- the ratified PVT table; sim/lib/corners.py owns it
    DEFAULT_CORNERS,
    DEFAULT_TEMPS_C,
    VDD_BY_CORNER,
)
from spice_harness import (  # noqa: E402
    BATCH_CAPACITY_WAIT_S,
    KLT_CMD,
    KltSimError,
    allocate_record_id,
    git_sha,
    klt_sim,
    klt_version,
    write_new,
)

TESTBENCH_DIR = EXP_DIR / "testbench"
RECORDS_DIR = EXP_DIR / "records"
ARTIFACT_BENCH = "opamp-psrr-noise"
SNAPSHOT_DIR = EXP_DIR / "netlist-snapshots"
DESIGN_NETLIST = REPO_ROOT / dut_identity.CURRENT_NETLIST_REL

# DEFAULT_CORNERS, DEFAULT_TEMPS_C and VDD_BY_CORNER come from
# sim/lib/corners.py (imported above), which owns the ratified table and its
# DR-002 Sec (f) / spec/target-spec.md Sec 1 citation -- including why sf/fs
# take nominal VDD. Re-exported here so importers keep reading them off this
# module. Never re-type the numbers; this bench must sweep the same table
# pvt_sweep.py does or two records labelled `ss` mean different supplies.

# Frequency grid: `dec PPD F0 F1`. Index k <-> f = F0 * 10**(k/PPD).
PPD = 20
F0_HZ = 0.1
F1_HZ = 1e9
N_PTS = int(round(PPD * math.log10(F1_HZ / F0_HZ))) + 1  # 201
CURVE_STEP = 5  # report every 5th index -> 4 points/decade
CURVE_IDX = list(range(0, N_PTS, CURVE_STEP))
# `.meas ... find at=<f>` rejects the very last grid point (rounding puts it a
# hair outside the sweep), so the PSRR curve stops one step short of 1 GHz.
PSRR_CURVE_IDX = [k for k in CURVE_IDX if k < N_PTS - 1]


def idx_of(freq_hz: float) -> int:
    k = round(PPD * math.log10(freq_hz / F0_HZ))
    assert abs(F0_HZ * 10 ** (k / PPD) - freq_hz) < 1e-9 * freq_hz
    return k


def freq_of(k: int) -> float:
    return F0_HZ * 10 ** (k / PPD)


# Consumer-imposed PSRR window (bandgap's PSRR row, DC-1 kHz) and the spec's
# proposed noise band (spec/target-spec.md Sec 2: 100 Hz - 1 MHz).
PSRR_WIN_HI_IDX = idx_of(1e3)
NOISE_LO_IDX = idx_of(1e2)
NOISE_HI_IDX = idx_of(1e6)
# DR-018 sampled-minimum diagnostic on the nine published quarter-decade spots.
FLOOR_LO_IDX = idx_of(1e5)
FLOOR_HI_IDX = idx_of(1e7)
FLOOR_WINDOW_IDX = [k for k in CURVE_IDX if FLOOR_LO_IDX <= k <= FLOOR_HI_IDX]
# Compare the sampled total density with DR-003's figure for reporting only.
FLOOR_COMPARISON_REFERENCE_V_RTHZ = 30e-9


def min2_expr(a: str, b: str) -> str:
    """min(a, b) as one ngspice `let` expression: 0.5*(a+b-abs(a-b)).

    Exact for reals; ngspice's control expression language has vecmin for
    whole vectors but no n-ary minimum over *selected* samples, and slicing
    `inoise_spectrum[lo,hi]` would take all 41 underlying samples -- the
    population DR-018 pins to the nine reported spots. The deck reduction
    therefore references the reported `en_k*` lets, pairwise via this
    identity, in declaration order (klt emits one `let` per expr measurement
    in list order, so a later expr resolves the earlier lets)."""
    return f"0.5*({a}+{b}-abs({a}-{b}))"


def noise_floor_measurements() -> list[dict]:
    """Compute the sampled total-density minimum in the simulator."""
    ms: list[dict] = []
    work = [f"en_k{k:03d}" for k in FLOOR_WINDOW_IDX]
    rnd = 0
    while len(work) > 2:
        nxt = [f"en_floor_r{rnd}m{i // 2}" for i in range(0, len(work) - 1, 2)]
        ms.extend({"name": n, "expr": min2_expr(work[i], work[i + 1]), "unit": "V/rtHz"}
                  for i, n in zip(range(0, len(work) - 1, 2), nxt))
        if len(work) % 2:
            nxt.append(work[-1])
        work = nxt
        rnd += 1
    ms.append({"name": "en_floor", "expr": min2_expr(work[0], work[1]), "unit": "V/rtHz"})
    return ms

BENCHES = {
    "psrr_vdd": {"netlist": "psrr_vdd.cir", "kind": "ac", "tag": "psrr-vdd"},
    "psrr_vss": {"netlist": "psrr_vss.cir", "kind": "ac", "tag": "psrr-vss"},
    "noise": {"netlist": "noise.cir", "kind": "noise", "tag": "noise"},
}


def measurements(bench: str) -> list[dict]:
    m: list[dict] = []
    if bench.startswith("psrr"):
        # Supply-to-output gain in dB, closed-loop unity gain: PSRR = -gain.
        # `.meas` cards (not `expr`) on purpose: they are understood by every
        # klt runner version the batch fleet has shipped (klt 0.5.0 rejects
        # `measurements[].expr` outright -- klayout-tools#2877).
        for k in PSRR_CURVE_IDX:
            m.append({
                "name": f"avs_k{k:03d}",
                "spice": f".meas ac avs_k{k:03d} find vdb(out) at={freq_of(k):.10g}",
                "unit": "dB",
            })
        m.append({
            "name": "avs_win_max",
            "spice": f".meas ac avs_win_max max vdb(out) from={F0_HZ:g} to=1k",
            "unit": "dB",
        })
    else:
        for k in CURVE_IDX:
            m.append({"name": f"en_k{k:03d}", "expr": f"noise1.inoise_spectrum[{k}]", "unit": "V/rtHz"})
        lo, hi = NOISE_LO_IDX, NOISE_HI_IDX
        n = hi - lo + 1
        s = "noise1.inoise_spectrum"
        f = "noise1.frequency"
        # Trapezoid in ln f of S^2 * f (the integrand of the PSD integral on a
        # log grid), cross-checked against ngspice's own inoise_total on a
        # band-limited run (see README).
        integrand_body = f"mean({s}[{lo},{hi}]^2 * mag({f}[{lo},{hi}])) * {n}"
        edge = (
            f"0.5 * {s}[{lo}]^2 * mag({f}[{lo}]) + 0.5 * {s}[{hi}]^2 * mag({f}[{hi}])"
        )
        m.append({
            "name": "vn_int_band",
            "expr": f"sqrt(ln(10) / {PPD} * ({integrand_body} - ({edge})))",
            "unit": "V",
        })
        # Emit the diagnostic minimum after the spot lets it references;
        # `vn_int_band` and the spots stay ungraded diagnostics.
        m.extend(noise_floor_measurements())
    return m


def build_request(bench: str, corners: list[str], temps: list[float], netlist_rel: str,
                  keep_artifacts: bool, runner_version_check: str | None = None,
                  backend: str = "local") -> dict:
    spec = BENCHES[bench]
    supplies = sorted({VDD_BY_CORNER[c] for c in corners})
    exclude = []
    for c in corners:
        for v in supplies:
            if v != VDD_BY_CORNER[c]:
                exclude.append({"process": c, "supply_v": {"vdd": v}})
    if spec["kind"] == "ac":
        analysis = {"kind": "ac", "args": f"dec {PPD} {F0_HZ:g} {F1_HZ:g}"}
    else:
        analysis = {"kind": "noise", "args": f"v(out) Vinp dec {PPD} {F0_HZ:g} {F1_HZ:g}"}
    options = {"timeout_s": 600, "keep_artifacts": keep_artifacts}
    if spec["kind"] == "noise":
        options["ngspice_init"] = ["set numdgt=8"]
    req = {
        "netlist": netlist_rel,
        "netlist_source": "schematic",
        "models": {"pdk": "sky130A", "lib": "libs.tech/ngspice/sky130.lib.spice"},
        "corners": {
            "process": corners,
            "supply_v": {"vdd": supplies},
            "temperature_c": temps,
        },
        "exclude": exclude,
        "analysis": analysis,
        "measurements": measurements(bench),
        "options": options,
    }
    if backend == "batch":
        req["batch"] = {"capacity_wait_s": BATCH_CAPACITY_WAIT_S}
        if runner_version_check:
            req["batch"]["runner_version_check"] = runner_version_check
    return req


def capture_benches(snap_dir: Path, benches: list[str], src: Path | None = None,
                    repo_root: Path | None = None) -> tuple[dict, dict[str, Path]]:
    """Capture the DUT bytes ONCE into a fresh ``snap_dir`` and render every
    selected bench against that copy (issue #151). Returns (dut block, bench ->
    rendered body path). Nothing later reads the live netlist or the committed
    testbench include again."""
    src = Path(src) if src is not None else DESIGN_NETLIST
    repo_root = Path(repo_root) if repo_root is not None else REPO_ROOT
    snap_dir.mkdir(parents=True)
    dut = dut_identity.capture_dut(src, snap_dir, repo_root)
    bodies = {}
    for bench in benches:
        body = snap_dir / f"{BENCHES[bench]['tag']}.spice"
        write_new(body, dut_identity.render_dut_include(
            (TESTBENCH_DIR / BENCHES[bench]["netlist"]).read_text()))
        bodies[bench] = body
    return dut, bodies


def run_klt(request_path: Path, outdir: Path, backend: str | None) -> tuple[int, dict | None, str]:
    """(exit code, JSON report or None if klt printed none, stderr)."""
    try:
        run = klt_sim(request_path, outdir, backend)
    except KltSimError as exc:
        return exc.returncode, None, exc.stderr
    return run.returncode, run.payload, run.stderr


def num(corner: dict, name: str):
    for m in corner.get("measurements") or ():
        if m["name"] == name:
            return m.get("value")
    return None


def density(value):
    """Return a finite, nonnegative spectral density, or None if unavailable."""
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def sampled_floor(spots):
    values = [spots[k] for k in FLOOR_WINDOW_IDX]
    return min(values) if None not in values else None


def log_interp_crossing(freqs: list[float], psd: list[float], level: float) -> float | None:
    """Highest frequency at which psd falls through `level` going up in f
    (log-log interpolation); None if the curve never crosses."""
    for i in range(len(freqs) - 1):
        a, b = psd[i], psd[i + 1]
        if a >= level > b:
            t = (math.log(a) - math.log(level)) / (math.log(a) - math.log(b))
            return 10 ** (math.log10(freqs[i]) + t * (math.log10(freqs[i + 1]) - math.log10(freqs[i])))
    return None


def corner_rows(bench: str, payload: dict) -> tuple[list[dict], list[str]]:
    rows, fields = [], []
    for c in payload["corners"]:
        base = {
            "corner": c["process"], "temp_c": c["temperature_c"],
            "vdd_v": c["supply_v"].get("vdd"), "status": c["status"],
        }
        if bench.startswith("psrr"):
            curve = {k: num(c, f"avs_k{k:03d}") for k in PSRR_CURVE_IDX}
            win = num(c, "avs_win_max")
            row = dict(base)
            row["psrr_dc_0p1hz_db"] = -curve[0] if curve[0] is not None else None
            row["psrr_1khz_db"] = -curve[PSRR_WIN_HI_IDX] if curve[PSRR_WIN_HI_IDX] is not None else None
            row["psrr_window_min_db"] = -win if win is not None else None
            for k in PSRR_CURVE_IDX:
                row[f"psrr_db@{freq_of(k):.4g}Hz"] = -curve[k] if curve[k] is not None else None
        else:
            spot = {k: density(num(c, f"en_k{k:03d}")) for k in CURVE_IDX}
            row = dict(base)
            row["vn_int_100hz_1mhz_uvrms"] = (
                num(c, "vn_int_band") * 1e6 if num(c, "vn_int_band") is not None else None
            )
            floor = sampled_floor(spot)
            row["en_floor_nv_rthz"] = floor * 1e9 if floor is not None else None
            # Report the deck reduction beside the independent Python minimum.
            deck_floor = density(num(c, "en_floor"))
            row["en_floor_deck_nv_rthz"] = deck_floor * 1e9 if deck_floor is not None else None
            corner_hz = None
            if all(v is not None and v > 0 for v in spot.values()):
                corner_hz = log_interp_crossing(
                    [freq_of(k) for k in CURVE_IDX], [spot[k] for k in CURVE_IDX], math.sqrt(2.0) * floor
                )
            row["f_1overf_corner_hz"] = corner_hz
            for k in CURVE_IDX:
                row[f"en_nv_rthz@{freq_of(k):.4g}Hz"] = spot[k] * 1e9 if spot[k] is not None else None
        rows.append(row)
        fields = list(row)
    return rows, fields


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    def fmt(v):
        if isinstance(v, float):
            return f"{v:.6g}"
        return "" if v is None else v

    with path.open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        for r in rows:
            w.writerow([fmt(r[k]) for k in fields])


FLOOR_KLT_VS_PYTHON_REL_TOL = 1e-6  # both sides read the same printed spot values


def floor_diagnostic_meta(payload: dict) -> dict:
    """Cross-check the deck minimum and tally verified values against DR-003."""
    checks, worst, worst_at, n_reported = [], None, None, 0
    within, above = 0, 0
    for c in payload["corners"]:
        py_min = sampled_floor({k: density(num(c, f"en_k{k:03d}")) for k in FLOOR_WINDOW_IDX})
        deck_floor = num(c, "en_floor")
        if deck_floor is None:
            checks.append({"corner_id": c["corner_id"], "deck_min": None,
                           "python_min": py_min, "agrees": None})
            continue
        deck_floor = density(deck_floor)
        if deck_floor is not None:
            n_reported += 1
        if deck_floor is None or py_min is None:
            checks.append({"corner_id": c["corner_id"], "deck_min": deck_floor,
                           "python_min": py_min, "agrees": False})
            continue
        delta = abs(deck_floor - py_min)
        # A zero reference can agree only with zero; its relative error is undefined.
        rel = delta / py_min if py_min > 0 else None
        agrees = delta <= FLOOR_KLT_VS_PYTHON_REL_TOL * py_min
        if rel is not None and not math.isfinite(rel):
            rel = None
        if worst is None or delta > worst:
            worst, worst_at = delta, c["corner_id"]
        if agrees:
            if deck_floor <= FLOOR_COMPARISON_REFERENCE_V_RTHZ:
                within += 1
            else:
                above += 1
        checks.append({"corner_id": c["corner_id"], "deck_min": deck_floor,
                       "python_min": py_min, "rel_delta": rel, "agrees": agrees})
    graded = [c["agrees"] for c in checks if c["agrees"] is not None]
    return {
        "measurement": "en_floor", "spec_row": None,
        "quantity": "minimum reported spot density over "
                    f"[{freq_of(FLOOR_LO_IDX):g}, {freq_of(FLOOR_HI_IDX):g}] Hz, "
                    f"{len(FLOOR_WINDOW_IDX)} reported spots, inclusive endpoints",
        "window_hz": [freq_of(FLOOR_LO_IDX), freq_of(FLOOR_HI_IDX)],
        "reported_spots": len(FLOOR_WINDOW_IDX),
        "comparison": {"reference_v_rthz": FLOOR_COMPARISON_REFERENCE_V_RTHZ,
                       "within": within, "above": above, "unverified": len(checks) - within - above},
        "decision": "DR-018 sampled-minimum diagnostic; thermal-floor compliance unresolved",
        "dr": "spec/decision-records/DR-018-noise-graded-quantity.md",
        "klt_vs_python": {"reported_points": n_reported,
                          "max_abs_delta_v": worst, "at": worst_at,
                          "rel_tol": FLOOR_KLT_VS_PYTHON_REL_TOL,
                          "ungraded_corners": len(checks) - len(graded),
                          "agrees": all(graded) if graded else None},
        "corners": checks,
    }


def noise_coverage_errors(corners: list[str], temps: list[float], reported: list) -> list[str]:
    """Require one result per requested (process, VDD, temperature)."""
    expected = {(process, VDD_BY_CORNER[process], temp) for process in corners for temp in temps}
    if not expected:
        return ["noise: empty requested PVT grid"]
    if not isinstance(reported, list):
        return ["noise: expected a list of reported PVT corners"]

    seen = set()
    errors = []
    for i, row in enumerate(reported, 1):
        try:
            process, vdd, temp = row["process"], row["supply_v"]["vdd"], row["temperature_c"]
        except (KeyError, TypeError) as exc:
            errors.append(f"noise: corner {i} has incomplete PVT coordinates ({exc})")
            continue
        point = (process, vdd, temp)
        if not isinstance(process, str) or type(vdd) not in (int, float) or type(temp) not in (int, float):
            errors.append(f"noise: corner {i} has invalid PVT coordinates {point!r}")
            continue
        if point in seen:
            errors.append(f"noise: duplicate {point!r}")
        elif point not in expected:
            errors.append(f"noise: unexpected {point!r}")
        seen.add(point)
    errors.extend(f"noise: missing {point!r}" for point in sorted(expected - seen))
    return errors


def campaign_results(bench: str, payload: dict) -> tuple[dict, list[dict], list[str]]:
    """Summarize backend outcomes and account for invalid noise measurements."""
    rows, fields = corner_rows(bench, payload)
    grade = {key: payload[key] for key in ("status", "corner_count", "passed", "failed", "errored")}
    grade["inconclusive"] = payload.get("inconclusive")
    if bench != "noise":
        return grade, rows, fields

    diagnostic = floor_diagnostic_meta(payload)
    grade["floor_diagnostic"] = diagnostic
    for row, check in zip(rows, diagnostic["corners"], strict=True):
        if not check["agrees"]:
            row["status"] = "error"
            print(f"[noise] {check['corner_id']}: cannot verify en_floor "
                  f"(deck minimum={check['deck_min']}, spot minimum={check['python_min']})",
                  file=sys.stderr)
    counts = Counter(row["status"] for row in rows)
    grade.update(passed=counts["pass"], failed=counts["fail"], errored=counts["error"])
    if grade["inconclusive"] is not None:
        grade["inconclusive"] = counts["inconclusive"]
    if grade["errored"]:
        grade["status"] = "error"
    elif grade["failed"] and grade["status"] in ("pass", "pass_partial"):
        grade["status"] = "fail"
    return grade, rows, fields


def public_environment(environment: dict) -> dict:
    """Drop executable and install locations; keep tool and model identities.

    A path outside the repository is recorded as external, never by location
    (manifests/design-evidence-tiers.md, "Provenance hygiene"). The version
    banner, build and model hashes and the PDK stamp still pin the worker.
    """
    environment = deepcopy(environment)
    environment.pop("client_ngspice_binary", None)
    environment.pop("ngspice_binary", None)
    worker = (environment.get("remote") or {}).get("worker_environment") or {}
    if "selected_path" in (worker.get("simulator") or {}):
        worker["simulator"]["selected_path"] = None
        worker["simulator"]["selected_path_scope"] = "external"
    if "root" in (worker.get("pdk") or {}):
        worker["pdk"]["root"] = None
        worker["pdk"]["root_scope"] = "external"
    return environment


def stored_log_uris(manifest_path: Path | None) -> dict[str, str]:
    """Map each stored log's file name to its durable artifact URI."""
    try:
        entries = json.loads(Path(manifest_path).read_text())["entries"]
    except (OSError, TypeError, ValueError, KeyError):
        return {}
    return {Path(e["name"]).name: e["uri"] for e in entries if e.get("name") and e.get("uri")}


def published_envelope(payload: dict, deck_refs: dict | None = None, log_refs: dict | None = None) -> dict:
    """Publish the response with references that resolve in a clean checkout.

    `deck_refs` / `log_refs` map a corner id to its repo-relative snapshot deck
    and its stored-log artifact URI. A corner artifact with no such reference
    is recorded as absent rather than as a temporary path.
    """
    deck_refs, log_refs = deck_refs or {}, log_refs or {}
    out = dict(payload)
    if payload.get("environment"):
        out["environment"] = public_environment(payload["environment"])
    if "corners" in payload:
        corners = []
        for corner in payload["corners"]:
            corner = dict(corner)
            if corner.get("artifacts"):
                cid = corner.get("corner_id")
                refs = {"log": log_refs.get(cid), "deck": deck_refs.get(cid)}
                corner["artifacts"] = {key: refs.get(key) for key in corner["artifacts"]}
            corners.append(corner)
        out["corners"] = corners
    return out


def check_env() -> int:
    ok = 0
    for tool in ("klt", "ngspice"):
        p = shutil.which(tool)
        print(f"{tool:8}: {'OK   ' + p if p else 'MISSING'}")
        ok |= 0 if p else 1
    print(f"backend : $KLT_SIM_BACKEND={os.environ.get('KLT_SIM_BACKEND', '(unset -> local)')}")
    print("klt     :", klt_version())
    return ok


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check-env", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--benches", default=",".join(BENCHES))
    p.add_argument("--corners", default=",".join(DEFAULT_CORNERS))
    p.add_argument("--temps", default=",".join(f"{t:g}" for t in DEFAULT_TEMPS_C))
    p.add_argument("--backend", default=None)
    p.add_argument("--label", default="")
    p.add_argument("--runner-version-check", choices=("enforce", "warn"), default=None,
                   help="forwarded as batch.runner_version_check (batch backend only)")
    p.add_argument("--allow-errors", action="store_true",
                   help="record a bench even if some corners errored (default: write nothing)")
    p.add_argument("--export-envelopes", default=None, metavar="DIR",
                   help="publish klt envelopes in this repo-relative directory instead of records/")
    args = p.parse_args(argv)

    if args.check_env:
        return check_env()

    if args.export_envelopes:
        args.export_envelopes = (REPO_ROOT / args.export_envelopes).resolve()
        if not args.export_envelopes.is_relative_to(REPO_ROOT):
            print(f"ERROR: --export-envelopes must stay inside the checkout: "
                  f"{args.export_envelopes}", file=sys.stderr)
            return 1

    benches = [b.strip() for b in args.benches.split(",") if b.strip()]
    corners = [c.strip() for c in args.corners.split(",") if c.strip()]
    temps = [float(t) for t in args.temps.split(",") if t.strip()]
    for b in benches:
        if b not in BENCHES:
            print(f"ERROR: unknown bench '{b}' (choices: {sorted(BENCHES)})", file=sys.stderr)
            return 1
    for c in corners:
        if c not in VDD_BY_CORNER:
            print(f"ERROR: unknown corner '{c}'", file=sys.stderr)
            return 1
    if not shutil.which(KLT_CMD[0]):
        print(f"ERROR: {KLT_CMD[0]} not found on PATH", file=sys.stderr)
        return 1

    sha = git_sha(REPO_ROOT)
    # Issue #240: raw outputs go to the artifact store; fail closed before
    # reserving a record or submitting anything if they cannot be stored.
    if not args.dry_run:
        try:
            artifact_store.preflight()
        except artifact_store.ArtifactError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    # Include the export directory when reserving the append-only namespace.
    extra_dirs = [SNAPSHOT_DIR]
    if args.export_envelopes and not args.dry_run:
        extra_dirs.append(args.export_envelopes)
    try:
        record_id = allocate_record_id(RECORDS_DIR, sha, extra_dirs=extra_dirs)
    except OSError as exc:
        print(f"ERROR: cannot reserve campaign record: {exc}", file=sys.stderr)
        return 1

    # Capture the DUT once (issue #151) and render every bench against that
    # copy before any request is prepared. The snapshot directory holds the DUT,
    # the rendered bodies and the replayable requests, so they survive whatever
    # the backend returns. A dry run uses a persistent scratch dir instead and
    # never touches the records tree.
    snap_dir = SNAPSHOT_DIR / f"{record_id}-psrr-noise"
    if args.dry_run:
        snap_dir = Path(tempfile.mkdtemp(prefix="opamp-psrr-noise-dryrun-")) / "snapshot"
    with ExitStack() as rollback:
        if not args.dry_run:
            rollback.callback(shutil.rmtree, snap_dir, ignore_errors=True)
        try:
            rc, recorded = _run(args, benches, corners, temps, sha, record_id, snap_dir, rollback)
        except OSError as exc:
            print(f"ERROR: campaign {record_id} could not be written: {exc}", file=sys.stderr)
            return 1
        if recorded:
            rollback.pop_all()
        return rc


def _run(args, benches, corners, temps, sha, record_id, snap_dir, rollback) -> tuple[int, bool]:
    """(exit code, record written)."""
    dut_root = snap_dir.parent if args.dry_run else REPO_ROOT
    dut, bodies = capture_benches(snap_dir, benches, repo_root=dut_root)
    print(f"DUT snapshot: {dut['snapshot_path']} ({dut['sha256']})", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="opamp-psrr-noise-") as tmp, ExitStack() as staging:
        tmpdir = Path(tmp)
        results: dict[str, dict] = {}
        failures: list[str] = []
        prepared: dict[str, tuple[dict, Path, Path]] = {}
        # Resolved before request construction so every emitted request -- dry-run
        # snapshots included -- is gated on the backend it will actually run on
        # (issue #315): a batch backend must carry the capacity wait, a local one
        # must carry no `batch` block at all.
        backend_label = args.backend or os.environ.get("KLT_SIM_BACKEND") or "local"
        for bench in benches:
            req = build_request(bench, corners, temps, str(bodies[bench]), keep_artifacts=True,
                                runner_version_check=args.runner_version_check,
                                backend=backend_label)
            req_path = tmpdir / f"{bench}.request.json"
            req_path.write_text(json.dumps(req, indent=2) + "\n")
            # Replayable request beside its body and the DUT copy.
            snap_req = dict(req)
            snap_req["netlist"] = bodies[bench].name
            write_new(snap_dir / f"{BENCHES[bench]['tag']}.request.json", json.dumps(snap_req, indent=2) + "\n")
            if args.dry_run:
                print(f"{snap_dir / (BENCHES[bench]['tag'] + '.request.json')} "
                      f"({len(req['measurements'])} measurements)")
                continue
            prepared[bench] = (req, req_path, tmpdir / f"out-{bench}")
        if args.dry_run:
            print(f"dry-run snapshot dir (kept, outside the records tree): {snap_dir}")
            return 0, False

        # Test writability before dispatch. Stage on each destination filesystem
        # so a complete file can be linked into place without overwriting one.
        envelope_dir = args.export_envelopes or RECORDS_DIR
        stage_dirs = {}
        for directory in {RECORDS_DIR, envelope_dir}:
            directory.mkdir(parents=True, exist_ok=True)
            stage_dirs[directory] = Path(staging.enter_context(
                tempfile.TemporaryDirectory(prefix=f".{record_id}-", dir=directory)))
        pending = {}

        def stage_path(destination):
            path = stage_dirs[destination.parent] / destination.name
            pending[destination] = path
            return path

        # One `klt sim` per bench. They are submitted concurrently only because
        # each is a thin client waiting on its own backend job (the batch fleet
        # does the ngspice work); no ngspice runs on this host unless the
        # backend is `local`, in which case they are run one at a time.

        def submit(bench):
            req, req_path, outdir = prepared[bench]
            print(f"[{bench}] klt sim ({backend_label}) ...", file=sys.stderr, flush=True)
            return bench, run_klt(req_path, outdir, args.backend)

        workers = 1 if backend_label.startswith("local") else len(prepared)
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            outcomes = list(pool.map(submit, prepared))
        for bench, (rc, payload, err) in outcomes:
            if payload is None or "corners" not in payload:
                msg = (payload or {}).get("error", {}).get("message") if payload else err.strip()[-500:]
                failures.append(f"{bench}: klt sim produced no report (exit {rc}): {msg}")
                print(f"[{bench}] FAILED: {msg}", file=sys.stderr)
                continue
            if bench == "noise":
                coverage_errors = noise_coverage_errors(corners, temps, payload["corners"])
                if coverage_errors:
                    failures.extend(coverage_errors)
                    continue
            grade, rows, fields = campaign_results(bench, payload)
            print(f"[{bench}] status={grade['status']} corners={grade['corner_count']} "
                  f"pass={grade['passed']} fail={grade['failed']} err={grade['errored']}", file=sys.stderr)
            if bench == "noise":
                comparison = grade["floor_diagnostic"]["comparison"]
                print(f"[noise] sampled minimum vs {comparison['reference_v_rthz'] * 1e9:g} nV/√Hz "
                      f"(diagnostic): within={comparison['within']} above={comparison['above']} "
                      f"unverified={comparison['unverified']}", file=sys.stderr)
            if grade["errored"] and not args.allow_errors:
                message = f"{bench}: {grade['errored']} errored corner(s)"
                diag = next((d for c in payload["corners"] for d in c.get("diagnostics", [])), None)
                if diag:
                    message += f", e.g. {diag.get('code')}: {str(diag.get('message'))[:400]}"
                failures.append(message)
                continue
            results[bench] = {"request": prepared[bench][0], "payload": payload, "grade": grade,
                              "rows": rows, "fields": fields}
        if failures or not results:
            # Do NOT fall back to a local grid and do not write a partial record.
            print("\nNo record written. Failures:", file=sys.stderr)
            for f in failures:
                print(f"  - {f}", file=sys.stderr)
            return 1, False

        log_dir = artifact_store.stage_dir(ARTIFACT_BENCH, record_id)
        # Stage the per-corner logs and store them BEFORE any record is written: a failed
        # put leaves nothing under manifests/ or records/ and the stage is kept (issue #240).
        n_logs = {}
        for bench, res in results.items():
            tag = BENCHES[bench]["tag"]
            n_logs[bench] = 0
            for c in res["payload"]["corners"]:
                src = (c.get("artifacts") or {}).get("log")
                if src and Path(src).is_file():
                    shutil.copy(src, log_dir / f"{tag}-{c['corner_id'].replace('/', '_')}.log")
                    n_logs[bench] += 1
        manifest_path = None
        if any(n_logs.values()):
            try:
                manifest_path, summary = artifact_store.store(
                    ARTIFACT_BENCH, record_id, log_dir, artifact_store.klt_command())
                for path in (manifest_path, summary):
                    rollback.callback(path.unlink, missing_ok=True)
            except artifact_store.ArtifactError as exc:
                print(f"ERROR: raw outputs not stored; no record written: {exc}", file=sys.stderr)
                return 1, False
        log_uris = stored_log_uris(manifest_path)
        written, meta_benches, any_bad = [], {}, False
        for bench, res in results.items():
            payload, tag = res["payload"], BENCHES[bench]["tag"]
            csv_path = RECORDS_DIR / f"{record_id}-{tag}.csv"
            write_csv(stage_path(csv_path), res["rows"], res["fields"])
            written.append(csv_path)
            req_rec = dict(res["request"])
            req_rec["netlist"] = os.path.relpath(bodies[bench], RECORDS_DIR)
            req_path = RECORDS_DIR / f"{record_id}-{tag}.request.json"
            write_new(stage_path(req_path), json.dumps(req_rec, indent=2) + "\n")
            env_path = envelope_dir / f"{record_id}-{tag}.klt.json"
            n_art = n_logs[bench]
            deck_refs, log_refs = {}, {}
            for c in payload["corners"]:
                cid, stem = c["corner_id"], c["corner_id"].replace("/", "_")
                src = (c.get("artifacts") or {}).get("deck")
                if src and Path(src).is_file():
                    snap_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy(src, snap_dir / f"{tag}-{stem}.spice")
                    deck_refs[cid] = (snap_dir / f"{tag}-{stem}.spice").relative_to(REPO_ROOT).as_posix()
                    n_art += 1
                if f"{tag}-{stem}.log" in log_uris:
                    log_refs[cid] = log_uris[f"{tag}-{stem}.log"]
            write_new(stage_path(env_path),
                      json.dumps(published_envelope(payload, deck_refs, log_refs), indent=2) + "\n")
            remote = public_environment(payload.get("environment") or {}).get("remote")
            meta_benches[bench] = {
                **res["grade"],
                "engine_version": (payload.get("environment") or {}).get("engine_version"),
                "backend_remote": remote,
                "artifacts_copied": n_art,
                "rendered_body": bodies[bench].relative_to(REPO_ROOT).as_posix(),
                "request_snapshot": (snap_dir / f"{tag}.request.json").relative_to(REPO_ROOT).as_posix(),
                "csv": f"sim/opamp-characterization/records/{csv_path.name}",
                "envelope": env_path.relative_to(REPO_ROOT).as_posix(),
            }
            any_bad |= res["grade"]["status"] not in ("pass", "pass_partial")

        meta = {
            "record_id": record_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git": {"sha": sha},
            "label": args.label,
            "experiment": {
                "slug": "opamp-characterization/psrr-noise",
                "claim": "Pre-layout (schematic netlist) PSRR+/PSRR- and input-referred noise of "
                         "design/netlist/opamp_core.spice over the 5-corner x 3-temperature grid "
                         "(corner-paired VDD), via klt sim corner requests.",
                "netlist_source": "schematic (pre-layout)",
            },
            "matrix": {"corners": corners, "temps_c": temps, "benches": benches,
                       "vdd_by_corner": {c: VDD_BY_CORNER[c] for c in corners},
                       "grid": {"ppd": PPD, "f0_hz": F0_HZ, "f1_hz": F1_HZ, "curve_step": CURVE_STEP},
                       "psrr_window_hz": [F0_HZ, 1e3], "noise_band_hz": [1e2, 1e6]},
            "backend_arg": args.backend,
            "env_KLT_SIM_BACKEND": os.environ.get("KLT_SIM_BACKEND"),
            "dut": dut,
            "benches": meta_benches,
            "artifacts": {"manifest": manifest_path.relative_to(REPO_ROOT).as_posix() if manifest_path else None},
            "tools": {
                "klt": klt_version(),
                "python": platform.python_version(),
                "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
            },
        }
        write_new(stage_path(RECORDS_DIR / f"{record_id}-psrr-noise.json"), json.dumps(meta, indent=2) + "\n")
        # Publish metadata last. Roll back only the links this run created.
        for destination, source in pending.items():
            os.link(source, destination)
            rollback.callback(destination.unlink, missing_ok=True)
        print(f"Wrote record {record_id}-psrr-noise:")
        for w in written:
            print(f"  {w.relative_to(REPO_ROOT)}")
        return (1 if any_bad else 0), True


if __name__ == "__main__":
    sys.exit(main())
