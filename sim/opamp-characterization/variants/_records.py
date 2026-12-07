"""Shared record-loading, point-keying and replicate-merging primitives for the
variants/ report scripts (issue #426). Standard library only.

`sink_bias_report.py` (the bias-margin stage report) and `input-stage/collate.py`
(the icmr-rebias screen) implement one evidence policy between them: read a
record's CSV, key every row by the full (corner, temp_c, vdd_v) tuple owned by
sim/lib/point_identity.py, refuse a key that repeats inside one record, accept
the same key in two distinct records only as a replicate that agrees in every
measured column, select the row listed last, and use a record's rows only once
it is the expected, snapshot-verified DUT. Before this module existed each
script carried its own copy, and the collate copy had drifted from the policy
its own docstring stated: it kept the first-listed row, accepted a record listed
twice as a replicate of itself, and let an unverified record escape as a raw
KeyError.

Each caller keeps its own failure type: pass `exc` (SystemExit for the stage
report, CollateError for the collation) and every refusal is raised as that.
Replicate overlaps are appended to `log` as `{table, key, selected, replicates}`
records; the caller renders them in its own report format.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LIB = REPO / "sim" / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))
import dut_identity  # noqa: E402
from point_identity import IDENTITY_EXC  # noqa: E402

#: Per-run timing, not a measurement: may differ between replicates.
RUN_COLS = frozenset({"elapsed_s"})


class RecordError(ValueError):
    """A record cannot be used as evidence (identity, replicate or DUT failure)."""


def fmt_point(k):
    """House rendering of a point key: TT/27C/1.8V."""
    return f"{k[0].upper()}/{k[1]:g}C/{k[2]:g}V"


def read_csv(records_dir, rid, suffix=None, *, exc=RecordError):
    """Rows of `<rid>[-suffix].csv` under `records_dir`.

    An absent file is "no units", never an error: a record whose every unit
    failed writes none, and the record's own `errors` carry that. A path that
    exists but is not a regular file, or a row with more fields than the header,
    is refused with `exc` naming the path, never read as "no units".
    """
    path = Path(records_dir) / (f"{rid}-{suffix}.csv" if suffix else f"{rid}.csv")
    if not path.exists():
        return []
    if not path.is_file():
        raise exc(f"{rid}: {path} exists but is not a regular file")
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for i, r in enumerate(rows, 1):
        if None in r:
            raise exc(f"{rid}: {path} row {i} has more fields than its header")
    return rows


def no_repeats(ids, where, *, exc=RecordError):
    """A record listed twice is a listing error, never a replicate of itself."""
    seen = set()
    for rid in ids:
        if rid in seen:
            raise exc(f"{where}: record {rid} listed more than once")
        seen.add(rid)


def unique_rows(rows, kfn, where, *, exc=RecordError):
    """Key rows; a key that repeats inside one record is an error, never last-row-wins.

    A row whose measurement key is unusable (blank corner, nonfinite or missing
    temp_c/vdd_v) is refused with its row number, so a malformed row can no
    longer reach a generated table unremarked (issue #291).
    """
    out = {}
    for i, r in enumerate(rows, 1):
        try:
            k = kfn(r)
        except IDENTITY_EXC as e:
            raise exc(f"{where}: row {i} has no usable measurement key: {e!r}")
        if k in out:
            raise exc(f"{where}: duplicate measurement key {k} within one record")
        out[k] = r
    return out


def reconcile(tbl, k, row, rid, where, log, *, exc=RecordError):
    """Replicate-agreement policy for one key seen in a further, distinct record.

    Stores a copy of `row` in `tbl[k]` with `_records` listing every source
    record id in listed order, so the selected row is the one listed last. A key
    already present must agree in every measured column (`_`-prefixed keys and
    RUN_COLS excepted); a conflict is an error, so no silent choice is made.
    Each overlap appends `{table, key, selected, replicates}` to `log`.
    """
    row = dict(row, _records=[rid])
    prev = tbl.get(k)
    if prev is not None:
        cols = sorted(c for c in set(prev) | set(row)
                      if not c.startswith("_") and c not in RUN_COLS and prev.get(c) != row.get(c))
        if cols:
            raise exc(f"{where} {k}: conflicting duplicate between {prev['_records']} and {rid} "
                      f"(columns {cols}); no replay selection is made for conflicting evidence")
        row["_records"] = prev["_records"] + [rid]
        log.append({"table": where, "key": k, "selected": rid, "replicates": list(prev["_records"])})
    tbl[k] = row


def check_dut(rid, meta, expect_sha, repo_root, *, kind=None, tag=None, exc=RecordError):
    """Refuse a record that is not the expected DUT or whose captured snapshot is not intact."""
    sha = (meta.get("dut") or {}).get("sha256")
    if sha != expect_sha:
        raise exc(f"{rid}: DUT hash {sha} != expected {expect_sha}")
    state, problems = dut_identity.verify_record_dut(meta, repo_root)
    if state != dut_identity.VERIFIED or problems:
        raise exc(f"{rid}: DUT snapshot not verified ({state}): {'; '.join(problems)}")
    for field, want in (("kind", kind), ("tag", tag)):
        if want is not None and meta.get(field) != want:
            raise exc(f"{rid}: {field} {meta.get(field)!r} != expected {want!r}")
