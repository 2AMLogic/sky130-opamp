#!/usr/bin/env python3
"""GDSII stream hygiene and committed-cell import for ``compose-cell.py``.

The klt-free half of the compose chain, split out of ``compose-cell.py``
(issue #438) and re-exported from it, so every name the script has always
exposed still resolves there.

* **Byte hygiene.** A GDSII stream carries modification/access timestamps in
  its ``BGNLIB``/``BGNSTR`` records. :func:`normalize_gds_timestamps` zeroes
  those twelve-short date fields in place (and reports whether anything was
  non-zero), so ``--check``'s SHA-256 comparison of two streams is meaningful
  regardless of the writer.
* **Committed-cell import** (issue #210). ``blocks[].cell`` places an
  already-committed GDS. :func:`validate_blocks` checks the stream (exists,
  inside the repo, defines ``cell_name``) before any tool runs, and
  :func:`stage_import` copies it into the scratch ``gen/`` with timestamps
  normalised on the *copy only*, next to a ``*.import.json`` identity record
  (source and staged SHA-256 plus the metadata) that ``--check`` diffs. The
  source is never written.

The stream walkers share one GDSII record iterator (:func:`_gds_records`);
a record shorter than its own four-byte header is a ``BuildError``.
"""

from __future__ import annotations

import hashlib
import shutil
import struct
from collections.abc import Iterator
from pathlib import Path

from _klt_common import BuildError, write_json

REPO_ROOT = Path(__file__).resolve().parents[2]

#: GDSII record types whose payload is two 6-short timestamps.
_GDS_BGNLIB = 0x0102
_GDS_BGNSTR = 0x0502
_GDS_STRNAME = 0x0606
_GDS_SNAME = 0x1206  # structure named by an SREF or AREF
_GDS_ENDLIB = 0x0400


def _gds_records(path: Path, data: bytes | bytearray) -> Iterator[tuple[int, int, int]]:
    """Yield ``(record type, payload start, payload end)`` per GDSII record.

    Walks the ``[length u16be][type u16be][payload]`` records of *data* up to
    and including ``ENDLIB``. Payload *offsets* are yielded rather than copies
    so a caller can rewrite its ``bytearray`` in place while iterating.
    """
    offset = 0
    while offset + 4 <= len(data):
        length, rectype = struct.unpack_from(">HH", data, offset)
        if length < 4:
            raise BuildError(f"{path}: malformed GDS record at byte {offset}")
        yield rectype, offset + 4, offset + length
        if rectype == _GDS_ENDLIB:
            break
        offset += length


def normalize_gds_timestamps(path: Path) -> bool:
    """Zero the BGNLIB/BGNSTR timestamps of a GDSII stream in place.

    Returns True when any timestamp was non-zero (i.e. the file changed).
    """
    data = bytearray(path.read_bytes())
    changed = False
    for rectype, start, end in _gds_records(path, data):
        if rectype in (_GDS_BGNLIB, _GDS_BGNSTR) and any(data[start:end]):
            data[start:end] = bytes(end - start)
            changed = True
    if changed:
        path.write_bytes(bytes(data))
    return changed


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# Imported (committed) cells
# --------------------------------------------------------------------------

#: Suffix of the per-import identity record written next to the staged copy.
IMPORT_RECORD = ".import.json"


def gds_cell_names(path: Path) -> list[str]:
    """STRNAME records of a GDSII stream (the cells it defines), in order."""
    data = path.read_bytes()
    names: list[str] = []
    for rectype, start, end in _gds_records(path, data):
        if rectype == _GDS_STRNAME:
            names.append(data[start:end].rstrip(b"\x00").decode())
    return names


def gds_top_cell_names(path: Path, data: bytes) -> set[str]:
    """Top cells are defined structures that no instance references."""
    defined = set()
    referenced = set()
    for rectype, start, end in _gds_records(path, data):
        if rectype == _GDS_STRNAME:
            defined.add(data[start:end].rstrip(b"\x00").decode())
        elif rectype == _GDS_SNAME:
            referenced.add(data[start:end].rstrip(b"\x00").decode())
        elif rectype == _GDS_ENDLIB:
            return defined - referenced
    raise BuildError(f"{path}: missing GDS ENDLIB record")


