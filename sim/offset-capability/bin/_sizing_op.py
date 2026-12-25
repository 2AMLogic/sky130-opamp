"""Single-corner operating-point probe for the matched-group sizing candidates."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import offset_probe
import pelgrom_handcalc as hc
from dut_identity import sha256_file
from spice_harness import allocate_record_id, write_new

OP_DEVICES = {"XM1": "nfet", "XM2": "nfet", "XM3": "pfet", "XM4": "pfet", "XM6": "pfet", "XM7": "nfet",
              "XMB1": "nfet", "XM5": "nfet"}
OP_PARAMS = ("id", "gm", "gds", "vgs", "vds", "vth", "vdsat", "cgg")
OP_NODES = ("out", "d1", "d2", "tail", "ibias")
VDD, VCM, TEMP = 1.8, 0.9, 27.0


def op_deck(pdk: Path, duts: dict[str, Path]) -> str:
    lines = ["* issue #144: ONE single-corner operating-point probe (tt, 27 C, VDD 1.8 V) of every",
             "* candidate and the canonical netlist, each wrapped as its own subcircuit and biased",
             "* identically (ideal 5 uA Iref, unity-gain buffer, VCM 0.9 V, 2 pF load). Not a grid.",
             ".option scale=1u", ".param mc_mm_switch=0", ".param mc_pr_switch=0",
             f'.include "{pdk}/libs.tech/ngspice/corners/tt.spice"',
             f'.include "{pdk}/libs.tech/ngspice/r+c/res_typical__cap_typical.spice"',
             f'.include "{pdk}/libs.tech/ngspice/r+c/res_typical__cap_typical__lin.spice"',
             f".temp {TEMP:g}", f"Vdd vdd 0 dc {VDD}", "Vss vss 0 dc 0"]
    for n, path in duts.items():
        lines += [f".subckt dut_{n} vdd vss inn inp out ibias", f'.include "{path}"', f".ends dut_{n}",
                  f"Xc_{n} vdd vss out_{n} inp_{n} out_{n} ibias_{n} dut_{n}",
                  f"Iref_{n} vdd ibias_{n} dc 5u", f"Vinp_{n} inp_{n} 0 dc {VCM}", f"Cl_{n} out_{n} 0 2p"]
    lines += [".control", "op"]
    for n in duts:
        for node in OP_NODES:
            lines.append(f"echo OPV {n} {node} $&v(xc_{n}.{node})" if node not in ("out", "ibias")
                         else f"echo OPV {n} {node} $&v({node}_{n})")
        for inst, kind in OP_DEVICES.items():
            dev = f"m.xc_{n}.{inst.lower()}.msky130_fd_pr__{kind}_01v8"
            for prm in OP_PARAMS:
                lines.append(f"echo OPD {n} {inst} {prm} $&@{dev}[{prm}]")
        lines.append(f"echo OPI {n} $&i(vdd)")
    lines += [".endc", ".end"]
    return "\n".join(lines) + "\n"


def parse_op(stdout: str) -> dict:
    out: dict[str, dict] = {}
    for ln in stdout.splitlines():
        t = ln.split()
        if not t or t[0] not in ("OPV", "OPD"):
            continue
        try:
            if t[0] == "OPV":
                out.setdefault(t[1], {"nodes": {}, "dev": {}})["nodes"][t[2]] = float(t[3])
            else:
                out.setdefault(t[1], {"nodes": {}, "dev": {}})["dev"].setdefault(t[2], {})[t[3]] = float(t[4])
        except (IndexError, ValueError):
            raise SystemExit(f"unparseable OP line: {ln!r}")
    return out


def pelgrom_op(dev: dict) -> dict:
    """The OP keys pelgrom_handcalc.calc() consumes, from THIS netlist's own OP."""
    return {"id1": dev["XM1"]["id"], "gm1": dev["XM1"]["gm"], "gds2": dev["XM2"]["gds"],
            "id3": abs(dev["XM3"]["id"]), "gm3": dev["XM3"]["gm"], "gds4": dev["XM4"]["gds"],
            "id6": abs(dev["XM6"]["id"]), "gm6": dev["XM6"]["gm"],
            "id7": dev["XM7"]["id"], "gm7": dev["XM7"]["gm"]}


