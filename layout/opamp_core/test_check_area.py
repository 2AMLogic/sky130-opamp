"""Exercise both area signoff commands on a small hierarchical GDS."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import klayout.db as db

REPO = Path(__file__).resolve().parents[2]
MANIFEST = Path("manifests/integrator.json")


class AreaSignoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.man = json.loads((REPO / MANIFEST).read_text())
        for rel in (self.man["netlist"], self.man["maturity"]["source"]):
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, dest)

        self.gds = self.root / self.man["gds"]
        self.gds.parent.mkdir(parents=True)
        self.man["area_record"] = "manifests/extent.json"
        self.layout = db.Layout()
        self.layout.dbu = 0.001
        self.top = self.layout.create_cell(self.man["top_cell"])
        self.child = self.layout.create_cell("stage1")
        self.layer = self.layout.layer(69, 20)
        self.child.shapes(self.layer).insert(db.Box(0, 0, 1000, 1000))
        self.top.insert(db.CellInstArray(self.child.cell_index(), db.Trans()))
        self.extent = self.top.shapes(self.layer).insert(db.Box(-20000, -32410, 141500, 28150))
        self.record = {
            "gds": self.man["gds"], "block": self.top.name,
            "bbox_um": {"left": -20, "bottom": -32.41, "right": 141.5, "top": 28.15,
                        "width": 161.5, "height": 60.56},
        }
        self.publish(9780.44)

    def publish(self, area):
        self.layout.write(str(self.gds))
        self.record.update(gds_sha256=hashlib.sha256(self.gds.read_bytes()).hexdigest(),
                           area_um2=area, per_layer_merged_sum_um2=area, projected_union_um2=area)
        self.man["area_um2"] = area
        (self.root / MANIFEST).write_text(json.dumps(self.man))
        (self.root / self.man["area_record"]).write_text(json.dumps(self.record))

    def check_commands(self, error=None):
        for args in (["design/bin/integrator_check.py", "validate"],
                     ["layout/opamp_core/check_area.py"]):
            with self.subTest(command=args):
                proc = subprocess.run([sys.executable, REPO / args[0], *args[1:], "--root", self.root],
                                      capture_output=True, text=True)
                output = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, int(error is not None), output)
                if error:
                    self.assertIn(error, output)

    def test_one_grid_step_and_alternate_record(self):
        # Leave the old record at the conventional path. Both checks must read
        # the updated record published by the manifest.
        shutil.copy(self.root / self.man["area_record"], self.gds.with_name("area.json"))
        self.extent.box = db.Box(-20000, -32410, 141500, 28155)
        self.record["bbox_um"].update(top=28.155, height=60.565)
        self.publish(9781.25)
        self.check_commands()

    def test_outlying_subcell_text_does_not_extend_footprint(self):
        self.child.shapes(self.layer).insert(db.Text("pin", db.Trans(200000, 100000)))
        self.publish(9780.44)
        self.check_commands()

    def test_geometry_checks_selected_record_even_when_area_matches(self):
        shutil.copy(self.root / self.man["area_record"], self.gds.with_name("area.json"))
        # Translate the recorded box one grid step. Its dimensions, area and
        # hash still agree, and the conventional record has the correct edges.
        self.record["bbox_um"].update(bottom=-32.405, top=28.155)
        (self.root / self.man["area_record"]).write_text(json.dumps(self.record))
        proc = subprocess.run([sys.executable, REPO / "layout/opamp_core/check_area.py",
                               "--root", self.root], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("bbox_um.top", proc.stdout)
        self.assertIn(self.man["area_record"], proc.stdout)

    def test_subcell_record_with_matching_area_is_rejected(self):
        self.record.update(block=self.child.name,
                           bbox_um={"left": 0, "bottom": 0, "right": 1, "top": 1, "width": 1, "height": 1})
        self.publish(1)
        self.check_commands("area_record.block")

    def test_published_cell_must_be_a_gds_top(self):
        wrapper = self.layout.create_cell("wrapper")
        wrapper.insert(db.CellInstArray(self.top.cell_index(), db.Trans()))
        self.publish(9780.44)
        self.check_commands("is not a GDS top cell")


if __name__ == "__main__":
    unittest.main()
