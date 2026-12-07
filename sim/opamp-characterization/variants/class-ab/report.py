"""Render the pre-fleet tables in DR-020 from the three archived controls and local probes."""

import json
import sys
from pathlib import Path

VARIANTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VARIANTS))
import compare
from _gmid import gate_area
from _records import REPO, check_dut, fmt_point, read_csv, unique_rows
from dut_identity import sha256_file
from point_identity import point_key

RECORDS = VARIANTS.parent / "records"
BASE = "20261011-140526-04489d4-7e5893"
BASE_DIAG = "20261011-201913-046fe81-7c5771"
SINK = "20261010-234542-1d6c918-7dfe83"
PROBES = "20261204-092005-b60f35f7-1afd02"
CANDIDATE = VARIANTS / "class-ab/output-stage.spice"


BASE_SHA = "sha256:e954d17d085642d1d384694fc3c7799382b6d9ea777b650d60e6125fe918ce79"


def main():
    for rid, sha in [
        (BASE, BASE_SHA),
        (BASE_DIAG, BASE_SHA),
        (
            SINK,
            "sha256:7fe48494026d002fafe6258bfb090f897552497fbbfad7dab15cecd63366a0e2",
        ),
    ]:
        check_dut(rid, json.loads((RECORDS / f"{rid}.json").read_text()), sha, REPO)

    measurements = json.loads((RECORDS / f"{PROBES}-class-ab-probes.json").read_text())
    check_dut(PROBES, measurements, sha256_file(CANDIDATE), REPO)
    snap = (REPO / measurements["dut"]["snapshot_path"]).parent
    local = {}
    for probe in measurements["probes"]:
        req = snap / probe["request"]
        body = snap / json.loads(req.read_text())["netlist"]
        if (sha256_file(req), sha256_file(body)) != (
            probe["request_sha256"],
            probe["body_sha256"],
        ):
            raise ValueError(f"{req.name}: request or body differs from measured bytes")
        key = probe["process"], probe["temperature_c"], probe["supply_v"]["vdd"]
        values = local.setdefault(key, {})
        for m in probe["measurements"]:
            if m["name"] in values:
                raise ValueError(f"duplicate {m['name']} at {key}")
            values[m["name"]] = m["value"]

    data = compare.load_all([BASE, SINK], RECORDS)
    diag = unique_rows(
        read_csv(RECORDS, BASE_DIAG, "tran-sr-icmr"), point_key, BASE_DIAG
    )
    expected = {
        (c, t, v)
        for c, v in (("tt", 1.8), ("ss", 1.62), ("ff", 1.98), ("sf", 1.8), ("fs", 1.8))
        for t in (-40, 27, 125)
    }
    if diag.keys() != expected or any(
        rows.keys() != expected for tables in data.values() for rows in tables.values()
    ):
        raise ValueError("archived comparator grid differs from the 15 paired tuples")

    print("# Class-AB screen measurements\n")
    print(
        "Falling slew in V/µs. Standard and ICMR-contained steps are separate stimuli. A dash marks a missing measurement.\n"
    )
    print(
        "| Corner / °C / V | DR-013 std | DR-013 ICMR (class) | DR-012 std | DR-012 ICMR | Candidate std (local) | Candidate ICMR |"
    )
    print("|---|---:|---|---:|---|---:|---|")
    for k in sorted(expected):
        base = data[BASE]["tran-sr"][k]["sr_fall_v_per_us"]
        sink = data[SINK]["tran-sr"][k]["sr_fall_v_per_us"]
        row = diag[k]
        claimed = row["fall_sr_claim_v_per_us"]
        icmr = f"{float(claimed):.2f}" if claimed else "—"
        fall = local.get(k, {}).get("sr_fall_v_per_us")
        spot = f"{fall:.2f}" if fall is not None else "—"
        print(
            f"| {fmt_point(k)} | {float(base):.2f} | {icmr} ({row['fall_class']}) | {float(sink):.2f} | — | {spot} | — |"
        )

    print("\n| Metric | DR-013 paired worst | DR-012 paired worst |")
    print("|---|---|---|")
    for label, suffix, col, scale, worst, unit in compare.METRICS:
        cells = []
        for rid in (BASE, SINK):
            rows = data[rid][suffix]
            k = compare.worst_point(rows, col, worst)
            cells.append(f"{float(rows[k][col]) * scale:.2f} {unit} @ {fmt_point(k)}")
        print(f"| {label} | {' | '.join(cells)} |")

    print(
        "\n| Local probe | ng rest → fall (V) | d2 rest → fall (V) | M7 rest → fall (µA) | Rise / fall SR (V/µs) |"
    )
    print("|---|---|---|---|---|")
    for k, v in sorted(local.items()):
        print(
            f"| {fmt_point(k)} | {v['ng_rest']:.4f} → {v['ng_fall']:.4f} | {v['d2_rest']:.4f} → {v['d2_fall']:.4f} | "
            f"{1e6 * v['sink_rest']:.2f} → {1e6 * v['sink_fall']:.2f} | {v['sr_rise_v_per_us']:.2f} / {v['sr_fall_v_per_us']:.2f} |"
        )
    tt = local["tt", 27, 1.8]
    print(
        f"\nAt TT/27 °C the candidate measures {tt['gain_dc_db']:.2f} dB, {tt['gbw_hz'] / 1e6:.2f} MHz, {tt['phase_margin_deg']:.2f}°."
    )
    baseline = json.loads((RECORDS / f"{BASE}.json").read_text())["dut"][
        "snapshot_path"
    ]
    base_area, candidate_area = (
        gate_area(path)[1] for path in (REPO / baseline, CANDIDATE)
    )
    print(
        f"\nDrawn MOS gate area is {base_area:.3f} µm² in the baseline and {candidate_area:.3f} µm² in the candidate ({candidate_area - base_area:+.3f} µm²)."
    )


if __name__ == "__main__":
    main()
