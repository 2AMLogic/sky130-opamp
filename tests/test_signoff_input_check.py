import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _paths

sic = _paths.load_module(
    "signoff_input_check", _paths.REPO / "design" / "bin" / "signoff_input_check.py"
)

SIGNOFF = "manifests/sky130-opamp.signoff.json"
INTEGRATOR = "manifests/integrator.json"
PUBLISHED_GDS = "layout/published/opamp_core.gds"
PUBLISHED_BYTES = b"published core revision"
PUBLISHED_HASH = "sha256:" + hashlib.sha256(PUBLISHED_BYTES).hexdigest()

LAYOUT_CITATIONS = {
    2: ("layout/opamp_core/extract.json", "extract"),
    3: ("layout/opamp_core/drc.json", "drc"),
    4: ("layout/opamp_core/lvs.json", "lvs"),
    7: ("sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json", "pex"),
}
TITLES = {
    2: "Layout",
    3: "DRC clean",
    4: "LVS clean",
    7: "Post-layout verification",
    11: "Power delivery (structural)",
}

OFFENDING = re.compile(r"(\S+) \[kind (\w+)\] input_verified=(\S+) --")


def cite(file, kind, input_verified=True, **extra):
    c = {
        "file": file,
        "command": None,
        "kind": kind,
        "check_status": "pass",
        "content_hash": PUBLISHED_HASH,
        "exit_status": 0,
    }
    if input_verified is not ...:
        c["input_verified"] = input_verified
    c.update(extra)
    return c


def item(id, title, status, citation):
    return {
        "tier": "T1",
        "id": id,
        "title": title,
        "status": status,
        "reason": None if status == "met" else "no_evidence",
        "citation": citation,
    }


def item11(erc_verified=True, lvs_verified=True):
    erc = cite(
        "layout/opamp_core/erc.json", "erc", erc_verified, check_status="not_checked"
    )
    lvs = cite("layout/opamp_core/lvs.json", "lvs", lvs_verified, check_status="match")
    c = dict(erc)
    c["parts"] = [erc, lvs]
    return item(11, TITLES[11], "met", c)


def record(items):
    return {
        "schema_version": 1,
        "block": "sky130-opamp",
        "tier": None,
        "t1_item_count": 11,
        "t1_met_count": 9,
        "items": items,
    }


def fresh_items():
    items = [
        item(n, TITLES[n], "met", cite(f, k)) for n, (f, k) in LAYOUT_CITATIONS.items()
    ]
    items.append(item11())
    return items


def label(f):
    """'item 2 (Layout)' -- the item-naming prefix of a failure line."""
    return f.split(":")[0]


def offending(f):
    """(report, kind, rendered input_verified) from a stale-citation failure."""
    return OFFENDING.search(f).groups()


