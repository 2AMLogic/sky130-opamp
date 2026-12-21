"""Check the bbox and secondary areas in the published integrator area record against the routed GDS using KLayout."""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

import klayout.db as db

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "design" / "bin"))
from integrator_check import BuildError, MANIFEST, load_area_record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO)
    root = parser.parse_args().root
    try:
        manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
        record = load_area_record(root, manifest)
    except (OSError, ValueError, BuildError) as exc:
        sys.exit(str(exc))
    label = manifest["area_record"]
    layout = db.Layout()
    layout.read(str(root / manifest["gds"]))
    top = layout.cell(manifest["top_cell"])

    projected = db.Region()
    layer_sum = 0
    for layer in layout.layer_indices():
        region = db.Region(top.begin_shapes_rec(layer)).merged()
        layer_sum += region.area()
        projected += region

    matched = True

    # Compare integer database units scaled to µm. Only areas are rounded.
    # The recursive polygon regions include routed paths and pin stubs but omit text.
    box = projected.bbox()
    dbu = Decimal(str(layout.dbu))
    bbox = {
        "left": box.left * dbu,
        "bottom": box.bottom * dbu,
        "right": box.right * dbu,
        "top": box.top * dbu,
        "width": box.width() * dbu,
        "height": box.height() * dbu,
    }
    recorded_bbox = record.get("bbox_um") or {}
    for field, value in bbox.items():
        print(f"bbox_um.{field}: GDS {value} µm, {label} {recorded_bbox.get(field)} µm")
        if value != recorded_bbox.get(field):
            matched = False
    bbox_area = round(box.width() * box.height() * dbu**2, 2)
    print(f"area_um2: GDS bbox {bbox_area:.2f} µm², {label} {record['area_um2']} µm²")
    if bbox_area != record["area_um2"]:
        matched = False

    measured = {
        "per_layer_merged_sum_um2": layer_sum,
        "projected_union_um2": projected.merged().area(),
    }
    for field, area in measured.items():
        area_um2 = round(area * dbu**2, 2)
        print(f"{field}: GDS {area_um2:.2f} µm², {label} {record[field]} µm²")
        if area_um2 != record[field]:
            matched = False
    return 0 if matched else 1


if __name__ == "__main__":
    sys.exit(main())