def derive(name: str, path: Path, opn: dict, root: Path, attr: dict, base_calc: dict) -> dict:
    dev, nodes = opn["dev"], opn["nodes"]
    po = pelgrom_op(dev)
    c = hc.calc(root, op=po, core_path=path)
    g = c["group_sigma_v"]
    bg = base_calc["group_sigma_v"]
    # measured-anchored estimate: #107's measured group sigma x (candidate / baseline) hand-calc ratio.
    anchored = {k: attr[k] * (g[k] / bg[k]) if bg[k] else 0.0 for k in ("pair", "mirror", "stage2", "bias")}
    core = hc.parse_core(path)
    cgg = lambda i: abs(dev[i]["cgg"])  # noqa: E731
    vsg3 = abs(dev["XM3"]["vgs"])
    return {
        "netlist": str(path.relative_to(offset_probe.REPO)),
        "geometry": {i: core[i] for i in ("XM1", "XM3", "XM6", "XM7", "XMB1")},
        "gate_area_um2": {
            "pair_two_devices": 2 * core["XM1"]["w"] * core["XM1"]["l"],
            "mirror_two_devices": 2 * core["XM3"]["w"] * core["XM3"]["l"],
            "xm6_total": core["XM6"]["w"] * core["XM6"]["l"] * core["XM6"]["mult"],
            "all_mos_total": sum(v["w"] * v["l"] * v["mult"] for v in core.values() if v["kind"] in ("nfet", "pfet")),
        },
        "op": {"nodes": nodes, "devices": dev, "i_vdd_a": None},
        "gm_over_id": {"XM1": dev["XM1"]["gm"] / dev["XM1"]["id"], "XM3": dev["XM3"]["gm"] / abs(dev["XM3"]["id"]),
                       "XM6": dev["XM6"]["gm"] / abs(dev["XM6"]["id"]), "XM7": dev["XM7"]["gm"] / dev["XM7"]["id"]},
        "sensitivities": {
            "note": "input-referred Vos per unit threshold shift of one device, from this netlist's own OP",
            "pair_dVos_dVT1": 1.0,
            "mirror_dVos_dVT3": po["gm3"] / po["gm1"],
            "stage2_dVos_dVT6": 1.0 / c["first_stage_gain_A1"],
            "first_stage_gain_A1": c["first_stage_gain_A1"],
        },
        "pelgrom_handcalc_sigma_v": {**g, "total": c["total_sigma_v"]},
        "measured_anchored_estimate_sigma_v": {**anchored,
                                               "total": math.sqrt(sum(v * v for v in anchored.values()))},
        "capacitance_estimate_f": {
            "note": "BSIM4 cgg at the OP (gate total); the mirror node (d1) holds cgg3+cgg4; the "
                    "second-stage input node (d2) holds cgg6 (all 10 fingers) -- estimates, the AC "
                    "fleet bench is the measurement",
            "d1_cgg3_plus_cgg4": cgg("XM3") + cgg("XM4"), "d2_cgg6": cgg("XM6"),
            "input_cgg1": cgg("XM1"),
            "mirror_pole_estimate_hz": dev["XM3"]["gm"] / (2 * math.pi * (cgg("XM3") + cgg("XM4"))),
        },
        "headroom": {
            "vsg3_v": vsg3, "vth3_v": abs(dev["XM3"]["vth"]),
            "vsg6_v": abs(dev["XM6"]["vgs"]), "vdsat6_v": abs(dev["XM6"]["vdsat"]),
            "v_d1_minus_v_d2_v": nodes["d1"] - nodes["d2"],
            "pair_sat_margin_v": dev["XM1"]["vds"] - dev["XM1"]["vdsat"],
            "icmr_upper_edge_estimate_v": VDD - vsg3 + abs(dev["XM1"]["vth"]),
            "note": "ICMR upper edge ~ VDD - Vsg3 + Vth1 (pair enters triode); tt/27 C only",
        },
        # buffer: out = inn, so V(inp) - V(inn) = VCM - V(out) is the systematic input offset
        "systematic_vos_estimate_v": VCM - nodes["out"],
    }


