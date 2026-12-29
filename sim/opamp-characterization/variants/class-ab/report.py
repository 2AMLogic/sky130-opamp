"""Render the DR-020 tables from the archived controls, the fleet records and the mismatch populations.

Simulator-free; reads only committed records, every number printed is taken
from one of them. Three DUTs are compared on the 15 paired points, joined on
process, temperature and supply:

* candidate  -- the class-AB fleet campaign (ac, tran_sr, dc_swing, icmr,
  tran_sr_icmr) on the frozen DUT, plus the pre-fleet local probes;
* DR-013     -- the canonical DUT re-measured on the same fleet as the
  candidate, with its archived standard and ICMR-aware records as replicates;
* DR-012 sink -- the archived standard record for AC, swing and slew, and the
  fleet diagnostics (icmr, tran_sr_icmr) on the same frozen DUT.

Graded rows are read with the limits the fleet envelopes themselves carried
(`spec_row_grading` in each record), so no limit is retyped here, and each
fleet record's klt grading must agree with the table's own worst case. A dash
marks a missing or failed measurement; gaps are listed, never dropped.
`variants/class-ab/records.json` names the records.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

VARIANTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VARIANTS))
sys.path.insert(0, str(VARIANTS / "class-ab"))
import compare
import mismatch
from _gmid import gate_area
from _records import REPO, RecordError, check_dut, fmt_point, read_csv, unique_rows
from dut_identity import sha256_file
from point_identity import point_key

RECORDS = VARIANTS.parent / "records"
EXP_REL = "sim/opamp-characterization"
MANIFEST = VARIANTS / "class-ab" / "records.json"
CANDIDATE = VARIANTS / "class-ab" / "output-stage.spice"
PROBES = "20261204-092005-b60f35f7-1afd02"

BASE_SHA = "sha256:e954d17d085642d1d384694fc3c7799382b6d9ea777b650d60e6125fe918ce79"
SINK_SHA = "sha256:7fe48494026d002fafe6258bfb090f897552497fbbfad7dab15cecd63366a0e2"
CANDIDATE_SHA = mismatch.CANDIDATE_SHA
IQ_BUDGET_A = 65e-6
ROW_SUPPLY_V = 1.98
ROW_FIGURE_UW = IQ_BUDGET_A * ROW_SUPPLY_V * 1e6

ANALYSES = ("ac", "tran_sr", "dc_swing", "icmr", "tran_sr_icmr")
SUFFIX = {"ac": "ac", "tran_sr": "tran-sr", "dc_swing": "dc-swing", "icmr": "icmr", "tran_sr_icmr": "tran-sr-icmr"}
ANALYSIS_OF = {v: k for k, v in SUFFIX.items()}
SINK_DIAGNOSTICS = ("icmr", "tran_sr_icmr")
GRADED = {
    "gain_dc_db": ("open_loop_dc_gain", "ac", "gain_dc_db", 1.0, "dB"),
    "gbw_hz": ("gbw_cl2pf", "ac", "gbw_hz", 1e-6, "MHz"),
    "phase_margin_deg": ("phase_margin", "ac", "phase_margin_deg", 1.0, "deg"),
    "sr_rise_v_per_us": ("slew_rate", "tran_sr", "sr_rise_v_per_us", 1.0, "V/us"),
    "sr_fall_v_per_us": ("slew_rate", "tran_sr", "sr_fall_v_per_us", 1.0, "V/us"),
    "iq_a": ("quiescent_power", "ac", "iq_a", 1e6, "uA"),
    "lo_40db": ("input_common_mode_range", "icmr", "icmr_low_v", 1.0, "V"),
    "hi_40db": ("input_common_mode_range", "icmr", "icmr_high_v", 1.0, "V"),
}
GRADED_ROWS = ("open_loop_dc_gain", "gbw_cl2pf", "phase_margin", "slew_rate", "quiescent_power",
               "input_common_mode_range")
ROW_LABEL = {"open_loop_dc_gain": "Open-loop DC gain", "gbw_cl2pf": "GBW", "phase_margin": "Phase margin",
             "slew_rate": "Slew rate", "quiescent_power": "Quiescent power",
             "input_common_mode_range": "Input common-mode range"}
KLT_REL_TOL = 1e-3
MEAS_LABEL = {
    "gain_dc_db": "Open-loop DC gain", "gbw_hz": "GBW", "phase_margin_deg": "Phase margin",
    "sr_rise_v_per_us": "Slew rate, rising edge", "sr_fall_v_per_us": "Slew rate, falling edge",
    "iq_a": "Quiescent current (quiescent power row)", "lo_40db": "ICMR lower edge at 40 dB",
    "hi_40db": "ICMR upper edge at 40 dB"}
UNIT = {"uA": "µA", "V/us": "V/µs", "deg": "°", "dB": "dB", "MHz": "MHz", "V": "V"}
CONDITIONS = ("complete data", "standard fall slew reaching 20 V/µs across the grid",
              "zero nominal power cost against 131.92 µW", "no new row failure or railed mismatch sample")


def expected_points():
    return {(c, t, v) for c, v in (("tt", 1.8), ("ss", 1.62), ("ff", 1.98), ("sf", 1.8), ("fs", 1.8))
            for t in (-40, 27, 125)}


def load_campaign(rid, sha, analyses=ANALYSES):
    """(metadata, rows per analysis keyed by the full point tuple) of one snapshot-verified record."""
    meta = json.loads((RECORDS / f"{rid}.json").read_text())
    check_dut(rid, meta, sha, REPO)
    return meta, {a: unique_rows(read_csv(RECORDS, rid, SUFFIX[a]), point_key, rid) for a in analyses}


def load_meta(m, group, sha):
    """`load_campaign` of each record of one DUT's fleet group, in listed order, with the analyses the
    manifest names for it."""
    return [load_campaign(e["id"], sha, e.get("analyses", ANALYSES)) for e in m[group]["records"]]


def load_sink(m):
    """Keep the archived standard metrics and fill the two diagnostic tables from all sink campaigns.
    Read the original diagnostic CSVs even for a partially listed campaign. Grading still sees
    only the analyses named in each manifest entry."""
    first, *rest = m["sink"]["records"]
    listed = first.get("analyses", ANALYSES)
    meta, rows = load_campaign(first["id"], SINK_SHA, tuple(dict.fromkeys((*listed, *SINK_DIAGNOSTICS))))
    group = [(meta, {a: rows[a] for a in listed})]
    later = load_meta({"sink": {"records": rest}}, "sink", SINK_SHA)
    merged = merge_group([(meta, rows), *later])
    return group + later, {a: merged[a] for a in SINK_DIAGNOSTICS}


def _differ(a, b):
    return sorted(c for c in set(a) | set(b) if not c.startswith("_") and c != "elapsed_s" and a.get(c) != b.get(c))


def merge_group(loaded):
    """Rows per analysis of one DUT over its role-tagged fleet records, as `load_meta` read them in
    listed order: the campaign's rows, completed with a retry's rows where the campaign has none. A
    point present in two records must agree in every measured column; the first-listed row is kept."""
    tables = {a: {} for a in ANALYSES}
    for meta, by_point in loaded:
        for analysis, rows in by_point.items():
            for k, r in rows.items():
                if k in tables[analysis]:
                    cols = _differ(tables[analysis][k], r)
                    if cols:
                        raise RecordError(f"{analysis} {fmt_point(k)}: {meta['record_id']} conflicts with an "
                                          f"earlier record of the same DUT (columns {cols})")
                else:
                    tables[analysis][k] = r
    return tables


def load_fleet(m):
    """`(grids, fleet, archived)`, every record read once per call. `grids` holds the rows per analysis
    of each DUT: candidate and DR-013 from their fleet records, the DR-012 sink from its archived
    standard record completed with the fleet diagnostics, and the archived DR-013 standard completed
    with the archived diagnostic's ICMR. `fleet` holds `load_meta`'s records of the candidate, DR-013
    and DR-012 fleet groups; `archived` the archived DR-013 standard's metadata, the archived DR-013
    diagnostic's rows and the archived DR-012 standard's metadata."""
    c, s = m["canonical"], m["sink"]
    if any(not m[g]["records"] for g in ("candidate", "sink")):
        raise RecordError("manifest: the candidate and the DR-012 sink each need a fleet record")
    sink_group, sink_diag = load_sink(m)
    fleet = {"candidate": load_meta(m, "candidate", CANDIDATE_SHA), "canonical": load_meta(m, "canonical", BASE_SHA),
             "sink": sink_group}
    arch_base_meta, arch_base = load_campaign(c["archived"]["standard"], BASE_SHA, ("ac", "tran_sr", "dc_swing"))
    _, arch_base_diag = load_campaign(c["archived"]["icmr_aware"], BASE_SHA, ("icmr", "tran_sr_icmr"))
    arch_sink_meta, arch_sink = load_campaign(s["archived"]["standard"], SINK_SHA, ("ac", "tran_sr", "dc_swing"))
    return ({"candidate": merge_group(fleet["candidate"]), "canonical": merge_group(fleet["canonical"]),
             "sink": {**arch_sink, **sink_diag},
             "DR-013 archived": {**arch_base, "icmr": arch_base_diag["icmr"]}},
            fleet, (arch_base_meta, arch_base_diag, arch_sink_meta))


def graded_limits(metas, names=GRADED):
    """The `limits` block per graded measurement as the fleet envelopes carried it: read from klt's own
    grading where a request ran, and from the committed request of every campaign (the same numbers
    the envelope was built with), so a refused request still leaves its limit on record."""
    out = {}
    for meta in metas:
        blocks = [m for row in ((meta.get("spec_row_grading") or {}).get("rows") or {}).values()
                  for m in row["measurements"]]
        for req in sorted((REPO / EXP_REL / "netlist-snapshots" / str(meta.get("record_id", ""))).glob("*-request.json")):
            blocks += [m for m in json.loads(req.read_text()).get("measurements") or [] if m.get("spec_row")]
        for m in blocks:
            name = m.get("name")
            if name not in names or not m.get("limits"):
                continue
            lim = m["limits"]
            if name in out and out[name] != lim:
                raise RecordError(f"graded limits for {name} differ between fleet records")
            out[name] = lim
    missing = sorted(set(names) - set(out))
    if missing:
        raise RecordError(f"fleet records carry no graded limits for {missing}")
    return out


def _number(v):
    try:
        x = float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return x if x is None or math.isfinite(x) else None


def grade(tables, limits):
    """Per graded measurement: worst value at its binding point and the points outside the limit."""
    out = {}
    for name, (row, analysis, col, scale, unit) in GRADED.items():
        lim = limits.get(name)
        rows = tables.get(analysis) or {}
        if lim is None:
            continue
        sense, bound = ("min", lim["min"]) if "min" in lim else ("max", lim["max"])
        vals = {}
        for k, r in rows.items():
            v = _number(r.get(col))
            if v is not None:
                vals[k] = v
        if not vals:
            out[name] = None
            continue
        pick = min if sense == "min" else max
        k = pick(sorted(vals), key=lambda q: vals[q])
        outside = lambda v: v < bound if sense == "min" else v > bound  # noqa: E731
        out[name] = {"row": row, "sense": sense, "limit": bound * scale, "unit": unit, "scale": scale,
                     "value": vals[k] * scale, "raw_value": vals[k], "point": k,
                     "margin": (vals[k] - bound) * scale if sense == "min" else (bound - vals[k]) * scale,
                     "failing": sorted(q for q, v in vals.items() if outside(v)), "points": len(vals)}
    return out


def ungraded_rows(grading, expect=GRADED_ROWS):
    return [r for r in expect if r not in (grading.get("rows") or {})]


def klt_graded(meta):
    """klt's own grading of one record: measurement name -> its entry (row, status, worst case)."""
    return {m["name"]: dict(m, row=row)
            for row, r in ((meta.get("spec_row_grading") or {}).get("rows") or {}).items()
            for m in r["measurements"] if m.get("name") in GRADED}


