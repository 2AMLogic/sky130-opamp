#!/usr/bin/env python3
"""Matched-group sizing feasibility for the proposed offset allocation (issue #144).

Question: can enlarging the matched device groups (PMOS mirror XM3/XM4 and
input pair XM1/XM2) plausibly bring the open-loop input-referred offset sigma
to the DR-009 *proposed* allocation (sigma <= 0.275 mV) while the ratified
performance rows still hold? DR-009 stays proposed; spec/target-spec.md and
the canonical design (design/opamp_core.sch, design/netlist/opamp_core.spice)
are NOT modified by anything here.

Subcommands (all stdlib; only `op` runs a simulator, once, locally, one corner):

  bounds   simulator-free area bounds from the measured #107 attribution
           (records/20261009-attribution-summary.json): mirror-only floor,
           pair-only area factor, area-optimal combined factors, with the
           sampling (N=300) and model (Pelgrom vs measured) uncertainty bands.
  gmid     gm/ID-first: the inversion level each candidate's matched devices are
           predicted to sit at, read from the COMMITTED bare-device gm/ID sweep
           (sim/gm-id-characterization records) at the candidate's current
           density, before any candidate is simulated.
  gen      write the candidate netlists under ../candidates/ from the canonical
           netlist (geometry scaled per CANDIDATES, every MOS/passive W/L snapped
           to the 0.005 um grid and checked with design/bin/grid_check.py).
  op       ONE local ngspice -b run (tt, 27 C, VDD 1.8 V, unity-gain buffer at
           VCM 0.9 V) holding every candidate and the canonical netlist as
           separate subcircuit instances in the same deck. Single operating
           point, single corner: a debug probe, not a grid. Writes the per-device
           OP and the NEWLY DERIVED sensitivities and Pelgrom predictions for
           each candidate (never the baseline OP constants for a resized DUT).
  summarize  join the exploratory Monte Carlo campaigns and the fleet PVT
           records named in the plan into one append-only summary JSON.

The Monte Carlo and PVT runs themselves are NOT launched by this script: they
are `offset_probe.py campaign --netlist` (klt sim monte_carlo) and
`pvt_sweep.py --fleet --netlist` (klt sim corners) requests on the batch
fleet, listed with their budget in the predeclared plan file
(records/sizing-feasibility-plan-20261010.json).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
REPO = EXP.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "sim" / "lib"))
sys.path.insert(0, str(REPO / "design" / "bin"))
import grid_check  # noqa: E402
import pelgrom_handcalc as hc  # noqa: E402
from _sizing_op import (  # noqa: E402, F401
    OP_DEVICES,
    OP_NODES,
    OP_PARAMS,
    TEMP,
    VCM,
    VDD,
    derive,
    op_deck,
    parse_op,
    pelgrom_op,
    run_op,
)
from _sizing_summary import (  # noqa: E402, F401
    ATTR_SUMMARY,
    CANON_TT_C0,
    N_ATTR,
    PLAN,
    PVT_RECORDS,
    RECORDS,
    TARGET_SIGMA_V,
    TARGETS,
    _attr,
    _csv,
    _vos_by_index,
    area_optimal,
    decide,
    extrapolate,
    mc_metrics,
    paired_vs_canonical,
    pvt_metrics,
    sigma_rel_se,
    write_summary,
)
from dut_identity import sha256_file as _sha  # noqa: E402, F401

CAND_DIR = EXP / "candidates"
CANON = REPO / "design" / "netlist" / "opamp_core.spice"
GMID_SWEEP = REPO / "sim" / "gm-id-characterization" / "records" / "20260909-062847-35a9d46-full-sweep.csv"

GRID_UM = 0.005

# Candidate set (bounded: 3 sizing candidates + 1 grid-only reference). Each
# scales W and L of a matched group by the same factor s (W/L, mult, and the
# XM6:XM3 = 10:1 mirror ratio preserved; gate area x s^2). The PMOS group is
# XM3/XM4 *and* XM6: XM6's Vsg is matched to XM3's to keep the first-stage
# drains balanced (systematic offset), so it scales with the mirror.
# The bias group XM5/XMB1/XM7 W 7.819 is off grid (owned by #120); every
# netlist here uses the nearest grid value 7.820 as a placeholder, which does
# not pre-empt #120's choice.
CANDIDATES = {
    "grid0": {"pmos_scale": 1, "pair_scale": 1, "mc": False,
              "why": "reference: canonical sizing snapped to the 0.005 um grid only "
                     "(4.634->4.635, 7.819->7.820); isolates the grid snap from the resizes"},
    "m2p1": {"pmos_scale": 2, "pair_scale": 1, "mc": True,
             "why": "mirror-only: PMOS group W,L x2 (area x4), pair unchanged; tests the "
                    "mirror-only path and exposes the input-pair floor"},
    "m2p2": {"pmos_scale": 2, "pair_scale": 2, "mc": True,
             "why": "balanced moderate: PMOS group and pair both W,L x2 (area x4 each)"},
    "m4p2": {"pmos_scale": 4, "pair_scale": 2, "mc": True,
             "why": "largest bounded step along the area-optimal direction (mirror area "
                    "factor ~ 5.7x the pair's, see `bounds`): PMOS x4 (area x16), pair x2 (area x4)"},
}
PMOS_GROUP = ("XM3", "XM4", "XM6")
PAIR_GROUP = ("XM1", "XM2")
BIAS_GROUP = ("XM5", "XMB1", "XM7")
DIFF = 0.29   # xschem sky130 diffusion extension (um) used for ad/as/pd/ps/nrd/nrs


def snap(x: float) -> float:
    return round(round(x / GRID_UM) * GRID_UM, 6)


def fmt(x: float) -> str:
    return f"{x:.6g}"


# ------------------------------------------------------------------ bounds --

def bounds() -> dict:
    s = _attr()
    core = hc.parse_core()
    a_pair = 2 * core["XM1"]["w"] * core["XM1"]["l"] * core["XM1"]["mult"]
    a_mir = 2 * core["XM3"]["w"] * core["XM3"]["l"] * core["XM3"]["mult"]
    rest = math.hypot(s["stage2"], s["bias"])
    se = sigma_rel_se(N_ATTR)
    out = {"inputs": {"attribution": str(ATTR_SUMMARY.relative_to(REPO)), "group_sigma_v": s,
                      "target_sigma_v": TARGET_SIGMA_V, "target_status": "DR-009 proposed, not ratified",
                      "matched_gate_area_um2": {"pair_two_devices": a_pair, "mirror_two_devices": a_mir},
                      "sigma_rel_standard_error_N300": se,
                      "tag": "ESTIMATE (first-order Pelgrom area scaling at a fixed operating point)"}}
    # 1. mirror-only: even an infinitely large mirror leaves the pair (and the fixed terms).
    floor = math.sqrt(s["pair"] ** 2 + rest ** 2)
    out["mirror_only"] = {
        "floor_sigma_v": floor, "floor_over_target": floor / TARGET_SIGMA_V,
        "floor_band_2se_v": [floor * (1 - 2 * se), floor * (1 + 2 * se)],
        "statement": "with the mirror term driven to zero, sigma -> sigma_pair; the pair alone is "
                     f"{s['pair'] / TARGET_SIGMA_V:.1f}x the target, so no mirror size meets it"}
    # 2. pair-only area factor with the mirror term removed (lower bound on pair area).
    kp_min = (s["pair"] / math.sqrt(TARGET_SIGMA_V ** 2 - rest ** 2)) ** 2
    out["pair_area_factor_min"] = {
        "k": kp_min, "band_2se": [kp_min * (1 - 2 * se) ** 2, kp_min * (1 + 2 * se) ** 2],
        "note": "pair gate area multiplier needed even if the mirror contributed nothing"}
    # 3. area-optimal split (both groups scaled), central value and 2-SE band.
    cen = area_optimal(s["pair"], s["mirror"], a_pair, a_mir, TARGET_SIGMA_V, rest)
    lo = area_optimal(s["pair"] * (1 - 2 * se), s["mirror"] * (1 - 2 * se), a_pair, a_mir, TARGET_SIGMA_V, rest)
    hi = area_optimal(s["pair"] * (1 + 2 * se), s["mirror"] * (1 + 2 * se), a_pair, a_mir, TARGET_SIGMA_V, rest)
    out["area_optimal"] = {"central": cen, "low_2se": lo, "high_2se": hi,
                           "mirror_to_pair_factor_ratio": cen["k_mirror"] / cen["k_pair"]}
    # 4. model uncertainty: the hand calc under-predicts the pair by 43 % (#107). Using the
    #    hand calc's own pair/mirror instead of the measured split changes the answer by:
    c = hc.calc()
    hp, hm = c["group_sigma_v"]["pair"], c["group_sigma_v"]["mirror"]
    out["area_optimal_handcalc_split"] = area_optimal(hp, hm, a_pair, a_mir, TARGET_SIGMA_V, rest)
    out["area_optimal_handcalc_split"]["note"] = (
        "same optimisation with the Pelgrom hand-calc group sigmas (pair 1.77 mV, mirror 7.08 mV) "
        "instead of the measured ones: the model-uncertainty end of the range")
    # 5. operating-point lever on the mirror: input-referred mirror term ~ (gm3/gm1) sigma_VT3.
    gmid3 = hc.OP["gm3"] / hc.OP["id3"]
    out["mirror_gmid_lever"] = {
        "baseline_gm_over_id_3": gmid3,
        "reduction_if_gmid3_5": gmid3 / 5.0,
        "note": "lowering the mirror gm/ID (higher overdrive) divides the mirror term by "
                "gm/ID3_old/gm/ID3_new at constant area; even gm/ID = 5 (deep strong inversion, "
                f"~{2 / 5.0 * 1e3:.0f} mV overdrive) is a {gmid3 / 5.0:.1f}x reduction, and the mirror's "
                "Vsg rise is taken straight out of the ICMR upper edge (DR-002: 136 mV window at the "
                "worst corner) and the XM6 overdrive"}
    # 6. the reference points for the bounded candidates (measured-anchored scaling).
    out["candidates_area_scaling_estimate"] = {}
    for name, cd in CANDIDATES.items():
        kp, km = cd["pair_scale"] ** 2, cd["pmos_scale"] ** 2
        est = math.sqrt(s["pair"] ** 2 / kp + s["mirror"] ** 2 / km + rest ** 2)
        out["candidates_area_scaling_estimate"][name] = {
            "k_pair": kp, "k_mirror": km, "sigma_v": est, "over_target": est / TARGET_SIGMA_V}
    return out


# -------------------------------------------------------------------- gmid --

def _sweep_rows():
    with GMID_SWEEP.open() as f:
        return list(csv.DictReader(f))


def gmid_at_density(rows, device: str, l_um: float, id_per_sq: float, corner="tt", temp=27.0) -> dict:
    """gm/ID of the committed bare-device sweep (W = 2 um, |Vds| = 0.9 V) at the drain
    current per square `id_per_sq` = Id / (W/L), log-interpolated in Id. If the sweep has
    no row at this L, the nearest swept L <= l_um is used and flagged (long-channel proxy)."""
    ls = sorted({float(r["length_um"]) for r in rows if r["device"] == device})
    use_l = l_um if l_um in ls else max(x for x in ls if x <= l_um)
    sel = [r for r in rows if r["device"] == device and float(r["length_um"]) == use_l
           and r["corner"] == corner and float(r["temp_c"]) == temp and r["gm_id_per_v"]]
    sel.sort(key=lambda r: float(r["id_a"]))
    w_over_l = float(sel[0]["width_um"]) / use_l
    target_id = id_per_sq * w_over_l
    for a, b in zip(sel, sel[1:]):
        ia, ib = float(a["id_a"]), float(b["id_a"])
        if ia <= target_id <= ib and ia > 0:
            t = (math.log(target_id) - math.log(ia)) / (math.log(ib) - math.log(ia))
            ga, gb = float(a["gm_id_per_v"]), float(b["gm_id_per_v"])
            return {"device": device, "l_um_requested": l_um, "l_um_swept": use_l,
                    "proxy": use_l != l_um, "id_per_square_a": id_per_sq,
                    "gm_over_id": ga + t * (gb - ga), "bracket_rows_id_a": [ia, ib]}
    raise SystemExit(f"current density {id_per_sq} outside the swept range for {device} L={use_l}")


def gmid() -> dict:
    rows = _sweep_rows()
    core = hc.parse_core()
    i1, i3 = hc.OP["id1"], hc.OP["id3"]   # branch currents are set by the bias (unchanged)
    out = {"source": str(GMID_SWEEP.relative_to(REPO)), "basis": "tt / 27 C, |Vds| 0.9 V, Vsb 0",
           "note": "scaling W and L by the same factor keeps W/L and Id, hence Id per square; "
                   "a change in gm/ID comes only from L-dependent device physics", "candidates": {}}
    for name, cd in CANDIDATES.items():
        geo = candidate_geometry(core, cd)
        p, m = geo["XM1"], geo["XM3"]
        out["candidates"][name] = {
            "pair": gmid_at_density(rows, "nfet", p["l"], i1 / (p["w"] / p["l"])),
            "mirror": gmid_at_density(rows, "pfet", m["l"], i3 / (m["w"] / m["l"])),
        }
    return out


# --------------------------------------------------------------------- gen --

# The #144 candidates (and the Monte Carlo records already run on them) were
# derived from the DR-007 canonical widths. Issue #120 / DR-013 moved the
# canonical netlist to 4.635 / 7.820 um; the committed candidates are immutable,
# so the derivation base stays pinned to the DR-007 widths they were run from.
DR007_BASE_W = {**{i: 4.634 for i in PMOS_GROUP}, **{i: 7.819 for i in BIAS_GROUP}}


def candidate_geometry(core: dict, cd: dict) -> dict:
    out = {}
    for inst, g in core.items():
        if g["kind"] not in ("nfet", "pfet"):
            continue
        g = {**g, "w": DR007_BASE_W.get(inst, g["w"])}
        s = cd["pmos_scale"] if inst in PMOS_GROUP else cd["pair_scale"] if inst in PAIR_GROUP else 1
        out[inst] = {"kind": g["kind"], "w": snap(g["w"] * s), "l": snap(g["l"] * s), "mult": g["mult"]}
    return out


def candidate_netlist(name: str) -> str:
    cd = CANDIDATES[name]
    core = hc.parse_core()
    geo = candidate_geometry(core, cd)
    out = [f"** CANDIDATE netlist '{name}' for the issue #144 sizing-feasibility study -- NOT the canonical design.",
           "** Generated by sim/offset-capability/bin/sizing_feasibility.py gen from design/netlist/opamp_core.spice;",
           f"** {cd['why']}.",
           f"** pmos_scale={cd['pmos_scale']} (XM3/XM4/XM6 W and L), pair_scale={cd['pair_scale']} (XM1/XM2 W and L);",
           "** every W/L snapped to the 0.005 um grid; bias group W 7.819 -> 7.820 placeholder (owned by #120)."]
    from attribution import logical_lines
    for ln in logical_lines(CANON.read_text()):
        toks = ln.split()
        if toks and toks[0] in geo:
            g = geo[toks[0]]
            w, l = g["w"], g["l"]
            rep = {"L": fmt(l), "W": fmt(w), "ad": fmt(w * DIFF), "as": fmt(w * DIFF),
                   "pd": fmt(2 * (w + DIFF)), "ps": fmt(2 * (w + DIFF)),
                   "nrd": fmt(DIFF / w), "nrs": fmt(DIFF / w)}
            toks = [f"{k}={rep[k]}" if "=" in t and (k := t.split("=")[0]) in rep else t for t in toks]
            ln = " ".join(toks)
        out.append(ln)
    return "\n".join(out) + "\n"


def cand_path(name: str) -> Path:
    return CAND_DIR / f"opamp_core.{name}.spice"


def gen(check_only: bool = False) -> int:
    CAND_DIR.mkdir(exist_ok=True)
    bad = 0
    for name in CANDIDATES:
        text = candidate_netlist(name)
        v = grid_check.violations(text, classes=("passive", "mos"))
        if v:
            print(f"{name}: OFF GRID {v}", file=sys.stderr)
            bad += 1
        p = cand_path(name)
        if check_only:
            if not p.is_file() or p.read_text() != text:
                print(f"{p.relative_to(REPO)} differs from a regeneration", file=sys.stderr)
                bad += 1
            continue
        if p.exists() and p.read_text() != text:
            raise SystemExit(f"{p} exists with different content; candidates are immutable once run")
        p.write_text(text)
        print(p.relative_to(REPO))
    return 1 if bad else 0


def op(args) -> int:
    duts = {"canonical": CANON, **{n: cand_path(n) for n in CANDIDATES}}
    return run_op(duts, _attr())


def summarize(args) -> int:
    return write_summary(["canonical", *CANDIDATES], args.pvt or {}, bounds())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bounds")
    sub.add_parser("gmid")
    g = sub.add_parser("gen")
    g.add_argument("--check", action="store_true", help="verify committed candidates equal a regeneration")
    sub.add_parser("op")
    s = sub.add_parser("summarize")
    s.add_argument("--pvt", type=json.loads, default=None, help='JSON {"name": "pvt record id"} override')
    a = ap.parse_args(argv)
    if a.cmd == "bounds":
        print(json.dumps(bounds(), indent=2))
        return 0
    if a.cmd == "gmid":
        print(json.dumps(gmid(), indent=2))
        return 0
    if a.cmd == "gen":
        return gen(check_only=a.check)
    if a.cmd == "op":
        return op(a)
    return summarize(a)


if __name__ == "__main__":
    sys.exit(main())
