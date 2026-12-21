#!/usr/bin/env python3
"""Unit tests for the tool-free verdict logic in layout/bin/magic-signoff.py.

Run: python3 -m unittest layout/bin/test_magic_signoff.py
"""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _gds_import import _gds_records, gds_top_labels

_spec = importlib.util.spec_from_file_location("magic_signoff", HERE / "magic-signoff.py")
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)

PINS = ["vdd", "vss", "inn", "inp", "out", "ibias"]


def _summary(drc=0, pins=True, netlist=True, missing_types=(), pad_errors=()):
    return {
        "drc_total": drc,
        "boundary_label_errors": list(pad_errors),
        "missing_expected_types": list(missing_types),
        "magic_types_seen": ["nmos"],
        "netgen": {"pins_matched": pins, "netlists_match_uniquely": netlist},
    }


class SignoffVerdict(unittest.TestCase):
    def test_clean_passes(self):
        self.assertTrue(ms.signoff_clean(_summary(), True))

    def test_pin_mismatch_with_matching_topology_fails(self):
        self.assertFalse(ms.signoff_clean(_summary(pins=False), True))

    def test_wrong_pad_label_with_equivalent_netgen_pins_fails(self):
        self.assertFalse(ms.signoff_clean(_summary(pad_errors=[{"net": "tail"}]), True))

    def test_drc_or_netlist_failure_fails(self):
        self.assertFalse(ms.signoff_clean(_summary(drc=1), True))
        self.assertFalse(ms.signoff_clean(_summary(), False))


class PortDeclarations(unittest.TestCase):
    def test_promotes_exactly_the_declared_pins_in_declared_order(self):
        self.assertEqual(
            ms.port_tcl(PINS),
            'port "vdd" make 1\nport "vss" make 2\nport "inn" make 3\n'
            'port "inp" make 4\nport "out" make 5\nport "ibias" make 6\n',
        )

    def test_tcl_metacharacters_are_literal(self):
        self.assertEqual(
            ms.port_tcl(["data[0]", 'a b;$c"{d}\\e\nf']),
            'port "data\\[0]" make 1\nport "a b;\\$c\\"{d}\\\\e\\nf" make 2\n',
        )

    def test_never_promotes_every_label(self):
        # bare ``port makeall`` also exports internal labels as ports
        self.assertNotIn("makeall", ms.port_tcl(PINS))
        self.assertEqual(ms.port_tcl([]), "")


class PinComparison(unittest.TestCase):
    evidence = HERE.parent / "opamp_core" / "magic-signoff"

    def test_swapped_pin_rows_override_equivalence_for_the_compared_pair(self):
        # Netgen 1.5.133 reports this table when the bias GDS labels are swapped.
        swapped = """\
Subcircuit pins:
Circuit 1: opamp_bias                      |Circuit 2: opamp_bias
-------------------------------------------|-------------------------------------------
ibias                                      |tail **Mismatch**
vss                                        |vss
tail                                       |ibias **Mismatch**
---------------------------------------------------------------------------------------
Cell pin lists are equivalent.
"""
        clean = (HERE.parent / "opamp_bias" / "magic-signoff" / "netgen.out").read_text()
        clean = clean.replace("Circuit 2: opamp_bias", "Circuit 2: bias_ref")
        reports = {"clean first": clean + swapped, "swapped first": swapped + clean}
        for order, report in reports.items():
            with self.subTest(order=order):
                pins = ms.pin_lists_matched(report, "opamp_bias", "opamp_bias")
                self.assertIs(pins, False)
                self.assertFalse(ms.signoff_clean(_summary(pins=pins), True))
                self.assertIs(ms.pin_lists_matched(report, "opamp_bias", "bias_ref"), True)
                self.assertIsNone(ms.pin_lists_matched(report, "bias_ref", "opamp_bias"))

    def test_real_reports_distinguish_equivalent_and_mismatched_pins(self):
        normal = (self.evidence / "netgen.out").read_text()
        control = (self.evidence / "negative-control" / "netgen.out").read_text()
        self.assertIs(ms.pin_lists_matched(normal, "opamp_core", "opamp_core"), True)
        self.assertIs(ms.pin_lists_matched(control, "opamp_core", "opamp_core"), False)
        self.assertIsNone(ms.pin_lists_matched(control, "other_cell", "other_cell"))

    def test_topology_only_report_does_not_prove_a_pin_mismatch(self):
        report = (self.evidence / "negative-control" / "netgen.out").read_text()
        truncated = report.split("Subcircuit pins:", 1)[0]
        self.assertIn("Netlists match uniquely.", truncated)
        pins = ms.pin_lists_matched(truncated, "opamp_core", "opamp_core")
        self.assertIsNone(pins)
        self.assertFalse(ms.control_detected(_summary(pins=pins)))
        self.assertFalse(ms.signoff_clean(_summary(pins=pins), True))


