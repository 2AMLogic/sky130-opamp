"""Check the secondary areas in area.json against the routed GDS using KLayout."""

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

    measured = {
        "per_layer_merged_sum_um2": layer_sum,
        "projected_union_um2": projected.merged().area(),
    }
    matched = True
    for field, area in measured.items():
        area_um2 = round(area * layout.dbu**2, 2)
        print(f"{field}: GDS {area_um2:.2f} µm², area.json {record[field]} µm²")
        if area_um2 != record[field]:
            matched = False
    return 0 if matched else 1


if __name__ == "__main__":
    sys.exit(main())