class Fixture(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        self.write(INTEGRATOR, json.dumps({"gds": PUBLISHED_GDS}))
        self.write(PUBLISHED_GDS, PUBLISHED_BYTES)

    def write(self, rel, content):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
        return p

    def signoff(self, obj):
        self.write(SIGNOFF, json.dumps(obj))

    def run_check(self):
        return sic.check_record(SIGNOFF, self.root)


class CheckTests(Fixture):
    def test_all_verified_passes(self):
        self.signoff(record(fresh_items()))
        n, oks, fails = self.run_check()
        self.assertEqual((n, fails), (6, []))
        self.assertEqual(len(oks), 6)

    def test_verified_reports_must_match_the_published_gds(self):
        other = self.write(
            "layout/alternate/opamp_core.gds", b"alternate core revision"
        )
        other_hash = "sha256:" + hashlib.sha256(other.read_bytes()).hexdigest()
        drc = cite(
            None, "drc", command="cat alternate-drc.json", content_hash=other_hash
        )
        for part_index in range(2):
            with self.subTest(part=part_index + 1):
                power = item11()
                part = power["citation"]["parts"][part_index]
                part["content_hash"] = other_hash
                self.signoff(record([item(3, TITLES[3], "met", drc), power]))

                n, oks, fails = self.run_check()
                self.assertEqual((n, len(oks), len(fails)), (3, 1, 2))
                self.assertTrue(
                    fails[0].startswith("item 3 (DRC clean): cat alternate-drc.json")
                )
                self.assertIn(f"part {part_index + 1}/2 {part['file']}", fails[1])
                for failure in fails:
                    self.assertIn("input_verified=true", failure)
                    self.assertIn("content_hash", failure)
                    self.assertIn(PUBLISHED_GDS, failure)
                    self.assertIn(PUBLISHED_HASH, failure)
                    self.assertIn(other_hash, failure)

    def test_verified_report_with_missing_or_malformed_digest_fails(self):
        for bad in (..., None, {}, "sha256:x"):
            with self.subTest(content_hash=bad):
                drc = cite("drc.json", "drc", content_hash=bad)
                if bad is ...:
                    del drc["content_hash"]
                self.signoff(record([item(3, TITLES[3], "met", drc)]))
                n, oks, fails = self.run_check()
                self.assertEqual((n, oks, len(fails)), (1, [], 1))
                self.assertIn("drc.json", fails[0])
                self.assertIn("content_hash", fails[0])

    def test_verified_report_with_unavailable_published_gds_fails(self):
        self.signoff(record([item(3, TITLES[3], "met", cite("drc.json", "drc"))]))
        for manifest in (
            "{",
            "null",
            "{}",
            '{"gds": "missing.gds"}',
            '{"gds": "../outside.gds"}',
        ):
            with self.subTest(manifest=manifest):
                self.write(INTEGRATOR, manifest)
                n, oks, fails = self.run_check()
                self.assertEqual((n, oks, len(fails)), (1, [], 1))
                self.assertIn(INTEGRATOR, fails[0])
                self.assertIn("drc.json", fails[0])

    def test_stale_native_citation_fails_naming_item_and_report(self):
        items = fresh_items()
        items[0]["citation"]["input_verified"] = False
        self.signoff(record(items))
        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (6, 5, 1))
        self.assertEqual(label(fails[0]), "item 2 (Layout)")
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/extract.json", "extract", "false")
        )
        self.assertIn("a report input on disk differs from its recorded hash", fails[0])

    def test_command_sources_in_verified_and_stale_citations(self):
        drc = cite(None, "drc", command="cat drc.json")
        power = item11(lvs_verified=False)
        power["citation"]["parts"][1].update(file=None, command="cat lvs.json")
        self.signoff(record([item(3, TITLES[3], "met", drc), power]))

        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (3, 2, 1))
        self.assertEqual(
            oks[0], "item 3 (DRC clean): OK cat drc.json [kind drc] input_verified=true"
        )
        self.assertTrue(
            fails[0].startswith(
                "item 11 (Power delivery (structural)): part 2/2 cat lvs.json "
                "[kind lvs] input_verified=false --"
            ),
            fails[0],
        )

    def test_one_stale_item11_part_fails(self):
        self.signoff(record([item11(erc_verified=True, lvs_verified=False)]))
        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (2, 1, 1))
        self.assertEqual(label(fails[0]), "item 11 (Power delivery (structural))")
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/lvs.json", "lvs", "false")
        )
        self.assertIn("part 2/2", fails[0])
        self.assertNotIn("erc.json", fails[0])
        self.signoff(record([item11(erc_verified=False, lvs_verified=True)]))
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/erc.json", "erc", "false")
        )
        self.assertIn("part 1/2", fails[0])

    def test_item11_primary_mirror_not_reported_twice(self):
        it = item11()
        it["citation"]["input_verified"] = False  # the leading ERC copy
        it["citation"]["parts"][0]["input_verified"] = False
        self.signoff(record([it]))
        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (2, 1, 1))
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/erc.json", "erc", "false")
        )

    def test_null_input_verified_fails(self):
        items = fresh_items()
        items[1]["citation"]["input_verified"] = None
        self.signoff(record(items))
        n, _, fails = self.run_check()
        self.assertEqual((n, len(fails)), (6, 1))
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/drc.json", "drc", "null")
        )
        self.assertIn("could not verify every report input", fails[0])

    def test_missing_input_verified_fails(self):
        items = fresh_items()
        del items[1]["citation"]["input_verified"]
        self.signoff(record(items))
        n, _, fails = self.run_check()
        self.assertEqual((n, len(fails)), (6, 1))
        self.assertEqual(
            offending(fails[0]), ("layout/opamp_core/drc.json", "drc", "null")
        )

    def test_non_boolean_input_verified_fails(self):
        items = fresh_items()
        items[3]["citation"]["input_verified"] = "true"
        self.signoff(record(items))
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertEqual(offending(fails[0])[-1], '"true"')

    def test_unmet_items_are_valid_partial_results(self):
        items = fresh_items()
        items.append(item(5, "Full corner verification", "unmet", None))
        items.append(item(6, "Monte Carlo", "unmet", None))
        items.append(
            {
                "tier": "T2",
                "id": None,
                "title": "T2",
                "status": "unmet",
                "reason": "tier_not_supported",
                "citation": None,
            }
        )
        self.signoff(record(items))
        self.assertEqual(self.run_check()[::2], (6, []))

    def test_unmet_item_citing_stale_layout_is_not_checked(self):
        (self.root / INTEGRATOR).unlink()
        it = item(3, TITLES[3], "unmet", None)
        it["detail"] = {
            "cited_evidence": cite("layout/opamp_core/drc.json", "drc", False)
        }
        self.signoff(record([it]))
        self.assertEqual(self.run_check(), (0, [], []))

    def test_non_layout_kinds_skipped(self):
        items = [
            item(n, f"G{n}", "met", cite(f"ev/{n}.json", "generic", False))
            for n in (1, 8, 9, 10)
        ]
        items.append(item(6, "MC", "met", cite("ev/y.json", "yield", None)))
        items.append(item(5, "Corners", "met", cite("ev/s.klt.json", "sim", ...)))
        self.signoff(record(items))
        self.assertEqual(self.run_check(), (0, [], []))

    def test_failures_aggregate_in_record_order(self):
        items = fresh_items()
        for i in (0, 2, 3):
            items[i]["citation"]["input_verified"] = False
        items[4]["citation"]["parts"][0]["input_verified"] = False
        items[4]["citation"]["parts"][1]["input_verified"] = False
        self.signoff(record(items))
        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (6, 1, 5))
        self.assertEqual(
            [label(f) for f in fails],
            [
                "item 2 (Layout)",
                "item 4 (LVS clean)",
                "item 7 (Post-layout verification)",
                "item 11 (Power delivery (structural))",
                "item 11 (Power delivery (structural))",
            ],
        )
        self.assertIn("part 1/2", fails[3])
        self.assertIn("part 2/2", fails[4])

    def test_met_item_without_citation_object_fails(self):
        for bad in (None, "layout/opamp_core/drc.json", [], 3):
            self.signoff(record([item(3, TITLES[3], "met", bad)]))
            n, _, fails = self.run_check()
            self.assertEqual((n, len(fails)), (0, 1), bad)
            self.assertEqual(label(fails[0]), "item 3 (DRC clean)")
            self.assertIn("citation", fails[0])

    def test_malformed_part_fails(self):
        it = item11()
        it["citation"]["parts"][1] = "layout/opamp_core/lvs.json"
        self.signoff(record([it]))
        n, oks, fails = self.run_check()
        self.assertEqual((n, len(oks), len(fails)), (1, 1, 1))
        self.assertEqual(label(fails[0]), "item 11 (Power delivery (structural))")
        self.assertIn("part 2/2", fails[0])

    def test_malformed_parts_array_fails_closed(self):
        for bad in ({}, [], "x", False, None):
            it = item11()
            it["citation"]["parts"] = bad
            self.signoff(record([it]))
            n, oks, fails = self.run_check()
            self.assertEqual((n, len(oks), len(fails)), (0, 0, 1), bad)
            self.assertIn("citation.parts", fails[0])

    def test_malformed_citation_kind_fails(self):
        self.signoff(
            record(
                [
                    item(
                        3,
                        TITLES[3],
                        "met",
                        {"file": "x", "kind": ["drc"], "input_verified": True},
                    )
                ]
            )
        )
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertIn("kind", fails[0])


