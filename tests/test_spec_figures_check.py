import csv
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import _paths

sf = _paths.load_module("spec_figures_check", _paths.REPO / "design" / "bin" / "spec_figures_check.py")

RID = "20261001-000000-abcdef1"
SPEC = f"""# spec
## 1. Global
cites 20200101-000000-0000000 outside section 2
## 2. Performance targets
| Parameter | Target |
|---|---|
| Open-loop DC gain | superseded sizing: worst-case **61.64 dB @ FS / 125 °C** record `{RID}` |
| Other row | 61.64 dB @ FS / 125 °C quoted elsewhere |

Summary: gain fell to 61.64 dB @ FS / 125 °C.
## 3. Other
"""
CSV = ("corner,temp_c,vdd_v,gain_dc_db\n"
       "tt,27.0,1.8,66.0\nfs,125.0,1.8,61.6392\nss,-40.0,1.62,68.0\n")
MATRIX = {"record": RID, "csv": "ac", "supply_key": "vdd_v", "points": [
    {"corner": "tt", "temp_c": 27, "vdd_v": 1.8},
    {"corner": "fs", "temp_c": 125, "vdd_v": 1.8},
    {"corner": "ss", "temp_c": -40, "vdd_v": 1.62}]}
MAPPING = {"matrices": {"m": MATRIX}, "figures": [{
    "matrix": "m", "row": "Open-loop DC gain", "record": RID, "csv": "ac", "key": "gain_dc_db", "reduce": "min",
    "expected": 61.64, "tol": 0.005, "unit": "dB",
    "at": {"corner": "fs", "temp_c": 125, "supply_v": 1.8}, "printed": ["61.64 dB @ FS / 125 °C"],
    "scope": "historical", "scope_text": "superseded sizing", "historical_reason": "fixture", "legacy_unverified": True,
}]}


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        rec = self.tmp / sf.OPAMP_RECORDS
        rec.mkdir(parents=True)
        (rec / f"{RID}-ac.csv").write_text(CSV)
        (rec / f"{RID}.json").write_text("{}")
        (self.tmp / "spec").mkdir()
        (self.tmp / "manifests").mkdir()
        self.write_spec(SPEC)
        self.write_map(MAPPING)

    def write_spec(self, s):
        (self.tmp / sf.SPEC).write_text(s, encoding="utf-8")

    def write_map(self, m):
        (self.tmp / sf.MAPPING).write_text(json.dumps(m), encoding="utf-8")

    def fig(self, **kw):
        m = json.loads(json.dumps(MAPPING))
        m["figures"][0].update(kw)
        self.write_map(m)

    def test_fixture_passes(self):
        self.assertEqual(sf.check(self.tmp), [])

    def test_altered_mapped_figure_fails(self):
        self.fig(expected=61.74, printed=["61.74 dB @ FS / 125 °C"])
        self.write_spec(SPEC.replace("61.64", "61.74"))
        errs = sf.check(self.tmp)
        self.assertTrue(any("recomputed" in e for e in errs), errs)

    def alter_row(self, old, new):
        row = next(l for l in SPEC.splitlines() if l.startswith("| Open-loop"))
        self.assertIn(old, row)
        self.write_spec(SPEC.replace(row, row.replace(old, new)))

    def test_altered_row_figure_fails_despite_other_copies(self):
        # The Judge's repro: only the row's copy changes; the copy in another
        # row and in the summary paragraph stay correct.
        self.alter_row("61.64 dB", "61.65 dB")
        errs = sf.check(self.tmp)
        self.assertTrue(any("occurs 0x in its section 2 row" in e for e in errs), errs)

    def test_altered_row_corner_text_fails(self):
        self.alter_row("@ FS / 125", "@ SS / 125")
        errs = sf.check(self.tmp)
        self.assertTrue(any("occurs 0x" in e for e in errs), errs)
        self.assertTrue(any("not covered" in e for e in errs), errs)

    def test_unlisted_extra_copy_in_row_fails(self):
        self.alter_row("record", "(grid 61.64–70.0) record")
        errs = sf.check(self.tmp)
        self.assertTrue(any("not covered by any printed string" in e for e in errs), errs)

    def test_repeated_figure_listed_twice_passes_and_one_copy_altered_fails(self):
        self.alter_row("record", "again 61.64 dB @ FS / 125 °C record")
        self.fig(printed=["61.64 dB @ FS / 125 °C"] * 2)
        self.assertEqual(sf.check(self.tmp), [])
        self.alter_row("record", "again 61.65 dB @ FS / 125 °C record")
        errs = sf.check(self.tmp)
        self.assertTrue(any("occurs 1x" in e and "lists 2x" in e for e in errs), errs)

    def test_repeated_figure_listed_once_fails(self):
        self.alter_row("record", "again 61.64 dB @ FS / 125 °C record")
        errs = sf.check(self.tmp)
        self.assertTrue(any("occurs 2x" in e for e in errs), errs)

    def test_corner_missing_from_printed_fails(self):
        self.fig(printed=["61.64 dB"])
        errs = sf.check(self.tmp)
        self.assertTrue(any("binding corner 'FS / 125 °C'" in e for e in errs), errs)

    def test_negative_temp_corner_text(self):
        self.assertEqual(sf.corner_text({"corner": "ss", "temp_c": -40}), "SS / \u221240 °C")

    def test_expected_disagrees_with_printed_fails(self):
        self.fig(expected=61.63)
        errs = sf.check(self.tmp)
        self.assertTrue(any("disagrees with printed" in e for e in errs), errs)

    def test_tol_disagrees_with_printed_precision_fails(self):
        self.fig(tol=0.05)
        errs = sf.check(self.tmp)
        self.assertTrue(any("printed precision" in e for e in errs), errs)

    def test_missing_row_fails(self):
        self.fig(row_match="No such row")
        errs = sf.check(self.tmp)
        self.assertTrue(any("found 0" in e for e in errs), errs)

    def test_record_cited_only_outside_row_fails(self):
        self.alter_row(f"record `{RID}`", "record elsewhere")
        self.write_spec((self.tmp / sf.SPEC).read_text(encoding="utf-8").replace(
            "Summary:", f"Summary (`{RID}`):"))
        errs = sf.check(self.tmp)
        self.assertTrue(any("not cited in its section 2 row" in e for e in errs), errs)

    def test_altered_record_data_fails(self):
        p = self.tmp / sf.OPAMP_RECORDS / f"{RID}-ac.csv"
        p.write_text(CSV.replace("61.6392", "60.1000"))
        self.assertTrue(any("recomputed" in e for e in sf.check(self.tmp)))

    def test_wrong_binding_corner_fails(self):
        self.fig(at={"corner": "ss", "temp_c": 125, "supply_v": 1.8})
        self.assertTrue(any("binding corner" in e for e in sf.check(self.tmp)))

    def test_cited_record_id_missing_fails(self):
        self.write_spec(SPEC.replace(RID, "20261001-000000-abcdef2"))
        errs = sf.check(self.tmp)
        self.assertTrue(any("does not exist" in e for e in errs), errs)

    def test_id_outside_section2_ignored(self):
        self.assertEqual(sf.check(self.tmp), [])

    def test_unknown_key_fails(self):
        self.fig(key="nope")
        self.assertTrue(any("cannot recompute" in e for e in sf.check(self.tmp)))


