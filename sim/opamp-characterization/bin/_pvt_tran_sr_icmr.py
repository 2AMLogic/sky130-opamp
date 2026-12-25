#!/usr/bin/env python3
"""ICMR-aware unity-buffer slew diagnostic of pvt_sweep.py (issue #185).
Opt-in klt analysis `tran_sr_icmr`; the standard `tran_sr` stimulus, definition
and CSV are unchanged. It needs the SAME campaign's `icmr` rows (same DUT
snapshot, same supply points): per point it steps the buffer between two levels
chosen inside that point's measured ICMR window (`select_icmr_step`) and applies
explicit validity rules (`icmr_sr_extract`) so a missing crossing, an unsettled
response or a linear (non-slewing) step can never become a slew claim.
README "ICMR-aware slew diagnostic" documents the rules.

Private sibling of pvt_sweep.py (the design/bin/_common.py and
variants/_gmid.py pattern): the runner puts this directory on sys.path, imports
this module and re-exports its public names, so `pvt.icmr_sr_extract` and
friends keep resolving for tests and for spec_from_file_location loaders.

Nothing here imports pvt_sweep.py -- the import graph stays acyclic. The
runner owns what touches a waveform artifact or the bench: `load_wave`, the row
fold `tran_sr_icmr_row` (it loads the columns and hands them to
`icmr_sr_extract`), the ICMR-coverage check `_icmr_rows_for_slew`, every `klt
sim` submission (`run_tran_sr_icmr`) and the standard `tran_sr` stimulus
fractions / solver settings, whose live values it passes to `select_icmr_step`,
`plan_icmr_steps` and `tran_sr_icmr_settings`.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_LIB = Path(__file__).resolve().parents[2] / "lib"
if str(_LIB) not in sys.path:
    sys.path.insert(0, str(_LIB))
from point_identity import point_key  # noqa: E402

ICMR_SR_GUARD_V = 0.05  # guard band kept between the step and each measured ICMR edge
ICMR_SR_MIN_SPAN_V = 0.20  # smaller steps are not "large-signal" (20-80 % segment would be < 0.12 V)
ICMR_SR_T_DELAY_S, ICMR_SR_T_EDGE_S, ICMR_SR_T_PW_S, ICMR_SR_T_STOP_S = 200e-9, 1e-9, 1e-6, 2.2e-6  # = SR_TIMING / SR_TRAN_ARGS
ICMR_SR_CL_F, ICMR_SR_IBIAS_A = 2e-12, 5e-6  # numeric twins of CL_F / IBIAS_A
ICMR_SR_END_MARGIN_S = 10e-9  # the rise region ends this long before the falling edge starts
ICMR_SR_REACH_TOL = 0.10  # settled output change must equal the commanded step within this fraction
ICMR_SR_SETTLE_TOL = 0.01  # output moves < 1 % of the step over the last 10 % of the observation region
ICMR_SR_RATE_WINDOW_S = 6e-9  # finite-difference window of dv/dt
ICMR_SR_PLATEAU_FRAC = 0.9  # a sample is "at the slew rate" when |dv/dt| >= this fraction of the peak
ICMR_SR_SLEW_MIN_FRAC = 0.40  # >= this fraction of the 20-80 % transit at the plateau rate: slew_limited
ICMR_SR_LINEAR_MAX_FRAC = 0.15  # < this fraction: linear settling (a single pole gives ~0.08); between: inconclusive
ICMR_SR_TAIL_VDS_LOSS_V = 0.10  # proxy: tail-source VDS below this = tail current at risk
ICMR_SR_PAIR_VDS_LOSS_V = 0.10  # proxy: input-pair VDS below this = pair leaving saturation
ICMR_SR_GAIN_RATIO = 1.10  # ICMR-step fall SR >= this x the standard fall SR (same point): input range contributes
ICMR_SR_SAME_BAND = 0.90  # ratio in [this, GAIN_RATIO): no input-range effect; below: inconclusive
ICMR_SR_REQUIRED = ("time", "v(out)", "v(inp)", "i(vdd)")
ICMR_SR_PROXY_NODES = ("v(xdut.d1)", "v(xdut.d2)", "v(xdut.tail)")
ICMR_SR_CLASSES = ("slew_limited", "linear", "inconclusive", "invalid")


def select_icmr_step(vdd: float, icmr_low: float, icmr_high: float, guard: float = ICMR_SR_GUARD_V,
                     min_span: float = ICMR_SR_MIN_SPAN_V, *, std_fracs: tuple[float, float]) -> dict:
    """Step levels inside one point's measured ICMR window: the standard stimulus
    (std_fracs[0]..std_fracs[1] x VDD -- the runner's SR_FRAC_LOW/HIGH)
    intersected with [icmr_low + guard, icmr_high - guard]. `usable` is False --
    with a reason, never a clamped guess -- when the window is missing/inverted
    or the intersection is narrower than `min_span`. `same_as_standard` marks a
    window that already contains the standard stimulus (the diagnostic then
    repeats the standard step)."""
    std_lo, std_hi = std_fracs[0] * vdd, std_fracs[1] * vdd
    out = {"std_low_v": std_lo, "std_high_v": std_hi, "icmr_low_v": icmr_low, "icmr_high_v": icmr_high,
           "guard_v": guard, "usable": False, "reason": "", "v_low_v": float("nan"), "v_high_v": float("nan"),
           "same_as_standard": False}
    if not all(math.isfinite(x) for x in (vdd, icmr_low, icmr_high)) or icmr_high <= icmr_low:
        out["reason"] = "ICMR window missing or empty"
        return out
    out["std_below_icmr_v"] = max(0.0, icmr_low - std_lo)
    out["std_above_icmr_v"] = max(0.0, std_hi - icmr_high)
    out["std_inside_icmr"] = out["std_below_icmr_v"] == 0.0 and out["std_above_icmr_v"] == 0.0
    lo, hi = max(std_lo, icmr_low + guard), min(std_hi, icmr_high - guard)
    if hi - lo < min_span:
        out["reason"] = (f"no useful large-signal step: usable window {max(hi - lo, 0.0):.3f} V "
                         f"< {min_span:g} V after the {guard:g} V guard bands")
        return out
    out.update({"usable": True, "v_low_v": lo, "v_high_v": hi,
                "same_as_standard": abs(lo - std_lo) < 1e-12 and abs(hi - std_hi) < 1e-12})
    return out


def _at(t: list[float], v: list[float], x: float) -> float:
    if x <= t[0]:
        return v[0]
    for i in range(1, len(t)):
        if t[i] >= x:
            return v[i - 1] + (v[i] - v[i - 1]) * (x - t[i - 1]) / (t[i] - t[i - 1]) if t[i] > t[i - 1] else v[i]
    return v[-1]


def _first_cross(t: list[float], v: list[float], level: float, t0: float, t1: float, rising: bool) -> float | None:
    """First interpolated crossing of `level` in [t0, t1], in the stated direction."""
    for i in range(1, len(t)):
        if t[i] < t0 or t[i - 1] > t1:
            continue
        a, b = v[i - 1] - level, v[i] - level
        if (a < 0.0 <= b) if rising else (a > 0.0 >= b):
            return t[i - 1] + (t[i] - t[i - 1]) * (0.0 - a) / (b - a)
    return None


def _empty_edge(cls: str, reason: str) -> dict:
    nan = float("nan")
    return {"class": cls, "reason": reason, "sr_avg": nan, "sr_peak": nan, "sr_claim": nan, "plateau_frac": nan,
            "t2080_s": nan, "v_start": nan, "v_end": nan, "i_load_peak_a": nan, "tail_min_v": nan,
            "pair_vds_min_v": nan, "m3_vsg_peak_v": nan, "i_supply_excess_peak_a": nan,
            "i_supply_excess_pre_a": nan, "input_headroom_loss": ""}


def icmr_sr_edge(wave: dict[str, list[float]], v_from: float, v_to: float, t0: float, t1: float,
                 vdd: float) -> dict:
    """Validity rules and metrics of ONE edge of the ICMR-aware step (observation
    region [t0, t1]; the input commanded v_from -> v_to). Never raises for a
    response problem: it returns class "invalid" with the reason and no slew
    numbers. Order: step reached -> settled -> both crossings -> segment shape."""
    t, v = wave["time"], wave["v(out)"]
    if len(t) < 10 or any(b < a for a, b in zip(t, t[1:])):
        return _empty_edge("invalid", "time axis too short or non-monotonic")
    if t[0] > t0 or t[-1] < t1 - 1e-12:
        return _empty_edge("invalid", "waveform does not cover the observation region")
    rising = v_to > v_from
    v_start, v_end = _at(t, v, t0), _at(t, v, t1)
    d_cmd, d_out = v_to - v_from, v_end - v_start
    if not all(math.isfinite(x) for x in (v_start, v_end)):
        return _empty_edge("invalid", "non-finite output")
    if abs(d_out - d_cmd) > ICMR_SR_REACH_TOL * abs(d_cmd):
        e = _empty_edge("invalid", f"step not reached (output moved {d_out:.4g} V of {d_cmd:.4g} V commanded)")
        e.update(v_start=v_start, v_end=v_end)
        return e
    drift = _at(t, v, t1) - _at(t, v, t1 - 0.1 * (t1 - t0))
    if abs(drift) > ICMR_SR_SETTLE_TOL * abs(d_out):
        e = _empty_edge("invalid", f"unsettled (still moving {drift:.3g} V over the last 10 % of the region)")
        e.update(v_start=v_start, v_end=v_end)
        return e
    v20, v80 = v_start + 0.2 * d_out, v_start + 0.8 * d_out
    t20 = _first_cross(t, v, v20, t0, t1, rising)
    t80 = _first_cross(t, v, v80, t0, t1, rising)
    if t20 is None or t80 is None:
        e = _empty_edge("invalid", "missing 20 % / 80 % crossing")
        e.update(v_start=v_start, v_end=v_end)
        return e
    if t80 <= t20:
        e = _empty_edge("invalid", "inconsistent crossings (80 % level not after 20 % level)")
        e.update(v_start=v_start, v_end=v_end)
        return e
    # dv/dt on a uniform grid across the 20-80 % transit (central difference over the rate window)
    n, h = 200, 0.5 * ICMR_SR_RATE_WINDOW_S
    ts = [t20 + (t80 - t20) * (k + 0.5) / n for k in range(n)]
    sign = 1.0 if rising else -1.0
    rate = [sign * (_at(t, v, x + h) - _at(t, v, x - h)) / (2 * h) for x in ts]
    peak = max(rate)
    plateau = sum(1 for r in rate if r >= ICMR_SR_PLATEAU_FRAC * peak) / n if peak > 0 else 0.0
    cls = ("slew_limited" if plateau >= ICMR_SR_SLEW_MIN_FRAC else
           "linear" if plateau < ICMR_SR_LINEAR_MAX_FRAC else "inconclusive")
    sr_avg = 0.6 * abs(d_out) / (t80 - t20)
    k_peak = rate.index(peak)
    t_peak = ts[k_peak]
    out = _empty_edge(cls, "" if cls == "slew_limited" else
                      "linear settling (no sustained slew-limited segment)" if cls == "linear" else
                      "inconclusive (plateau fraction between the linear and slew-limited bounds)")
    out.update(sr_avg=sr_avg, sr_peak=peak, sr_claim=sr_avg if cls == "slew_limited" else float("nan"),
               plateau_frac=plateau, t2080_s=t80 - t20, v_start=v_start, v_end=v_end,
               i_load_peak_a=ICMR_SR_CL_F * peak)
    ivdd = wave["i(vdd)"]
    out["i_supply_excess_peak_a"] = -_at(t, ivdd, t_peak) - ICMR_SR_IBIAS_A
    out["i_supply_excess_pre_a"] = -_at(t, ivdd, t0) - ICMR_SR_IBIAS_A
    d1, d2, tail = (wave.get(k) for k in ICMR_SR_PROXY_NODES)
    if tail is not None:
        idx = [i for i, x in enumerate(t) if t20 <= x <= t80] or [min(range(len(t)), key=lambda i: abs(t[i] - t_peak))]
        out["tail_min_v"] = min(tail[i] for i in idx)
        if d1 is not None and d2 is not None:
            out["pair_vds_min_v"] = min(min(d1[i], d2[i]) - tail[i] for i in idx)
            out["m3_vsg_peak_v"] = vdd - _at(t, d1, t_peak)
        loss = out["tail_min_v"] < ICMR_SR_TAIL_VDS_LOSS_V or (
            math.isfinite(out["pair_vds_min_v"]) and out["pair_vds_min_v"] < ICMR_SR_PAIR_VDS_LOSS_V)
        out["input_headroom_loss"] = int(loss)
    return out


def icmr_sr_verdict(step: dict, fall_class: str, fall_claim: float, std_fall: float | None) -> str:
    """Attribution of the falling-edge result at one point. Only a slew_limited
    ICMR-step fall can support a claim; a smaller amplitude alone never does."""
    if not step["usable"]:
        return "no_useful_step"
    if step.get("std_inside_icmr"):
        return "standard_inside_icmr"
    if fall_class != "slew_limited" or not math.isfinite(fall_claim):
        return "inconclusive"
    if std_fall is None or not math.isfinite(std_fall) or std_fall <= 0:
        return "no_standard_reference"
    ratio = fall_claim / std_fall
    if ratio >= ICMR_SR_GAIN_RATIO:
        return "input_range_contributes"
    return "no_input_range_effect" if ratio >= ICMR_SR_SAME_BAND else "inconclusive"


def icmr_sr_extract(vdd: float, step: dict, wave: dict[str, list[float]], std_fall: float | None = None,
                    std_rise: float | None = None) -> dict:
    """Both edges + verdict of one point from its waveform (pure; no simulator)."""
    lo, hi = step["v_low_v"], step["v_high_v"]
    t_r0 = ICMR_SR_T_DELAY_S
    t_f0 = ICMR_SR_T_DELAY_S + ICMR_SR_T_EDGE_S + ICMR_SR_T_PW_S
    rise = icmr_sr_edge(wave, lo, hi, t_r0, t_f0 - ICMR_SR_END_MARGIN_S, vdd)
    fall = icmr_sr_edge(wave, hi, lo, t_f0 + ICMR_SR_T_EDGE_S, ICMR_SR_T_STOP_S, vdd)
    return icmr_sr_row_fields(step, rise, fall, std_rise, std_fall)


def _us(x: float) -> float:
    return x / 1e6


def icmr_sr_row_fields(step: dict, rise: dict, fall: dict, std_rise: float | None,
                       std_fall: float | None) -> dict:
    nan = float("nan")
    row = {
        "icmr_low_v": step["icmr_low_v"], "icmr_high_v": step["icmr_high_v"], "guard_v": step["guard_v"],
        "std_low_v": step["std_low_v"], "std_high_v": step["std_high_v"],
        "std_below_icmr_v": step.get("std_below_icmr_v", nan), "std_above_icmr_v": step.get("std_above_icmr_v", nan),
        "step_low_v": step["v_low_v"], "step_high_v": step["v_high_v"],
        "step_usable": int(step["usable"]), "same_as_standard": int(step["same_as_standard"]),
        "std_sr_rise_v_per_us": nan if std_rise is None else std_rise,
        "std_sr_fall_v_per_us": nan if std_fall is None else std_fall,
    }
    for name, e in (("rise", rise), ("fall", fall)):
        row.update({
            f"{name}_class": e["class"], f"{name}_reason": e["reason"],
            f"{name}_sr_avg_v_per_us": _us(e["sr_avg"]), f"{name}_sr_peak_v_per_us": _us(e["sr_peak"]),
            f"{name}_sr_claim_v_per_us": _us(e["sr_claim"]), f"{name}_plateau_frac": e["plateau_frac"],
            f"{name}_t2080_ns": e["t2080_s"] * 1e9, f"{name}_v_start_v": e["v_start"], f"{name}_v_end_v": e["v_end"],
            f"{name}_i_load_peak_ua": e["i_load_peak_a"] * 1e6,
            f"{name}_i_supply_excess_peak_ua": e["i_supply_excess_peak_a"] * 1e6,
            f"{name}_i_supply_excess_pre_ua": e["i_supply_excess_pre_a"] * 1e6,
            f"{name}_tail_min_v": e["tail_min_v"], f"{name}_pair_vds_min_v": e["pair_vds_min_v"],
            f"{name}_m3_vsg_peak_v": e["m3_vsg_peak_v"], f"{name}_input_headroom_loss": e["input_headroom_loss"],
        })
    ratio = row["fall_sr_claim_v_per_us"] / std_fall if std_fall and math.isfinite(row["fall_sr_claim_v_per_us"]) else nan
    row["fall_sr_ratio_to_std"] = ratio
    row["verdict"] = icmr_sr_verdict(step, fall["class"], row["fall_sr_claim_v_per_us"], std_fall)
    return row


def icmr_sr_unusable_row(step: dict, std_rise: float | None, std_fall: float | None) -> dict:
    """Row of a point whose ICMR window admits no useful step (nothing simulated)."""
    e = _empty_edge("invalid", step["reason"])
    return icmr_sr_row_fields(step, e, dict(e), std_rise, std_fall)


def tran_sr_icmr_settings(*, solver_settings: dict) -> dict:
    """The diagnostic's recorded settings; `solver_settings` is the runner's
    bench value (pvt_sweep.SOLVER_SETTINGS, passed in live)."""
    return {"guard_v": ICMR_SR_GUARD_V, "min_span_v": ICMR_SR_MIN_SPAN_V,
            "stimulus": "standard 0.3..0.7*VDD intersected with [ICMR_low+guard, ICMR_high-guard] of the same point",
            "end_margin_s": ICMR_SR_END_MARGIN_S, "timing": {"delay_s": ICMR_SR_T_DELAY_S, "edge_s": ICMR_SR_T_EDGE_S, "pw_s": ICMR_SR_T_PW_S,
                       "stop_s": ICMR_SR_T_STOP_S}, "reach_tol": ICMR_SR_REACH_TOL,
            "settle_tol": ICMR_SR_SETTLE_TOL, "rate_window_s": ICMR_SR_RATE_WINDOW_S,
            "plateau_frac_of_peak": ICMR_SR_PLATEAU_FRAC, "slew_limited_min_fraction": ICMR_SR_SLEW_MIN_FRAC,
            "linear_max_fraction": ICMR_SR_LINEAR_MAX_FRAC, "tail_vds_loss_v": ICMR_SR_TAIL_VDS_LOSS_V,
            "pair_vds_loss_v": ICMR_SR_PAIR_VDS_LOSS_V, "gain_ratio": ICMR_SR_GAIN_RATIO,
            "same_band_ratio": ICMR_SR_SAME_BAND, "solver_settings": solver_settings}


def plan_icmr_steps(icmr_rows: list[dict], *, std_fracs: tuple[float, float]) -> dict[tuple, dict]:
    """Index steps by point identity and retain the campaign temperature for simulation.
    `std_fracs` is the runner's standard tran_sr stimulus (SR_FRAC_LOW, SR_FRAC_HIGH)."""
    steps = {}
    for row in icmr_rows:
        key = point_key(row)
        step = select_icmr_step(float(row["vdd_v"]), float(row["icmr_low_v"]), float(row["icmr_high_v"]),
                                std_fracs=std_fracs)
        step["temp_c"] = float(row["temp_c"])
        steps[key] = step
    return steps


def tran_sr_icmr_summary(rows: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    return {"points": len(rows), "verdict_counts": counts,
            "fall_class_counts": {c: sum(1 for r in rows if r["fall_class"] == c) for c in ICMR_SR_CLASSES},
            "note": "diagnostic metric only; no target closure or topology adoption is implied"}
