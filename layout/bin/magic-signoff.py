#!/usr/bin/env python3
"""Second-opinion signoff of a composed cell with the PDK's own Magic/netgen.

``klt drc --deck sky130`` runs a curated rule subset. Its ``coverage`` block
says which rules ran, and it does not include sky130's implant rules or the
poly endcap rule (``poly.8``). This script checks the same committed GDS
against the open_pdks ``sky130A.tech`` full DRC style (``drc(full)``), then
extracts it with Magic and compares it to the cell's generated LVS
reference with netgen and ``sky130A_setup.tcl``. It is evidence beside the
klt chain, not part of it: ``compose-cell.py --check`` does not run it, and
it writes only under ``<cell>/magic-signoff/``.

The GDS is flattened at the *geometry* level first, with KLayout in batch
mode. Magic interprets layers per cell when it reads a hierarchical stream,
so an implant drawn in a sibling cell would never combine with the
diffusion it covers. Magic would then read every n-diffusion as p-diffusion
and report spurious nwell errors. Magic's own ``gds flatglob`` is no
substitute: on these streams it yields an empty top cell, which then
"passes" DRC vacuously. The script therefore also requires that Magic sees
the expected device types before it trusts a zero count.

The port boundary is the cell's declared ``lvs.pins``. Each pin label is
promoted by name (``port <pin> make <index>``) before extraction, so the
extracted subcircuit carries exactly the reference's pins. Every other label
stays a label and still names its node: bare ``port makeall`` also exports the
labelled internal nets as ports, and netgen then alters both pin lists to
finish. Before flattening, verify the actual top-cell TEXT at every declared
boundary pad's placed coordinates and layer. This catches a missing or wrong
pad label even if another label on the same net supplies a port. The separate
``--negative-control PIN=WRONG`` exercises netgen's pin-list comparison.

Usage:
    python3 layout/bin/magic-signoff.py layout/opamp_stage1/cell.json
    python3 layout/bin/magic-signoff.py layout/opamp_core/cell.json \\
        --negative-control out=oout
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _klt_common import BuildError, run_klt, write_json  # noqa: E402
from _gds_import import gds_top_labels  # noqa: E402
from _magic_common import flatten_gds, parse_magic_log, run_checked as run, run_magic  # noqa: E402

EXTRACT_TAIL = """\
extract all
ext2spice lvs
ext2spice -o {cell}.magic.spice
"""


def signoff_clean(summary: dict, netgen_match: bool) -> bool:
    """Require clean DRC, valid pad labels, matching topology and equivalent pins."""
    return (
        summary["drc_total"] == 0
        and not summary["boundary_label_errors"]
        and netgen_match
        and summary["netgen"]["pins_matched"] is True
    )


def boundary_label_errors(spec: dict, gds: Path, compose: Path) -> list[dict]:
    """Compare declared pads with actual top-cell labels before flattening.

    The compose response supplies the placed endpoint coordinates and layer
    for each declared (net, block, port); its labelled flag is not evidence
    of the label's presence in the stream being checked.
    """
    declarations = spec.get("pins", [])
    if {pin["net"] for pin in declarations} != set(spec["lvs"]["pins"]):
        raise BuildError("cell.json: pins must cover exactly the declared lvs.pins")
    if not compose.is_file():
        raise BuildError(f"{compose}: missing placed boundary port coordinates")
    ports = json.loads(compose.read_text())["ports"]
    dbu_um, labels = gds_top_labels(gds, spec["cell"])
    errors = []
    for pin in declarations:
        placed = [
            port for port in ports
            if all(port[key] == pin[key] for key in ("net", "block", "port"))
        ]
        if len(placed) != 1:
            raise BuildError(f"{compose}: expected one placed port for {pin}")
        port = placed[0]
        layer = port["layer"]["layer"]
        # Sky130 metal pin labels use TEXTTYPE 5 on the metal's GDS layer.
        x, y = (round(port[axis] / dbu_um) for axis in ("x_um", "y_um"))
        actual = labels.get((layer, 5, x, y), set())
        if actual != {pin["net"]}:
            errors.append({
                **pin,
                "layer": layer,
                "texttype": 5,
                "x_um": port["x_um"],
                "y_um": port["y_um"],
                "labels": sorted(actual),
            })
    return errors


def port_tcl(pins: list[str]) -> str:
    """Tcl promoting exactly *pins* to Magic ports, numbered in declared order.

    ``port <name> make <index>`` addresses a label by name; a declared name
    with no label makes no port and raises no Magic error.
    """
    # Double-quoted Tcl words still substitute backslashes, variables and
    # commands. Escape those characters (and the closing quote) literally.
    escapes = str.maketrans({
        "\\": "\\\\", '"': '\\"', "$": "\\$", "[": "\\[",
        "\n": "\\n", "\r": "\\r",
    })
    return "".join(
        f'port "{pin.translate(escapes)}" make {index}\n'
        for index, pin in enumerate(pins, 1)
    )


def parse_control(text: str) -> tuple[str, str]:
    """``PIN=WRONG``: promote boundary pin *PIN* under the name *WRONG*."""
    try:
        pin, wrong = text.split("=", 1)
    except ValueError as exc:
        raise BuildError(f"--negative-control wants PIN=WRONG, got {text!r}") from exc
    if not pin or not wrong:
        raise BuildError(f"--negative-control wants PIN=WRONG, got {text!r}")
    if pin == wrong:
        raise BuildError(f"--negative-control {pin!r} would be promoted as itself")
    return pin, wrong


def pin_lists_matched(report: str, cell: str, reference: str) -> bool | None:
    """Read the requested pair's pin table, or return None for a missing verdict."""
    header = [f"Circuit 1: {cell}", f"Circuit 2: {reference}"]
    altered = f"Cell pin lists for {cell} and {reference} altered to match."
    lines = iter(line.strip() for line in report.splitlines())
    verdict = None
    in_pin_table = False
    for line in lines:
        if line == altered:
            return False
        if line == "Subcircuit pins:":
            columns = next(lines, "").split("|")
            in_pin_table = [column.strip() for column in columns] == header
        elif in_pin_table:
            if "|" in line:
                # Netgen can mark swapped pins here and still summarize them as equivalent.
                if line.endswith(" **Mismatch**"):
                    return False
            elif line.strip("-"):
                if line == "Cell pin lists are equivalent.":
                    verdict = True
                in_pin_table = False
    return verdict


