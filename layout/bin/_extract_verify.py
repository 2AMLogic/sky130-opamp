#!/usr/bin/env python3
"""Extracted-geometry verification for ``compose-cell.py`` (issue #167).

``klt lvs`` compares topology only. After it matches, :func:`verify_extraction`
groups the ``klt extract`` devices by terminal nets and checks each reference
card's geometry against its group: MOS ``L`` exactly and ``W`` as the sum of
the drawn unit widths, resistor body ``L``/``W`` and count (``m*mult``),
capacitor summed plate area and perimeter. Source geometry comes from the
card itself via ``stage_reference.passive_geometry`` /
``effective_multiplicity``, so there is one parser per card kind.

A miswired net -- including the resistor substrate, which is part of the
grouping key -- surfaces as a "no extracted device on nets" problem before
any geometry is compared. Klt-free: everything here works on the
``extract.json`` and reference-body shapes.

Split out of ``compose-cell.py`` (issue #438) and re-exported from it.
"""

from __future__ import annotations

from stage_reference import (
    PASSIVE_MODELS,
    card_kind,
    card_params,
    card_terminals,
    effective_multiplicity,
    passive_geometry,
)


def _net(name: str) -> str:
    return name.lstrip("\\")


def _extracted_key(dev: dict) -> tuple | None:
    """Canonical connectivity key of an extracted device (None = unsupported).

    MOS source/drain, resistor ends and capacitor plates are each
    interchangeable, so those terminal pairs are sorted; the resistor's
    substrate net is part of the key, so a miswired substrate never groups
    with its reference card.
    """
    nets = {k: _net(v) for k, v in dev["nets"].items()}
    cls = dev["class"]
    if cls in ("nfet", "pfet"):
        return (cls, *min((nets["d"], nets["s"]), (nets["s"], nets["d"])), nets["g"], nets["b"])
    for info in PASSIVE_MODELS.values():
        if cls == info["extract_class"]:
            ends = tuple(sorted((nets["a"], nets["b"])))
            return (cls, *ends, nets["w"]) if info["kind"] == "resistor" else (cls, *ends)
    return None


def _reference_key(card: str) -> tuple:
    _name, terms, model = card_terminals(card)
    if card_kind(model) == "mos":
        d, g, s, b = terms
        cls = "nfet" if "nfet" in model.lower() else "pfet"
        return (cls, *min((d, s), (s, d)), g, b)
    info = PASSIVE_MODELS[model.lower()]
    ends = tuple(sorted(terms[:2]))
    if info["kind"] == "resistor":
        return (info["extract_class"], *ends, terms[2])
    return (info["extract_class"], *ends)


#: Passive geometry tolerances (um / um^2). The klt extract rounds lengths to
#: 1e-6 um and areas to 1e-4 um^2; anything beyond that is a real difference.
LENGTH_TOL_UM = 1e-6
AREA_REL_TOL = 1e-6
PERIMETER_TOL_UM = 1e-4


def _check_mos(card: str, units: list[dict]) -> list[str]:
    name, _terms, _model = card_terminals(card)
    params = card_params(card)
    want_l = params["l"]
    # Effective parallel copies are the instance m only; mult is a
    # mismatch-statistics parameter of the sky130 subckt (see
    # stage_reference.effective_multiplicity), so mult=2 m=2 is 2 units.
    want_w = params["w"] * effective_multiplicity(card)
    problems = []
    got_l = {round(u["params"]["l_um"], 6) for u in units}
    got_w = round(sum(u["params"]["w_um"] for u in units), 6)
    if got_l != {round(want_l, 6)}:
        problems.append(f"{name}: extracted L {sorted(got_l)} != netlist L={want_l}")
    if got_w != round(want_w, 6):
        problems.append(
            f"{name}: extracted total W {got_w} ({len(units)} units) != "
            f"netlist W={want_w}"
        )
    return problems


def _check_passive(card: str, units: list[dict]) -> list[str]:
    """Resistor: L and W of every body, count = m*mult. Capacitor: summed
    plate area and perimeter. Resistance/capacitance values are not compared
    (klt LVS excludes them as placeholders, and the extractor's R/C come
    from the extraction deck's own sheet data, not the SPICE model)."""
    name, _terms, _model = card_terminals(card)
    want = passive_geometry(card)
    problems = []
    if want["kind"] == "resistor":
        if len(units) != want["units"]:
            problems.append(
                f"{name}: {len(units)} extracted resistor bodies != "
                f"netlist m*mult={want['units']}"
            )
        for u in units:
            if abs(u["params"]["l_um"] - want["l_um"]) > LENGTH_TOL_UM:
                problems.append(
                    f"{name}: extracted L {u['params']['l_um']} != netlist L={want['l_um']}"
                )
            if abs(u["params"]["w_um"] - want["w_um"]) > LENGTH_TOL_UM:
                problems.append(
                    f"{name}: extracted W {u['params']['w_um']} != netlist W={want['w_um']}"
                )
        return problems
    area = sum(u["params"]["area_um2"] for u in units)
    perimeter = sum(u["params"]["perimeter_um"] for u in units)
    if abs(area - want["area_um2"]) > AREA_REL_TOL * want["area_um2"]:
        problems.append(
            f"{name}: extracted plate area {area} um2 != netlist W*L*MF*m="
            f"{want['area_um2']} um2"
        )
    if abs(perimeter - want["perimeter_um"]) > PERIMETER_TOL_UM:
        problems.append(
            f"{name}: extracted plate perimeter {perimeter} um != netlist "
            f"{want['perimeter_um']} um"
        )
    return problems


def verify_extraction(
    extract: dict, reference_body: list[str], pins: list[str]
) -> list[str]:
    """Extracted devices vs. reference cards; returns a list of problems.

    MOS: L exactly and W as the sum of unit widths. Passives: see
    :func:`_check_passive` (resistor L/W/body count, capacitor plate
    area/perimeter). Every device is grouped by terminal nets first, so a
    miswired net (including the resistor substrate) is a "no extracted
    device on nets" problem before any geometry is compared.
    """
    problems: list[str] = []
    groups: dict[tuple, list[dict]] = {}
    for dev in extract.get("devices", []):
        key = _extracted_key(dev)
        if key is None:
            problems.append(f"extracted device class {dev['class']!r} is unsupported")
            continue
        groups.setdefault(key, []).append(dev)
    for card in reference_body[1:-1]:
        name, _terms, model = card_terminals(card)
        key = _reference_key(card)
        units = groups.pop(key, [])
        if not units:
            problems.append(f"{name}: no extracted {key[0]} on nets {key[1:]}")
            continue
        check = _check_mos if card_kind(model) == "mos" else _check_passive
        problems += check(card, units)
    for key, units in groups.items():
        problems.append(f"extracted device(s) on {key} match no reference card")
    names = {_net(str(n.get("name", ""))) for n in extract.get("nets", [])}
    missing = [p for p in pins if p not in names]
    if missing:
        problems.append(f"pin net(s) {missing} not named in the extracted netlist")
    return problems