class MarkedRecordIdTests(unittest.TestCase):
    """Issue #510: `git_sha` marks a revision that was unpushed or dirty when
    stamped (`<rev>-unpushed[-dirty]`), so a record id carries the marks between
    its revision and its token; the id grammar must read the whole id."""

    MARKED = f"{RID}-unpushed-dirty-beef01"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        rec = self.tmp / sf.OPAMP_RECORDS
        rec.mkdir(parents=True)
        (rec / f"{self.MARKED}-ac.csv").write_text(CSV)
        (rec / f"{self.MARKED}.json").write_text("{}")
        (self.tmp / "spec").mkdir()
        (self.tmp / "manifests").mkdir()
        (self.tmp / sf.SPEC).write_text(SPEC.replace(RID, self.MARKED), encoding="utf-8")
        (self.tmp / sf.MAPPING).write_text(json.dumps(MAPPING).replace(RID, self.MARKED), encoding="utf-8")

    def test_marked_id_is_read_whole(self):
        for rid in (self.MARKED, f"{RID}-unpushed-beef01", f"{RID}-dirty-beef01", f"{RID}-beef01", RID):
            with self.subTest(rid=rid):
                self.assertEqual(sf.ID_RE.findall(f"record `{rid}` and {rid}-ac.csv"), [rid] * 2)

    def test_marked_record_cited_as_a_figure_passes(self):
        self.assertEqual(sf.check(self.tmp), [])

    def test_marked_campaign_variant_resolves(self):
        rec = self.tmp / sf.OPAMP_RECORDS
        (rec / f"{self.MARKED}.json").rename(rec / f"{self.MARKED}-psrr-noise.json")
        self.assertEqual(sf.resolve_record(self.tmp, self.MARKED),
                         (rec / f"{self.MARKED}-psrr-noise.json", None))


