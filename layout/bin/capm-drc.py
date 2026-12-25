#!/usr/bin/env python3
"""MiM-capacitor (``capm``) DRC with the PDK's own KLayout decks (issue #569).

``klt drc --deck sky130`` transcribes only some ``capm`` rules and reports the
rest as unchecked, and Magic's deck lacks some too. This runs the two decks
the pinned PDK ships, front-end (``capm``) checks enabled, on one cell:

* ``sky130A_mr.drc`` with ``-rd feol=true``;
* ``sky130A.lydrc``, whose ``FEOL`` switch is a constant set to ``false``: a
  scratch copy with that one line flipped is run, and the PDK is not touched.

The verdict covers ``capm.*`` categories only. Every other category the decks
report is recorded in ``other_violations``, not judged and not dropped.

    python3 layout/bin/capm-drc.py layout/<cell>/cell.json
    python3 layout/bin/capm-drc.py layout/<cell>/cell.json --negative-control

Writes ``<cell>/capm-drc/capm-drc.json`` (``negative-control.json`` for the
control, which adds an undersized ``capm`` plate to a scratch copy and must
see ``capm.1``). Needs ``PDK_ROOT`` at the pinned PDK and a ``klayout``
binary; the control also needs the KLayout Python bindings.

Exit 0: no ``capm`` violation (control: caught). Exit 3: ``capm`` violations
(control: missed). Exit 1: a deck did not run.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _klt_common import PDK_PIN, BuildError, write_json  # noqa: E402

FEOL_OFF = re.compile(r"^FEOL\s*=\s*false\b", re.MULTILINE)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def enable_feol(deck_text: str) -> str:
    """Flip the ``.lydrc``'s constant ``FEOL = false``; exactly one line."""
    text, count = FEOL_OFF.subn("FEOL    = true", deck_text)
    if count != 1:
        raise BuildError(f"expected one 'FEOL = false' line, found {count}")
    return text


def parse_report(path: Path) -> tuple[list[str], dict[str, int]]:
    """``(capm categories the deck ran, violation count by category)``."""
    root = ET.parse(path).getroot()
    ran = sorted(
        {
            name
            for c in root.iter("category")
            if (name := c.findtext("name")) and name.startswith("capm.")
        }
    )
    counts = collections.Counter(
        (item.findtext("category") or "").strip("'")
        for item in root.iter("item")
    )
    return ran, dict(sorted(counts.items()))


def run_deck(deck: Path, gds: Path, report: Path, extra: list[str]) -> None:
    proc = subprocess.run(
        ["klayout", "-b", "-r", str(deck), "-rd", f"input={gds}",
         "-rd", f"report={report}", *extra],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode or not report.is_file():
        raise BuildError(
            f"{deck.name} failed (exit {proc.returncode}):\n{proc.stdout[-2000:]}\n{proc.stderr}"
        )


def seed_violation(source: Path, target: Path) -> None:
    """Copy *source* with a 0.5 um wide ``capm`` plate added clear of the cell."""
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(source))
    top = layout.top_cell()
    x = top.bbox().right + round(20 / layout.dbu)
    top.shapes(layout.layer(89, 44)).insert(
        db.Box(x, 0, x + round(0.5 / layout.dbu), round(5 / layout.dbu))
    )
    layout.write(str(target))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cell_json", type=Path)
    parser.add_argument("--negative-control", action="store_true")
    args = parser.parse_args(argv)
    spec = json.loads(args.cell_json.read_text())
    cell_dir = args.cell_json.resolve().parent
    gds = cell_dir / f"{spec['cell']}.gds"
    pin = json.loads(PDK_PIN.read_text())
    try:
        pdk = Path(os.environ["PDK_ROOT"]) / pin["variant"]
        sources = (pdk / "SOURCES").read_text().strip()
        if pin["open_pdks_commit"] not in sources:
            raise BuildError(f"PDK {sources!r} != pinned {pin['open_pdks_commit']}")
        drc_dir = pdk / "libs.tech" / "klayout" / "drc"
        mr, lydrc = drc_dir / "sky130A_mr.drc", drc_dir / "sky130A.lydrc"
        with tempfile.TemporaryDirectory(prefix="capm-drc-") as tmp:
            t = Path(tmp)
            target = gds
            if args.negative_control:
                target = t / gds.name
                seed_violation(gds, target)
            patched = t / "sky130A.feol.lydrc"
            patched.write_text(enable_feol(lydrc.read_text()))
            decks = []
            for source, deck, extra in (
                (mr, mr, ["-rd", "feol=true"]),
                (lydrc, patched, []),
            ):
                report = t / f"{source.name}.lyrdb"
                run_deck(deck, target, report, extra)
                ran, counts = parse_report(report)
                if not ran:
                    raise BuildError(f"{source.name} ran no capm rule")
                decks.append(
                    {
                        "deck": source.name,
                        "deck_sha256": sha256(source),
                        "feol": "-rd feol=true" if extra else "FEOL constant set true in a scratch copy",
                        "capm_rules_run": ran,
                        "capm_violations": {k: v for k, v in counts.items() if k.startswith("capm.")},
                        "other_violations": {k: v for k, v in counts.items() if not k.startswith("capm.")},
                    }
                )
    except (BuildError, KeyError, OSError) as exc:
        print(f"capm-drc: {exc}", file=sys.stderr)
        return 1

    violated = sorted({k for d in decks for k in d["capm_violations"]})
    version = subprocess.run(
        ["klayout", "-v"], capture_output=True, text=True, check=False
    ).stdout.strip()
    result = {
        "cell": spec["cell"],
        "gds_sha256": sha256(gds),
        "pdk": sources,
        "klayout": version,
        "decks": decks,
        "capm_violated_rules": violated,
        "capm_status": "violations" if violated else "clean",
    }
    out = cell_dir / "capm-drc"
    if args.negative_control:
        result["gds_sha256"] = None
        result["seeded_on_gds_sha256"] = sha256(gds)
        result["caught"] = "capm.1" in violated
        write_json(out / "negative-control.json", result)
        print(f"negative control: capm.1 {'caught' if result['caught'] else 'MISSED'}")
        return 0 if result["caught"] else 3
    write_json(out / "capm-drc.json", result)
    print(f"capm: {result['capm_status']} {violated}")
    return 3 if violated else 0


if __name__ == "__main__":
    sys.exit(main())
