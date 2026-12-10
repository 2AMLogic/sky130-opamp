"""Check the bbox and secondary areas in area.json against the routed GDS using KLayout."""

import json
import sys
from pathlib import Path

import klayout.db as db


def main():
    directory = Path(__file__).resolve().parent
    record = json.loads((directory / "area.json").read_text())
    layout = db.Layout()
    layout.read(str(directory.parents[1] / record["gds"]))
    top = layout.cell(record["block"])
    if top is None:
        sys.exit(f"Missing GDS cell {record['block']}")

    projected = db.Region()
    layer_sum = 0
    for layer in layout.layer_indices():
        region = db.Region(top.begin_shapes_rec(layer)).merged()
        layer_sum += region.area()
        projected += region

    matched = True

    # Primary footprint: the top-cell bounding box over all layers (DR-021).
    # integrator_check.py trusts the coordinates recorded in area.json, so they
    # are compared with the routed cell here; a reroute that moves an edge fails
    # until the record is re-measured.
    box = top.bbox()
    dbu = layout.dbu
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
        value = round(value, 2)
        print(f"bbox_um.{field}: GDS {value:.2f} µm, area.json {recorded_bbox.get(field)} µm")
        if value != recorded_bbox.get(field):
            matched = False
    bbox_area = round(box.width() * box.height() * dbu**2, 2)
    print(f"area_um2: GDS bbox {bbox_area:.2f} µm², area.json {record['area_um2']} µm²")
    if bbox_area != record["area_um2"]:
        matched = False

    measured = {
        "per_layer_merged_sum_um2": layer_sum,
        "projected_union_um2": projected.merged().area(),
    }
    for field, area in measured.items():
        area_um2 = round(area * dbu**2, 2)
        print(f"{field}: GDS {area_um2:.2f} µm², area.json {record[field]} µm²")
        if area_um2 != record[field]:
            matched = False
    return 0 if matched else 1


if __name__ == "__main__":
    sys.exit(main())