def gds_top_labels(
    path: Path, cell: str
) -> tuple[float, dict[tuple[int, int, int, int], set[str]]]:
    """Return DBU in micrometres and TEXT names keyed by layer/type/x/y.

    Only TEXT elements of the named top structure count. In particular a
    child-cell label at the same location cannot satisfy a boundary pad.
    Coordinates in the keys are integer GDS database units.
    """
    data = path.read_bytes()
    if gds_top_cell_names(path, data) != {cell}:
        raise BuildError(f"{path}: expected a single GDS top cell {cell!r}")
    dbu_um = None
    labels: dict[tuple[int, int, int, int], set[str]] = {}
    in_top = False
    in_text = False
    for rectype, start, end in _gds_records(path, data):
        payload = data[start:end]
        if rectype == 0x0305:  # UNITS: second GDS real8 is metres per DBU
            if len(payload) != 16:
                raise BuildError(f"{path}: malformed GDS UNITS record")
            sign_exponent = payload[8]
            mantissa = int.from_bytes(payload[9:16], "big") / 2**56
            dbu_um = mantissa * 16.0 ** ((sign_exponent & 0x7f) - 64) * 1e6
            if sign_exponent & 0x80 or dbu_um <= 0:
                raise BuildError(f"{path}: invalid GDS database unit")
        elif rectype == _GDS_STRNAME:
            in_top = payload.rstrip(b"\x00").decode() == cell
        elif rectype == 0x0700:  # ENDSTR
            in_top = False
        elif in_top:
            if rectype == 0x0c00:  # TEXT
                in_text = True
                layer = texttype = xy = name = None
            elif in_text:
                if rectype == 0x0d02:  # LAYER
                    layer, = struct.unpack(">H", payload)
                elif rectype == 0x1602:  # TEXTTYPE
                    texttype, = struct.unpack(">H", payload)
                elif rectype == 0x1003:  # XY
                    xy = struct.unpack(">ii", payload)
                elif rectype == 0x1906:  # STRING
                    name = payload.rstrip(b"\x00").decode()
                elif rectype == 0x1100:  # ENDEL
                    if None in (layer, texttype, xy, name):
                        raise BuildError(f"{path}: incomplete GDS TEXT element")
                    labels.setdefault((layer, texttype, *xy), set()).add(name)
                    in_text = False
    if dbu_um is None:
        raise BuildError(f"{path}: missing GDS UNITS record")
    return dbu_um, labels


def validate_blocks(spec: dict, spec_dir: Path) -> dict[str, Path]:
    """Validate block ids and imported-cell metadata before any tool runs.

    Returns ``{block id: resolved source GDS}`` for every ``blocks[].cell``
    (committed-cell import). Source paths are resolved relative to the recipe
    directory. Hard errors: duplicate/missing block ids, a block with zero or
    several of ``draw``/``generator``/``cell``, malformed ``cell`` metadata,
    a missing source file, or a ``cell_name`` the stream does not define.
    """
    blocks = spec.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise BuildError("cell.json: blocks must be a non-empty list")
    seen: set[str] = set()
    sources: dict[str, Path] = {}
    for block in blocks:
        bid = block.get("id") if isinstance(block, dict) else None
        if not isinstance(bid, str) or not bid or "/" in bid or bid.startswith("."):
            raise BuildError(f"cell.json: malformed block id {bid!r}")
        if bid in seen:
            raise BuildError(f"cell.json: duplicate block id {bid!r}")
        seen.add(bid)
        kinds = [k for k in ("draw", "generator", "cell") if k in block]
        if len(kinds) != 1:
            raise BuildError(
                f"block {bid}: exactly one of draw/generator/cell required, got {kinds}"
            )
        if kinds[0] != "cell":
            continue
        cell = block["cell"]
        if not isinstance(cell, dict):
            raise BuildError(f"block {bid}: cell must be an object")
        extra = sorted(set(cell) - {"gds", "cell_name", "ports"})
        if extra:
            raise BuildError(f"block {bid}: unknown cell key(s) {extra}")
        for key in ("gds", "cell_name"):
            if not isinstance(cell.get(key), str) or not cell[key]:
                raise BuildError(f"block {bid}: cell.{key} must be a non-empty string")
        ports = cell.get("ports", [])
        if not isinstance(ports, list) or not all(
            isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"]
            for p in ports
        ):
            raise BuildError(f"block {bid}: cell.ports must be a list of objects with a name")
        names = [p["name"] for p in ports]
        if len(set(names)) != len(names):
            raise BuildError(f"block {bid}: duplicate port name in cell.ports")
        if Path(cell["gds"]).is_absolute():
            raise BuildError(f"block {bid}: cell.gds must be relative to the recipe directory")
        source = (spec_dir / cell["gds"]).resolve()
        try:
            source.relative_to(REPO_ROOT)
        except ValueError:
            raise BuildError(f"block {bid}: cell.gds {cell['gds']!r} leaves the repository") from None
        if not source.is_file():
            raise BuildError(f"block {bid}: cell.gds source {cell['gds']!r} not found")
        if cell["cell_name"] not in gds_cell_names(source):
            raise BuildError(
                f"block {bid}: {cell['cell_name']!r} is not defined in {cell['gds']}"
            )
        sources[bid] = source
    return sources


def stage_import(block: dict, source: Path, *, gen_dir: Path) -> dict:
    """Copy a committed cell into the scratch ``gen/`` and record identity.

    Only the scratch copy is timestamp-normalised; *source* is never written.
    The record carries the source and staged SHA-256 and the metadata, so
    ``--check`` notices a changed child.
    """
    bid, cell = block["id"], block["cell"]
    staged = gen_dir / f"{bid}.gds"
    if staged.resolve() == source.resolve():
        raise BuildError(f"block {bid}: source cell is its own staging path")
    shutil.copyfile(source, staged)
    normalize_gds_timestamps(staged)
    record = {
        "source": cell["gds"],
        "source_sha256": sha256(source),
        "staged_sha256": sha256(staged),
        "cell_name": cell["cell_name"],
        "ports": cell.get("ports", []),
    }
    write_json(gen_dir / f"{bid}{IMPORT_RECORD}", record)
    return record
