#!/usr/bin/env python3
"""Check spec/target-spec.md section 2 measured figures against committed records.

Stdlib only, simulator-free, report-only (never rewrites the spec or records).

  spec_figures_check.py validate [--root DIR]   exit 1 on any disagreement

For each figure in manifests/spec-section2-figures.json it recomputes the
worst case (min/max over the record's matrix), checks the value and binding
point against the mapping, and checks the spec text. A figure names one CSV
column with `key` or several with `keys`. For several columns, the same
reduction selects the value at each point and then the extremum over points.

Spec-side checks are scoped to the one section 2 table row whose first cell
starts with the mapping's `row_match` (default: `row`):
  - every `printed` string must occur in that row exactly as many times as it
    is listed (list a string twice if the row prints it twice);
  - every copy of the figure's number in that row must lie inside a matched
    `printed` occurrence, so no stray or hand-edited copy goes unaccounted;
  - the binding corner `at`, rendered as the spec prints it (e.g.
    "SS / \u221240 \u00b0C"), must appear in at least one `printed` string;
  - when `at.supply_v` (binding supply, volts) is set, any printed string
    that renders the corner followed by a voltage ("FF / 125 \u00b0C / 1.98 V")
    must print exactly that voltage; `print_supply: true` requires it;
  - the record id must be cited in that row;
  - `expected`/`tol` must agree with the number and precision printed in
    `printed[0]`, so the mapping cannot drift from its own text.
Copies of a figure outside the table rows (e.g. a section 2 summary paragraph)
are not covered. It also verifies every record id cited anywhere in section 2
exists under sim/*/records/.

Binding point: `at` carries the numeric binding supply `supply_v` (required for
matrix figures) and is compared, via the matrix's `supply_key`, with the row
that attains the extremum. Tie policy: all rows equal to the extremum (relative
1e-9) are valid; the authored point must match one of them, independent of CSV
row order. Diagnostics give the measured and claimed corner/temp/supply.

Matrix completeness: every figure names a `matrix` in the mapping's top-level
`matrices` table. A matrix is authored explicitly (never inferred from the CSV)
as either `points` (exact list of {corner, temp_c, <supply_key>}) or `axes`
(`corner` list, `temp_c` list) plus `supply` and optional `exclude`. `supply`
is either {"mode": "paired_with_corner", "by_corner": {corner: volts}}, the
repo's methodology (supply moves with the process corner, not an independent
sweep), or {"mode": "cartesian", "values": [...]}. The expected tuple set is
compared, after the figure's `where` filter, with the unique
(corner, temp_c, supply) tuples of the CSV: missing, duplicate and unexpected
points and nonfinite values in any of the figure's columns are errors, with
dataset and point diagnostics. Figures that cite the same matrix share one
validation.
The point identity itself (strip + reject a blank corner, reject a nonfinite
temp/supply, round to 6) and the per-row validation come from
sim/lib/point_identity.py, shared with
sim/opamp-characterization/variants/{compare,sink_bias_report}.py so this gate
and the report generators cannot disagree about a committed row (issue #291).
A row with a blank/whitespace-padded corner or a nonfinite identity field is
reported as a malformed row, not as an unexpected point.

Campaign figures (offset Monte Carlo, `campaign_figures` in the mapping):
statistics that live in a committed campaign summary JSON rather than a PVT
CSV (sim/offset-capability, issue #85). Each entry names the summary
(`campaign_json`), the per-corner `key` (e.g. sigma_v), a `reduce` (min/max)
over the authored `corners`, a `scale` to the printed unit, and the same
`expected`/`tol`/`at`/`printed`/`row_match` text rules as above. `at` is
the binding corner and, since the campaign ran at one temperature, its
`temp_c` must equal the summary's `temp_c`. Also checked: the summary's
corner set equals the authored `corners`, every corner has n_ok ==
n_requested == `n_per_corner` and n_failed == 0, and the cited
`record_md` file is linked from the row. For a PVT campaign, `campaign_plan`
supplies the archived DUT and the expected grid. Its summary must name that
DUT, pass its independent control, and have every draw at every grid point.

DUT scope and provenance (issue #186): every figure and campaign figure
declares `scope`, either "current" or "historical", plus a `scope_text`
phrase that must occur in the cited table row within SCOPE_WINDOW characters
before the first occurrence of `printed[0]`, so a JSON annotation alone cannot
hide a current-design claim in prose:
  - "current": the cited record's `dut` block must verify (snapshot present,
    hash intact, via sim/lib/dut_identity.verify_record_dut) AND equal the
    canonical design/netlist/opamp_core.spice (dut_identity.check_current). A
    numerically correct record for a different DUT, a missing/corrupt snapshot
    or a record with no `dut` block fails. The `scope_text` must say "current"
    and neither it nor the window before the figure may contain a historical
    word (`historical_words`, default HISTORICAL_WORDS).
  - "historical": needs a non-empty `historical_reason`, and its `scope_text`
    must contain a historical word (e.g. "superseded DR-002 sizing",
    "previous DUT"). A record with a `dut` block still has its identity
    verified; a record without one is legacy and the entry must say
    `"legacy_unverified": true` (never inferred from the Git SHA or today's
    netlist). Historical entries claim nothing about the current design.

Coverage (first increment): gain, GBW, phase margin, rise/fall slew, swing,
quiescent power, CMRR at both common-mode points and ICMR width/edges, all as
current-design figures on the DR-013 canonical records, plus the superseded
DR-002 gain and GBW worst cases (legacy record 20260916-032327-edc9f22) as
historical comparisons and the DR-007 offset Monte Carlo campaign as historical
evidence on the previous DUT. Not mapped: the ICMR low/high edge of the
narrowest window (needs a row-select key), other superseded-sizing figures,
and ranges.
"""
import argparse
import csv
import json
import math
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "sim" / "lib"))
from point_identity import IDENTITY_EXC, norm_corner, norm_num, validate_rows  # noqa: E402
from spice_harness import DIRTY_MARK, UNPUSHED_MARK  # noqa: E402