class SupplyBindingTests(unittest.TestCase):
    """Binding supply (issue #172). Fixture: power-like max with two supplies at ff/125."""
    PSPEC = SPEC.replace("| Other row |", f"| Quiescent power | superseded sizing **131.92 µW @ FF / 125 °C / 1.98 V** `{RID}` |\n| Other row |")
    HDR = "corner,temp_c,vdd_v,gain_dc_db,pq_w\n"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        rec = self.tmp / sf.OPAMP_RECORDS
        rec.mkdir(parents=True)
        (rec / f"{RID}.json").write_text("{}")
        (self.tmp / "spec").mkdir()
        (self.tmp / "manifests").mkdir()
        self.write_spec(self.PSPEC)
        self.rows = ["tt,27.0,1.8,66.0,0.00005", "fs,125.0,1.8,61.6392,0.00006",
                     "ss,-40.0,1.62,68.0,0.00004", "ff,125.0,1.98,70.0,0.00013192",
                     "ff,125.0,1.62,70.0,0.00010"]
        self.points = [{"corner": c, "temp_c": t, "vdd_v": v} for c, t, v in
                       [("tt", 27, 1.8), ("fs", 125, 1.8), ("ss", -40, 1.62), ("ff", 125, 1.98), ("ff", 125, 1.62)]]
        self.set_map()

    def set_map(self, at=None, printed=None, **kw):
        m = json.loads(json.dumps(MAPPING))
        m["matrices"]["m"]["points"] = self.points
        f = dict(m["figures"][0], row="Quiescent power", key="pq_w", reduce="max", scale=1e6,
                 expected=131.92, tol=0.005, unit="uW", print_supply=True,
                 at=at or {"corner": "ff", "temp_c": 125, "supply_v": 1.98},
                 printed=printed or ["131.92 µW @ FF / 125 °C / 1.98 V"])
        f.update(kw)
        m["figures"].append(f)
        m["figures"] = m["figures"][1:]
        self.write_map(m)

    def write_spec(self, t):
        (self.tmp / sf.SPEC).write_text(t, encoding="utf-8")

    def write_map(self, m):
        (self.tmp / sf.MAPPING).write_text(json.dumps(m), encoding="utf-8")

    def write_rows(self, rows=None):
        (self.tmp / sf.OPAMP_RECORDS / f"{RID}-ac.csv").write_text(self.HDR + "\n".join(rows or self.rows) + "\n")

    def test_distinguishes_actual_supply_and_passes(self):
        self.write_rows()
        self.assertEqual(sf.check(self.tmp), [])

    def test_row_order_irrelevant(self):
        self.write_rows(self.rows[::-1])
        self.assertEqual(sf.check(self.tmp), [])

    def test_coordinated_edit_to_162_fails_with_both_supplies(self):
        self.write_spec(self.PSPEC.replace("1.98 V", "1.62 V"))
        self.set_map(at={"corner": "ff", "temp_c": 125, "supply_v": 1.62},
                     printed=["131.92 µW @ FF / 125 °C / 1.62 V"])
        self.write_rows()
        errs = [e for e in sf.check(self.tmp) if "binding" in e]
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("1.98", errs[0])
        self.assertIn("1.62", errs[0])

    def test_printed_voltage_must_match_numeric_supply(self):
        self.write_spec(self.PSPEC.replace("1.98 V", "1.62 V"))
        self.set_map(printed=["131.92 µW @ FF / 125 °C / 1.62 V"])
        self.write_rows()
        errs = sf.check(self.tmp)
        self.assertTrue(any("printed supply 1.62 V" in e and "1.98" in e for e in errs), errs)

    def test_print_supply_requires_voltage_rendering(self):
        self.write_spec(self.PSPEC.replace(" / 1.98 V", ""))
        self.set_map(printed=["131.92 µW @ FF / 125 °C"])
        self.write_rows()
        self.assertTrue(any("print_supply" in e for e in sf.check(self.tmp)))

    def test_missing_supply_v_fails(self):
        self.set_map(at={"corner": "ff", "temp_c": 125})
        self.write_rows()
        self.assertTrue(any("at.supply_v" in e for e in sf.check(self.tmp)))

    def test_tie_any_tied_point_attains_extremum(self):
        tie = [r.replace("0.00010", "0.00013192") for r in self.rows]
        for order in (tie, tie[::-1]):
            for sv, txt in ((1.98, "1.98"), (1.62, "1.62")):
                self.write_spec(self.PSPEC.replace("1.98 V", f"{txt} V"))
                self.set_map(at={"corner": "ff", "temp_c": 125, "supply_v": sv},
                             printed=[f"131.92 µW @ FF / 125 °C / {txt} V"])
                self.write_rows(order)
                self.assertEqual(sf.check(self.tmp), [], (sv, order))

    def test_non_extremum_point_with_same_corner_fails(self):
        # ff/125/1.62 is not the max, so it cannot be authored as binding.
        self.write_spec(self.PSPEC.replace("1.98 V", "1.62 V"))
        self.set_map(at={"corner": "ff", "temp_c": 125, "supply_v": 1.62},
                     printed=["131.92 µW @ FF / 125 °C / 1.62 V"])
        self.write_rows()
        self.assertTrue(any("claimed" in e for e in sf.check(self.tmp)))

    def test_binding_accepts_the_corner_and_temp_spellings_the_matrix_accepts(self):
        """Issue #490: matrix coverage keys a stripped corner and a six-decimal
        temperature (point_identity); the binding row must compare the same way."""
        for spelling in (" ff ,125.0,1.98", "ff,125.0000001,1.98"):
            self.write_rows([r.replace("ff,125.0,1.98", spelling) for r in self.rows])
            self.assertEqual(sf.check(self.tmp), [], spelling)

    def test_supply_mismatch_detail_selected_under_equivalent_spelling(self):
        self.write_rows([r.replace("ff,125.0,1.98", " ff ,125.0000001,1.98") for r in self.rows])
        self.write_spec(self.PSPEC.replace("1.98 V", "1.62 V"))
        self.set_map(at={"corner": "ff", "temp_c": 125, "supply_v": 1.62},
                     printed=["131.92 µW @ FF / 125 °C / 1.62 V"])
        errs = [e for e in sf.check(self.tmp) if "binding" in e]
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("measured supply 1.98 V != claimed supply 1.62 V", errs[0])

    def test_unusable_authored_point_reports_errors_for_both_figures(self):
        self.write_rows([r.replace("61.6392", "60.0") for r in self.rows])
        mapping = json.loads((self.tmp / sf.MAPPING).read_text())
        power = mapping["figures"][0]
        mapping["figures"].append(MAPPING["figures"][0])
        for corner, temp, reason in ((" ", 125, "empty corner"),
                                     ("ff", "NaN", "nonfinite value"),
                                     ("ff", "Infinity", "nonfinite value")):
            with self.subTest(corner=corner, temp=temp):
                power["at"].update(corner=corner, temp_c=temp)
                self.write_map(mapping)
                errs = sf.check(self.tmp)
                self.assertTrue(any(e.startswith("Quiescent power: invalid mapping at")
                                    and reason in e for e in errs), errs)
                self.assertTrue(any(e.startswith("Open-loop DC gain: recomputed min gain_dc_db")
                                    for e in errs), errs)

    def test_unusable_identity_on_the_tied_row_is_a_mismatch_not_a_crash(self):
        self.write_rows([r.replace("ff,125.0,1.98", ",125.0,1.98") for r in self.rows])
        errs = [e for e in sf.check(self.tmp) if "binding corner is" in e]
        self.assertEqual(len(errs), 1, errs)


