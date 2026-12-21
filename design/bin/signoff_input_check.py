#!/usr/bin/env python3
"""Reject stale native layout evidence in a `klt signoff` tier verdict (stdlib only).

Under the pinned `klt`, a native layout report whose own recorded
`provenance.input.content_hash` no longer matches the layout it ran on is
disclosed, never graded: the item stays `met` with `input_verified: false`
beside it. `signoff.yml` byte-compares a fresh render against the
committed record, so regenerating the record after the GDS moves preserves
the passing grade. This checker closes that: every native layout citation
(`extract`, `drc`, `lvs`, `pex`, `erc`) that marks a T1 item `met` must
carry `input_verified: true` -- exactly `true`; `false` (re-hashed and
disagreeing), `null` (nothing re-hashed) and a missing key all fail --
and its `content_hash` must match the GDS published in the integrator
manifest. Both requirements apply to every part of item 11's compound
citation (ERC and LVS).

An `unmet` item is a valid partial T1 result and is never inspected (its
`citation` is null); non-layout kinds (`generic`, attest, sim, yield) are
other steps' business. Malformed input fails rather than passing
vacuously: the root must be an object with an `items` array of objects; a
T1 item needs an integer `id` and a string `status`; a `met` item needs an
object `citation` (and an array `parts`, when present), whose parts are
objects with a string `kind`. Failures aggregate in record order, each
naming the item and the offending report.

Used by .github/workflows/signoff.yml (the committed record, and the fresh
render before the byte-compare) and design/bin/check_ci.py. Exit 0 = every
cited layout input verified against the published GDS, 1 = any failure.

    python3 design/bin/signoff_input_check.py [--signoff PATH] [--root DIR]
"""

import argparse
import json
import os
import sys
from pathlib import Path

from _common import sha256_prefixed

REPO = Path(__file__).resolve().parent.parent.parent
DEFAULT_SIGNOFF = "manifests/sky130-opamp.signoff.json"
INTEGRATOR_MANIFEST = "manifests/integrator.json"

LAYOUT_KINDS = ("extract", "drc", "lvs", "pex", "erc")

REMEDIATION = (
    "Every native layout citation that marks a T1 item met must carry "
    "input_verified: true and match the published GDS. Re-run the producing "
    "klt command on the GDS published in manifests/integrator.json with the "
    "current inputs, commit the fresh report, update the manifest's pinned content_hash, "
    "and regenerate manifests/sky130-opamp.signoff.json in the same PR "
    "(see manifests/README.md)."
)

GLOSS = {
    False: "a report input on disk differs from its recorded hash",
    None: "klt could not verify every report input (check for a missing hash "
    "or a missing, unreadable or untracked input)",
}
NOT_AFFIRMATIVE = "only true is an affirmative input verification"


def _type_name(value):
    return "null" if value is None else type(value).__name__


def _render(value):
    return "null" if value is ... else json.dumps(value, default=repr)


def _report_source(citation):
    for key in ("file", "command"):
        source = citation.get(key)
        if isinstance(source, str) and source:
            return source
    return "<missing file or command>"


def _label(index, item):
    ident = item.get("id")
    if isinstance(ident, int) and not isinstance(ident, bool):
        title = item.get("title")
        if isinstance(title, str) and title:
            return f"item {ident} ({title})"
        return f"item {ident}"
    return f"item #{index}"


def _members(citation):
    """Return (members, error). Each member is (position, part). A present
    `parts` array is authoritative over the primary citation, which only
    mirrors the first part (item 11, klayout-tools #2025)."""
    parts = citation.get("parts")
    if "parts" not in citation:
        return [("", citation)], None
    if not isinstance(parts, list) or not parts:
        return (
            None,
            f"citation.parts must be a non-empty array, got {_type_name(parts)}",
        )
    return [(f"part {i + 1}/{len(parts)} ", p) for i, p in enumerate(parts)], None


def _published_gds(root):
    root = Path(root).resolve()
    manifest = json.loads((root / INTEGRATOR_MANIFEST).read_text(encoding="utf-8"))
    gds = manifest.get("gds") if isinstance(manifest, dict) else None
    if not isinstance(gds, str) or not gds.strip():
        raise ValueError("expected a non-empty 'gds' path")
    path = (root / gds).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(
            f"'gds' must name a regular file inside the checkout, got {gds!r}"
        )
    return gds, sha256_prefixed(path)