class NegativeControl(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(ms.parse_control("out=oout"), ("out", "oout"))

    def test_parse_rejects_malformed_and_ineffective_controls(self):
        for text in ("out", "=oout", "out=", "out=out", ""):
            with self.assertRaises(ms.BuildError, msg=text):
                ms.parse_control(text)

    def test_detected_only_when_topology_matches_and_pins_differ(self):
        self.assertTrue(ms.control_detected(_summary(pins=False)))
        # a control that breaks the extraction too proves nothing about the pins
        self.assertFalse(ms.control_detected(_summary(pins=False, netlist=False)))
        self.assertFalse(ms.control_detected(_summary()))
        self.assertFalse(ms.control_detected(_summary(pins=False, pad_errors=[{"net": "out"}])))


class BoundaryLabels(unittest.TestCase):
    bias = HERE.parent / "opamp_bias"

    def test_all_committed_cells_have_the_declared_pad_labels(self):
        for path in sorted(HERE.parent.glob("opamp_*/cell.json")):
            with self.subTest(cell=path.parent.name):
                spec = json.loads(path.read_text())
                self.assertEqual(
                    ms.boundary_label_errors(
                        spec, path.parent / f"{spec['cell']}.gds",
                        path.parent / "compose.response.json",
                    ),
                    [],
                )

    def test_child_labels_cannot_supply_a_mislabeled_core_pad(self):
        core = HERE.parent / "opamp_core"
        spec = json.loads((core / "cell.json").read_text())
        data = (core / "opamp_core.gds").read_bytes()
        # Change both top-cell out labels. Child-cell out labels are untouched.
        for xy in ((85750, -26945), (141500, -31790)):
            record = struct.pack(">HHiiHH", 12, 0x1003, *xy, 8, 0x1906)
            original = record + b"out\x00"
            self.assertEqual(data.count(original), 1)
            data = data.replace(original, record + b"oout")

        with tempfile.TemporaryDirectory(prefix="magic-core-pad-test-") as tmp:
            gds = Path(tmp) / "opamp_core.gds"
            gds.write_bytes(data)
            errors = ms.boundary_label_errors(spec, gds, core / "compose.response.json")
            self.assertEqual(errors, [{
                "net": "out", "block": "pin_out", "port": "PAD",
                "layer": 69, "texttype": 5, "x_um": 141.5, "y_um": -31.79,
                "labels": ["oout"],
            }])

    def test_mislabeled_or_missing_bias_pad_fails_despite_duplicate_route_label(self):
        """Change only pin_tail.PAD's TEXT in the real stream, preserving the route."""
        with tempfile.TemporaryDirectory(prefix="magic-pad-test-") as tmp:
            cell = Path(tmp)
            for filename in ("cell.json", "compose.response.json", "opamp_bias.ref.spice"):
                shutil.copyfile(self.bias / filename, cell / filename)
            gds = cell / "opamp_bias.gds"
            original = (self.bias / gds.name).read_bytes()

            # Find the exact TEXT element for the declared tail pad, not the
            # other tail label at (7300, -2200) on the same routing layer.
            pad_element = None
            in_top = False
            text_start = None
            for rectype, start, end in _gds_records(gds, original):
                if rectype == 0x0606:  # STRNAME
                    in_top = original[start:end].rstrip(b"\x00") == b"opamp_bias"
                elif rectype == 0x0700:  # ENDSTR
                    in_top = False
                elif in_top:
                    if rectype == 0x0c00:  # TEXT
                        text_start = start - 4
                        xy = name = None
                    elif text_start is not None:
                        if rectype == 0x1003:  # XY
                            xy = original[start:end]
                        elif rectype == 0x1906:  # STRING
                            name = original[start:end]
                        elif rectype == 0x1100:  # ENDEL
                            if xy == struct.pack(">ii", 15500, -2200) and name == b"tail":
                                pad_element = (text_start, end)
                                break
                            text_start = None
            self.assertIsNotNone(pad_element)
            start, end = pad_element
            text = original[start:end]
            old_string = struct.pack(">HH", 8, 0x1906) + b"tail"
            bad_string = struct.pack(">HH", 10, 0x1906) + b"taill\x00"
            self.assertIn(old_string, text)

            report = (self.bias / "magic-signoff" / "netgen.out").read_text()

            def run_tool(cmd, cwd):
                if cmd[0] == "netgen":
                    (cwd / "netgen.out").write_text(report)
                return "test version"

            def run_magic(cell, tech, cwd, **kwargs):
                (cwd / "opamp_bias.magic.spice").write_text("extraction")
                return "MAGIC_TYPES: nmos ndiff psubdiff poly\nMAGIC_DRC_TOTAL: 0\n"

            with (
                mock.patch.object(
                    ms, "run_klt", return_value={"assets": {"magic": "/magic", "netgen": "/netgen"}}
                ),
                mock.patch.object(ms, "flatten_gds"),
                mock.patch.object(ms, "run", side_effect=run_tool),
                mock.patch.object(ms, "run_magic", side_effect=run_magic),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()) as stderr,
            ):
                for replacement, expected_labels, code in (
                    (text, ["tail"], 0),
                    (text.replace(old_string, bad_string), ["taill"], 3),
                    (text.replace(struct.pack(">HHH", 6, 0x1602, 5),
                                  struct.pack(">HHH", 6, 0x1602, 6)), [], 3),
                    (b"", [], 3),
                ):
                    with self.subTest(labels=expected_labels):
                        gds.write_bytes(original[:start] + replacement + original[end:])
                        _, labels = gds_top_labels(gds, "opamp_bias")
                        self.assertEqual(labels[(69, 5, 7300, -2200)], {"tail"})
                        self.assertEqual(ms.main([str(cell / "cell.json")]), code)
                        summary = json.loads((cell / "magic-signoff" / "magic.json").read_text())
                        self.assertIs(summary["netgen"]["pins_matched"], True)
                        self.assertEqual(summary["drc_total"], 0)
                        errors = summary["boundary_label_errors"]
                        if code:
                            self.assertIn("boundary pad pin_tail.PAD expected 'tail'", stderr.getvalue())
                            self.assertEqual(errors, [{
                                "net": "tail", "block": "pin_tail", "port": "PAD",
                                "layer": 69, "texttype": 5, "x_um": 15.5, "y_um": -2.2,
                                "labels": expected_labels,
                            }])
                        else:
                            self.assertEqual(errors, [])