class MalformedRecordTests(Fixture):
    def raw(self, obj, text=None):
        self.write(SIGNOFF, text if text is not None else json.dumps(obj))

    def test_bad_roots_fail(self):
        for root in ([], None, "", False, 0):
            self.raw(root)
            n, _, fails = self.run_check()
            self.assertEqual((n, len(fails)), (0, 1), root)
            self.assertIn("root must be a JSON object", fails[0])

    def test_missing_items_fails(self):
        self.raw({})
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertIn("missing required 'items'", fails[0])

    def test_bad_items_types_fail(self):
        for items in ({}, "", False, None, 0, {"1": {}}):
            self.raw({"items": items})
            fails = self.run_check()[2]
            self.assertEqual(len(fails), 1, items)
            self.assertIn("'items' must be an array", fails[0])

    def test_empty_items_passes(self):
        self.raw({"items": []})
        self.assertEqual(self.run_check(), (0, [], []))

    def test_non_object_items_fail_by_position(self):
        self.raw({"items": [None, 3, "x"]})
        fails = self.run_check()[2]
        self.assertEqual([label(f) for f in fails], ["item #0", "item #1", "item #2"])

    def test_item_without_id_fails_by_position(self):
        self.raw(
            {"items": [{"tier": "T1", "title": "x", "status": "met", "citation": None}]}
        )
        fails = self.run_check()[2]
        self.assertEqual(label(fails[0]), "item #0")
        self.assertIn("id", fails[0])

    def test_item_without_status_fails(self):
        self.raw({"items": [{"tier": "T1", "id": 3, "citation": None}]})
        fails = self.run_check()[2]
        self.assertEqual(label(fails[0]), "item 3")
        self.assertIn("status", fails[0])

    def test_malformed_json_fails(self):
        self.raw(None, text="{not json")
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertIn("cannot read", fails[0])

    def test_absent_file_fails(self):
        fails = self.run_check()[2]
        self.assertEqual(len(fails), 1)
        self.assertIn("cannot read", fails[0])