class MatrixTests(FixtureTests):
    def csv(self, text):
        (self.tmp / sf.OPAMP_RECORDS / f"{RID}-ac.csv").write_text(text)

    def matrix(self, **kw):
        m = json.loads(json.dumps(MAPPING))
        m["matrices"]["m"].update(kw)
        self.write_map(m)

    def errs(self):
        return [e for e in sf.check(self.tmp) if "matrix" in e]

    def test_removed_non_binding_corner_fails(self):
        self.csv("corner,temp_c,vdd_v,gain_dc_db\nfs,125.0,1.8,61.6392\nss,-40.0,1.62,68.0\n")
        e = self.errs()
        self.assertEqual(len(e), 1)
        self.assertIn("missing expected point tt/27 C/1.8 V", e[0])
        self.assertIn(f"{RID}-ac", e[0])

    def test_duplicate_tuple_fails(self):
        self.csv(CSV + "tt,27.0,1.8,67.0\n")
        self.assertTrue(any("duplicate point tt/27 C/1.8 V in rows [1, 4]" in e for e in self.errs()))

    def test_unexpected_supply_fails(self):
        self.csv(CSV.replace("ss,-40.0,1.62", "ss,-40.0,1.98"))
        e = "\n".join(self.errs())
        self.assertIn("unexpected point ss/-40 C/1.98 V", e)
        self.assertIn("missing expected point ss/-40 C/1.62 V", e)

    def test_nonfinite_metric_fails(self):
        for bad in ("nan", "inf", ""):
            self.csv(CSV.replace("66.0", bad))
            self.assertTrue(any("point tt/27 C/1.8 V has nonfinite" in e for e in self.errs()), bad)

    # --- point-identity rows (issue #291): a malformed identity is a malformed
    # row, never a corner that happens to be named "" or a temperature of nan.
    # These are the three inputs on which this gate and
    # sim/opamp-characterization/variants/compare.py used to disagree.

    def test_blank_corner_is_a_malformed_row_not_an_unexpected_point(self):
        self.csv(CSV.replace("tt,27.0,1.8,66.0", ",27.0,1.8,66.0"))
        e = self.errs()
        self.assertTrue(any("row 1 has no usable corner/temp_c/vdd_v" in x
                            and "empty corner" in x for x in e), e)
        self.assertFalse(any("unexpected point" in x for x in e), e)
        self.assertTrue(any("missing expected point tt/27 C/1.8 V" in x for x in e), e)

    def test_padded_corner_keys_as_the_stripped_corner(self):
        self.csv(CSV.replace("tt,27.0,1.8,66.0", " tt ,27.0,1.8,66.0"))
        self.assertEqual(self.errs(), [])

    def test_nonfinite_identity_is_a_malformed_row(self):
        """A nan temp_c used to become its own dict key (nan != nan), so it was
        reported as an unexpected point and could never trip the duplicate
        check. Both copies of the row are now malformed rows."""
        self.csv(CSV + "tt,nan,1.8,66.0\ntt,nan,1.8,67.0\n")
        e = self.errs()
        for n in (4, 5):
            self.assertTrue(any(f"row {n} has no usable corner/temp_c/vdd_v" in x
                                and "nonfinite value" in x for x in e), (n, e))
        self.assertFalse(any("nan" in x and "unexpected point" in x for x in e), e)
        self.assertFalse(any("missing expected point" in x for x in e), e)

    def test_nonfinite_supply_is_a_malformed_row(self):
        self.csv(CSV.replace("tt,27.0,1.8,66.0", "tt,27.0,inf,66.0"))
        e = self.errs()
        self.assertTrue(any("row 1 has no usable corner/temp_c/vdd_v" in x
                            and "nonfinite value" in x for x in e), e)
        self.assertFalse(any("unexpected point" in x for x in e), e)

    def test_axes_paired_supply_and_exclusion(self):
        self.matrix(points=None)
        m = json.loads((self.tmp / sf.MAPPING).read_text())
        del m["matrices"]["m"]["points"]
        m["matrices"]["m"].update(
            axes={"corner": ["tt", "fs", "ss"], "temp_c": [-40, 27, 125]},
            supply={"mode": "paired_with_corner", "by_corner": {"tt": 1.8, "fs": 1.8, "ss": 1.62}},
            exclude=[{"corner": "tt", "temp_c": -40}, {"corner": "tt", "temp_c": 125},
                     {"corner": "fs", "temp_c": -40}, {"corner": "fs", "temp_c": 27},
                     {"corner": "ss", "temp_c": 27}, {"corner": "ss", "temp_c": 125}])
        self.write_map(m)
        self.assertEqual(sf.check(self.tmp), [])
        m["matrices"]["m"]["exclude"].append({"corner": "ff", "temp_c": 27})
        self.write_map(m)
        self.assertTrue(any("matches no expected point" in e for e in self.errs()))

    def test_paired_supply_is_not_cartesian(self):
        m = json.loads((self.tmp / sf.MAPPING).read_text())
        del m["matrices"]["m"]["points"]
        m["matrices"]["m"].update(
            axes={"corner": ["tt", "ss"], "temp_c": [27]},
            supply={"mode": "cartesian", "values": [1.62, 1.8]})
        self.write_map(m)
        self.assertTrue(any("missing expected point" in e for e in self.errs()))

    def test_missing_matrix_fails(self):
        m = json.loads((self.tmp / sf.MAPPING).read_text())
        m["figures"][0]["matrix"] = "nope"
        self.write_map(m)
        self.assertTrue(any("no authored matrix 'nope'" in e for e in sf.check(self.tmp)))

    def test_matrix_dataset_mismatch_fails(self):
        self.matrix(csv="other")
        self.assertTrue(any("matrix m csv" in e for e in self.errs()))

    def test_where_filtered_datasets_checked_independently(self):
        rows = ["corner,temp_c,vdd_v,cm_point,gain_dc_db"]
        for cm in ("mid", "window"):
            rows += [f"tt,27.0,1.8,{cm},66.0", f"fs,125.0,1.8,{cm},61.6392", f"ss,-40.0,1.62,{cm},68.0"]
        full = "\n".join(rows) + "\n"
        m = json.loads(json.dumps(MAPPING))
        base = m["matrices"]["m"]
        m["matrices"] = {"mid": dict(base, where={"cm_point": "mid"}),
                         "win": dict(base, where={"cm_point": "window"})}
        f0 = m["figures"][0]
        m["figures"] = [dict(f0, matrix="mid", where={"cm_point": "mid"}),
                        dict(f0, row="Other row", matrix="win", where={"cm_point": "window"})]
        self.write_map(m)
        self.csv(full)
        self.assertEqual(self.errs(), [])
        self.csv(full.replace("tt,27.0,1.8,window,66.0\n", ""))
        e = self.errs()
        self.assertEqual(len(e), 1)
        self.assertIn("matrix win", e[0])

    def test_shared_matrix_reported_once(self):
        m = json.loads(json.dumps(MAPPING))
        m["figures"].append(dict(m["figures"][0], row="Other row", key="gain_dc_db"))
        self.write_map(m)
        self.csv("corner,temp_c,vdd_v,gain_dc_db\nfs,125.0,1.8,61.6392\nss,-40.0,1.62,68.0\n")
        self.assertEqual(len(self.errs()), 1)


