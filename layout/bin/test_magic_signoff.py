#!/usr/bin/env python3
"""Unit tests for the tool-free verdict logic in layout/bin/magic-signoff.py.

Run: python3 -m unittest layout/bin/test_magic_signoff.py
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_spec = importlib.util.spec_from_file_location("magic_signoff", HERE / "magic-signoff.py")
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)

PINS = ["vdd", "vss", "inn", "inp", "out", "ibias"]


def _summary(drc=0, pins=True, netlist=True):
    return {
        "drc_total": drc,
        "missing_expected_types": [],
        "magic_types_seen": ["nmos"],
        "netgen": {"pins_matched": pins, "netlists_match_uniquely": netlist},
    }


class SignoffVerdict(unittest.TestCase):
    def test_clean_passes(self):
        self.assertTrue(ms.signoff_clean(_summary(), True))

    def test_pin_mismatch_with_matching_topology_fails(self):
        self.assertFalse(ms.signoff_clean(_summary(pins=False), True))

    def test_drc_or_netlist_failure_fails(self):
        self.assertFalse(ms.signoff_clean(_summary(drc=1), True))
        self.assertFalse(ms.signoff_clean(_summary(), False))


class PortDeclarations(unittest.TestCase):
    def test_promotes_exactly_the_declared_pins_in_declared_order(self):
        self.assertEqual(
            ms.port_tcl(PINS),
            "port vdd make 1\nport vss make 2\nport inn make 3\n"
            "port inp make 4\nport out make 5\nport ibias make 6\n",
        )

    def test_never_promotes_every_label(self):
        # bare ``port makeall`` also exports internal labels as ports
        self.assertNotIn("makeall", ms.port_tcl(PINS))
        self.assertEqual(ms.port_tcl([]), "")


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