class CliTests(Fixture):
    def cli(self, signoff=SIGNOFF, env=None):
        e = dict(os.environ)
        e.pop("GITHUB_ACTIONS", None)
        e.update(env or {})
        return subprocess.run(
            [
                sys.executable,
                str(_paths.REPO / "design/bin/signoff_input_check.py"),
                "--signoff",
                signoff,
                "--root",
                str(self.root),
            ],
            check=False,
            capture_output=True,
            text=True,
            env=e,
        )

    def stale(self):
        items = fresh_items()
        items[0]["citation"]["input_verified"] = False
        self.signoff(record(items))

    def test_exit_codes(self):
        self.signoff(record(fresh_items()))
        r = self.cli()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("input_verified: true", r.stdout)
        self.assertIn(": 6", r.stdout)
        self.stale()
        r = self.cli()
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "ERROR: item 2 (Layout): layout/opamp_core/extract.json", r.stderr
        )
        self.assertNotIn("::error::", r.stderr)
        self.assertIn(sic.REMEDIATION, r.stderr)
        self.assertNotIn("input_verified: true", r.stdout)

    def test_github_actions_error_prefix(self):
        self.stale()
        r = self.cli(env={"GITHUB_ACTIONS": "true"})
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "::error::item 2 (Layout): layout/opamp_core/extract.json", r.stderr
        )
        self.assertNotIn("::error::" + sic.REMEDIATION[:20], r.stderr)

    def test_absolute_signoff_path_outside_root(self):
        # CI passes "$RUNNER_TEMP/fresh-signoff.json" (rendered by klt) here.
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fresh-signoff.json"
            p.write_text(json.dumps(record(fresh_items())))
            self.assertEqual(self.cli(signoff=str(p)).returncode, 0)
            items = fresh_items()
            items[4]["citation"]["parts"][1]["input_verified"] = False
            p.write_text(json.dumps(record(items)))
            r = self.cli(signoff=str(p))
            self.assertEqual(r.returncode, 1)
            self.assertIn("item 11", r.stderr)
            self.assertIn("layout/opamp_core/lvs.json", r.stderr)

    def test_malformed_input_exits_nonzero(self):
        for obj, needle in (([], "root must be"), ({"items": {}}, "'items' must be")):
            self.write(SIGNOFF, json.dumps(obj))
            r = self.cli()
            self.assertEqual(r.returncode, 1)
            self.assertIn(needle, r.stderr)
            self.assertNotIn("input_verified: true", r.stdout)

    def test_no_layout_citations_reports_zero(self):
        self.signoff(record([item(1, "Sources", "met", cite("ev/1.json", "generic"))]))
        r = self.cli()
        self.assertEqual(r.returncode, 0)
        self.assertIn(": 0", r.stdout)


class CommittedRecordTests(unittest.TestCase):
    def test_committed_layout_citations_verify_the_published_gds(self):
        with open(_paths.REPO / sic.DEFAULT_SIGNOFF) as fh:
            items = json.load(fh)["items"]
        integrator = json.loads((_paths.REPO / INTEGRATOR).read_text())
        gds = _paths.REPO / integrator["gds"]
        digest = "sha256:" + hashlib.sha256(gds.read_bytes()).hexdigest()
        expected = []
        for item in items:
            if item["tier"] != "T1" or item["status"] != "met":
                continue
            citation = item["citation"]
            for part in citation.get("parts", [citation]):
                if part["kind"] in sic.LAYOUT_KINDS:
                    source = part.get("file") or part["command"]
                    self.assertIs(part["input_verified"], True, source)
                    self.assertEqual(part["content_hash"], digest, source)
                    expected.append(
                        f"{source} [kind {part['kind']}] input_verified=true"
                    )

        n, oks, fails = sic.check_record(sic.DEFAULT_SIGNOFF, _paths.REPO)
        self.assertEqual(fails, [])
        self.assertEqual(n, len(expected))
        self.assertEqual(len(oks), len(expected))
        for line, report in zip(oks, expected):
            self.assertTrue(line.endswith(report), line)