def control_detected(summary: dict) -> bool:
    """Require valid physical pads, matching topology and an explicit pin mismatch."""
    netgen = summary["netgen"]
    return (
        not summary["boundary_label_errors"]
        and netgen["netlists_match_uniquely"] is True
        and netgen["pins_matched"] is False
    )


def run_signoff(
    spec_path: Path, out: Path, ports: list[str], *, expect_types: str
) -> tuple[dict, bool]:
    """DRC, extract and compare the cell; write the evidence to *out*.

    *ports* are the labels promoted to Magic ports, in port order. Returns
    ``(summary, netgen_match)``.
    """
    spec = json.loads(spec_path.read_text())
    cell_dir = spec_path.parent
    cell = spec["cell"]
    variant = spec["pdk"]["variant"]
    gds = cell_dir / f"{cell}.gds"
    pad_errors = boundary_label_errors(spec, gds, cell_dir / "compose.response.json")
    for error in pad_errors:
        print(
            f"error: boundary pad {error['block']}.{error['port']} "
            f"expected {error['net']!r} at ({error['x_um']}, {error['y_um']}) um "
            f"on {error['layer']}/{error['texttype']}; found {error['labels']}",
            file=sys.stderr,
        )

    pdk = run_klt(["pdk", "find", "--pdk", variant], env=dict(os.environ))
    magic_tech = Path(pdk["assets"]["magic"]) / f"{variant}.tech"
    netgen_setup = Path(pdk["assets"]["netgen"]) / f"{variant}_setup.tcl"

    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="magic-signoff-") as tmp:
        tmp_dir = Path(tmp)
        flatten_gds(gds, tmp_dir)
        parsed = parse_magic_log(
            run_magic(
                cell,
                magic_tech,
                tmp_dir,
                pre=port_tcl(ports),
                post=EXTRACT_TAIL.format(cell=cell),
            )
        )
        types = parsed["magic_types_seen"]
        missing = [t for t in expect_types.split(",") if t and t not in types]

        (tmp_dir / "ref.spice").write_text((cell_dir / f"{cell}.ref.spice").read_text())
        netgen_log = run(
            [
                "netgen",
                "-batch",
                "lvs",
                f"{cell}.magic.spice {cell}",
                f"ref.spice {spec['lvs']['subckt']}",
                str(netgen_setup),
                "netgen.out",
            ],
            tmp_dir,
        )
        report = (tmp_dir / "netgen.out").read_text()
        (out / f"{cell}.magic.spice").write_text(
            (tmp_dir / f"{cell}.magic.spice").read_text()
        )
        (out / "netgen.out").write_text(report)
        version = run(["magic", "--version"], tmp_dir).strip()
        netgen_version = re.search(r"Netgen (\S+)", netgen_log)

    netgen_match = (
        "Netlists match uniquely." in report or "Circuits match uniquely." in report
    )
    summary = {
        "schema": "sky130-opamp/magic-signoff/1",
        "gds": f"{cell}.gds",
        "tools": {
            "magic": version,
            "netgen": netgen_version.group(1) if netgen_version else None,
            "pdk": pdk.get("version"),
            "magic_tech": f"{variant}.tech",
            "drc_style": "drc(full)",
            "netgen_setup": netgen_setup.name,
        },
        "boundary_pins": list(ports),
        "boundary_label_errors": pad_errors,
        "magic_types_seen": types,
        "missing_expected_types": missing,
        "drc_total": parsed["drc_total"],
        "drc_by_rule": parsed["drc_by_rule"],
        "netgen": {
            "netlists_match_uniquely": "Netlists match uniquely." in report,
            "pins_matched": pin_lists_matched(report, cell, spec["lvs"]["subckt"]),
            "result_lines": [
                line.strip()
                for line in report.splitlines()
                if "match" in line.lower() and "pin" not in line.lower()
            ][-6:],
        },
    }
    if missing:
        print(
            f"error: expected Magic types missing {missing} -- result would be vacuous",
            file=sys.stderr,
        )
    write_json(out / "magic.json", summary)
    return summary, netgen_match


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", type=Path)
    parser.add_argument(
        "--expect-types",
        default=None,
        help="comma-separated Magic types that must be present (anti-vacuous "
        "guard); default: the cell.json's expect.magic_types, else "
        "nmos,ndiff,psubdiff,poly",
    )
    parser.add_argument(
        "--negative-control",
        metavar="PIN=WRONG",
        help="promote boundary pin PIN under WRONG, a name no label has, and "
        "require netgen to report non-equivalent pin lists (evidence under "
        "<cell>/magic-signoff/negative-control/)",
    )
    args = parser.parse_args(argv)
    spec_path = args.spec.resolve()
    spec = json.loads(spec_path.read_text())
    cell_dir = spec_path.parent
    pins = spec.get("lvs", {}).get("pins")
    if (
        not isinstance(pins, list)
        or not pins
        or not all(isinstance(p, str) for p in pins)
    ):
        raise BuildError(f"{args.spec}: lvs.pins must be a non-empty list of pin names")
    expect_types = args.expect_types or ",".join(
        spec.get("expect", {}).get("magic_types", ["nmos", "ndiff", "psubdiff", "poly"])
    )

    if args.negative_control is not None:
        pin, wrong = parse_control(args.negative_control)
        if pin not in pins:
            raise BuildError(f"--negative-control pin {pin!r} is not a boundary pin")
        summary, _ = run_signoff(
            spec_path,
            cell_dir / "magic-signoff" / "negative-control",
            [wrong if p == pin else p for p in pins],
            expect_types=expect_types,
        )
        if summary["missing_expected_types"] or summary["boundary_label_errors"]:
            return 1
        pins_matched = summary["netgen"]["pins_matched"]
        status = {True: "EQUIVALENT", False: "differ", None: "not compared"}
        print(
            f"negative control {pin} promoted as {wrong}: netgen pin lists "
            f"{status[pins_matched]}"
        )
        if not control_detected(summary):
            if pins_matched is True:
                reason = "MATCHED -- the pin comparison is not discriminating"
            elif pins_matched is None:
                reason = "has no explicit pin comparison verdict"
            else:
                reason = "did not match the topology either"
            print(f"error: negative control {reason}", file=sys.stderr)
            return 1
        return 0

    summary, netgen_match = run_signoff(
        spec_path, cell_dir / "magic-signoff", pins, expect_types=expect_types
    )
    pin_status = {
        True: "pins equivalent", False: "PIN LISTS DIFFER", None: "PIN COMPARISON MISSING",
    }
    print(
        f"magic drc(full): {summary['drc_total']} errors; types seen: "
        f"{' '.join(summary['magic_types_seen'])}; netgen: "
        f"{'match' if netgen_match else 'NO MATCH'} "
        f"({pin_status[summary['netgen']['pins_matched']]})"
    )
    if summary["missing_expected_types"]:
        return 1
    return 0 if signoff_clean(summary, netgen_match) else 3


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
