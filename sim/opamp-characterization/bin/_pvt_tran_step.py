#!/usr/bin/env python3
"""tran_step diagnostic of pvt_sweep.py (issue #86): closed-loop small-step
overshoot / 1 % settling bench, an independent time-domain cross-check of the
AC bench's phase margin.

Private sibling of pvt_sweep.py (the design/bin/_common.py and
variants/_gmid.py pattern): the runner puts this directory on sys.path, imports
this module and re-exports its public names, so `pvt.step_metrics` and friends
keep resolving for tests and for spec_from_file_location loaders. The deck only
reports raw levels / band crossings; `step_metrics` below turns them into
overshoot and settling time, failing (never zeroing) any run that did not
produce a well-formed, settled response. `pm_overshoot_table` sets the measured
overshoot against the overshoot the AC phase margin implies (report only: it
edits and gates no spec target).

Nothing here imports pvt_sweep.py -- the import graph stays acyclic. The
runner owns the `klt sim` request (`build_klt_request` reads the STEP_*
constants and `tran_step_measurements`) and the AC-reference join key, which it
passes to `pm_overshoot_table` (`ref_key`).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_LIB = Path(__file__).resolve().parents[2] / "lib"
if str(_LIB) not in sys.path:
    sys.path.insert(0, str(_LIB))
from corners import VDD_BY_CORNER  # noqa: E402  -- the ratified PVT table; sim/lib/corners.py owns it
from spice_harness import HarnessError  # noqa: E402

STEP_HALF_V = 0.020  # input steps VDD/2 -/+ 20 mV (40 mV total: linear regime, no slewing)
STEP_V = 2 * STEP_HALF_V
STEP_BAND_FRAC = 0.01  # settling band: +-1 % of the step
STEP_TOL_V = STEP_BAND_FRAC * STEP_V
STEP_T_DELAY_S = 200e-9
STEP_T_EDGE_S = 1e-9
STEP_T_STOP_S = 4e-6  # observation window end; a response not inside the band by here is non-settling
STEP_T_PRE_S = 190e-9  # pre-edge sample time for v_init / v_ofs
STEP_PM_TOL_PP = 5.0  # AC-PM-implied vs measured overshoot: agreement tolerance, percentage points
STEP_EDGE_MID_S = STEP_T_DELAY_S + 0.5 * STEP_T_EDGE_S  # settling time is counted from the edge midpoint


def tran_step_measurements() -> list[dict]:
    t0, t1 = f"{STEP_T_DELAY_S:g}", f"{STEP_T_STOP_S:g}"
    return [
        {"name": "v_init", "unit": "V", "spice": f".meas tran v_init find v(out) at={STEP_T_PRE_S:g}"},
        {"name": "v_ofs", "unit": "V", "spice": f".meas tran v_ofs find v(ofs) at={STEP_T_PRE_S:g}"},
        {"name": "v_final", "unit": "V", "spice": f".meas tran v_final find v(out) at={t1}"},
        {"name": "v_peak", "unit": "V", "spice": f".meas tran v_peak max v(out) from={t0} to={t1}"},
        {"name": "t_lo_cross", "unit": "s", "spice": ".meas tran t_lo_cross when v(out)=v(lo) cross=last"},
        {"name": "t_hi_cross", "unit": "s", "spice": ".meas tran t_hi_cross when v(out)=v(hi) cross=last"},
    ]


def step_metrics(values: dict, vdd: float, label: str = "tran_step") -> dict:
    """Overshoot (% of the settled step) and 1 % settling time from the raw
    deck quantities. Raises HarnessError -- a FAILED measurement, never a
    zero -- when a quantity is missing/non-finite, the step did not happen, the
    output is not inside the +-1 % band at the end of the window, or the
    crossings are inconsistent. `t_hi_cross` is legitimately absent when the
    response never exceeds the upper band edge (checked against v_peak)."""
    def num(k, required=True):
        x = values.get(k)
        if x is None:
            if required:
                raise HarnessError(f"{label}: missing measurement '{k}'")
            return None
        if not math.isfinite(x):
            raise HarnessError(f"{label}: non-finite measurement '{k}'")
        return float(x)

    v_init, v_ofs, v_final, v_peak = (num(k) for k in ("v_init", "v_ofs", "v_final", "v_peak"))
    center = 0.5 * vdd + STEP_HALF_V + v_ofs  # same centre the deck's band uses
    eps = 1e-9
    if abs((v_final - v_init) - STEP_V) > 0.5 * STEP_V:
        raise HarnessError(f"{label}: step not seen at the output (v_init={v_init:.5g}, v_final={v_final:.5g})")
    if abs(v_final - center) > STEP_TOL_V + eps:
        raise HarnessError(f"{label}: non-settling -- v_final {v_final:.6g} is outside the +-{STEP_BAND_FRAC:.0%} "
                           f"band around {center:.6g} at t={STEP_T_STOP_S:g}s")
    t_lo, t_hi = num("t_lo_cross"), num("t_hi_cross", required=False)
    if t_hi is None and v_peak > center + STEP_TOL_V + eps:
        raise HarnessError(f"{label}: inconsistent -- v_peak above the upper band edge but no upper crossing")
    t_end = max(t_lo, t_hi if t_hi is not None else t_lo)
    if t_end <= STEP_EDGE_MID_S:
        raise HarnessError(f"{label}: inconsistent -- band crossing at {t_end:g}s precedes the step edge")
    if t_end >= STEP_T_STOP_S:
        raise HarnessError(f"{label}: non-settling -- last band crossing {t_end:g}s is at the window end")
    return {
        "overshoot_pct": max(0.0, (v_peak - v_final) / (v_final - v_init) * 100.0),
        "settle_1pct_s": t_end - STEP_EDGE_MID_S,
        "v_ofs_v": v_ofs, "v_final_v": v_final,
    }


def analyze_waveform(t: list[float], v: list[float], vdd: float, label: str = "tran_step") -> dict:
    """Reference implementation of the deck's .meas cards on a sampled v(out)
    waveform (monotonic time axis): derives the same raw quantities and hands
    them to `step_metrics`. Used by the simulator-free test; also handy for
    checking a rawfile dumped from a single-corner debug run."""
    def at(x):
        for i in range(1, len(t)):
            if t[i] >= x:
                return v[i - 1] + (v[i] - v[i - 1]) * (x - t[i - 1]) / (t[i] - t[i - 1])
        return v[-1]

    def last_cross(level):
        for i in range(len(t) - 1, 0, -1):
            a, b = v[i - 1] - level, v[i] - level
            if a * b <= 0.0 and a != b:
                return t[i - 1] + (t[i] - t[i - 1]) * (0.0 - a) / (b - a)
        return None

    v_init = at(STEP_T_PRE_S)
    v_ofs = v_init - (0.5 * vdd - STEP_HALF_V)
    center = 0.5 * vdd + STEP_HALF_V + v_ofs
    raw = {
        "v_init": v_init, "v_ofs": v_ofs, "v_final": at(STEP_T_STOP_S),
        "v_peak": max(x for tt, x in zip(t, v) if STEP_T_DELAY_S <= tt <= STEP_T_STOP_S),
        "t_lo_cross": last_cross(center - STEP_TOL_V), "t_hi_cross": last_cross(center + STEP_TOL_V),
    }
    return step_metrics(raw, vdd, label)


def pm_to_overshoot_pct(pm_deg: float) -> float:
    """Step overshoot (%) of the unity-feedback standard second-order loop
    L(s) = wn^2 / (s (s + 2 zeta wn)) whose phase margin is `pm_deg` (the
    textbook PM -> zeta -> overshoot chain). PM >= 76.3 deg means zeta >= 1:
    no overshoot. An approximation: a real op-amp has a third pole/RHP zero."""
    def pm_of(z):
        return math.degrees(math.atan(2 * z / math.sqrt(math.sqrt(1 + 4 * z ** 4) - 2 * z ** 2)))
    if pm_deg <= 0:
        raise ValueError("phase margin must be positive")
    lo, hi = 1e-6, 1.0
    if pm_deg >= pm_of(hi):
        return 0.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if pm_of(mid) < pm_deg else (lo, mid)
    z = 0.5 * (lo + hi)
    return 100.0 * math.exp(-math.pi * z / math.sqrt(1 - z * z))


def tran_step_row(corner: str, temp: float, info: dict, vdd: float | None = None) -> dict:
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    m = step_metrics(info["values"], vdd, f"tran_step[{corner}/{temp:g}C]")
    return {"corner": corner, "temp_c": temp, "vdd_v": vdd, "step_v": STEP_V,
            "overshoot_pct": m["overshoot_pct"], "settle_1pct_ns": m["settle_1pct_s"] * 1e9,
            "v_ofs_uv": m["v_ofs_v"] * 1e6, "elapsed_s": round(info["runtime_s"] or 0.0, 2)}


def pm_overshoot_table(ac_rows: list[dict], step_rows: list[dict], tol_pp: float = STEP_PM_TOL_PP, *,
                       ref_key) -> list[dict]:
    """AC phase margin vs measured step overshoot, one row per step point.
    Report only: `agrees` is None when there is no AC reference at the point,
    else whether |measured - AC-PM-implied| <= tol_pp. Nothing here edits or
    gates a spec target. `ref_key` is the runner's AC-reference join key
    (pvt_sweep._ref_key: process, temperature, optional supply)."""
    ac: dict[tuple, float] = {}
    dup: set[tuple] = set()
    for r in ac_rows:
        k = ref_key(r)
        if k in ac:
            dup.add(k)
        ac[k] = float(r["phase_margin_deg"])
    out = []
    for r in step_rows:
        k, pm, ref_status = ref_key(r), None, "matched"
        if k in dup:
            ref_status = "duplicate_reference"
        elif k in ac:
            pm = ac[k]
        elif k[2] is None:  # step row carries no supply: only an unambiguous corner/temp reference qualifies
            same = [kk for kk in ac if kk[:2] == k[:2]]
            if len(same) == 1 and same[0] not in dup:
                pm = ac[same[0]]
            else:
                ref_status = "ambiguous_supply" if same else "missing_reference"
        else:
            ref_status = "missing_reference"
        row = {"corner": r["corner"], "temp_c": float(r["temp_c"]), "ac_pm_deg": pm,
               "expected_overshoot_pct": None, "measured_overshoot_pct": float(r["overshoot_pct"]),
               "delta_pp": None, "agrees": None, "settle_1pct_ns": float(r["settle_1pct_ns"]),
               "reference_status": ref_status}
        if k[2] is not None:
            row["vdd_v"] = k[2]
        if pm is not None:
            row["expected_overshoot_pct"] = pm_to_overshoot_pct(pm)
            row["delta_pp"] = row["measured_overshoot_pct"] - row["expected_overshoot_pct"]
            row["agrees"] = abs(row["delta_pp"]) <= tol_pp
        out.append(row)
    return out


def pm_overshoot_summary(table: list[dict], tol_pp: float = STEP_PM_TOL_PP) -> dict:
    cmp_rows = [r for r in table if r["agrees"] is not None]
    return {"tolerance_pp": tol_pp, "points": len(table), "points_with_ac_reference": len(cmp_rows),
            "points_without_ac_reference": [
                f"{r['corner']}/{r['temp_c']:g}C" + (f"/{r['vdd_v']:g}V" if "vdd_v" in r else "")
                + f" ({r.get('reference_status', 'missing_reference')})" for r in table if r["agrees"] is None],
            "points_disagreeing": [f"{r['corner']}/{r['temp_c']:g}C" + (f"/{r['vdd_v']:g}V" if "vdd_v" in r else "")
                                for r in cmp_rows if not r["agrees"]],
            "max_abs_delta_pp": max((abs(r["delta_pp"]) for r in cmp_rows), default=None)}
