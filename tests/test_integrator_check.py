import json
import shutil
import tempfile
import unittest
from pathlib import Path

import _paths

ic = _paths.load_module("integrator_check", _paths.REPO / "design" / "bin" / "integrator_check.py")


class IntegratorCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for rel in (ic.MANIFEST, ic.SIGNOFF, "design/netlist/opamp_core.spice"):
            dst = self.tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(_paths.REPO / rel, dst)
        man = json.loads((self.tmp / ic.MANIFEST).read_text())
        for rel in (man["gds"], man["area_record"]):
            dst = self.tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(_paths.REPO / rel, dst)

    def mutate(self, fn):
        p = self.tmp / ic.MANIFEST
        m = json.loads(p.read_text())
        fn(m)
        p.write_text(json.dumps(m))

    def test_committed_manifest_is_consistent(self):
        self.assertEqual(ic.check(_paths.REPO), [])

    def test_published_spec_status_matches_target_spec_summary(self):
        status = json.loads((_paths.REPO / ic.MANIFEST).read_text())["spec_status"]
        spec = (_paths.REPO / status["source"]).read_text()
        summary = spec.partition("- **Status**: ")[2].partition("\n- ")[0]
        self.assertEqual(" ".join(summary.split()),
                         f"**{status['state']}** — {status['detail']}")

    def test_no_tier_awarded(self):
        m = json.loads((_paths.REPO / ic.MANIFEST).read_text())
        self.assertIsNone(m["maturity"]["tier"])
        self.assertEqual(m["gds"], "layout/opamp_core/opamp_core.gds")
        self.assertEqual(m["area_um2"], 9780.44)

    def test_parses_xschem_comment_and_plain_subckt(self):
        self.assertEqual(ic.parse_subckt("**.subckt a x y\n"), ("a", ["x", "y"]))
        self.assertEqual(ic.parse_subckt(".subckt b p q\n"), ("b", ["p", "q"]))

    def test_changed_count(self):
        self.mutate(lambda m: m["maturity"].update(t1_met=0))
        errs = ic.check(self.tmp)
        self.assertEqual(errs, ["maturity.t1_met: expected 7 (from source), actual 0"])

    def test_swapped_ports(self):
        def sw(m):
            p = m["ports"]
            p[0], p[1] = p[1], p[0]
        self.mutate(sw)
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertTrue(errs[0].startswith("ports: expected ['vdd', 'vss'"))
        self.assertIn("actual ['vss', 'vdd'", errs[0])

    def _set_gds(self, m, value):
        # Path-validation tests isolate the gds checks from the area record.
        m.pop("area_record", None)
        m["gds"] = value

    def test_missing_artifact_path(self):
        self.mutate(lambda m: self._set_gds(m, "layout/opamp_core.gds"))
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("gds: expected existing path", errs[0])
        self.assertIn("layout/opamp_core.gds", errs[0])

    def test_gds_pointing_at_stage1_partial(self):
        d = self.tmp / "layout" / "opamp_stage1"
        d.mkdir(parents=True)
        (d / "x.gds").write_bytes(b"")
        self.mutate(lambda m: self._set_gds(m, "layout/opamp_stage1/x.gds"))
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("gds: expected full-core GDS outside layout/opamp_stage1/", errs[0])

    def _partial(self):
        d = self.tmp / "layout" / "opamp_stage1"
        d.mkdir(parents=True)
        (d / "x.gds").write_bytes(b"")
        return d

    def _gds_errs(self, value):
        self.mutate(lambda m: self._set_gds(m, value))
        return ic.check(self.tmp)

    def test_gds_parent_dir_alias_of_partial(self):
        self._partial()
        errs = self._gds_errs("layout/other/../opamp_stage1/x.gds")
        self.assertEqual(len(errs), 1)
        self.assertIn("partial layout", errs[0])

    def test_gds_symlink_alias_of_partial(self):
        d = self._partial()
        (self.tmp / "layout" / "alias.gds").symlink_to(d / "x.gds")
        (self.tmp / "layout" / "aliasdir").symlink_to(d, target_is_directory=True)
        for v in ("layout/alias.gds", "layout/aliasdir/x.gds"):
            errs = self._gds_errs(v)
            self.assertEqual(len(errs), 1, v)
            self.assertIn("partial layout", errs[0])

    def test_gds_directory_fails(self):
        (self.tmp / "layout" / "full").mkdir(parents=True)
        errs = self._gds_errs("layout/full")
        self.assertEqual(len(errs), 1)
        self.assertIn("regular file", errs[0])

    def test_gds_outside_repo_fails(self):
        outside = self.tmp.parent / (self.tmp.name + "_out.gds")
        outside.write_bytes(b"")
        self.addCleanup(outside.unlink)
        for v in ("../" + outside.name, str(outside)):
            errs = self._gds_errs(v)
            self.assertEqual(len(errs), 1, v)
            self.assertIn("escapes root", errs[0])

    def test_gds_malformed_fails(self):
        for v in ("", 5, "a\0b"):
            errs = self._gds_errs(v)
            self.assertEqual(len(errs), 1, repr(v))
            self.assertIn("malformed", errs[0])

    def test_gds_regular_file_in_allowed_location_passes(self):
        self.assertEqual(self._gds_errs("layout/opamp_core/opamp_core.gds"), [])
        self.assertEqual(self._gds_errs("./layout/opamp_core/../opamp_core/opamp_core.gds"), [])

    def test_area_record_matches_gds_and_manifest(self):
        rec = json.loads((_paths.REPO / "layout/opamp_core/area.json").read_text())
        self.assertEqual(rec["area_um2"], 9780.44)
        self.assertEqual(rec["per_layer_merged_sum_um2"], 2752.45)
        self.assertEqual(rec["projected_union_um2"], 1231.35)

    def test_changed_gds_fails_area_record(self):
        gds = self.tmp / "layout" / "opamp_core" / "opamp_core.gds"
        gds.write_bytes(gds.read_bytes() + b"\0\0")
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("area_record.gds_sha256", errs[0])

    def test_manifest_area_must_equal_bbox_area(self):
        self.mutate(lambda m: m.update(area_um2=9352.465))
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("area_um2: expected 9780.44", errs[0])

    def test_area_record_outside_root_fails(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, True)
        shutil.copy(self.tmp / "layout/opamp_core/area.json", outside / "area.json")
        rel = "../" * 8 + str(outside / "area.json").lstrip("/")
        self.mutate(lambda m: m.update(area_record=rel))
        errs = ic.check(self.tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("area_record: expected path inside repository root", errs[0])

    def test_area_record_malformed_fails(self):
        for v in ("", 5, "a\0b"):
            self.mutate(lambda m, v=v: m.update(area_record=v))
            errs = ic.check(self.tmp)
            self.assertEqual(len(errs), 1, repr(v))
            self.assertIn("malformed", errs[0])

    def test_refresh_fixes_derived_keeps_authored(self):
        def drift(m):
            m["maturity"]["t1_met"] = 9
            m["ports"].reverse()
            m["consumers"] = [{"repo": "x"}]
        self.mutate(drift)
        ic.refresh(self.tmp)
        self.assertEqual(ic.check(self.tmp), [])
        m = json.loads((self.tmp / ic.MANIFEST).read_text())
        self.assertEqual(m["consumers"], [{"repo": "x"}])
        self.assertEqual(m["gds"], "layout/opamp_core/opamp_core.gds")
        self.assertIn("not a foundry-DRC-clean claim", m["gds_note"])


if __name__ == "__main__":
    unittest.main()
