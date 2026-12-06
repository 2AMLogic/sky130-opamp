#!/usr/bin/env python3
"""swing_fixcm diagnostic of pvt_sweep.py (issue #181): fixed-input-common-mode
output-swing diagnostic. Opt-in klt analysis (like icmr/cmrr/tran_step). The
body ../testbench/opamp_swing_fixcm.spice.tmpl holds the input common mode at
FIXCM_VCM_FRAC*VDD and servos the output across 0..VDD; the sweep comes back as
the klt waveform artifact and `fixcm_extract` applies the rules below. It
answers one question the unity-buffer dc_swing bench cannot: is that bench's
edge set by the output stage, or by the input common mode moving with the
output? `swing_fixcm_comparison` puts the two (and icmr) side by side.
dc_swing itself, its rule and its CSV are unchanged.

Private sibling of pvt_sweep.py (the design/bin/_common.py and
variants/_gmid.py pattern): the runner puts this directory on sys.path, imports
this module and re-exports its public names, so `pvt.fixcm_extract` and friends
keep resolving for tests and for spec_from_file_location loaders.

Nothing here imports pvt_sweep.py -- the import graph stays acyclic. The
runner owns what touches a waveform artifact or the bench: `load_wave`, the row
folds `swing_fixcm_row` / `buffer_edge_headroom` (they load the columns and
hand them to `fixcm_extract` / `fixcm_proxy_columns`), the `klt sim` request
(`build_klt_request` reads `fixcm_body_subs()` and `swing_fixcm_measurements()`)
and the sweep grid / load / solver constants, whose live values it passes to
`fixcm_settings`.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_LIB = Path(__file__).resolve().parents[2] / "lib"
if str(_LIB) not in sys.path:
    sys.path.insert(0, str(_LIB))
from point_identity import point_key  # noqa: E402
from spice_harness import HarnessError  # noqa: E402

FIXCM_VCM_FRAC = 0.5  # Vcm = VDD/2: inside the 40 dB ICMR at all 15 points (record 20261009-103006-566b9a5)
FIXCM_G = 100.0  # servo node e = G * vid (resolves uV-scale vid above ngspice's default vntol, DR-006)
FIXCM_KS = 1.0  # servo: vid = KS * (v(set) - v(out)) before the clamp
FIXCM_VID_CLAMP_V = 0.25  # smooth tanh clamp of the servo's vid (input pair fully steered beyond it)
FIXCM_VID_VALID_V = 0.05  # point validity: |vid| <= this keeps the input pair in its small-signal regime
FIXCM_CM_TOL_V = 1e-6  # unit validity: |(v(inp)+v(inn))/2 - Vcm| at every point
FIXCM_VID_CONSISTENCY_V = 1e-9  # v(inp)-v(inn) must equal v(e)/G (the body is what the extractor assumes)
# Local open-loop gain floors. 12.04 dB = A of 4: a follower's slope A/(1+A) is
# then 0.8, the dc_swing rule's threshold, so it is the PRIMARY (buffer-
# equivalent) floor; 40 dB and 60 dB (the ratified gain target, not edited)
# form the sensitivity band.
FIXCM_GAIN_FLOORS_DB = {"12db": 20.0 * math.log10(4.0), "40db": 40.0, "60db": 60.0}
FIXCM_PRIMARY = "12db"
# Attribution tolerance: buffer and fixed-CM edges within this are "the same
# edge". 4 sweep steps of VDD/360 at 1.8 V (the dc_swing fleet-vs-local lower
# edge moved by up to 3 steps, README "Baseline fleet record").
FIXCM_ATTRIB_TOL_V = 0.02
FIXCM_REQUIRED = ("v(sw)", "v(out)", "v(e)", "v(inp)", "v(inn)", "v(vdd)")
# Headroom proxies (saved node voltages / source currents; NOT device
# operating-point parameters -- klt 0.5.0 on the fleet takes .meas cards only).
FIXCM_PROXY_NODES = ("v(xdut.d1)", "v(xdut.d2)", "v(xdut.tail)", "i(vdd)")
assert FIXCM_VID_VALID_V < 0.5 * FIXCM_VID_CLAMP_V  # a valid point is never a clamped one


def fixcm_body_subs() -> dict:
    return {"VCM_FRAC": f"{FIXCM_VCM_FRAC:g}", "G": f"{FIXCM_G:g}", "KS": f"{FIXCM_KS:g}",
            "EMAX": f"{FIXCM_G * FIXCM_VID_CLAMP_V:g}", "VID_CLAMP": f"{FIXCM_VID_CLAMP_V:g}"}


def swing_fixcm_measurements() -> list[dict]:
    """Sanity `.meas` cards only; the sweep itself is the waveform artifact."""
    return [{"name": "vout_mid_v", "unit": "V", "spice": ".meas dc vout_mid_v find v(out) at=0.5"},
            {"name": "vcm_v", "unit": "V", "spice": ".meas dc vcm_v find v(cm) at=0.5"}]


def _interp(xs: list[float], i: int, j: int, t: float) -> float:
    return xs[i] + t * (xs[j] - xs[i])


def fixcm_proxy_columns(vdd: float, wave: dict[str, list[float]]) -> dict[str, list[float] | None]:
    """Headroom PROXIES from saved node voltages / the supply current (None when
    the DUT has no such node, e.g. a --netlist candidate with other names):
    m6_vsg = VDD - v(d2) (output PMOS gate drive), m2_vds = v(d2) - v(tail)
    (input-pair headroom on the d2 side), tail = v(tail) (tail-source VDS),
    m3_vsg = VDD - v(d1) (mirror diode, tracks the tail current), iq = -i(vdd)."""
    d1, d2, tail, ivdd = (wave.get(k) for k in FIXCM_PROXY_NODES)
    return {
        "m6_vsg": None if d2 is None else [vdd - v for v in d2],
        "m2_vds": None if d2 is None or tail is None else [a - b for a, b in zip(d2, tail)],
        "tail": tail,
        "m3_vsg": None if d1 is None else [vdd - v for v in d1],
        "iq": None if ivdd is None else [-v for v in ivdd],
    }


def fixcm_extract(vdd: float, wave: dict[str, list[float]], label: str = "swing_fixcm") -> dict:
    """Edges, required vid, local gain and headroom proxies of one fixed-CM sweep.

    Rules (README "Fixed-input-common-mode swing diagnostic"):
    - unit validity: supply equals `vdd`, the set-point sweep covers 0..VDD
      monotonically, the input common mode is within FIXCM_CM_TOL_V of
      FIXCM_VCM_FRAC*VDD at every point, and v(inp)-v(inn) == v(e)/G;
    - local gain A_i = d out / d vid (central difference; one-sided at the ends);
    - a point is VALID when |vid| <= FIXCM_VID_VALID_V and out and vid both
      increase across it (A_i > 0, finite);
    - from the point whose v(out) is nearest VDD/2 (must be valid with A >=
      the primary floor -- else the operating interval is invalid), walk
      outward over valid points with A >= floor; the edge is interpolated in
      dB between the last passing and the first failing point (stop
      "gain_floor"), or is the last swept point (stop "sweep_end": the gain
      held to the end of the sweep);
    - a primary edge whose walk stops at an INVALID point fails the unit.
    Raises HarnessError for every failure; never returns a guessed edge."""
    n = len(wave["v(out)"])
    if n < 5:
        raise HarnessError(f"{label}: too few sweep points ({n})")
    sw, out, e = wave["v(sw)"], wave["v(out)"], wave["v(e)"]
    if any(abs(v - vdd) > 1e-6 * max(1.0, vdd) for v in wave["v(vdd)"]):
        raise HarnessError(f"{label}: waveform supply is not {vdd:g} V")
    if any(b <= a for a, b in zip(sw, sw[1:])) or sw[0] > 1e-9 or sw[-1] < 1.0 - 1e-6:
        raise HarnessError(f"{label}: set-point sweep does not cover 0..VDD monotonically")
    vcm = FIXCM_VCM_FRAC * vdd
    cm_err = max(abs(0.5 * (p + q) - vcm) for p, q in zip(wave["v(inp)"], wave["v(inn)"]))
    if cm_err > FIXCM_CM_TOL_V:
        raise HarnessError(f"{label}: input common mode not held (max error {cm_err:.3g} V)")
    vid = [x / FIXCM_G for x in e]
    mism = max(abs((p - q) - v) for p, q, v in zip(wave["v(inp)"], wave["v(inn)"], vid))
    if mism > FIXCM_VID_CONSISTENCY_V:
        raise HarnessError(f"{label}: v(inp)-v(inn) differs from v(e)/G by {mism:.3g} V")

    gain, valid, why = [], [], []
    for i in range(n):
        a, b = max(i - 1, 0), min(i + 1, n - 1)
        d_out, d_vid = out[b] - out[a], vid[b] - vid[a]
        g = d_out / d_vid if d_vid > 0 else float("nan")
        gain.append(g)
        if not (d_out > 0 and d_vid > 0 and math.isfinite(g)):
            valid.append(False)
            why.append("non-monotonic")
        elif abs(vid[i]) > FIXCM_VID_VALID_V:
            valid.append(False)
            why.append(f"|vid| {abs(vid[i]):.3g} V > {FIXCM_VID_VALID_V:g} V")
        else:
            valid.append(True)
            why.append("")
    gdb = [20.0 * math.log10(g) if valid[i] else float("nan") for i, g in enumerate(gain)]
    m = min(range(n), key=lambda i: abs(out[i] - 0.5 * vdd))
    floor_p = FIXCM_GAIN_FLOORS_DB[FIXCM_PRIMARY]
    if not valid[m] or gdb[m] < floor_p:
        raise HarnessError(f"{label}: invalid operating interval -- mid-supply point (v(out)={out[m]:.4g} V) "
                           + (f"is invalid ({why[m]})" if not valid[m] else
                              f"has gain {gdb[m]:.1f} dB < {floor_p:.2f} dB"))

    def walk(floor: float, step: int):
        """(edge_v, stop, (i_pass, i_fail, t)) walking from m in direction step."""
        i = m
        while True:
            j = i + step
            if j < 0 or j >= n:
                return out[i], "sweep_end", (i, i, 0.0)
            if not valid[j]:
                return out[i], "invalid", (i, j, 0.0)
            if gdb[j] < floor:
                t = (gdb[i] - floor) / (gdb[i] - gdb[j])
                return _interp(out, i, j, t), "gain_floor", (i, j, t)
            i = j

    row: dict = {"vcm_v": vcm, "gain_mid_db": gdb[m], "vid_mid_v": vid[m]}
    for label_f, floor in FIXCM_GAIN_FLOORS_DB.items():
        sfx = "" if label_f == FIXCM_PRIMARY else f"_{label_f}"
        if gdb[m] < floor:  # mid gain below this (secondary) floor: no interval exists
            row[f"out_low_v{sfx}"] = row[f"out_high_v{sfx}"] = row[f"out_width_v{sfx}"] = float("nan")
            continue
        lo, lo_stop, lo_at = walk(floor, -1)
        hi, hi_stop, hi_at = walk(floor, +1)
        if label_f == FIXCM_PRIMARY:
            for side, stop, at in (("low", lo_stop, lo_at), ("high", hi_stop, hi_at)):
                if stop == "invalid":
                    raise HarnessError(f"{label}: {side} edge not measurable -- the walk reached an invalid point "
                                       f"at v(out)={out[at[1]]:.4g} V ({why[at[1]]}) with gain still >= "
                                       f"{floor:.2f} dB")
            row["low_stop"], row["high_stop"] = lo_stop, hi_stop
            row["vid_low_v"] = _interp(vid, *lo_at)
            row["vid_high_v"] = _interp(vid, *hi_at)
            for name, col in fixcm_proxy_columns(vdd, wave).items():
                unit = "a" if name == "iq" else "v"
                for where, at in (("mid", (m, m, 0.0)), ("low", lo_at), ("high", hi_at)):
                    row[f"{name}_{where}_{unit}"] = _interp(col, *at) if col is not None else float("nan")
        row[f"out_low_v{sfx}"], row[f"out_high_v{sfx}"] = lo, hi
        row[f"out_width_v{sfx}"] = hi - lo
    row["n_points"] = n
    row["n_invalid_points"] = valid.count(False)
    return row


def fixcm_settings(*, swing_points: int, swing_end: float, cl_f: str, solver_settings: dict) -> dict:
    """Every constant the fixed-CM diagnostic's result depends on (recorded).
    The sweep grid, load and solver entries are the runner's bench values
    (pvt_sweep.py's SWING_POINTS / SWING_END / CL_F / SOLVER_SETTINGS, passed
    in live so the record describes the sweep that was actually requested)."""
    return {"vcm_frac_of_vdd": FIXCM_VCM_FRAC, "servo_scale_g": FIXCM_G, "servo_gain_ks": FIXCM_KS,
            "vid_clamp_v": FIXCM_VID_CLAMP_V, "vid_valid_v": FIXCM_VID_VALID_V, "cm_tol_v": FIXCM_CM_TOL_V,
            "gain_floors_db": FIXCM_GAIN_FLOORS_DB, "primary_floor": FIXCM_PRIMARY,
            "attribution_tol_v": FIXCM_ATTRIB_TOL_V,
            "sweep": f"Vsw 0 {swing_end:.8g} {1.0 / swing_points:.12g} (v(set) = VDD*v(sw))",
            "load": {"cl_f": cl_f, "dc_load": "none (Cload only)"}, "solver_settings": solver_settings}


def _attribute(side: str, buffer_edge: float, fixcm_edge: float, tol: float) -> str:
    """Rule: a buffer edge INSIDE the fixed-CM (output-stage) range by more than
    `tol` cannot be an output-stage limit -> "input_cm" (the follower's moving
    input common mode binds first); within `tol` -> "output_stage"; a fixed-CM
    edge inside the buffer edge is contradictory -> "inconsistent"."""
    inside = (buffer_edge - fixcm_edge) if side == "low" else (fixcm_edge - buffer_edge)
    if inside > tol:
        return "input_cm"
    if inside >= -tol:
        return "output_stage"
    return "inconsistent"


def swing_fixcm_comparison(fixcm_rows: list[dict], swing_rows: list[dict] | None, icmr_rows: list[dict] | None,
                           buffer_headroom: dict | None = None, tol: float = FIXCM_ATTRIB_TOL_V) -> dict:
    """Per-point comparison of the fixed-CM diagnostic with the unchanged
    unity-buffer metric and the ICMR (40 dB) window at matching (process,
    temperature, supply). Report only: no spec target or dc_swing figure is
    edited or re-graded. A point lacking a buffer row is not attributed; a
    point whose fixed Vcm is outside its ICMR window (or has no ICMR row) is
    attributed with `vcm_inside_icmr` False/None and `conclusive` False."""
    sw = {point_key(r): r for r in swing_rows or []}
    ic = {point_key(r): r for r in icmr_rows or []}
    bh = buffer_headroom or {}
    table, unmatched = [], []
    for f in fixcm_rows:
        k = point_key(f)
        b = sw.get(k)
        name = f"{k[0]}/{k[1]:g}C/{k[2]:g}V"
        if b is None:
            unmatched.append(f"{name}: no unity-buffer (dc_swing) row in this campaign")
            continue
        i = ic.get(k)
        vcm = float(f["vcm_v"])
        inside = None if i is None else float(i["icmr_low_v"]) <= vcm <= float(i["icmr_high_v"])
        row = {"corner": k[0], "temp_c": float(f["temp_c"]), "vdd_v": k[2], "vcm_v": vcm, "vcm_inside_icmr": inside,
               "icmr_low_v": None if i is None else float(i["icmr_low_v"]),
               "icmr_high_v": None if i is None else float(i["icmr_high_v"]),
               "buffer_vpp_v": float(b["vpp_v"]),
               "fixcm_vpp_v": float(f["out_width_v"])}
        for side, bcol, fcol in (("low", "vout_min_v", "out_low_v"), ("high", "vout_max_v", "out_high_v")):
            be, fe = float(b[bcol]), float(f[fcol])
            att = _attribute(side, be, fe, tol)
            outside = None if i is None else (be < float(i["icmr_low_v"]) if side == "low"
                                              else be > float(i["icmr_high_v"]))
            row[side] = {
                "buffer_edge_v": be, "fixcm_edge_v": fe, "fixcm_stop": f.get(f"{side}_stop"),
                "attribution": att,
                "buffer_edge_cm_outside_icmr": outside,
                "conclusive": bool(inside) and att != "inconsistent",
                "fixcm_headroom": {"vid_v": f.get(f"vid_{side}_v"),
                                   "m6_vsg_v": f.get(f"m6_vsg_{side}_v"), "m6_vsg_mid_v": f.get("m6_vsg_mid_v"),
                                   "m2_vds_v": f.get(f"m2_vds_{side}_v"), "tail_v": f.get(f"tail_{side}_v"),
                                   "iq_a": f.get(f"iq_{side}_a"), "iq_mid_a": f.get("iq_mid_a")},
                "buffer_headroom": (bh.get(k) or {}).get(side),
            }
        table.append(row)
    counts: dict[str, int] = {}
    for r in table:
        for side in ("low", "high"):
            c = r[side]["attribution"] + ("" if r[side]["conclusive"] else " (inconclusive)")
            counts[f"{side}: {c}"] = counts.get(f"{side}: {c}", 0) + 1
    return {"rule": {"primary_floor": FIXCM_PRIMARY, "primary_floor_db": FIXCM_GAIN_FLOORS_DB[FIXCM_PRIMARY],
                     "tolerance_v": tol,
                     "input_cm": "buffer edge inside the fixed-CM edge by > tolerance",
                     "output_stage": "edges agree within tolerance",
                     "inconsistent": "fixed-CM edge inside the buffer edge by > tolerance",
                     "conclusive": "fixed Vcm inside the same point's 40 dB ICMR window and not inconsistent"},
            "points": len(table), "unmatched": unmatched, "summary": counts,
            "icmr_available": bool(icmr_rows), "table": table}