class CampaignFigureTests(unittest.TestCase):
    CJ = "sim/x/records/camp.campaign.json"
    MD = "sim/x/records/camp.md"
    SPEC = ("# spec\n## 2. Targets\n| P | T |\n|---|---|\n"
            "| Input-referred offset | previous DUT: sigma 8.69 mV @ SS / 27 °C [camp.md](../sim/x/records/camp.md) camp.campaign.json |\n## 3. x\n")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "spec").mkdir()
        (self.tmp / "manifests").mkdir()
        (self.tmp / "sim/x/records").mkdir(parents=True)
        (self.tmp / self.MD).write_text("x")
        self.write_json(n_ok_ss=300)
        (self.tmp / sf.SPEC).write_text(self.SPEC, encoding="utf-8")
        fig = {"row": "Input-referred offset", "campaign_json": self.CJ, "record_md": self.MD,
               "corners": ["tt", "ss"], "n_per_corner": 300, "key": "sigma_v", "reduce": "max",
               "scale": 1000.0, "expected": 8.69, "tol": 0.005, "unit": "mV",
               "at": {"corner": "ss", "temp_c": 27}, "printed": ["8.69 mV @ SS / 27 °C"],
               "scope": "historical", "scope_text": "previous DUT", "historical_reason": "fixture",
               "legacy_unverified": True}
        (self.tmp / sf.MAPPING).write_text(json.dumps({"figures": [], "campaign_figures": [fig]}))

    def write_json(self, n_ok_ss):
        def st(sig, n_ok):
            return {"n_requested": 300, "n_ok": n_ok, "n_failed": 300 - n_ok, "sigma_v": sig}
        (self.tmp / self.CJ).write_text(json.dumps(
            {"temp_c": 27.0, "corners": {"tt": st(0.0085, 300), "ss": st(0.0086919, n_ok_ss)}}))

    def test_passes(self):
        self.assertEqual(sf.check(self.tmp), [])

    def test_altered_summary_fails(self):
        (self.tmp / self.CJ).write_text((self.tmp / self.CJ).read_text().replace("0.0086919", "0.0087919"))
        self.assertTrue(any("recomputed" in e for e in sf.check(self.tmp)))

    def test_failed_samples_fail(self):
        self.write_json(n_ok_ss=299)
        self.assertTrue(any("expected 300 ok / 0 failed" in e for e in sf.check(self.tmp)))

    def test_altered_spec_copy_fails(self):
        (self.tmp / sf.SPEC).write_text(self.SPEC.replace("8.69", "8.68"), encoding="utf-8")
        self.assertTrue(any("occurs 0x" in e for e in sf.check(self.tmp)))


