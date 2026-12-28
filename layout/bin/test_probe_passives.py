#!/usr/bin/env python3
"""Unit tests for the tool-free logic in layout/bin/probe-passives.py.

No klt, Magic or PDK is needed: ``magic_drc`` runs with the KLayout and Magic
processes faked to return canned logs, and ``main --check`` runs with ``build_probe`` and the toolchain check replaced.

Run: python3 -m unittest layout/bin/test_probe_passives.py
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_spec = importlib.util.spec_from_file_location("probe_passives", HERE / "probe-passives.py")
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)


class OffGrid(unittest.TestCase):
    def test_on_grid(self):
        for v in (9.765, 9.76, 15.62, 1.41, 0.0):
            self.assertFalse(pp.off_grid(v), v)

    def test_one_nm_off_grid(self):
        self.assertTrue(pp.off_grid(9.766))
        self.assertTrue(pp.off_grid(9.764))

    def test_float_noise_values(self):
        self.assertFalse(pp.off_grid(9.76))
        self.assertTrue(pp.off_grid(9.763))


NORMAL_LOG = """\
Magic 8.3 revision 500
MAGIC_TYPES: {rpoly polyres}
MAGIC_DRC_TOTAL: 3
MAGIC_DRC_WHY: 2 :: Poly resistor too short
MAGIC_DRC_WHY: 1 :: Other rule
"""


class MagicDrc(unittest.TestCase):
    """``magic_drc`` end to end; only the KLayout and Magic processes are faked."""

    def _run(self, log):
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd[0])
            stdout = log if cmd[0] == "magic" else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        with mock.patch.object(subprocess, "run", side_effect=run):
            report = pp.magic_drc(Path("cell.gds"), "cell", Path("sky130A.tech"))
        self.assertEqual(calls, ["klayout", "magic"])
        return report

    def test_normal(self):
        # items(), not the dict: field order is part of the written evidence.
        self.assertEqual(list(self._run(NORMAL_LOG).items()), [
            ("drc_style", "drc(full)"),
            ("drc_total", 3),
            ("drc_by_rule", [
                {"count": 2, "rule": "Poly resistor too short"},
                {"count": 1, "rule": "Other rule"},
            ]),
            ("magic_types_seen", ["rpoly", "polyres"]),
            ("vacuous", False),
        ])

    def test_vacuous(self):
        r = self._run("MAGIC_TYPES: \nMAGIC_DRC_TOTAL: 0\n")
        self.assertEqual(r["magic_types_seen"], [])
        self.assertTrue(r["vacuous"])
        self.assertEqual(r["drc_total"], 0)
        self.assertEqual(r["drc_by_rule"], [])


def _summary(i, verdict="clean"):
    return {"id": f"p{i}", "klt_drc": {"status": verdict, "violation_count": 0}}


class KltCmd(unittest.TestCase):
    def test_env_override(self):
        with mock.patch.dict(pp.os.environ, {"KLT_CMD": "uvx --from pkg klt"}):
            self.assertEqual(pp.klt_cmd(), ["uvx", "--from", "pkg", "klt"])

    def test_reads_shlex_word_from_pins_klt_install(self):
        pin = {"klt_install": 'uvx --from "klayout-tools @ git+https://x@gitcommit" klt'}
        with mock.patch.object(pp, "PDK_PIN") as pin_path:
            pin_path.read_text.return_value = json.dumps(pin)
            self.assertEqual(pp.klt_cmd(), [
                "uvx", "--from", "klayout-tools @ git+https://x@gitcommit", "klt",
            ])

    def test_default_reads_the_committed_pin(self):
        argv = pp.klt_cmd()
        pin = json.loads(pp.PDK_PIN.read_text())["cells"]["passive_probes"]
        self.assertEqual(argv[0], "uvx")
        self.assertEqual(argv[-1], "klt")
        self.assertIn(f"@{pin['klt_commit']}", " ".join(argv))


class MainCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        out_root = Path(self.tmp.name)
        self.summaries = [_summary(i) for i in range(len(pp.PROBES))]
        self.tools = {"klt": "1", "pdk": "x"}
        self.index = {"schema": "sky130-opamp/passive-probes/1", "tools": self.tools,
                      "probes": self.summaries}
        (out_root / "index.json").write_text(json.dumps(self.index))
        self.out_root = out_root
        self.scratch = []

    def _fake_build(self, built, fail_id=None):
        by_id = {p["id"]: s for p, s in zip(pp.PROBES, built)}

        def build(probe, out, *a, **k):
            self.scratch.append(Path(out))
            Path(out).mkdir(parents=True)
            if probe["id"] == fail_id:
                raise pp.BuildError(f"klt gen failed for {probe['id']}")
            return by_id[probe["id"]]

        return build

    def _run(self, build):
        pdk = {"variant": "sky130A", "assets": {"magic": "/x/libs.tech/magic"}}
        patches = [
            mock.patch.object(pp, "OUT_ROOT", self.out_root),
            mock.patch.object(pp, "klt_cmd", return_value=["klt"]),
            mock.patch.object(pp, "check_toolchain", return_value=({**self.tools}, pdk)),
            mock.patch.object(pp, "build_probe", side_effect=build),
        ]
        err = io.StringIO()
        with contextlib.ExitStack() as st:
            for p in patches:
                st.enter_context(p)
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            st.enter_context(contextlib.redirect_stderr(err))
            return pp.main(["--check"]), err.getvalue()

    def assert_scratch_removed(self):
        self.assertTrue(self.scratch, "the mocked build never ran")
        for out in self.scratch:
            self.assertFalse(out.exists(), f"scratch left behind: {out}")

    def test_identical_index_returns_zero(self):
        rc, _ = self._run(self._fake_build(copy.deepcopy(self.summaries)))
        self.assertEqual(rc, 0)
        self.assert_scratch_removed()

    def test_changed_verdict_returns_one(self):
        built = copy.deepcopy(self.summaries)
        built[0]["klt_drc"]["status"] = "fail"
        rc, err = self._run(self._fake_build(built))
        self.assertEqual(rc, 1)
        self.assertIn("differs", err)
        self.assert_scratch_removed()

    def test_build_error_removes_scratch(self):
        fail_id = pp.PROBES[-1]["id"]
        with self.assertRaises(pp.BuildError):
            self._run(self._fake_build(self.summaries, fail_id=fail_id))
        self.assertEqual(len(self.scratch), len(pp.PROBES))
        self.assert_scratch_removed()


if __name__ == "__main__":
    unittest.main()