def grading_disagreements(meta, tables, limits):
    """Ways klt's own grading of one fleet record differs from `grade()` on the same rows. klt reports
    one worst case per envelope, and an ICMR envelope covers one process corner, so each entry is
    compared with the table's worst over that envelope's rows. An analysis whose table is absent in
    this record (its request was refused) has nothing to compare."""
    out, seen = [], set()
    mine = grade(tables, limits)
    for row, r in ((meta.get("spec_row_grading") or {}).get("rows") or {}).items():
        for m in r["measurements"]:
            name = m.get("name")
            if name not in GRADED:
                continue
            seen.add(name)
            wc, envelope = m.get("worst_case") or {}, m.get("envelope") or ""
            where = f" ({envelope})" if envelope else ""
            if mine.get(name) is None or wc.get("value") is None:
                continue
            corner = envelope.removeprefix("icmr-") if envelope.startswith("icmr-") else None
            rows = {k: v for k, v in (tables.get(GRADED[name][1]) or {}).items() if corner in (None, k[0])}
            local = grade({GRADED[name][1]: rows}, {name: limits[name]})[name]
            if local is None:
                continue
            # `Iq` is a separate request joined onto the AC rows: with a partial AC sweep the table holds
            # a subset of klt's points, which may only be no worse than klt's own worst case.
            if name == "iq_a" and local["points"] < len(expected_points()):
                if local["raw_value"] > float(wc["value"]) * (1 + KLT_REL_TOL):
                    out.append(f"{name}{where}: table value {local['raw_value']} exceeds klt worst {wc['value']}")
                continue
            if abs(float(wc["value"]) - local["raw_value"]) > KLT_REL_TOL * max(1.0, abs(local["raw_value"])):
                out.append(f"{name}{where}: worst value klt {wc['value']} vs table {local['raw_value']}")
            if (m.get("status") == "pass") != (not local["failing"]):
                out.append(f"{name}{where}: status klt {m.get('status')} vs table "
                           f"{len(local['failing'])} point(s) outside")
    for name, g in mine.items():
        if g is not None and name not in seen:
            out.append(f"{name}: rows present but not graded by klt in this record")
    return out


