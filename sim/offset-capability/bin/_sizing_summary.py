"""Campaign metrics, variance extrapolation, and sizing decision for the offset study."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from offset_probe import RECORDS, REPO, extract_samples
from spice_harness import allocate_record_id, write_new

ATTR_SUMMARY = RECORDS / "20261009-attribution-summary.json"
PLAN = RECORDS / "sizing-feasibility-plan-20261010.json"
PVT_RECORDS = REPO / "sim" / "opamp-characterization" / "records"
CANON_TT_C0 = "20261009-143703-offset-mc300-ttssff-tt-c0-b49127"   # #85 tt chunk 0, seed 20261085

TARGET_SIGMA_V = 0.275e-3          # DR-009 proposed (not ratified) allocation, kept as is
N_ATTR = 300                       # #107 samples per MOS group
# Ratified/proposed §2 rows the candidates are graded against (UNCHANGED targets).
TARGETS = {"gain_dc_db_min": 60.0, "gbw_hz_min": 16e6, "pm_deg_min": 60.0, "sr_v_per_us": 20.0,
           "swing_vpp_ss_m40_target_v": 1.39}


def _attr() -> dict:
    g = json.loads(ATTR_SUMMARY.read_text())["groups"]
    return {k: g[k]["sigma_v"] for k in ("pair", "mirror", "stage2", "bias")}


def area_optimal(s_pair: float, s_mir: float, a_pair: float, a_mir: float, target: float,
                 rest: float = 0.0) -> dict:
    """Minimise k_p a_p + k_m a_m subject to s_p^2/k_p + s_m^2/k_m + rest^2 <= T^2
    (Pelgrom: group variance scales 1/area at a fixed operating point).
    Lagrange: k_i = s_i sqrt(lambda / a_i), total area = (sum s_i sqrt(a_i))^2 / T_eff^2."""
    t2 = target ** 2 - rest ** 2
    if t2 <= 0:
        return {"feasible": False, "reason": "fixed (non-scaled) terms alone exceed the target"}
    sq = s_pair * math.sqrt(a_pair) + s_mir * math.sqrt(a_mir)
    rl = sq / t2
    kp, km = s_pair * rl / math.sqrt(a_pair), s_mir * rl / math.sqrt(a_mir)
    return {"feasible": True, "k_pair": kp, "k_mirror": km, "area_um2": sq ** 2 / t2,
            "area_baseline_um2": a_pair + a_mir, "area_factor": sq ** 2 / t2 / (a_pair + a_mir)}


def sigma_rel_se(n: int) -> float:
    """Relative standard error of a sample standard deviation for n > 1."""
    return 1 / math.sqrt(2 * (n - 1))


def _csv(path: Path) -> list[dict]:
    with path.open() as f:
        return [{k: (float(v) if k not in ("corner",) else v) for k, v in r.items()} for r in csv.DictReader(f)]


def pvt_metrics(record_id: str) -> dict:
    rec = json.loads((PVT_RECORDS / f"{record_id}.json").read_text())
    ac = _csv(PVT_RECORDS / f"{record_id}-ac.csv")
    sr = _csv(PVT_RECORDS / f"{record_id}-tran-sr.csv")
    sw = _csv(PVT_RECORDS / f"{record_id}-dc-swing.csv")
    worst = lambda rows, k, f=min: f(rows, key=lambda r: r[k])  # noqa: E731
    w = lambda r: f"{r['corner']}/{r['temp_c']:g}C"  # noqa: E731
    out = {"record_id": record_id, "dut_sha256": rec["dut"]["sha256"], "n_failed": rec["matrix"]["n_failed"],
           "n_rows": {"ac": len(ac), "tran_sr": len(sr), "dc_swing": len(sw)},
           "jobs": [(j["tag"], (j.get("remote") or {}).get("job_id")) for j in rec.get("klt_jobs", [])]}
    for key, rows, col, f in (("gain_dc_db_min", ac, "gain_dc_db", min), ("gbw_hz_min", ac, "gbw_hz", min),
                              ("pm_deg_min", ac, "phase_margin_deg", min),
                              ("sr_rise_min", sr, "sr_rise_v_per_us", min), ("sr_fall_min", sr, "sr_fall_v_per_us", min),
                              ("vpp_min", sw, "vpp_v", min), ("pq_w_max", ac, "pq_w", max)):
        if rows:
            r = worst(rows, col, f)
            out[key] = {"value": r[col], "at": w(r)}
    tt = [r for r in ac if r["corner"] == "tt" and r["temp_c"] == 27.0]
    if tt:
        out["tt27"] = {k: tt[0][k] for k in ("gain_dc_db", "gbw_hz", "phase_margin_deg", "pq_w", "iq_a")}
    ssm = [r for r in sw if r["corner"] == "ss" and r["temp_c"] == -40.0]
    if ssm:
        out["swing_ss_m40"] = {k: ssm[0][k] for k in ("vout_min_v", "vout_max_v", "vpp_v")}
    return out


def mc_metrics(label: str) -> dict | None:
    reps = sorted(RECORDS.glob(f"*campaign-{label}-*.campaign.json"))
    if not reps:
        return None
    rep = json.loads(reps[-1].read_text())
    tt = rep["corners"]["tt"]
    se = sigma_rel_se(tt["n_ok"]) if tt["n_ok"] and tt["n_ok"] > 1 else None
    return {"campaign": reps[-1].name, "dut": rep["dut"], "base_seed": rep["base_seed"], "n_requested": tt["n_requested"],
            "n_ok": tt["n_ok"], "n_failed": tt["n_failed"], "failure_reasons": tt["failure_reasons"],
            "mean_v": tt["mean_v"], "sigma_v": tt["sigma_v"], "min_v": tt["min_v"], "max_v": tt["max_v"],
            "sigma_rel_se": se, "attempts": rep["attempts"],
            "label": "EXPLORATORY (N=100, tt / 27 C / 1.8 V only); not an N>=300 + corners result"}


def _vos_by_index(summary_json: Path) -> dict[int, float]:
    meta = json.loads(summary_json.read_text())
    payload = json.loads((summary_json.parent / f"{meta['record_id']}.klt.json").read_text())
    return {s["monte_carlo"]["sample_index"]: s["vos_v"] for s in extract_samples(payload, "offset") if s["ok"]}


def paired_vs_canonical(mc: dict) -> dict | None:
    """Same per-sample seeds as #85's tt chunk 0 (base seed 20261085): sigma ratio on the
    common samples and the Pearson correlation (how far the draws stay aligned after resizing)."""
    import attribution
    rid = next((a["record_id"] for a in reversed(mc["attempts"]) if a["got_samples"]), None)
    if rid is None:
        return None
    cand = _vos_by_index(RECORDS / f"{rid}.summary.json")
    base = _vos_by_index(RECORDS / f"{CANON_TT_C0}.summary.json")
    idx = sorted(set(cand) & set(base))
    if len(idx) < 3:
        return None

    def sd(values):
        mean = math.fsum(values) / len(values)
        return math.sqrt(math.fsum((x - mean) ** 2 for x in values) / (len(values) - 1))

    c, b = [cand[i] for i in idx], [base[i] for i in idx]
    sigma_base, sigma_candidate = sd(b), sd(c)
    return {"canonical_record": CANON_TT_C0, "n_common": len(idx), "sigma_canonical_v": sigma_base,
            "sigma_candidate_v": sigma_candidate, "sigma_ratio": sigma_candidate / sigma_base,
            "pearson": attribution.pearson(c, b)}


def extrapolate(cands: dict) -> dict | None:
    """Area still needed, anchored on the MEASURED candidate sigmas instead of the baseline split.

    m2p1 (pair unchanged) isolates the long-L mirror: sigma_mir^2 = sigma(m2p1)^2 - sigma_pair0^2,
    with sigma_pair0 the #107 measured pair term. m2p2 (same PMOS geometry as m2p1) then gives the
    2x-scaled pair: sigma_pair^2 = sigma(m2p2)^2 - sigma_mir^2. Each per-area coefficient
    (sigma * sqrt(area)) feeds the same area-optimal split as `bounds`. The band propagates
    +/-2 SE (N = 100) of each candidate sigma, worst-case direction; the pair term from #107 keeps
    its own N = 300 SE. Differences of noisy variances are fragile; the band says how fragile."""
    try:
        s1, s2 = cands["m2p1"]["mc"]["sigma_v"], cands["m2p2"]["mc"]["sigma_v"]
        se1, se2 = cands["m2p1"]["mc"]["sigma_rel_se"], cands["m2p2"]["mc"]["sigma_rel_se"]
        a_m = cands["m2p1"]["op"]["gate_area_um2"]["mirror_two_devices"]
        a_p = cands["m2p2"]["op"]["gate_area_um2"]["pair_two_devices"]
    except (KeyError, TypeError):
        return None
    attr = _attr()
    rest = math.hypot(attr["stage2"], attr["bias"])
    se_attr = sigma_rel_se(N_ATTR)

    def one(f1: float, f2: float, fp: float) -> dict:
        p0 = attr["pair"] * fp
        vm = (s1 * f1) ** 2 - p0 ** 2
        vp = (s2 * f2) ** 2 - max(vm, 0.0)
        if vm <= 0 or vp <= 0:
            return {"resolvable": False, "reason": "variance difference not positive at this end of the band"}
        sm, sp = math.sqrt(vm), math.sqrt(vp)
        r = area_optimal(sp, sm, a_p, a_m, TARGET_SIGMA_V, rest)
        r.update({"resolvable": True, "sigma_mirror_long_l_v": sm, "sigma_pair_x4_v": sp,
                  "area_factor_vs_canonical_matched": r["area_um2"] / (2 * 6.03 * 1.2 + 2 * 4.634 * 0.3)})
        # XM6 must follow the mirror (10:1, same W and L): its gate area and the d2 node load grow with k_mirror.
        g = cands["m2p1"]["op"]
        r["xm6_area_um2"] = g["gate_area_um2"]["xm6_total"] * r["k_mirror"]
        r["d2_cgg6_estimate_f"] = g["capacitance_estimate_f"]["d2_cgg6"] * r["k_mirror"]
        return r
    return {"method": extrapolate.__doc__.split("\n\n")[0].strip(),
            "anchors": {"m2p1_sigma_v": s1, "m2p2_sigma_v": s2, "pair_107_sigma_v": attr["pair"],
                        "mirror_area_um2_m2p1": a_m, "pair_area_um2_m2p2": a_p},
            "central": one(1, 1, 1),
            "low": one(1 - 2 * se1, 1 - 2 * se2, 1 + 2 * se_attr),
            "high": one(1 + 2 * se1, 1 + 2 * se2, 1 - 2 * se_attr),
            "tag": "ESTIMATE (Pelgrom area law extrapolated far outside the simulated range)"}


def decide(cands: dict) -> dict:
    """Mechanical application of the plan's predeclared decision rule."""
    rows = {}
    ref = cands.get("grid0", {}).get("pvt")
    for name in ("m2p1", "m2p2", "m4p2"):
        c = cands.get(name, {})
        mc, pv = c.get("mc"), c.get("pvt")
        if not (mc and pv and mc["sigma_v"] is not None):
            rows[name] = {"complete": False}
            continue
        upper = mc["sigma_v"] * (1 + 2 * mc["sigma_rel_se"])
        perf = {"gain": pv["gain_dc_db_min"]["value"] >= TARGETS["gain_dc_db_min"],
                "gbw": pv["gbw_hz_min"]["value"] >= TARGETS["gbw_hz_min"],
                "pm": pv["pm_deg_min"]["value"] >= TARGETS["pm_deg_min"]}
        regress = {}
        if ref:
            for k, better in (("sr_rise_min", "high"), ("sr_fall_min", "high"), ("vpp_min", "high"), ("pq_w_max", "low")):
                d = pv[k]["value"] - ref[k]["value"]
                regress[k] = (d < 0) if better == "high" else (d > 0)
        rows[name] = {"complete": True, "sigma_upper_2se_v": upper, "offset_meets_proposed": upper <= TARGET_SIGMA_V,
                      "ratified_rows_met_all_15": perf, "regresses_vs_grid0": regress,
                      "supported": upper <= TARGET_SIGMA_V and all(perf.values()) and not any(regress.values())}
    verdict = ("sizing_candidate_supported" if any(r.get("supported") for r in rows.values())
               else "sizing_insufficient" if all(r.get("complete") for r in rows.values()) else "incomplete")
    return {"rule": "plan.decision_rule", "per_candidate": rows, "verdict": verdict}