class RecordFixtureTests(Fixture):
    def test_fixed_fixture_expects_six_citations(self):
        self.signoff(record(fresh_items()))
        n, oks, fails = self.run_check()
        self.assertEqual((n, fails), (6, []))
        self.assertEqual(
            [offending(f"{o} --")[0] for o in oks],
            [
                "layout/opamp_core/extract.json",
                "layout/opamp_core/drc.json",
                "layout/opamp_core/lvs.json",
                "sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json",
                "layout/opamp_core/erc.json",
                "layout/opamp_core/lvs.json",
            ],
        )

    def test_regenerated_record_on_swapped_gds_is_rejected(self):
        # Fixed fixture of the klt 0.8.0 9/11 record: on a GDS whose top-level
        # labels were swapped, every layout citation flips input_verified to
        # false (items 2, 3, 4, 7 and item 11's parts), items still `met`.
        d = record(fresh_items())
        for it in d["items"]:
            c = it["citation"]
            for target in [c] + c.get("parts", []):
                target["input_verified"] = False
        self.signoff(d)
        n, oks, fails = self.run_check()
        self.assertEqual((n, oks), (6, []))
        self.assertEqual(
            [label(f) for f in fails],
            [
                "item 2 (Layout)",
                "item 3 (DRC clean)",
                "item 4 (LVS clean)",
                "item 7 (Post-layout verification)",
                "item 11 (Power delivery (structural))",
                "item 11 (Power delivery (structural))",
            ],
        )
        self.assertEqual(
            [offending(f) for f in fails],
            [
                ("layout/opamp_core/extract.json", "extract", "false"),
                ("layout/opamp_core/drc.json", "drc", "false"),
                ("layout/opamp_core/lvs.json", "lvs", "false"),
                (
                    "sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json",
                    "pex",
                    "false",
                ),
                ("layout/opamp_core/erc.json", "erc", "false"),
                ("layout/opamp_core/lvs.json", "lvs", "false"),
            ],
        )

    def test_partial_record_with_unmet_drc_passes(self):
        items = [i for i in fresh_items() if i["id"] != 3]
        items.append(item(3, TITLES[3], "unmet", None))
        self.signoff(record(items))
        n, _oks, fails = self.run_check()
        self.assertEqual((n, fails), (5, []))

    def test_non_scalar_input_verified_is_a_diagnostic_not_a_crash(self):
        for bad in ([], {}):
            items = fresh_items()
            items[0]["citation"]["input_verified"] = bad
            self.signoff(record(items))
            _n, _oks, fails = self.run_check()
            self.assertEqual(len(fails), 1)
            self.assertIn(sic.NOT_AFFIRMATIVE, fails[0])

    def test_string_t1_id_is_rejected(self):
        items = [item("3", TITLES[3], "met", cite("layout/opamp_core/drc.json", "drc"))]
        self.signoff(record(items))
        _n, _oks, fails = self.run_check()
        self.assertEqual(len(fails), 1)
        self.assertIn("integer 'id'", fails[0])

    def test_layout_kinds_are_the_native_layout_reports(self):
        self.assertEqual(set(sic.LAYOUT_KINDS), {"extract", "drc", "lvs", "pex", "erc"})

    def test_signoff_workflow_checks_committed_and_fresh_records(self):
        text = (_paths.REPO / ".github/workflows/signoff.yml").read_text()
        self.assertIn("design/bin/signoff_input_check.py", text)
        self.assertIn(
            'signoff_input_check.py --signoff "$RUNNER_TEMP/fresh-signoff.json"', text
        )
        self.assertNotIn("hashlib", text)

    def test_local_runner_calls_checker(self):
        ci = _paths.load_module(
            "check_ci_s", _paths.REPO / "design" / "bin" / "check_ci.py"
        )
        self.assertEqual(
            sum(
                "signoff_input_check.py" in " ".join(c) for _, c in ci.default_checks()
            ),
            1,
        )


if __name__ == "__main__":
    unittest.main()