class OffsetPvtFigureTests(unittest.TestCase):
    """Exercise the spec gate with the archived PVT record and a mutable spec/DUT."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mapping = json.loads((_paths.REPO / sf.MAPPING).read_text())
        self.fig, = (f for f in mapping["campaign_figures"] if "campaign_plan" in f)
        self.mapping = self.root / sf.MAPPING
        self.mapping.parent.mkdir()
        self.write_mapping()
        self.spec = self.root / sf.SPEC
        self.spec.parent.mkdir()
        self.row, = sf.table_rows(sf.section2((_paths.REPO / sf.SPEC).read_text()), self.fig["row_match"])
        self.write_row(self.row)
        (self.root / "sim").symlink_to(_paths.REPO / "sim")
        self.dut = self.root / sf._dut_identity().CURRENT_NETLIST_REL
        self.dut.parent.mkdir(parents=True)
        shutil.copyfile(_paths.REPO / sf._dut_identity().CURRENT_NETLIST_REL, self.dut)

    def write_row(self, row):
        self.spec.write_text("## 2. Targets\n" + row + "\n")

    def write_mapping(self):
        self.mapping.write_text(json.dumps({"figures": [], "campaign_figures": [self.fig]}))

    def test_row_has_six_cells_with_the_binding_and_status_visible(self):
        cells = re.split(r"(?<!\\)\|", self.row.strip("|"))
        self.assertEqual(len(cells), 6)
        self.assertEqual(cells[2].strip(), "—")
        self.assertIn(self.fig["printed"][1], cells[4])
        self.assertIn("not met", cells[5])

    def test_altered_value_or_link_fails_even_with_original_link_text(self):
        self.assertEqual(sf.check(self.root), [])
        for old, new, diagnostic in (("29.78", "19.78", "occurs 0x"),
                                     ("](../" + self.fig["record_md"], "](../wrong", "missing link")):
            with self.subTest(new=new):
                self.write_row(self.row.replace(old, new))
                self.assertTrue(any(diagnostic in e for e in sf.check(self.root)))

    def test_binding_supply_comes_from_measured_rows(self):
        # Change prose and mapping together. Their mutual agreement is insufficient.
        self.write_row(self.row.replace("SS / 125 °C / 1.80 V", "SS / 125 °C / 1.62 V"))
        self.fig["printed"] = [s.replace("1.80 V", "1.62 V") for s in self.fig["printed"]]
        self.fig["at"]["supply_v"] = 1.62
        self.write_mapping()
        self.assertTrue(any("binding corner is" in e for e in sf.check(self.root)))

    def test_current_claim_fails_after_canonical_dut_changes(self):
        self.dut.write_text("* revised canonical netlist\n")
        self.assertTrue(any("stale design" in e for e in sf.check(self.root)))


class ScopeProvenanceTests(unittest.TestCase):
    """DUT scope and provenance (issue #186). Fixture: a current-design gain
    figure on a record whose dut block names a snapshot equal to the canonical
    netlist."""
    NET = b"* canonical DUT\n.subckt opamp_core\n.ends\n"
    SNAP = "sim/opamp-characterization/netlist-snapshots/" + RID + "/opamp_core.spice"
    CSPEC = SPEC.replace("| Open-loop DC gain | superseded sizing: worst-case",
                         "| Open-loop DC gain | on the current sizing: worst-case")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        rec = self.tmp / sf.OPAMP_RECORDS
        rec.mkdir(parents=True)
        (rec / f"{RID}-ac.csv").write_text(CSV)
        (self.tmp / "spec").mkdir()
        (self.tmp / "manifests").mkdir()
        (self.tmp / "design/netlist").mkdir(parents=True)
        (self.tmp / "design/netlist/opamp_core.spice").write_bytes(self.NET)
        (self.tmp / self.SNAP).parent.mkdir(parents=True)
        (self.tmp / self.SNAP).write_bytes(self.NET)
        self.write_record(self.NET)
        self.write_spec(self.CSPEC)
        self.fig()

    def write_record(self, data, dut=True):
        import hashlib
        rec = {"record_id": RID}
        if dut:
            rec["dut"] = {"source_path": "design/netlist/opamp_core.spice", "snapshot_path": self.SNAP,
                          "sha256": "sha256:" + hashlib.sha256(data).hexdigest()}
        (self.tmp / sf.OPAMP_RECORDS / f"{RID}.json").write_text(json.dumps(rec))

    def write_spec(self, t):
        (self.tmp / sf.SPEC).write_text(t, encoding="utf-8")

    def fig(self, **kw):
        f = dict(MAPPING["figures"][0], scope="current", scope_text="on the current sizing")
        for k in ("historical_reason", "legacy_unverified"):
            f.pop(k, None)
        f.update(kw)
        self.write_map({"matrices": MAPPING["matrices"], "figures": [f]})

    def write_map(self, m):
        (self.tmp / sf.MAPPING).write_text(json.dumps(m), encoding="utf-8")

    def errs(self):
        return sf.check(self.tmp)

    def test_current_verified_equal_passes(self):
        self.assertEqual(self.errs(), [])

    def test_current_other_dut_fails_despite_correct_numbers(self):
        other = b"* an older DUT\n"
        (self.tmp / self.SNAP).write_bytes(other)
        self.write_record(other)
        errs = self.errs()
        self.assertTrue(any("DUT mismatch" in e for e in errs), errs)
        self.assertFalse(any("recomputed" in e for e in errs), errs)

    def test_current_missing_snapshot_fails(self):
        (self.tmp / self.SNAP).unlink()
        self.assertTrue(any("snapshot missing" in e for e in self.errs()))

    def test_current_corrupt_snapshot_fails(self):
        (self.tmp / self.SNAP).write_bytes(self.NET + b"* edited\n")
        self.assertTrue(any("corrupted" in e for e in self.errs()))

    def test_current_missing_canonical_netlist_fails(self):
        (self.tmp / "design/netlist/opamp_core.spice").unlink()
        self.assertTrue(any("current netlist missing" in e for e in self.errs()))

    def test_current_legacy_record_fails(self):
        self.write_record(self.NET, dut=False)
        self.assertTrue(any("no verified `dut` block" in e for e in self.errs()))

    def test_current_cannot_be_marked_legacy(self):
        self.write_record(self.NET, dut=False)
        self.fig(legacy_unverified=True)
        self.assertTrue(any("no verified `dut` block" in e for e in self.errs()))

    def test_historical_legacy_needs_explicit_flag(self):
        self.write_record(self.NET, dut=False)
        self.write_spec(SPEC)
        self.fig(scope="historical", scope_text="superseded sizing", historical_reason="why")
        self.assertTrue(any("legacy_unverified" in e for e in self.errs()))
        self.fig(scope="historical", scope_text="superseded sizing", historical_reason="why",
                 legacy_unverified=True)
        self.assertEqual(self.errs(), [])

    def test_historical_verified_other_dut_is_allowed_but_integrity_checked(self):
        other = b"* an older DUT\n"
        (self.tmp / self.SNAP).write_bytes(other)
        self.write_record(other)
        self.write_spec(SPEC)
        self.fig(scope="historical", scope_text="superseded sizing", historical_reason="why")
        self.assertEqual(self.errs(), [])
        (self.tmp / self.SNAP).write_bytes(other + b"* edited\n")
        self.assertTrue(any("corrupted" in e for e in self.errs()))

    def test_legacy_flag_on_record_with_dut_fails(self):
        self.write_spec(SPEC)
        self.fig(scope="historical", scope_text="superseded sizing", historical_reason="why",
                 legacy_unverified=True)
        self.assertTrue(any("carries a `dut` block" in e for e in self.errs()))

    def test_historical_needs_reason(self):
        self.write_spec(SPEC)
        self.fig(scope="historical", scope_text="superseded sizing")
        self.assertTrue(any("historical_reason" in e for e in self.errs()))

    def test_missing_or_unknown_scope_fails(self):
        self.fig(scope=None)
        self.assertTrue(any("scope must be one of" in e for e in self.errs()))
        self.fig(scope="recent")
        self.assertTrue(any("scope must be one of" in e for e in self.errs()))

    def test_prose_calls_current_figure_historical_fails(self):
        # JSON says current; the row's prose describes the figure as superseded.
        self.write_spec(self.CSPEC.replace("on the current sizing: worst-case",
                                           "on the current sizing, superseded by none, but historical: worst-case"))
        self.assertTrue(any("describes it as historical" in e for e in self.errs()))

    def test_prose_scope_text_absent_fails(self):
        # JSON says current but the row carries no current-design wording.
        self.write_spec(SPEC)
        self.assertTrue(any("does not occur within" in e for e in self.errs()))

    def test_historical_json_with_current_prose_fails(self):
        self.fig(scope="historical", scope_text="on the current sizing", historical_reason="why")
        self.assertTrue(any("contains no historical word" in e for e in self.errs()))

    def test_current_scope_text_with_historical_word_fails(self):
        self.write_spec(self.CSPEC.replace("on the current sizing", "on the current (superseded) sizing"))
        self.fig(scope_text="on the current (superseded) sizing")
        self.assertTrue(any("must say 'current'" in e for e in self.errs()))

    def test_scope_text_after_figure_does_not_count(self):
        self.write_spec(SPEC.replace("superseded sizing: worst-case **61.64 dB @ FS / 125 °C**",
                                     "worst-case **61.64 dB @ FS / 125 °C** (current sizing)"))
        self.fig(scope_text="current sizing")
        self.assertTrue(any("does not occur within" in e for e in self.errs()))


class RecordResolutionTests(FixtureTests):
    """Campaign records are written as `<rid>-<campaign>.json` with no bare
    `<rid>.json` sibling (issue #282: the PSRR/noise campaign writes only
    `<rid>-psrr-noise.json`). Both the section-2 citation check and the
    figure's own provenance load must resolve that spelling, and an id that
    matches two campaign records must be an error rather than a silent pick.
    Inherits the whole FixtureTests battery, re-run against that spelling."""

    CAMPAIGN = "psrr-noise"

    def setUp(self):
        super().setUp()
        rec = self.tmp / sf.OPAMP_RECORDS
        (rec / f"{RID}.json").rename(rec / f"{RID}-{self.CAMPAIGN}.json")

    def test_resolve_record_finds_the_campaign_file(self):
        path, err = sf.resolve_record(self.tmp, RID)
        self.assertIsNone(err)
        self.assertEqual(path.name, f"{RID}-{self.CAMPAIGN}.json")

    def test_tokenized_record_cannot_satisfy_a_shortened_citation(self):
        short_id = "20261114-032827-96d9fbc"
        full_id = f"{short_id}-288af8"
        record = Path(sf.OPAMP_RECORDS) / f"{full_id}-{self.CAMPAIGN}.json"
        (self.tmp / record).write_text("{}")
        citation = f"[{full_id}](../{record})"
        self.write_spec(SPEC.replace("Summary:", citation))
        self.assertEqual(sf.check(self.tmp), [])

        broken_link = f"[{full_id}](../{record.parent}/{short_id}-{self.CAMPAIGN}.json)"
        for shortened in (short_id, broken_link):
            with self.subTest(citation=shortened):
                self.write_spec(SPEC.replace("Summary:", shortened))
                self.assertIn(f"section 2 cites record {short_id} which does not exist under {sf.RECORDS_GLOB}",
                              sf.check(self.tmp))

    def test_tokenized_citation_cannot_stand_in_for_legacy_figure_id(self):
        full_id = f"{RID}-288af8"
        (self.tmp / sf.OPAMP_RECORDS / f"{full_id}-{self.CAMPAIGN}.json").write_text("{}")
        self.assertEqual(sf.check(self.tmp), [])
        self.alter_row(RID, full_id)
        self.assertEqual(sf.check(self.tmp),
                         [f"Open-loop DC gain: record {RID} is not cited in its section 2 row"])

    def test_bare_spelling_still_wins_when_both_exist(self):
        (self.tmp / sf.OPAMP_RECORDS / f"{RID}.json").write_text("{}")
        path, err = sf.resolve_record(self.tmp, RID)
        self.assertIsNone(err)
        self.assertEqual(path.name, f"{RID}.json")

    def test_replay_envelope_siblings_are_not_records(self):
        # `<rid>-<bench>.klt.json` / `.request.json` are replay envelopes, and
        # several share one record id: they must not resolve, and must not
        # manufacture an ambiguity between themselves.
        rec = self.tmp / sf.OPAMP_RECORDS
        (rec / f"{RID}-{self.CAMPAIGN}.json").rename(rec / f"{RID}-psrr-vdd.klt.json")
        (rec / f"{RID}-psrr-vss.klt.json").write_text("{}")
        (rec / f"{RID}-psrr-vdd.request.json").write_text("{}")
        path, err = sf.resolve_record(self.tmp, RID)
        self.assertIsNone(err)
        self.assertIsNone(path)
        errs = sf.check(self.tmp)
        self.assertTrue(any("does not exist" in e for e in errs), errs)

    def test_two_campaign_records_are_ambiguous_not_a_silent_pick(self):
        (self.tmp / sf.OPAMP_RECORDS / f"{RID}-ac-pvt.json").write_text("{}")
        path, err = sf.resolve_record(self.tmp, RID)
        self.assertIsNone(path)
        self.assertIn("ambiguously", err)
        errs = sf.check(self.tmp)
        self.assertTrue(any("ambiguously" in e for e in errs), errs)
        self.assertTrue(any(e.startswith("Open-loop DC gain:") and "ambiguously" in e
                            for e in errs), errs)

    def test_same_record_stem_in_different_directories_is_ambiguous(self):
        other = self.tmp / "sim/other/records"
        other.mkdir(parents=True)
        for stem in (f"{RID}-{self.CAMPAIGN}", RID):
            with self.subTest(stem=stem):
                record = self.tmp / sf.OPAMP_RECORDS / f"{stem}.json"
                record.write_text("{}")
                record.with_suffix(".md").write_text("companion report")
                self.assertEqual(sf.resolve_record(self.tmp, RID), (record, None))

                duplicate = other / record.name
                duplicate.write_text('{"other": true}')
                errors = sf.check(self.tmp)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"section 2: record id {RID} resolves ambiguously to 2", errors[0])
                for path in (record, duplicate):
                    self.assertIn(str(path.relative_to(self.tmp)), errors[0])

    def test_md_only_campaign_record_satisfies_the_citation_check(self):
        rec = self.tmp / sf.OPAMP_RECORDS
        (rec / f"{RID}-{self.CAMPAIGN}.json").rename(rec / f"{RID}-{self.CAMPAIGN}.md")
        path, err = sf.resolve_record(self.tmp, RID)
        self.assertIsNone(err)
        self.assertEqual(path.name, f"{RID}-{self.CAMPAIGN}.md")
        # ...but a figure still needs the record JSON for its DUT identity.
        path, err = sf.resolve_record(self.tmp, RID, exts=(".json",),
                                      dirs=(sf.OPAMP_RECORDS,))
        self.assertIsNone(err)
        self.assertIsNone(path)


class CommittedTests(unittest.TestCase):
    def test_committed_spec_agrees_with_records(self):
        self.assertEqual(sf.check(_paths.REPO), [])

    def test_cmrr_1hz_only_regression_changes_minimum_and_binding(self):
        mapping = json.loads((_paths.REPO / sf.MAPPING).read_text(encoding="utf-8"))
        for bias in ("mid", "window"):
            with self.subTest(bias=bias):
                fig, = (f for f in mapping["figures"]
                        if f["csv"] == "cmrr" and f["where"]["cm_point"] == bias)
                record = _paths.RECORDS / f"{fig['record']}-cmrr.csv"
                with record.open(newline="", encoding="utf-8") as f:
                    rows = list(csv.DictReader(f))
                point, = (row for row in rows if row["cm_point"] == bias
                          and row["corner"] == "tt" and float(row["temp_c"]) == 27
                          and float(row["vdd_v"]) == 1.8)
                point["cmrr_1hz_db"] = "49"
                point["acm_1hz_db"] = str(float(point["adm_1hz_db"]) - 49)
                minimum, tied, count = sf.worst(fig, rows)
                self.assertEqual(count, 45)
                self.assertEqual(minimum, 49)
                self.assertEqual(tied, [point])

    def test_committed_scopes_are_explicit(self):
        m = json.loads((_paths.REPO / sf.MAPPING).read_text(encoding="utf-8"))
        allf = m["figures"] + m["campaign_figures"]
        self.assertTrue(all(f.get("scope") in sf.SCOPES for f in allf))
        # The DR-007 campaign predates verified DUT snapshots.
        for f in m["campaign_figures"]:
            if f["record_md"].endswith("campaign-20261009-offset-mc300.md"):
                self.assertEqual(f["scope"], "historical")
                self.assertTrue(f.get("legacy_unverified"))
        # Deterministic current claims cite the DR-013 paired records, the
        # issue #110 independent-supply campaigns, or the issue #282 PSRR
        # re-run, all on the same canonical DUT snapshot.
        for f in m["figures"]:
            if f["scope"] == "current":
                self.assertIn(f["record"], (
                    "20261011-140526-04489d4-7e5893",  # DR-013 paired ac/tran-sr/dc-swing
                    "20261011-141126-04489d4-b4ac6f",  # DR-013 paired icmr/cmrr/tran-step
                    "20261011-194651-046fe81-86146b",  # issue #110 cartesian fleet campaign
                    "20261011-200341-046fe81-f7ce78",  # DR-008 45-point CMRR grid
                    "20261114-032827-96d9fbc-288af8",  # issue #282 PSRR+/PSRR- re-run
                    "20261119-030444-02cc663-b6d61e",  # issue #506 November integrated-noise campaign
                ))

    def test_integrated_noise_range_is_mapped_and_drift_fails(self):
        m = json.loads((_paths.REPO / sf.MAPPING).read_text(encoding="utf-8"))
        noise = {f["reduce"]: f for f in m["figures"] if f.get("key") == "vn_int_100hz_1mhz_uvrms"}
        self.assertEqual({k: v["expected"] for k, v in noise.items()}, {"min": 62.49, "max": 82.19})
        spec = _paths.REPO / "spec" / "target-spec.md"
        text = spec.read_text(encoding="utf-8")
        self.assertEqual(text.count("**62.49–82.19 µV rms**"), 1)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for old in ("62.49", "82.19"):
            with self.subTest(drifted=old):
                # Fixture built from symlinks to the committed tree, with only the
                # spec text substituted: nothing is copied, so the temp dir may sit
                # inside the checkout without the fixture recursing into itself.
                root = tmp / old
                (root / "spec").mkdir(parents=True)
                for entry in _paths.REPO.iterdir():
                    if entry.name != "spec":
                        (root / entry.name).symlink_to(entry)
                for entry in (_paths.REPO / "spec").iterdir():
                    if entry.name != "target-spec.md":
                        (root / "spec" / entry.name).symlink_to(entry)
                (root / "spec" / "target-spec.md").write_text(
                    text.replace("**62.49–82.19 µV rms**", f"**{'62.50' if old == '62.49' else '62.49'}–"
                                 f"{'82.19' if old == '62.49' else '82.20'} µV rms**"), encoding="utf-8")
                errs = sf.check(root)
                self.assertTrue(any("noise" in e.lower() for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