def write_summary(names: list[str], pvt_ids: dict[str, str], bounds: dict) -> int:
    plan = json.loads(PLAN.read_text())
    opr = json.loads((REPO / plan["op_record"]).read_text())   # the plan names the OP record it used
    out = {"plan": str(PLAN.relative_to(REPO)), "op_record": opr["record_id"],
           "targets_unchanged": TARGETS, "offset_target_sigma_v": TARGET_SIGMA_V,
           "bounds": bounds, "candidates": {}}
    for name in names:
        entry: dict = {}
        if name in opr["candidates"]:
            c = opr["candidates"][name]
            entry["op"] = {k: c[k] for k in ("gm_over_id", "sensitivities", "pelgrom_handcalc_sigma_v",
                                             "measured_anchored_estimate_sigma_v", "capacitance_estimate_f",
                                             "headroom", "gate_area_um2", "systematic_vos_estimate_v")}
        pv = pvt_ids.get(name)
        if pv:
            entry["pvt"] = pvt_metrics(pv)
        mc = mc_metrics(plan["monte_carlo"]["labels"][name]) if name in plan["monte_carlo"]["labels"] else None
        if mc:
            mc["paired_with_canonical_first_100"] = paired_vs_canonical(mc)
            entry["mc"] = mc
            entry["mc"]["over_target"] = mc["sigma_v"] / TARGET_SIGMA_V if mc["sigma_v"] else None
        out["candidates"][name] = entry
    out["extrapolation_from_candidates"] = extrapolate(out["candidates"])
    out["decision"] = decide(out["candidates"])
    rid = allocate_record_id(RECORDS, "sizing144-summary")
    write_new(RECORDS / f"{rid}.json", json.dumps(out, indent=2) + "\n")
    print(rid)
    return 0
