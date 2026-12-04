"""Simulator-free tests for sim/offset-capability/bin/attribution.py (issue #107)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import _paths
from _paths import REPO

at = _paths.load_module("attribution", REPO / "sim" / "offset-capability" / "bin" / "attribution.py")
CORE = at.CORE.read_text()


def interleaved_core() -> str:
    """The committed core with a comment and a blank between XM5 and its `+` line."""
    lines = CORE.splitlines()
    i = next(i for i, ln in enumerate(lines) if ln.startswith("XM5 ")) + 1
    return "\n".join(lines[:i] + ["*.ipin tail", ""] + lines[i:]) + "\n"


class Benches(unittest.TestCase):
    def test_committed_benches_equal_regenerated(self):
        for g in at.GROUPS:
            self.assertEqual(at.bench_text(g).encode(), at.bench_path(g).read_bytes(), g)

    def test_group_instances_exist_and_partition_the_core(self):
        inst = at.instances(CORE)
        listed = [i for g, (on, _n) in at.GROUPS.items() if g != "none" for i in on]
        self.assertEqual(sorted(listed), sorted(inst))      # every device in exactly one group

    def test_only_group_devices_keep_pdk_model(self):
        for g, (on, _n) in at.GROUPS.items():
            cards = {ln.split()[0]: ln for ln in at.logical_lines(at.gated_netlist(CORE, on))
                     if ln.startswith("X")}
            for name, ln in cards.items():
                wrapped = any(t.startswith("mmoff_") for t in ln.split())
                self.assertEqual(wrapped, name not in on, (g, name))

    def test_wrapped_cards_differ_from_core_only_in_model_token(self):
        orig = {ln.split()[0]: ln.split() for ln in at.logical_lines(CORE) if ln.startswith("X")}
        for ln in at.logical_lines(at.gated_netlist(CORE, ())):
            if ln.startswith("X"):
                t = ln.split()
                o = orig[t[0]]
                self.assertEqual(len(t), len(o))
                diff = [(a, b) for a, b in zip(o, t) if a != b]
                self.assertEqual(len(diff), 1)
                self.assertEqual(at.MODEL_WRAP[diff[0][0]], diff[0][1])

    def test_wrappers_pass_m_and_mult_and_zero_the_switch(self):
        lines = at.WRAPPERS.splitlines()
        self.assertEqual(lines.count(".param mc_mm_switch=0"), 4)
        inner = [ln for ln in lines if ln.startswith("XX")]
        self.assertEqual(len(inner), 4)
        for ln in inner:
            self.assertIn("m={m}", ln)
        for ln in inner[:2]:
            self.assertIn("mult={mult}", ln)

    def test_bench_keeps_offset_bench_sources(self):
        base = at.BASE_BENCH.read_text().split(".include")[1].split("\n", 1)[1]
        for g in at.GROUPS:
            self.assertTrue(at.bench_text(g).endswith(base))

    def test_unknown_instance_rejected(self):
        with self.assertRaises(SystemExit):
            at.gated_netlist(CORE, ("XNOPE",))


class CommentInterleaving(unittest.TestCase):
    """Issue #301: a comment/blank between a card and its `+` line must not
    swallow the continuation (`mult=` lives there) and must stay on its own
    line in the emitted bench."""

    def test_gated_netlist_keeps_mult_and_comment_line(self):
        gated = at.gated_netlist(interleaved_core(), ("XM5", "XMB1")).splitlines()
        xm5 = [ln for ln in gated if ln.startswith("XM5 ")]
        self.assertEqual(len(xm5), 1)
        self.assertIn("mult=2 m=2", xm5[0])
        self.assertIn("*.ipin tail", gated)

    def test_bench_text_keeps_mult_and_comment_line(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "opamp_core.spice"
            p.write_text(interleaved_core())
            orig = at.CORE
            at.CORE = p
            try:
                text = at.bench_text("bias")
            finally:
                at.CORE = orig
        lines = text.splitlines()
        xm5 = [ln for ln in lines if ln.startswith("XM5 ")]
        self.assertEqual(len(xm5), 1)
        self.assertIn("mult=2 m=2", xm5[0])
        self.assertIn("*.ipin tail", lines)

    def test_instances_mapping_unchanged_by_interleaving(self):
        self.assertEqual(at.instances(interleaved_core()), at.instances(CORE))


class Plan(unittest.TestCase):
    def test_seeds_match_campaign_scheme(self):
        p = at.plan(["pair", "passives"], 20261085)
        self.assertEqual([(x["group"], x["chunk"], x["seed"], x["n"], x["offset"]) for x in p],
                         [("pair", 0, 20261085, 100, 0), ("pair", 1, 20261086, 100, 100),
                          ("pair", 2, 20261087, 100, 200), ("passives", 0, 20261085, 100, 0)])

    def test_request_points_at_group_bench_and_mm_section(self):
        r = at.request_for("mirror", {"n": 100, "seed": 5})
        self.assertEqual(r["netlist"], "../bench/attribution/offset_dc_attr_mirror.cir")
        self.assertEqual(r["corners"]["process"], ["tt_mm"])
        self.assertEqual(r["monte_carlo"]["vary"], "mismatch")


class RunRetries(unittest.TestCase):
    def run_chunks(self, only, submit, *options):
        with (
            patch.object(at.op, "run_one", submit),
            patch.object(at.time, "sleep") as sleep,
            redirect_stdout(io.StringIO()) as output,
        ):
            at.main(["run", "--label", "test", "--base-seed", "10", "--only", only, *options])
        return sleep, [json.loads(line) for line in output.getvalue().splitlines()]

    def test_permanent_failure_advances_to_next_chunk_without_waiting(self):
        failure = {"record_id": "failed", "exit_code": 1, "stderr": "ngspice: singular matrix"}
        submit = Mock(return_value=failure)
        sleep, log = self.run_chunks("pair:0,pair:1", submit)

        sleep.assert_not_called()
        self.assertEqual(submit.call_count, 2)
        self.assertEqual(
            [(row["chunk"], row["attempt"], row["got_samples"]) for row in log],
            [(0, 1, False), (1, 1, False)],
        )

    def test_capacity_refusal_waits_and_retries_same_seed(self):
        submit = Mock(
            side_effect=[
                {"record_id": "refused", "exit_code": 1, "stderr": "batch_no_capacity"},
                {"record_id": "ok", "exit_code": 0, "samples": [{"ok": True}]},
            ]
        )
        sleep, log = self.run_chunks("none:0", submit, "--retry-wait-s", "7")

        sleep.assert_called_once_with(7)
        self.assertEqual(
            [call.args[0]["monte_carlo"]["seed"] for call in submit.call_args_list], [10, 10]
        )
        self.assertEqual(
            [(row["attempt"], row["got_samples"]) for row in log], [(1, False), (2, True)]
        )

    def test_capacity_refusals_stop_at_attempt_limit(self):
        submit = Mock(
            return_value={"record_id": "refused", "exit_code": 1, "stderr": "batch_no_capacity"}
        )
        sleep, _ = self.run_chunks("none:0", submit, "--max-attempts", "2", "--retry-wait-s", "7")

        self.assertEqual(submit.call_count, 2)
        sleep.assert_called_once_with(7)


if __name__ == "__main__":
    unittest.main()