def power_cost(pq_uw, figure_uw, canon_worst_uw):
    """Signed excess of one quiescent power against the canonical worst case and the row figure."""
    if pq_uw is None:
        return None, None
    return round(pq_uw - canon_worst_uw, 2), round(pq_uw - figure_uw, 2)


def nominal_power_met(worst_uw, canonical_uw, complete):
    """One nominal miss settles the condition. A pass requires all 15 nominal points."""
    if worst_uw is None:
        return None
    if worst_uw > canonical_uw:
        return False
    return True if complete else None


def iq_envelope(group):
    """The worst `Iq` any record of one DUT's fleet group had klt grade. `Iq` is its own request, so
    this stands whether or not the AC sweep it is joined to for table rows returned anything."""
    found = [e for meta, _ in group if (e := klt_graded(meta).get("iq_a"))
             and _number((e.get("worst_case") or {}).get("value")) is not None]
    return max(found, key=lambda e: float(e["worst_case"]["value"]), default=None)


def envelope_power_uw(entry):
    """(power, corner id) at the worst-`Iq` corner of one klt entry. It is one measured point, so it can
    show a miss but never that all the paired points pass."""
    if entry is None:
        return None, None
    corner = entry["worst_case"].get("corner_id") or ""
    vdd = re.search(r"/([\d.]+)V/", corner)
    if not vdd:
        raise RecordError(f"Iq envelope corner carries no supply: {corner!r}")
    return float(entry["worst_case"]["value"]) * float(vdd.group(1)) * 1e6, corner


def finite_power_uw(rows):
    return {k: v * 1e6 for k, r in rows.items() if (v := _number(r.get("pq_w"))) is not None}


def fleet_environment(meta):
    runners, engines = set(), set()
    for job in meta.get("klt_jobs") or []:
        remote = job.get("remote") or {}
        banner = ((remote.get("worker_environment") or {}).get("simulator") or {}).get("version_banner") or ""
        found = re.search(r"ngspice-\d+", banner)
        if remote.get("runner_klt_version"):
            runners.add(remote["runner_klt_version"])
        if found:
            engines.add(found.group(0))
    return sorted(runners), sorted(engines)


def passive_areas(text):
    cap = re.search(r"^XCdrive \S+ \S+ sky130_fd_pr__cap_mim_m3_1 W=([\d.]+) L=([\d.]+)", text, re.M)
    res = re.search(r"^XRbias \S+ \S+ \S+ sky130_fd_pr__res_high_po_(\d)p(\d+) L=([\d.]+)", text, re.M)
    if not cap or not res:
        raise RecordError("candidate netlist: coupling capacitor or bias resistor card not found")
    return float(cap.group(1)) * float(cap.group(2)), float(f"{res.group(1)}.{res.group(2)}") * float(res.group(3))