def run_op(duts: dict[str, Path], attr: dict) -> int:
    root = hc.pdk_root()
    ngspice = shutil.which("ngspice")
    if not ngspice:
        raise SystemExit("ngspice not on PATH")
    for path in duts.values():
        if not path.is_file():
            raise SystemExit(f"missing netlist {path} (run `gen` first)")
    records = offset_probe.RECORDS
    records.mkdir(exist_ok=True)
    rid = allocate_record_id(records, "sizing144-op")
    deck = op_deck(root, duts)
    with tempfile.TemporaryDirectory(prefix="sizing144-op-") as tmp:
        shutil.copy(offset_probe.REPO / "sim" / "gm-id-characterization" / "spiceinit", Path(tmp) / ".spiceinit")
        (Path(tmp) / "op.spice").write_text(deck)
        proc = subprocess.run([ngspice, "-b", "op.spice"], cwd=tmp, capture_output=True,
                              text=True, timeout=300, check=False)
    record_deck = deck.replace(str(offset_probe.REPO) + "/", "").replace(str(root), "$PDK_ROOT/sky130A")
    write_new(records / f"{rid}.deck.spice", record_deck)
    write_new(records / f"{rid}.ngspice.log", proc.stdout + "\n--- stderr ---\n" + proc.stderr)
    if proc.returncode != 0:
        raise SystemExit(f"ngspice exit {proc.returncode}; see {rid}.ngspice.log")
    parsed = parse_op(proc.stdout)
    base_calc = hc.calc(root)
    canon_check = {k: (pelgrom_op(parsed["canonical"]["dev"])[k], hc.OP[k]) for k in hc.OP}
    res = {"record_id": rid, "kind": "single-corner operating-point probe (local ngspice -b, one run)",
           "conditions": {"corner": "tt", "temp_c": TEMP, "vdd_v": VDD, "vcm_v": VCM, "iref_a": 5e-6,
                          "bench": "unity-gain buffer, 2 pF"},
           "ngspice": (proc.stdout.split("\n")[0] if proc.stdout else ""),
           "pdk_root": str(root), "dut_sha256": {n: sha256_file(p) for n, p in duts.items()},
           "canonical_op_vs_pelgrom_constants": canon_check,
           "candidates": {n: derive(n, p, parsed[n], root, attr, base_calc) for n, p in duts.items()}}
    write_new(records / f"{rid}.json", json.dumps(res, indent=2) + "\n")
    print(rid)
    for n, r in res["candidates"].items():
        a, h = r["measured_anchored_estimate_sigma_v"], r["pelgrom_handcalc_sigma_v"]
        print(f"{n:9s} gm/ID1={r['gm_over_id']['XM1']:5.2f} gm/ID3={r['gm_over_id']['XM3']:5.2f} "
              f"gm3/gm1={r['sensitivities']['mirror_dVos_dVT3']:.3f} A1={r['sensitivities']['first_stage_gain_A1']:.1f} "
              f"hand={h['total'] * 1e3:.3f} mV anchored={a['total'] * 1e3:.3f} mV "
              f"fp_mirror~{r['capacitance_estimate_f']['mirror_pole_estimate_hz'] / 1e6:.0f} MHz "
              f"ICMR+~{r['headroom']['icmr_upper_edge_estimate_v']:.3f} V Vos_sys={r['systematic_vos_estimate_v'] * 1e3:+.3f} mV")
    return 0