def check_record(signoff, root=REPO):
    """Return (checked_count, ok_lines, failures)."""
    try:
        with open(Path(root) / signoff) as handle:
            data = json.load(handle)
    except Exception as exc:
        return 0, [], [f"cannot read signoff record {signoff}: {exc}"]
    if not isinstance(data, dict):
        return (
            0,
            [],
            [
                f"signoff record {signoff}: root must be a JSON object, "
                f"got {_type_name(data)}"
            ],
        )
    if "items" not in data:
        return 0, [], [f"signoff record {signoff}: missing required 'items' array"]
    items = data["items"]
    if not isinstance(items, list):
        return (
            0,
            [],
            [
                f"signoff record {signoff}: 'items' must be an array, "
                f"got {_type_name(items)}"
            ],
        )

    checked, oks, failures = 0, [], []
    gds_path = gds_hash = gds_error = None
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            failures.append(
                f"item #{index}: item must be a JSON object, got {_type_name(item)}"
            )
            continue
        if item.get("tier") != "T1":
            continue
        ident = item.get("id")
        if not isinstance(ident, int) or isinstance(ident, bool):
            failures.append(f"item #{index}: T1 item is missing its integer 'id'")
            continue
        label = _label(index, item)
        status = item.get("status")
        if not isinstance(status, str):
            failures.append(
                f"{label}: 'status' must be a string, got {_type_name(status)}"
            )
            continue
        if status != "met":
            continue
        citation = item.get("citation")
        if not isinstance(citation, dict):
            failures.append(
                f"{label}: a met item needs an object 'citation', got {_type_name(citation)}"
            )
            continue
        members, error = _members(citation)
        if error:
            failures.append(f"{label}: {error}")
            continue
        for position, part in members:
            if not isinstance(part, dict):
                failures.append(
                    f"{label}: {position}citation must be a JSON object, got {_type_name(part)}"
                )
                continue
            kind = part.get("kind")
            if not isinstance(kind, str) or not kind:
                failures.append(
                    f"{label}: {position}citation.kind must be a non-empty string, got {_type_name(kind)}"
                )
                continue
            if kind not in LAYOUT_KINDS:
                continue
            checked += 1
            report = _report_source(part)
            verified = part.get("input_verified", ...)
            head = (
                f"{position}{report} [kind {kind}] input_verified={_render(verified)}"
            )
            if verified is not True:
                failures.append(
                    f"{label}: {head} -- "
                    f"{GLOSS[verified] if verified is False or verified is None else NOT_AFFIRMATIVE}"
                )
                continue
            if gds_hash is None and gds_error is None:
                try:
                    gds_path, gds_hash = _published_gds(root)
                except (OSError, RuntimeError, ValueError) as exc:
                    gds_error = (
                        f"cannot read published GDS from {INTEGRATOR_MANIFEST}: {exc}"
                    )
            content_hash = part.get("content_hash")
            if gds_error is not None:
                failures.append(f"{label}: {head} -- {gds_error}")
            elif content_hash != gds_hash:
                failures.append(
                    f"{label}: {head} -- content_hash={_render(content_hash)} "
                    f"does not match the published GDS {gds_path!r} ({gds_hash})"
                )
            else:
                oks.append(f"{label}: OK {head}")
    return checked, oks, failures


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--signoff",
        default=DEFAULT_SIGNOFF,
        help="klt signoff tier-verdict JSON to check, relative to --root "
        "or absolute (default: %(default)s)",
    )
    ap.add_argument(
        "--root", default=str(REPO), help="repository root (default: this repo)"
    )
    args = ap.parse_args(argv)

    checked, oks, failures = check_record(args.signoff, args.root)
    for line in oks:
        print(line)
    if failures:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else "ERROR: "
        for failure in failures:
            print(prefix + failure, file=sys.stderr)
        print(REMEDIATION, file=sys.stderr)
        return 1
    print(
        f"Met native layout citations with input_verified: true and matching published GDS: {checked}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