MAPPING = "manifests/spec-section2-figures.json"
SPEC = "spec/target-spec.md"
RECORDS_GLOB = "sim/*/records"
ID_RE = re.compile(
    r"\b\d{8}-\d{6}-[0-9a-f]{7,40}"
    rf"(?:{re.escape(UNPUSHED_MARK)})?(?:{re.escape(DIRTY_MARK)})?(?:-[0-9a-f]{{6}})?\b")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
OPAMP_RECORDS = "sim/opamp-characterization/records"
SCOPES = ("current", "historical")
SCOPE_WINDOW = 600
HISTORICAL_WORDS = ("superseded", "historical", "previous dut", "prior record", "prior grid", "prior sizing")


def _dut_identity():
    mod = sys.modules.get("dut_identity")
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("dut_identity", REPO / "sim" / "lib" / "dut_identity.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["dut_identity"] = mod
        spec.loader.exec_module(mod)
    return mod


def section2(text):
    m = re.search(r"^## 2\. .*$", text, re.M)
    if not m:
        raise ValueError("no '## 2.' heading in spec")
    n = re.search(r"^## ", text[m.end():], re.M)
    return text[m.end(): m.end() + n.start()] if n else text[m.end():]


def table_rows(spec2, prefix):
    """Section 2 table rows whose first cell starts with `prefix`."""
    out = []
    for line in spec2.splitlines():
        cells = line.split("|")
        if line.startswith("|") and len(cells) > 2 and cells[1].strip().startswith(prefix):
            out.append(line)
    return out


def corner_text(at):
    t = float(at["temp_c"])
    t = f"{t:g}".replace("-", "\u2212")
    return f"{at['corner'].upper()} / {t} \u00b0C"


def occurrences(hay, needle):
    i, out = 0, []
    while needle and (j := hay.find(needle, i)) >= 0:
        out.append((j, j + len(needle)))
        i = j + len(needle)
    return out


def check_text(name, fig, row):
    errs = []
    printed = fig["printed"]
    if not printed:
        return [f"{name}: mapping lists no printed text"]
    m = NUM_RE.search(printed[0])
    if not m:
        return [f"{name}: printed[0] {printed[0]!r} contains no number"]
    num = m.group(0)
    if not math.isclose(float(num), fig["expected"], rel_tol=0, abs_tol=1e-12):
        errs.append(f"{name}: mapping expected {fig['expected']} disagrees with printed {num!r}")
    dec = len(num.split(".")[1]) if "." in num else 0
    if not math.isclose(fig["tol"], 0.5 * 10 ** -dec, rel_tol=1e-9):
        errs.append(f"{name}: mapping tol {fig['tol']} is not half the printed precision of {num!r}")
    spans = []
    for s in sorted(set(printed)):
        occ = occurrences(row, s)
        want = printed.count(s)
        if len(occ) != want:
            errs.append(f"{name}: printed {s!r} occurs {len(occ)}x in its section 2 row, mapping lists {want}x")
        spans += occ
    for n in re.finditer(rf"(?<![\d.]){re.escape(num)}(?!\d)", row):
        if not any(a <= n.start() and n.end() <= b for a, b in spans):
            ctx = row[max(0, n.start() - 30): n.end() + 30]
            errs.append(f"{name}: copy of {num} in its section 2 row not covered by any printed string: ...{ctx}...")
    ct = corner_text(fig["at"])
    if not any(ct in s for s in printed):
        errs.append(f"{name}: binding corner {ct!r} does not appear in any printed string")
    return errs + check_supply_text(name, fig, printed)


def hist_words(mapping):
    return tuple(w.lower() for w in mapping.get("historical_words", HISTORICAL_WORDS))


def check_scope_text(name, fig, row, words):
    """Bind the declared scope to the cited table-row prose."""
    scope, st = fig.get("scope"), fig.get("scope_text")
    if scope not in SCOPES:
        return [f"{name}: scope must be one of {SCOPES}, got {scope!r}"]
    if not isinstance(st, str) or not st.strip():
        return [f"{name}: scope {scope!r} needs a non-empty scope_text that appears in its section 2 row"]
    errs = []
    st_hist = [w for w in words if w in st.lower()]
    if scope == "historical":
        if not str(fig.get("historical_reason", "")).strip():
            errs.append(f"{name}: historical scope needs a non-empty historical_reason")
        if not st_hist:
            errs.append(f"{name}: historical scope_text {st!r} contains no historical word {list(words)}")
    elif st_hist or "current" not in st.lower():
        errs.append(f"{name}: current scope_text {st!r} must say 'current' and contain no historical word")
    pos = row.find(fig["printed"][0]) if fig.get("printed") else -1
    if pos < 0:
        return errs  # check_text already reports the missing printed text
    window = row[max(0, pos - SCOPE_WINDOW): pos]
    if st not in window:
        errs.append(f"{name}: scope_text {st!r} does not occur within {SCOPE_WINDOW} characters before "
                    f"{fig['printed'][0]!r} in its section 2 row")
    elif scope == "current":
        hit = [w for w in words if w in window.lower()]
        if hit:
            errs.append(f"{name}: declared current-design but its section 2 prose describes it as "
                        f"historical (found {hit} before the figure)")
    return errs


def check_provenance(root, name, fig, rec_path):
    """DUT identity of the record behind a figure, per its declared scope."""
    scope = fig.get("scope")
    if scope not in SCOPES:
        return []  # reported by check_scope_text
    root = Path(root)
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        if not isinstance(rec, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        return [f"{name}: cannot read record {rec_path.name} for DUT identity: {e}"]
    di = _dut_identity()
    try:
        state, problems = di.verify_record_dut(rec, root)
        stale = di.check_current(rec, root) if scope == "current" and state == di.VERIFIED else []
    except (AttributeError, TypeError, OSError) as e:
        return [f"{name}: record {rec_path.name} has an unusable dut block: {e!r}"]
    errs = [f"{name}: {p}" for p in problems + stale]
    legacy = fig.get("legacy_unverified") is True
    if state == di.UNVERIFIED:
        if scope == "current":
            errs.append(f"{name}: declared current-design but {rec_path.name} has no verified `dut` block "
                        f"(legacy record); cite a record for the canonical DUT or mark the figure historical")
        elif not legacy:
            errs.append(f"{name}: {rec_path.name} has no `dut` block; a historical figure on it must set "
                        f"\"legacy_unverified\": true")
    elif legacy:
        errs.append(f"{name}: legacy_unverified is set but {rec_path.name} carries a `dut` block")
    return errs


def _campaign_variants(d, rid, ext):
    """`<rid>-<campaign><ext>` files in `d` -- the spelling a campaign runner
    writes when it writes no bare `<rid><ext>` at all (the PSRR/noise campaign
    writes only `<rid>-psrr-noise.json`). The campaign tag carries no dot, which
    excludes the raw per-bench `klt sim` siblings (`<rid>-<bench>.klt.json`,
    `<rid>-<bench>.request.json`): those are replay envelopes, not the record's
    own metadata, and several of them share one record id."""
    out = []
    for q in sorted(d.glob(f"{rid}-*{ext}")):
        # A six-hex run token belongs to the record ID, before the campaign.
        record_id = ID_RE.match(q.name)
        if record_id is None or record_id.group() != rid:
            continue
        tag = q.name[len(rid) + 1: -len(ext)]
        if q.is_file() and tag and "." not in tag:
            out.append(q)
    return out


def resolve_record(root, rid, exts=(".json", ".md"), dirs=None):
    """(path, error) of the record file behind a cited record id.

    Accepts a bare `<rid><ext>` first, else a *unique* `<rid>-<campaign><ext>`.
    JSON and Markdown files with the same stem in one directory describe one
    record. `(None, None)` means no record file exists for the id at all.
    """
    root = Path(root)
    search = [root / d for d in dirs] if dirs is not None else sorted(root.glob(RECORDS_GLOB))
    bare = (d / f"{rid}{ext}" for d in search for ext in exts)
    hits = [path for path in bare if path.is_file()]
    if not hits:
        for d in search:
            for ext in exts:
                hits.extend(_campaign_variants(d, rid, ext))
    records = {path.with_suffix("") for path in hits}
    if len(records) > 1:
        paths = ", ".join(str(path.relative_to(root)) for path in sorted(hits))
        return None, f"record id {rid} resolves ambiguously to {len(records)} records: {paths}"
    return (hits[0] if hits else None), None


def filtered(fig, rows):
    for k, v in fig.get("where", {}).items():
        rows = [r for r in rows if r.get(k) == v]
    return rows


def _fmt(t):
    return f"{t[0]}/{t[1]:g} C/{t[2]:g} V"


def expected_points(m):
    """Authored expected set of (corner, temp_c, supply) tuples for a matrix."""
    sk = m.get("supply_key", "vdd_v")
    if "points" in m:
        if "axes" in m:
            raise ValueError("matrix gives both points and axes")
        pts = [(norm_corner(p["corner"]), norm_num(p["temp_c"]), norm_num(p[sk])) for p in m["points"]]
        if len(set(pts)) != len(pts):
            raise ValueError("matrix points contain duplicates")
        return set(pts)
    axes, sup = m["axes"], m["supply"]
    if sup["mode"] == "paired_with_corner":
        by = sup["by_corner"]
        if set(by) != set(axes["corner"]):
            raise ValueError("supply.by_corner keys must equal axes.corner")
        pts = [(norm_corner(c), norm_num(t), norm_num(by[c]))
               for c in axes["corner"] for t in axes["temp_c"]]
    elif sup["mode"] == "cartesian":
        pts = [(norm_corner(c), norm_num(t), norm_num(v))
               for c in axes["corner"] for t in axes["temp_c"] for v in sup["values"]]
    else:
        raise ValueError(f"unknown supply mode {sup['mode']!r}")
    if len(set(pts)) != len(pts):
        raise ValueError("matrix axes contain repeated values")
    pts = set(pts)
    for ex in m.get("exclude", []):
        hit = {p for p in pts if p[0] == norm_corner(ex["corner"]) and p[1] == norm_num(ex["temp_c"])
               and (sk not in ex or p[2] == norm_num(ex[sk]))}
        if not hit:
            raise ValueError(f"exclusion {ex} matches no expected point")
        pts -= hit
    return pts


def check_matrix(name, m, rows, keys):
    """Errors for one matrix against its (already filtered) rows.

    Row identity/validation is point_identity.validate_rows; the `want`/`seen`
    set arithmetic below is this mapping's own and stays here.
    """
    sk = m.get("supply_key", "vdd_v")
    try:
        want = expected_points(m)
    except (KeyError, TypeError, ValueError) as e:
        return [f"matrix {name}: bad matrix definition: {e!r}"]
    v = validate_rows(rows, keys, f"matrix {name}", sk, _fmt)
    errs = list(v.errors)
    for t in sorted(want - set(v.seen)):
        errs.append(f"matrix {name}: missing expected point {_fmt(t)}")
    for t in sorted(set(v.seen) - want):
        errs.append(f"matrix {name}: unexpected point {_fmt(t)}")
    errs += v.duplicate_errors
    return errs


def figure_keys(fig):
    return fig["keys"] if "keys" in fig else (fig["key"],)


def worst(fig, rows, supply_key="vdd_v"):
    """(extremum, tied rows, n). Tied rows all attain the extremum (nonfinite
    values are ignored here; the matrix check reports them), sorted by
    (corner, temp_c, supply) so the result never depends on CSV row order."""
    rows = filtered(fig, rows)
    if not rows:
        raise ValueError("no rows after filter")
    keys = figure_keys(fig)
    pick = min if fig["reduce"] == "min" else max
    fin = []
    for r in rows:
        values = []
        for key in keys:
            try:
                v = float(r[key])
            except (TypeError, ValueError):
                continue
            if math.isfinite(v):
                values.append(v)
        if values:
            fin.append((pick(values), r))
    if not fin:
        raise ValueError(f"no finite values in {', '.join(keys)}")
    ext = pick(v for v, _ in fin)
    tied = [r for v, r in fin if math.isclose(v, ext, rel_tol=1e-9, abs_tol=1e-12)]
    try:
        tied.sort(key=lambda r: (r["corner"], float(r["temp_c"]), float(r.get(supply_key) or "nan")))
    except (KeyError, TypeError, ValueError):
        pass
    return ext * fig.get("scale", 1.0), tied, len(rows)


SUPPLY_RE = r"\s*/\s*(\d+(?:\.\d+)?)\s*V\b"


def check_supply_text(name, fig, printed):
    """Validate the numeric binding supply `at.supply_v` against printed text.

    A printed string that renders the binding corner followed by a voltage
    ("FF / 125 \u00b0C / 1.98 V") must print exactly `supply_v`. Figures that
    print no voltage after the corner keep their text unchanged unless the
    mapping sets `print_supply: true`, which requires that rendering.
    """
    sv = fig["at"].get("supply_v")
    if sv is None:
        return []
    errs, ct, found = [], corner_text(fig["at"]), False
    for s in printed:
        for m in re.finditer(re.escape(ct) + SUPPLY_RE, s):
            found = True
            if not math.isclose(float(m.group(1)), float(sv), rel_tol=0, abs_tol=1e-9):
                errs.append(f"{name}: printed supply {m.group(1)} V in {s!r} != mapping at.supply_v {sv} V")
    if fig.get("print_supply") and not found:
        errs.append(f"{name}: print_supply set but no printed string renders '{ct} / {float(sv):g} V'")
    return errs


def check_figure_matrix(name, fig, matrices, allrows, figures, checked):
    mname = fig.get("matrix")
    m = matrices.get(mname)
    if m is None:
        return [f"{name}: no authored matrix {mname!r} in mapping `matrices`"]
    errs = []
    for k in ("record", "csv"):
        if m.get(k) != fig[k]:
            errs.append(f"{name}: matrix {mname} {k} {m.get(k)!r} != figure {k} {fig[k]!r}")
    if m.get("where", {}) != fig.get("where", {}):
        errs.append(f"{name}: matrix {mname} where {m.get('where', {})} != figure where {fig.get('where', {})}")
    if mname in checked:
        return errs
    checked.add(mname)
    keys = sorted({key for f in figures if f.get("matrix") == mname for key in figure_keys(f)})
    ds = f"{m.get('record')}-{m.get('csv')}" + (f" where {m['where']}" if m.get("where") else "")
    return errs + [e.replace(f"matrix {mname}:", f"matrix {mname} [{ds}]:", 1)
                   for e in check_matrix(mname, m, filtered(m, allrows), keys)]


def check(root):
    root = Path(root)
    errs = []
    try:
        spec2 = section2((root / SPEC).read_text(encoding="utf-8"))
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"cannot load inputs: {e}"]
    for rid in sorted(set(ID_RE.findall(spec2))):
        rid_path, rid_err = resolve_record(root, rid)
        if rid_err:
            errs.append(f"section 2: {rid_err}")
        elif rid_path is None:
            errs.append(f"section 2 cites record {rid} which does not exist under {RECORDS_GLOB}")
    matrices = mapping.get("matrices", {})
    checked = set()
    for fig in mapping["figures"]:
        name = fig["row"]
        rows = table_rows(spec2, fig.get("row_match", name))
        if len(rows) != 1:
            errs.append(f"{name}: expected exactly one section 2 table row starting "
                        f"{fig.get('row_match', name)!r}, found {len(rows)}")
        else:
            errs += check_text(name, fig, rows[0])
            errs += check_scope_text(name, fig, rows[0], hist_words(mapping))
            if fig["record"] not in ID_RE.findall(rows[0]):
                errs.append(f"{name}: record {fig['record']} is not cited in its section 2 row")
        rec_path, rec_err = resolve_record(root, fig["record"], exts=(".json",), dirs=(OPAMP_RECORDS,))
        if rec_err:
            errs.append(f"{name}: {rec_err}")
        else:
            # Fall back to the bare spelling when nothing resolved, so a missing
            # record still reports check_provenance's "cannot read record" error.
            errs += check_provenance(root, name, fig,
                                     rec_path or root / OPAMP_RECORDS / f"{fig['record']}.json")
        path = root / OPAMP_RECORDS / f"{fig['record']}-{fig['csv']}.csv"
        if not path.is_file():
            errs.append(f"{name}: record CSV missing: {path.relative_to(root)}")
            continue
        try:
            with path.open(newline="", encoding="utf-8") as f:
                allrows = list(csv.DictReader(f))
            errs += check_figure_matrix(name, fig, matrices, allrows, mapping["figures"], checked)
            m = matrices.get(fig.get("matrix"))
            sk = (m or {}).get("supply_key", "vdd_v")
            val, tied, n = worst(fig, allrows, sk)
        except (KeyError, ValueError) as e:
            errs.append(f"{name}: cannot recompute from {path.name}: {e!r}")
            continue
        if abs(val - fig["expected"]) > fig["tol"]:
            errs.append(
                f"{name}: recomputed {fig['reduce']} {', '.join(figure_keys(fig))} = {val:.6g} {fig['unit']}, "
                f"spec states {fig['expected']} (tol {fig['tol']})"
            )
        errs += check_binding(name, fig, tied, sk, m is not None)
    errs += check_campaign_figures(root, spec2, mapping)
    return errs


def check_binding(name, fig, tied, sk, has_matrix):
    """The authored binding point must attain the extremum.

    Tie policy: every row equal to the extremum (relative 1e-9) is a valid
    binding point; the authored `at` passes if it matches any of them, so the
    result is independent of CSV row order. `at.supply_v` is required for
    matrix figures and compared with the row's supply column (`supply_key`).

    Corner and temperature compare under the shared point identity
    (`norm_corner`, `norm_num`), the same one matrix coverage keys on, so a row
    the matrix accepts never fails binding on its spelling (issue #490). A tied
    row with an unusable identity (already reported by the matrix check) is
    never a hit.
    """
    at = fig["at"]
    sv = at.get("supply_v")
    if has_matrix and sv is None:
        return [f"{name}: mapping at.supply_v (binding supply, volts) is required for matrix figures"]
    try:
        ac, at_t = norm_corner(at["corner"]), norm_num(at["temp_c"])
    except IDENTITY_EXC as e:
        return [f"{name}: invalid mapping at.corner or at.temp_c: {e}"]

    def supply(r):
        try:
            return float(r[sk])
        except (KeyError, TypeError, ValueError):
            return None

    def same_point(r):
        try:
            return norm_corner(r["corner"]) == ac and norm_num(r["temp_c"]) == at_t
        except IDENTITY_EXC:
            return False

    def hit(r):
        s = supply(r)
        return (same_point(r)
                and (sv is None or (s is not None and math.isclose(s, float(sv), rel_tol=0, abs_tol=1e-6))))

    if any(hit(r) for r in tied):
        return []
    meas = ", ".join(f"{r['corner']}/{r['temp_c']} C/{r.get(sk)} V" for r in tied)
    claimed = f"{at['corner']}/{at['temp_c']} C" + (f"/{sv} V" if sv is not None else "")
    return [f"{name}: binding corner is {meas} (measured {sk}), mapping says {claimed} (claimed)"
            + (f"; measured supply {tied[0].get(sk)} V != claimed supply {sv} V"
               if sv is not None and len(tied) == 1 and same_point(tied[0]) else "")]


def campaign_rows(root, name, fig, data):
    """Adapt both offset summary formats to the same extremum and binding checks."""
    if "campaign_plan" not in fig:
        corners = data["corners"]
        if set(corners) != set(fig["corners"]):
            raise ValueError(f"campaign corners {sorted(corners)} != authored {sorted(fig['corners'])}")
        return [dict(st, corner=c, temp_c=data["temp_c"]) for c, st in corners.items()], []

    plan = json.loads((root / fig["campaign_plan"]).read_text(encoding="utf-8"))
    if data["campaign"] != plan["campaign"] or data["dut_sha256"] != plan["dut"]["sha256"]:
        raise ValueError("campaign label or DUT hash differs from the cited plan")
    if data["n_per_condition"] != plan["n"] or plan["n"] != fig["n_per_corner"]:
        raise ValueError("sample count differs from the cited plan or mapping")
    if not data["worst"] or not data["control"] or data["control"]["pass"] is not True:
        raise ValueError("no overall bound with a passing reproducibility control")
    points = [dict(c, corner=c["process"], temp_c=c["temperature_c"]) for c in data["conditions"]]
    matrix = {"axes": {"corner": plan["processes"], "temp_c": plan["temperatures_c"]},
              "supply": {"mode": "cartesian", "values": plan["supplies_v"]}}
    errors = check_matrix(name, matrix, points, figure_keys(fig))
    return points, errors


def check_campaign_figures(root, spec2, mapping):
    errs = []
    for fig in mapping.get("campaign_figures", []):
        name = fig["row"]
        record = root / fig["record_md"]
        summary = root / fig["campaign_json"]
        rows = table_rows(spec2, fig.get("row_match", name))
        if len(rows) != 1:
            errs.append(f"{name}: expected exactly one section 2 table row starting "
                        f"{fig.get('row_match', name)!r}, found {len(rows)}")
        else:
            row = rows[0]
            errs += check_text(name, fig, row)
            errs += check_scope_text(name, fig, row, hist_words(mapping))
            href = os.path.relpath(record, (root / SPEC).parent)
            if href not in re.findall(r"\[[^\]]*\]\(([^)]+)\)", row):
                errs.append(f"{name}: missing link to {href} in its section 2 row")
            citation = row
            if "campaign_plan" in fig and record.is_file():
                citation += record.read_text(encoding="utf-8")
            if summary.name not in citation:
                errs.append(f"{name}: missing citation for {summary.name}")
        if not record.is_file():
            errs.append(f"{name}: cited campaign file missing: {fig['record_md']}")
        errs += check_provenance(root, name, fig, root / fig.get("campaign_plan", fig["campaign_json"]))
        try:
            data = json.loads(summary.read_text(encoding="utf-8"))
            points, errors = campaign_rows(root, name, fig, data)
            errs += errors
            for point in points:
                n = fig["n_per_corner"]
                if not (point["n_requested"] == point["n_ok"] == point.get("n_returned", n) == n
                        and point["n_failed"] == 0):
                    errs.append(f"{name}: corner {point['corner']} has n_ok={point['n_ok']} "
                                f"n_failed={point['n_failed']} of {point['n_requested']}, expected {n} ok / 0 failed")
                if not math.isfinite(float(point[fig["key"]])):
                    raise ValueError(f"nonfinite {fig['key']} at {point['corner']}")
            val, tied, _ = worst(fig, points)
            if "campaign_plan" in fig:
                w = data["worst"]
                if dict(w, corner=w["process"], temp_c=w["temperature_c"]) not in tied:
                    errs.append(f"{name}: saved worst condition does not attain the measured extremum")
        except (OSError, KeyError, TypeError, ValueError) as e:
            errs.append(f"{name}: cannot recompute from {fig['campaign_json']}: {e!r}")
            continue
        if abs(val - fig["expected"]) > fig["tol"]:
            errs.append(f"{name}: recomputed {fig['reduce']} {fig['key']} = {val:.6g} {fig['unit']}, "
                        f"spec states {fig['expected']} (tol {fig['tol']})")
        errs += check_binding(name, fig, tied, "vdd_v", "campaign_plan" in fig)
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["validate"])
    ap.add_argument("--root", default=str(REPO))
    a = ap.parse_args(argv)
    errs = check(a.root)
    for e in errs:
        print(f"FAIL {SPEC} {e}")
    if not errs:
        print(f"OK {SPEC} section 2 figures agree with committed records")
        try:
            m = json.loads((Path(a.root) / MAPPING).read_text(encoding="utf-8"))
            allf = m["figures"] + m.get("campaign_figures", [])
            cur = sum(f["scope"] == "current" for f in allf)
            leg = [f["row"] for f in allf if f.get("legacy_unverified")]
            print(f"NOTE {cur} figure(s) verified against the canonical DUT; "
                  f"{len(allf) - cur} historical, {len(leg)} of them legacy/unverified: {', '.join(leg) or 'none'}")
        except (OSError, ValueError, KeyError):
            pass
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
