#!/usr/bin/env python3
"""Validate / refresh manifests/integrator.json against its cited sources.

Stdlib only, simulator-free.

  integrator_check.py validate [--root DIR]   exit 1 on any disagreement
  integrator_check.py refresh  [--root DIR]   rewrite derived fields only

Derived fields (rewritten by refresh, compared by validate):
  maturity.tier / t1_met / t1_total   <- manifests/sky130-opamp.signoff.json
  top_cell, ports (ordered)           <- design/netlist/opamp_core.spice
Authored fields (never touched): consumers, spec_status, evaluated_at, notes.
Validate also resolves every non-null artifact path against the repo root
(rejecting malformed or root-escaping paths), requires `gds` to be a regular
file, and rejects any `gds` that resolves into layout/opamp_stage1 (a partial
layout, not the full core), including `..` and symlink aliases.

When the manifest carries `area_record`, validate also requires that record's
`gds` to be the manifest's `gds`, its `gds_sha256` to equal the SHA-256 of that
file, and its bbox width x height (rounded to 0.01 um2) to equal both its own
`area_um2` and the manifest's `area_um2`. A re-routed GDS therefore fails the
check until the record is re-measured (`klt stats --format json`). The record path
is confined to the repository root like the other artifact paths. The record's bbox
coordinates themselves are compared with the routed cell by
layout/opamp_core/check_area.py (KLayout), which this stdlib-only check cannot run.

Snapshot semantics: the manifest describes the current checkout. It does not
embed its own resulting commit SHA; `evaluated_at` is a disclosed historical
stamp and is not compared.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
MANIFEST = "manifests/integrator.json"
SIGNOFF = "manifests/sky130-opamp.signoff.json"
PARTIAL_DIR = "layout/opamp_stage1"
GDS_NOTE = (
    "no full-core layout exists yet; a partial stage-1 layout (input pair only) "
    "is in layout/opamp_stage1 and is not the full-core deliverable"
)

_SUBCKT = re.compile(r"^\s*(?:\*\*)?\.subckt\s+(\S+)\s*(.*)$", re.IGNORECASE)


def parse_subckt(text, top=None):
    """Return (name, ports) of the first .subckt (or **.subckt) line, or of
    the one named `top` if given."""
    for line in text.splitlines():
        m = _SUBCKT.match(line)
        if not m:
            continue
        toks = [t for t in m.group(2).split() if "=" not in t]
        if top is None or m.group(1) == top:
            return m.group(1), toks
    return None, []


def _load(root, rel):
    return json.loads((Path(root) / rel).read_text(encoding="utf-8"))


def derive(root):
    so = _load(root, SIGNOFF)
    man = _load(root, MANIFEST)
    net = (Path(root) / man.get("netlist", "design/netlist/opamp_core.spice")).read_text()
    name, ports = parse_subckt(net, man.get("top_cell"))
    return {
        "top_cell": name,
        "ports": ports,
        "maturity.tier": so.get("tier"),
        "maturity.t1_met": so.get("t1_met_count"),
        "maturity.t1_total": so.get("t1_item_count"),
    }


def _get(man, dotted):
    cur = man
    for k in dotted.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def check(root):
    """Return a list of diagnostic strings (empty == consistent)."""
    root = Path(root)
    man = _load(root, MANIFEST)
    errs = []
    for field, expected in derive(root).items():
        actual = _get(man, field)
        if actual != expected:
            errs.append(f"{field}: expected {expected!r} (from source), actual {actual!r}")
    root_r = root.resolve()
    partial_r = (root_r / PARTIAL_DIR).resolve()
    for field in ("netlist", "gds", "maturity.source"):
        p = _get(man, field)
        if p is None:
            continue
        if not isinstance(p, str) or not p.strip() or "\0" in p:
            errs.append(f"{field}: expected non-empty path string, actual {p!r} (malformed)")
            continue
        try:
            res = (root_r / p).resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            errs.append(f"{field}: expected resolvable path, actual {p!r} ({exc})")
            continue
        if not res.is_relative_to(root_r):
            errs.append(f"{field}: expected path inside repository root, actual {p!r} (escapes root)")
            continue
        if field == "gds" and res.is_relative_to(partial_r):
            errs.append(
                f"gds: expected full-core GDS outside {PARTIAL_DIR}/ (partial layout), actual {p!r}"
            )
            continue
        if not res.exists():
            errs.append(f"{field}: expected existing path, actual {p!r} (missing)")
        elif field == "gds" and not res.is_file():
            errs.append(f"gds: expected regular file, actual {p!r} (not a regular file)")
    if man.get("area_record") is not None:
        errs.extend(check_area_record(root, man))
    return errs


def check_area_record(root, man):
    """Diagnostics for the area record cited by `area_record` (empty == consistent)."""
    root = Path(root)
    root_r = root.resolve()
    rel = man["area_record"]
    if not isinstance(rel, str) or not rel.strip() or "\0" in rel:
        return [f"area_record: expected non-empty path string, actual {rel!r} (malformed)"]
    try:
        rec_path = (root_r / rel).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        return [f"area_record: expected resolvable path, actual {rel!r} ({exc})"]
    if not rec_path.is_relative_to(root_r):
        return [f"area_record: expected path inside repository root, actual {rel!r} (escapes root)"]
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"area_record: expected readable JSON at {rel!r} ({exc})"]
    if not isinstance(rec, dict):
        return [f"area_record: expected a JSON object at {rel!r}"]
    errs = []
    if rec.get("gds") != man.get("gds"):
        return [f"area_record.gds: expected {man.get('gds')!r}, actual {rec.get('gds')!r}"]
    # Hash the validated manifest GDS (the path check() already confined to the
    # root), now that the record is known to name it.
    gds_rel = man.get("gds")
    if not isinstance(gds_rel, str) or not gds_rel.strip() or "\0" in gds_rel:
        return errs + [f"area_record.gds: expected manifest gds path string, actual {gds_rel!r}"]
    gds = (root_r / gds_rel).resolve()
    if not gds.is_relative_to(root_r):
        return errs + [f"area_record.gds: expected path inside repository root, actual {gds_rel!r} (escapes root)"]
    if not gds.is_file():
        return errs + [f"area_record.gds: expected existing file, actual {gds_rel!r} (missing)"]
    digest = hashlib.sha256(gds.read_bytes()).hexdigest()
    if rec.get("gds_sha256") != digest:
        errs.append(
            f"area_record.gds_sha256: expected {digest} (sha256 of GDS), actual "
            f"{rec.get('gds_sha256')!r}; re-measure with klt stats and update {rel}"
        )
    bb = rec.get("bbox_um") or {}
    try:
        measured = round((bb["right"] - bb["left"]) * (bb["top"] - bb["bottom"]), 2)
    except (KeyError, TypeError):
        return errs + ["area_record.bbox_um: expected left/right/bottom/top numbers"]
    for where, val in (("area_record.area_um2", rec.get("area_um2")), ("area_um2", man.get("area_um2"))):
        if val != measured:
            errs.append(f"{where}: expected {measured} (bbox width x height), actual {val!r}")
    return errs


def refresh(root):
    root = Path(root)
    path = root / MANIFEST
    man = json.loads(path.read_text())
    d = derive(root)
    man["top_cell"] = d["top_cell"]
    man["ports"] = d["ports"]
    man["maturity"]["tier"] = d["maturity.tier"]
    man["maturity"]["t1_met"] = d["maturity.t1_met"]
    man["maturity"]["t1_total"] = d["maturity.t1_total"]
    if man.get("gds") is None:
        man["gds_note"] = GDS_NOTE
    out = json.dumps(man, indent=2, ensure_ascii=False)
    # keep the ports list on one line (matches the authored layout)
    out = re.sub(
        r'"ports": \[([^\]]*)\]',
        lambda m: '"ports": [' + ", ".join(t.strip() for t in m.group(1).split(",")) + "]",
        out,
    )
    path.write_text(out + "\n", encoding="utf-8")
    return man


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["validate", "refresh"])
    ap.add_argument("--root", default=str(REPO))
    a = ap.parse_args(argv)
    if a.mode == "refresh":
        refresh(a.root)
        print(f"refreshed {MANIFEST}")
        return 0
    errs = check(a.root)
    for e in errs:
        print(f"FAIL {MANIFEST} {e}")
    if not errs:
        print(f"OK {MANIFEST} agrees with cited sources")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