class MainWiring(unittest.TestCase):
    """``main`` drives ``run_signoff`` with the declared boundary (tools patched)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="magic-signoff-test-")
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.spec = self.dir / "cell.json"
        self.spec.write_text(
            json.dumps(
                {
                    "cell": "c",
                    "pdk": {"variant": "sky130A"},
                    "lvs": {"pins": PINS, "subckt": "c"},
                    "expect": {"magic_types": ["nmos", "ppolyres"]},
                }
            )
        )

    def _main(self, summary, *extra):
        with (
            mock.patch.object(ms, "run_signoff", return_value=(summary, True)) as run,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            code = ms.main([str(self.spec), *extra])
        return code, run

    def test_signoff_promotes_the_declared_pins(self):
        code, run = self._main(_summary())
        self.assertEqual(code, 0)
        run.assert_called_once_with(
            self.spec,
            self.dir / "magic-signoff",
            PINS,
            expect_types="nmos,ppolyres",
        )

    def test_drc_only_failure_exits_3(self):
        code, _ = self._main(_summary(drc=2))
        self.assertEqual(code, 3)

    def test_control_promotes_the_pin_under_the_wrong_name_in_place(self):
        code, run = self._main(_summary(pins=False), "--negative-control", "out=oout")
        self.assertEqual(code, 0)
        self.assertEqual(
            run.call_args.args,
            (self.spec, self.dir / "magic-signoff" / "negative-control",
             ["vdd", "vss", "inn", "inp", "oout", "ibias"]),
        )

    def test_control_without_a_pin_comparison_exits_1(self):
        code, _ = self._main(_summary(pins=None), "--negative-control", "out=oout")
        self.assertEqual(code, 1)

    def test_required_magic_types_are_enforced_in_both_modes(self):
        for extra in ((), ("--negative-control", "out=oout")):
            with self.subTest(extra=extra):
                code, run = self._main(
                    _summary(pins=False if extra else True, missing_types=["metal5"]),
                    "--expect-types", "metal5", *extra,
                )
                self.assertEqual(code, 1)
                self.assertEqual(run.call_args.kwargs["expect_types"], "metal5")

    def test_empty_control_does_not_write_ordinary_evidence(self):
        evidence = self.dir / "magic-signoff"
        evidence.mkdir()
        ordinary = evidence / "magic.json"
        ordinary.write_text("existing evidence")
        with mock.patch.object(ms, "run_signoff") as run:
            with self.assertRaises(ms.BuildError):
                ms.main([str(self.spec), "--negative-control", ""])
        run.assert_not_called()
        self.assertEqual(ordinary.read_text(), "existing evidence")
        self.assertEqual(list(evidence.iterdir()), [ordinary])

    def test_declared_and_replacement_pin_names_reach_tcl_literally(self):
        spec = json.loads(self.spec.read_text())
        spec["lvs"]["pins"] = ["data[0]", "out"]
        self.spec.write_text(json.dumps(spec))
        (self.dir / "c.ref.spice").write_text("reference")

        report = (PinComparison.evidence / "negative-control" / "netgen.out").read_text()
        report = report.replace("opamp_core", "c")

        def run_tool(cmd, cwd):
            if cmd[0] == "netgen":
                (cwd / "netgen.out").write_text(report)
            return "test version"

        def run_magic(cell, tech, cwd, **kwargs):
            (cwd / "c.magic.spice").write_text("extraction")
            return "MAGIC_TYPES: nmos ppolyres\nMAGIC_DRC_TOTAL: 0\n"

        with (
            mock.patch.object(
                ms, "run_klt", return_value={"assets": {"magic": "/magic", "netgen": "/netgen"}}
            ),
            mock.patch.object(ms, "boundary_label_errors", return_value=[]),
            mock.patch.object(ms, "flatten_gds"),
            mock.patch.object(ms, "run", side_effect=run_tool),
            mock.patch.object(ms, "run_magic", side_effect=run_magic) as magic,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()) as stderr,
        ):
            argv = [str(self.spec), "--negative-control", "out=wrong[1]"]
            self.assertEqual(ms.main(argv), 0)
            self.assertEqual(
                magic.call_args.kwargs["pre"],
                'port "data\\[0]" make 1\nport "wrong\\[1]" make 2\n',
            )

            # Exercise the full CLI verdict on a report missing the pin section.
            report = report.split("Subcircuit pins:", 1)[0]
            self.assertEqual(ms.main(argv), 1)
            self.assertIn("no explicit pin comparison verdict", stderr.getvalue())
            evidence = self.dir / "magic-signoff" / "negative-control" / "magic.json"
            self.assertIsNone(json.loads(evidence.read_text())["netgen"]["pins_matched"])

    def test_control_that_passes_the_pin_comparison_exits_1(self):
        code, _ = self._main(_summary(), "--negative-control", "out=oout")
        self.assertEqual(code, 1)

    def test_control_rejects_an_undeclared_pin(self):
        with mock.patch.object(ms, "run_signoff") as run:
            with self.assertRaises(ms.BuildError):
                ms.main([str(self.spec), "--negative-control", "d1=x1"])
        run.assert_not_called()

    def test_missing_declared_boundary_is_an_error(self):
        self.spec.write_text(json.dumps({"cell": "c", "lvs": {}}))
        with self.assertRaises(ms.BuildError):
            ms.main([str(self.spec)])


if __name__ == "__main__":
    unittest.main()