def _cell(v, fmt="{:.2f}"):
    v = _number(v)
    return fmt.format(v) if v is not None else "—"


def _signed(v):
    return "—" if v is None else f"{v:+.2f}"


def _icmr_cell(row, edge="fall"):
    if row is None:
        return "—"
    claim = _number(row.get(f"{edge}_sr_claim_v_per_us"))
    cls = row.get(f"{edge}_class") or "no class"
    if claim is None:
        return f"— ({cls}: {row.get(f'{edge}_reason') or 'no claim'})"
    return f"{claim:.2f} ({cls})"


def gap_lines(grids, expected, names):
    """One line per DUT and analysis with missing points, grouped by process corner."""
    out = []
    for name in names:
        for analysis in ANALYSES:
            missing = sorted(expected - set(grids[name].get(analysis) or ()))
            if not missing:
                continue
            by_corner = {}
            for corner, temp, _v in missing:
                by_corner.setdefault(corner, []).append(temp)
            full = [c.upper() for c in sorted(by_corner) if len(by_corner[c]) == 3]
            part = [fmt_point(k) for k in missing if k[0].upper() not in full]
            where = ", ".join(full) + (" at all three temperatures" if full else "")
            where += ("; " if where and part else "") + ", ".join(part)
            out.append(f"{name}: {analysis} has no row at {len(missing)} of 15 points ({where})")
    return out


def _short_error(text):
    code = re.search(r'"code":\s*"([a-z_]+)"', text)
    message = re.search(r'"message":\s*"([^"]{0,200})', text)
    tag = text.split(":", 1)[0]
    if code:
        return f"{tag}: {code.group(1)}: {message.group(1) if message else ''}".rstrip()
    job = re.search(r"batch job (klt-sim-[0-9a-f]+)", text)
    if "no JSON report on stdout" in text and job:
        return f"{tag}: no JSON report on stdout (job {job.group(1)}; the refusal code is in records.json)"
    return " ".join(text.split())[:240]


def refusal_entries(rid):
    """Requests of one campaign the fleet refused, read from the klt stderr saved in its stage
    directory; `build()` checks each against the campaign record and its artifact manifest."""
    stage = REPO / "sim" / ".work" / ".stage" / f"opamp-characterization-{rid}"
    out = []
    for path in sorted(stage.glob("klt-*/*-request.stderr.txt")):
        text = path.read_text()
        code = re.search(r'"code":\s*"([a-z_]+)"', text)
        job = re.search(r"batch job (klt-sim-[0-9a-f]+)", text)
        if code:
            out.append({"record": rid, "request": path.name[: -len("-request.stderr.txt")], "code": code.group(1),
                        "job_id": job.group(1) if job else None, "retry": []})
    return out


def request_identity(rid, tag):
    """The bytes of one request a record froze: its request JSON and the netlist body it names."""
    snap = REPO / EXP_REL / "netlist-snapshots" / rid
    path = snap / f"{tag}-request.json"
    if not path.is_file():
        return None
    request = path.read_bytes()
    return request, (snap / json.loads(request)["netlist"]).read_bytes()


def check_refusals(m, metas):
    """Every listed refusal is a request error of its campaign record with a stored stderr artifact;
    every retried record is listed, ran the refused record's DUT and froze the same request (tag, JSON
    and netlist body), and nothing measured was retried."""
    for entry in m["retries"]["refused"]:
        meta = metas.get(entry["record"])
        if meta is None:
            continue
        if not any(e.startswith(entry["request"] + ":") for e in meta.get("errors") or []):
            raise RecordError(f"{entry['record']}: {entry['request']} is not a recorded request error")
        names = [e.get("name", "") for e in json.loads((REPO / meta["artifacts"]["manifest"]).read_text())["entries"]]
        if not any(n.endswith(f"/{entry['request']}-request.stderr.txt") for n in names):
            raise RecordError(f"{entry['record']}: no stored stderr artifact for {entry['request']}")
        for rid in entry["retry"]:
            retried = metas.get(rid)
            if retried is None:
                raise RecordError(f"{entry['record']}: retry {rid} is not a committed record")
            if retried["dut"]["sha256"] != meta["dut"]["sha256"]:
                raise RecordError(f"{rid}: retry of {entry['record']} ran a different DUT")
            again = request_identity(rid, entry["request"])
            if rid == entry["record"] or again is None or again != request_identity(entry["record"], entry["request"]):
                raise RecordError(f"{rid}: does not re-run {entry['request']} of {entry['record']}")


def _pop_label(pop):
    point = mismatch.POPULATIONS[pop]
    return f"{point['process']}/{point['temperature_c']:g}C/{point['vdd_v']:g}V"


def _max_delta(a, b, col):
    common = [k for k in a if k in b and _number(a[k].get(col)) is not None and _number(b[k].get(col)) is not None]
    return max((abs(_number(a[k][col]) - _number(b[k][col])) for k in common), default=None), len(common)


def local_probes():
    measurements = json.loads((RECORDS / f"{PROBES}-class-ab-probes.json").read_text())
    check_dut(PROBES, measurements, sha256_file(CANDIDATE), REPO)
    snap = (REPO / measurements["dut"]["snapshot_path"]).parent
    local = {}
    for probe in measurements["probes"]:
        req = snap / probe["request"]
        body = snap / json.loads(req.read_text())["netlist"]
        if (sha256_file(req), sha256_file(body)) != (probe["request_sha256"], probe["body_sha256"]):
            raise ValueError(f"{req.name}: request or body differs from measured bytes")
        key = probe["process"], probe["temperature_c"], probe["supply_v"]["vdd"]
        values = local.setdefault(key, {})
        for m in probe["measurements"]:
            if m["name"] in values:
                raise ValueError(f"duplicate {m['name']} at {key}")
            values[m["name"]] = m["value"]
    return local


def mismatch_record(rid, pop):
    meta = json.loads((RECORDS / f"{rid}-{mismatch.KIND}-{pop}.json").read_text())
    check_dut(rid, meta, CANDIDATE_SHA, REPO, kind=mismatch.KIND)
    if meta.get("population") != pop:
        raise RecordError(f"{rid}: population {meta.get('population')!r} != {pop!r}")
    if "counts" not in meta:
        return meta, None
    with open(REPO / meta["links"]["samples_csv"], newline="") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) != meta["counts"]["returned"]:
        raise RecordError(f"{rid}: samples CSV has {len(rows)} rows, record says {meta['counts']['returned']}")
    used = [r for r in rows if r["ok"] == "True" and r["railed"] == "False"]
    for col in mismatch.STATS:
        x = sorted(float(r[col]) for r in used)
        again = {"median": (x[len(x) // 2] if len(x) % 2 else (x[len(x) // 2 - 1] + x[len(x) // 2]) / 2) if x else None,
                 "p95": mismatch.nearest_rank(x, 0.95) if x else None, "max": x[-1] if x else None}
        for stat, value in again.items():
            if meta["stats"][col][stat] != value and abs(meta["stats"][col][stat] - value) > 1e-9:
                raise RecordError(f"{rid}: {col} {stat} in record {meta['stats'][col][stat]} != CSV {value}")
    return meta, rows


def _worst_cell(tables, suffix, col, scale, worst, unit):
    rows = {k: r for k, r in (tables.get(suffix) or {}).items() if _number(r.get(col)) is not None}
    if not rows:
        return "—"
    k = compare.worst_point(rows, col, worst)
    return f"{float(rows[k][col]) * scale:.2f} {unit} @ {fmt_point(k)}"


def build(m):
    grids, fleet, archived = load_fleet(m)
    arch_base_meta, arch_base_diag, arch_sink_meta = archived
    c = m["canonical"]
    for name in fleet:
        roles = [e["role"] for e in m[name]["records"]]
        if "campaign" in roles and roles[0] != "campaign":
            raise RecordError(f"manifest: the first record of the {name} must be its campaign")
    base_meta = fleet["canonical"][0][0] if fleet["canonical"] else None
    _, sink_diag = fleet["sink"][0]
    limits = graded_limits([meta for group in fleet.values() for meta, _ in group])
    check_refusals(m, {meta["record_id"]: meta for group in fleet.values() for meta, _ in group})
    for name, group in fleet.items():
        for meta, tables in group:
            problems = grading_disagreements(meta, tables, limits)
            if problems:
                raise RecordError(f"{name} {meta['record_id']}: klt grading disagrees with the table: "
                                  + "; ".join(problems))
    expected = expected_points()
    refusals, request_errors = [], []
    for name, group in fleet.items():
        for entry, (meta, _) in zip(m[name]["records"], group):
            rid = meta["record_id"]
            if entry["role"] != "campaign":
                refusals.append(f"{name} {rid} ({entry['role']}): {entry['reason']}")
            request_errors += [f"{name} {rid}: {_short_error(e)}" for e in meta.get("errors") or []]
    gaps = gap_lines(grids, expected, ("candidate", "canonical", "sink"))
    candidate_missing = sum(int(re.search(r"at (\d+) of 15", g).group(1)) for g in gaps if g.startswith("candidate:"))
    for name in ("candidate", "canonical", "sink"):
        for k, r in sorted((grids[name].get("tran_sr_icmr") or {}).items()):
            if r.get("step_usable") not in ("1", 1):
                gaps.append(f"{name}: ICMR-aware step unusable at {fmt_point(k)} ({r.get('fall_reason')})")
    graded = {name: grade(tables, limits) for name, tables in grids.items()}
    cg, bg = graded["candidate"], graded["canonical"]

    def reference(name):
        return bg[name] or graded["DR-013 archived"][name]

    def newly_failing(name):
        g, r = cg[name], reference(name)
        if not g or not g["failing"]:
            return []
        return sorted(set(g["failing"]) - set(r["failing"])) if r else list(g["failing"])
    fall = cg["sr_fall_v_per_us"]
    canon_worst_point = compare.worst_point(grids["DR-013 archived"]["ac"], "pq_w", max)
    canon_worst_uw = float(grids["DR-013 archived"]["ac"][canon_worst_point]["pq_w"]) * 1e6
    cand_pq = finite_power_uw(grids["candidate"]["ac"])
    cand_env_uw, cand_env_corner = envelope_power_uw(iq_envelope(fleet["candidate"]))
    evidence = []
    if cand_pq:
        k = max(sorted(cand_pq), key=cand_pq.get)
        evidence.append((cand_pq[k], fmt_point(k)))
    if cand_env_uw is not None:
        evidence.append((cand_env_uw, f"{cand_env_corner} (`ac-iq` envelope)"))
    cand_worst_uw, cand_worst = max(evidence, key=lambda e: e[0], default=(None, None))
    control_iq = iq_envelope(fleet["canonical"])
    local = local_probes()
    duts = ("DR-013 archived", "canonical", "sink", "candidate")
    title = {"canonical": "DR-013 fleet", "sink": "DR-012 sink", "candidate": "Candidate"}

    out = []
    p = out.append
    p("# Class-AB screen measurements\n")
    p("Generated by `report.py` from the committed records named in `records.json`; no number is hand-transcribed. "
      "Slew in V/µs. Standard and ICMR-contained steps are separate stimuli. A dash marks a missing or failed "
      "measurement.\n")
    p("| DUT | Fleet record | Purpose | Runner klt | Simulator |")
    p("|---|---|---|---|---|")
    for name, group in fleet.items():
        for entry, (meta, _) in zip(m[name]["records"], group):
            runners, engines = fleet_environment(meta)
            p(f"| {title[name]} `{meta['dut']['sha256'][7:15]}` | `{meta['record_id']}` | {entry['role']} | "
              f"{', '.join(runners) or '—'} | {', '.join(engines) or '—'} |")
    p(f"\nArchived controls are DR-013 `{arch_base_meta['record_id']}` and `{c['archived']['icmr_aware']}`, "
      f"and DR-012 `{arch_sink_meta['record_id']}`.\n")

    def std(tables, k, edge):
        return _cell(tables["tran_sr"].get(k, {}).get(f"sr_{edge}_v_per_us"))

    p("## Falling slew at the 15 paired points\n")
    p("| Corner / °C / V | DR-013 std archived | DR-013 std fleet | DR-013 ICMR archived | DR-013 ICMR fleet | "
      "DR-012 std archived | DR-012 ICMR fleet | Candidate std | Candidate ICMR fleet |")
    p("|---|---:|---:|---|---|---:|---|---:|---|")
    for k in sorted(expected):
        p(f"| {fmt_point(k)} | " + " | ".join([
            std(grids["DR-013 archived"], k, "fall"), std(grids["canonical"], k, "fall"),
            _icmr_cell(arch_base_diag["tran_sr_icmr"].get(k)), _icmr_cell(grids["canonical"]["tran_sr_icmr"].get(k)),
            std(grids["sink"], k, "fall"), _icmr_cell(grids["sink"]["tran_sr_icmr"].get(k)),
            std(grids["candidate"], k, "fall"), _icmr_cell(grids["candidate"]["tran_sr_icmr"].get(k))]) + " |")

    p("\n## Rising slew at the 15 paired points\n")
    p("| Corner / °C / V | DR-013 std archived | DR-013 std fleet | DR-012 std archived | Candidate std | "
      "Candidate ICMR fleet |")
    p("|---|---:|---:|---:|---:|---|")
    for k in sorted(expected):
        p(f"| {fmt_point(k)} | " + " | ".join([
            std(grids["DR-013 archived"], k, "rise"), std(grids["canonical"], k, "rise"), std(grids["sink"], k, "rise"),
            std(grids["candidate"], k, "rise"),
            _icmr_cell(grids["candidate"]["tran_sr_icmr"].get(k), "rise")]) + " |")

    p("\n## Binding corner per metric\n")
    p("| Metric | " + " | ".join(title.get(d, d) for d in duts) + " |")
    p("|---|" + "---|" * len(duts))
    for label, suffix, col, scale, worst, unit in compare.METRICS:
        p(f"| {label} | " + " | ".join(
            _worst_cell(grids[d], ANALYSIS_OF[suffix], col, scale, worst, unit) for d in duts) + " |")

    p("\n## Ratified rows at their binding corners\n")
    p("Limits are those the fleet envelopes were built with (klt's grading where a request ran, else its committed "
      "request); \"n fail\" counts paired points outside the limit. "
      "A dash means the DUT has no rows for that measurement.\n")
    p("| Graded measurement | " + " | ".join(title.get(d, d) for d in duts) + " |")
    p("|---|" + "---|" * len(duts))
    for name, (row, _a, _col, scale, unit) in GRADED.items():
        symbol = "≥" if "min" in limits[name] else "≤"
        bound = limits[name].get("min", limits[name].get("max")) * scale
        cells = []
        for d in duts:
            g = graded[d][name]
            cells.append("—" if g is None else
                         f"{g['value']:.4g} {UNIT[unit]} @ {fmt_point(g['point'])}" + (f"; {len(g['failing'])} fail"
                                                                                       if g["failing"] else ""))
        p(f"| {MEAS_LABEL[name]} {symbol} {bound:g} {UNIT[unit]} | " + " | ".join(cells) + " |")
    swing = grids["candidate"]["dc_swing"]
    if swing:
        k = compare.worst_point(swing, "vpp_v", min)
        p(f"\nOutput swing carries no numeric limit in the envelopes (the ratified row is a contiguous-run rule); "
          f"the candidate's smallest is {float(swing[k]['vpp_v']):.2f} Vpp @ {fmt_point(k)}.\n")
    control_rows = sum(_number(r.get("iq_a")) is not None for r in grids["canonical"]["ac"].values())
    if control_iq and control_rows < len(expected):
        w = control_iq["worst_case"]
        p(f"\nThe DR-013 fleet control's `ac-iq` companion (klt envelope; the joined table has `Iq` at {control_rows} "
          f"of {len(expected)} points) grades its worst `Iq` as {float(w['value']) * 1e6:.2f} µA @ {w['corner_id']}: "
          f"{control_iq['status']}.\n")

    p("## Rows the candidate misses\n")
    for name, g in cg.items():
        if g is None or not g["failing"]:
            continue
        also = reference(name) and reference(name)["failing"]
        p(f"- {MEAS_LABEL[name]}: {g['value']:.2f} {UNIT[g['unit']]} @ {fmt_point(g['point'])} against "
          f"{g['sense']} {g['limit']:g} {UNIT[g['unit']]} (margin {g['margin']:+.2f}); {len(g['failing'])} of "
          f"{g['points']} points fail, {len(newly_failing(name))} of them not failing in DR-013"
          + (f" (DR-013 fails {len(also)})" if also else "") + ".")
    if absent := [ROW_LABEL[GRADED[n][0]] for n in GRADED if cg[n] is None]:
        p("\nNot gradable on the fleet for the candidate (no rows): " + ", ".join(absent) + ".")

    p("\n## ICMR coverage\n")
    p("| DUT | Points | Covers target window 0.888–1.024 V | Covers 0.73 V | ICMR width min–max (V) |")
    p("|---|---:|---:|---:|---|")
    for d in ("canonical", "sink", "candidate"):
        rows = grids[d]["icmr"]
        widths = sorted(float(r["icmr_width_v"]) for r in rows.values())
        p(f"| {title[d]} | {len(rows)} | "
          f"{sum(r.get('covers_target_window') in ('1', 1) for r in rows.values())} | "
          f"{sum(r.get('covers_0v73') in ('1', 1) for r in rows.values())} | "
          + (f"{widths[0]:.3f}–{widths[-1]:.3f} |" if widths else "— |"))
    p(f"\nThe archived DR-013 diagnostic covers the target window at "
      f"{sum(r.get('covers_target_window') in ('1', 1) for r in arch_base_diag['icmr'].values())} of 15 points.\n")

    p("## Quiescent power and its mismatch spread\n")
    populations = {pop: mismatch_record(m["mismatch"][pop], pop)[0] if m["mismatch"][pop] else None
                   for pop in mismatch.POPULATIONS}
    p(f"The archived canonical worst case is {canon_worst_uw:.2f} µW @ {fmt_point(canon_worst_point)}; the "
      f"`Iq` budget of {IQ_BUDGET_A * 1e6:g} µA gives the ratified row figure {ROW_FIGURE_UW:.2f} µW at "
      f"{ROW_SUPPLY_V:g} V. \"Power-neutral\" means no higher than the canonical worst case. "
      + (f"With finite power at {len(cand_pq)} of {len(expected)} paired points, the highest measured candidate "
         f"power is {cand_worst_uw:.2f} µW @ {cand_worst} "
         f"({_signed(power_cost(cand_worst_uw, ROW_FIGURE_UW, canon_worst_uw)[0])} µW against the canonical worst "
         f"case, {_signed(power_cost(cand_worst_uw, ROW_FIGURE_UW, canon_worst_uw)[1])} µW against the row figure). "
         if cand_worst_uw is not None else
         "The candidate has no measured nominal power on the paired grid. ")
      + "Each population is reported without assigning a tolerance.\n")
    p("| Population | Planned | Successful | Failed | Missing | Railed | Sink current median / p95 / max (µA) | "
      "Supply power median / p95 / max (µW) | Samples above canonical worst | Excess of median vs "
      f"{canon_worst_uw:.2f} / {ROW_FIGURE_UW:.2f} µW | Excess of p95 vs {canon_worst_uw:.2f} / {ROW_FIGURE_UW:.2f} µW | "
      f"Excess of max vs {canon_worst_uw:.2f} / {ROW_FIGURE_UW:.2f} µW |")
    p("|---|---:|---:|---:|---:|---:|---|---|---:|---|---|---|")
    for pop in sorted(mismatch.POPULATIONS, key=lambda q: (mismatch.POPULATIONS[q]["temperature_c"], q)):
        label = f"{_pop_label(pop)}, seed {mismatch.POPULATIONS[pop]['seed']}"
        rid = m["mismatch"][pop]
        if not rid:
            p(f"| {label} | {mismatch.N_PLANNED} | — | — | — | — | not submitted | not submitted | — | — | — | — |")
            continue
        meta, rows = mismatch_record(rid, pop)
        if "counts" not in meta:
            p(f"| {label} | {mismatch.N_PLANNED} | 0 | 0 | {mismatch.N_PLANNED} | — | unmeasured ({meta['outcome']}) | "
              "unmeasured | — | — | — | — |")
            continue
        cnt, st = meta["counts"], meta["stats"]
        above = sum(float(r["pq_uw"]) > canon_worst_uw for r in rows if r["ok"] == "True")
        trip = lambda col: " / ".join("unmeasured" if st[col][q] is None else f"{st[col][q]:.2f}"  # noqa: E731
                                      for q in ("median", "p95", "max"))
        excess = lambda stat: " / ".join(  # noqa: E731
            "—" if st["pq_uw"][stat] is None
            else _signed(power_cost(st["pq_uw"][stat], ROW_FIGURE_UW, canon_worst_uw)[i]) for i in (0, 1))
        p(f"| {label} `{rid}` | {cnt['planned']} | {cnt['successful']} | {cnt['failed']} | {cnt['missing']} | "
          f"{cnt['railed']} | {trip('i_sink_ua')} | {trip('pq_uw')} | {above} of {cnt['successful']} | "
          f"{excess('median')} | {excess('p95')} | {excess('max')} |")

    p("\n## Carry-forward conditions\n")
    new_points = {n: newly_failing(n) for n in GRADED}
    new_points = {n: k for n, k in new_points.items() if k}
    railed = sum((meta.get("counts") or {}).get("railed", 0) for meta in populations.values() if meta)
    unmeasured = sorted(pop for pop, meta in populations.items() if not meta or "counts" not in meta)
    verdicts = [
        (CONDITIONS[0], candidate_missing == 0, f"{candidate_missing} candidate point(s) have no row, listed below"
         if candidate_missing else f"candidate has 15 rows in each of {', '.join(ANALYSES)}"),
        (CONDITIONS[1], bool(fall) and not fall["failing"],
         "no standard fall slew row" if fall is None else
         f"smallest standard fall slew {fall['value']:.2f} V/µs @ {fmt_point(fall['point'])}; "
         f"{len(fall['failing'])} of {fall['points']} points below {fall['limit']:g} V/µs"),
        (CONDITIONS[2], nominal_power_met(cand_worst_uw, canon_worst_uw, set(cand_pq) == expected),
         "no measured nominal power" if cand_worst_uw is None else
         f"highest measured {cand_worst_uw:.2f} µW @ {cand_worst}; finite power at {len(cand_pq)} of "
         f"{len(expected)} paired points"),
        (CONDITIONS[3], not new_points and railed == 0 and not unmeasured,
         "points failing in the candidate but not in DR-013: "
         + (", ".join(f"{MEAS_LABEL[n]} {len(k)}" for n, k in new_points.items()) or "none")
         + f"; railed mismatch samples: {railed}"
         + (f"; unmeasured populations: {', '.join(unmeasured)}" if unmeasured else "")),
    ]
    for text, met, why in verdicts:
        status = {True: "met", False: "not met", None: "undetermined"}[met]
        p(f"- {status}: {text} ({why}).")
    carried = all(met for _, met, _ in verdicts)
    p("\nCarry forward: " + ("yes, all conditions hold." if carried else
                              "no. At least one condition fails, so the candidate is not carried forward; the "
                              "gaps below are evidence still open, not a pass."))

    p("\n## Replicates and gaps\n")
    for label, a, b, col in (
            ("DR-013 fleet control against its archived standard, fall SR", grids["canonical"]["tran_sr"],
             grids["DR-013 archived"]["tran_sr"], "sr_fall_v_per_us"),
            ("DR-013 fleet control against its archived standard, rise SR", grids["canonical"]["tran_sr"],
             grids["DR-013 archived"]["tran_sr"], "sr_rise_v_per_us"),
            ("DR-012 sink fleet re-measurement against its archived standard, fall SR", sink_diag["tran_sr"],
             grids["sink"]["tran_sr"], "sr_fall_v_per_us"),
            ("Candidate fleet against the pre-fleet local probes, fall SR", grids["candidate"]["tran_sr"],
             {k: v for k, v in local.items()}, "sr_fall_v_per_us"),
            ("Candidate fleet against the pre-fleet local probes, rise SR", grids["candidate"]["tran_sr"],
             {k: v for k, v in local.items()}, "sr_rise_v_per_us")):
        d, n = _max_delta(a, b, col)
        p(f"- {label}: largest absolute difference {'—' if d is None else format(d, '.4g')} V/µs over {n} "
          "common point(s).")
    same = [k for k, r in grids["canonical"]["tran_sr_icmr"].items()
            if r.get("fall_class") == arch_base_diag["tran_sr_icmr"].get(k, {}).get("fall_class")]
    p(f"- DR-013 ICMR-aware fall class, fleet control against the archived diagnostic: {len(same)} of "
      f"{len(grids['canonical']['tran_sr_icmr'])} fleet points agree."
      if grids["canonical"]["tran_sr_icmr"] else
      "- DR-013 ICMR-aware fall class: no fleet point was measured for the control.")
    p("- klt's own grading agrees with the table for every graded measurement that has table rows.")
    jobs = {name: sum(len(meta.get("klt_jobs") or []) for meta, _ in group) for name, group in fleet.items()}
    p(f"- Fleet jobs accepted: candidate {jobs['candidate']}, DR-013 control {jobs['canonical']}, "
      f"DR-012 sink {jobs['sink']}; request errors recorded in the fleet records: {len(request_errors)}.")
    for text in refusals:
        p(f"- Retried request (its campaign recorded no measurement for it): {text}")
    p(f"- Evidence gaps after retries ({len(gaps)} line(s), {candidate_missing} of them candidate points):"
      if gaps else "- Evidence gaps after retries: none.")
    for g in gaps:
        p(f"  - {g}")
    p("- Request errors recorded in the fleet records:")
    for text in request_errors:
        p(f"  - {text}")

    p("\n## Pre-fleet local probes\n")
    p("| Local probe | ng rest → fall (V) | d2 rest → fall (V) | M7 rest → fall (µA) | Rise / fall SR (V/µs) |")
    p("|---|---|---|---|---|")
    for k, v in sorted(local.items()):
        p(f"| {fmt_point(k)} | {v['ng_rest']:.4f} → {v['ng_fall']:.4f} | {v['d2_rest']:.4f} → {v['d2_fall']:.4f} | "
          f"{1e6 * v['sink_rest']:.2f} → {1e6 * v['sink_fall']:.2f} | {v['sr_rise_v_per_us']:.2f} / "
          f"{v['sr_fall_v_per_us']:.2f} |")
    tt = local["tt", 27, 1.8]
    p(f"\nAt TT/27 °C the local AC probe measures {tt['gain_dc_db']:.2f} dB, {tt['gbw_hz'] / 1e6:.2f} MHz, "
      f"{tt['phase_margin_deg']:.2f}° (single point, local ngspice).\n")

    p("## Drawn area\n")
    base_area, candidate_area = (gate_area(path)[1] for path in (
        REPO / arch_base_meta["dut"]["snapshot_path"], CANDIDATE))
    mim, res = passive_areas(CANDIDATE.read_text())
    p(f"Drawn MOS gate area is {base_area:.3f} µm² in the baseline and {candidate_area:.3f} µm² in the candidate "
      f"({candidate_area - base_area:+.3f} µm²). The candidate adds one {mim:.2f} µm² MIM plate and a "
      f"{res:.2f} µm² high-poly resistor body by drawn W × L, excluding contacts, spacing and routing.")
    return "\n".join(out) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--refusals"]:
        for rid in argv[1:]:
            for entry in refusal_entries(rid):
                print(json.dumps(entry))
        return 0
    sys.stdout.write(build(json.loads(MANIFEST.read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
