# layout/opamp_core: assembled op-amp core (issue #220)

`opamp_core` is the four committed sub-block GDS files placed and routed in
one cell through `layout/bin/compose-cell.py`: `opamp_bias` (`XMB1`/`XM5`),
`opamp_stage1` (`XM1`-`XM4`), `opamp_out` (`XM6`/`XM7`) and `opamp_comp`
(`XRz`/`XCc`), imported with `blocks[].cell` (#210). The LVS reference is the
whole of `design/netlist/opamp_core.spice` (all 10 device cards) with pins
`vdd vss inn inp out ibias`; `d1`, `d2`, `tail` and `cz` are
`lvs.internal_nets`.

**Status: klt DRC, extraction and LVS pass; the PDK's Magic `drc(full)` does
NOT pass.** The Magic failure is the `opamp_comp` resistor-head finding
(`opamp_comp/README.md`, "Magic DRC blocker"), inherited unchanged. It was not
fixed here and is not waived: this layout must not be described as
foundry-DRC-clean. A reassembly on klt 0.10.0 measures Magic `drc(full)` clean
(2026-12-22, "klt 0.10.0 reassembly, not adopted" below). It is not the
committed stream, so this status is unchanged. No schematic, spec or sizing changed, so no new PVT
campaign was run. `manifests/sky130-opamp.json` cites `extract.json`, `drc.json`, `lvs.json` and `erc.json` for T1 items 2, 3, 4 and 11 (#222).

## Result

| Step | Result | Evidence |
|---|---|---|
| `klt drc --deck sky130` | `status: "clean"`, `violation_count: 0` | `drc.json` |
| `klt extract --deck sky130` | `extracted`: 35 unit devices (10 + 3 + 20 + 2 from the sub-blocks), 10 nets | `extract.json`, `opamp_core.spice` |
| Geometry checks (`compose-cell.py`) | every reference card's `L`, summed `W` (MOS), resistor and capacitor geometry match the extraction | run it |
| `klt lvs` vs the full `opamp_core` reference | `status: "match"`: devices 10/10, nets 10/10; boundary pins `vdd vss inn inp out ibias` | `lvs.json` |
| LVS negative control (`XM6` gate `d2` -> `vss`) | `status: "mismatch"`, `mismatch_count: 10`; nets 6/10, devices 9/10 matched | `negative-control/` |
| `klt erc` (`erc-spec.json`, `--deck sky130 --findings-only`) | `erc_status: "clean"`, no findings; `vdd`/`vss` one island each, n-well tap tie checked. The p-substrate tie is disclosed, not graded (no pwell drawn) | `erc.json` |
| `compose-cell.py --check` | rebuild is byte-identical (SHA-256 of `opamp_core.gds`, every `gen/*.gds`, import records, reference, verdicts) | run it |
| Magic 8.3.683 `drc(full)`, `sky130A.tech` | **FAIL: `drc_total` 2** (Magic `drc listall count total`; `drc listall why`: 2 boxes in 1 message), rule `poly contact extends poly resistor by < 2.16um (licon.1c + li.5)`, the inherited `opamp_comp` finding. The `opamp_comp` run also reported the contact-length rule (1 box); it is absent here. Not investigated. Non-vacuous: types seen include `nmos pmos ppolyres mimcap metal1-4` | `magic-signoff/magic.json` |
| netgen 1.5.133 + `sky130A_setup.tcl` (Magic extraction vs the same reference) | `Circuits match uniquely.`, `Netlists match uniquely.`, `Cell pin lists are equivalent.` (#540): `magic-signoff.py` promotes exactly the six `lvs.pins` labels to Magic ports (`port <pin> make <index>`), so the extraction is `.subckt opamp_core vdd vss inn inp out ibias`. `d1 d2 tail cz` stay labels and still name their nets (10/10 nets, 10/10 devices); `pins_matched` is `true`, and the exit 3 below is DRC only. Before #540 a bare `port makeall` also exported those four internal nets as ports and netgen altered the pin lists to match | `magic-signoff/netgen.out`, `magic-signoff/opamp_core.magic.spice` |
| Magic pin negative control (`--negative-control out=oout`: `out` promoted under a name no label has) | **Rejected**: devices and nets still match (`Circuits match uniquely.`) but netgen reports `(no matching pin)` for `out` and `Cell pin lists ... altered to match.`; `pins_matched` is `false`, so the pin comparison alone fails the signoff. The control command exits 0 | `magic-signoff/negative-control/` |

The layout verification used klt `0.7.0+g4cbdfa769875`, KLayout 0.30.12 and sky130A open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b` (`layout/pdk.json`). The SHA-256 of [the top-cell GDS](opamp_core.gds) is
`59f900e1dcbb088a7b9da9aad761685def2208f7139a671db2f0fbe5d46bf25a`.

Across all layers of `opamp_core` and its instances, the drawn geometry
spans (−20.0, −32.41) to (141.5, 28.15) µm, including pin stubs. The
measurement excludes text origins.
The footprint is **161.5 µm × 60.56 µm = 9780.44 µm²**. Layer 69/20 reaches
the upper Y edge. The [compose report](compose.response.json) gives 25.5 µm
for that edge and therefore understates the final routed extent.

With the KLayout Python bindings installed, run
`python3 layout/opamp_core/check_area.py` from the repository root to check
the published top cell, its bounding box at database-unit precision, and both
secondary areas in the [manifest’s](../../manifests/integrator.json) selected
[measurement record](area.json). Merging polygons within
each layer and summing yields 2668.48 µm². Merging again across layers counts
each covered location once and yields 1205.30 µm².

## Regenerate and check

```
uv venv /tmp/klt-4cbdfa7
uv pip install --python /tmp/klt-4cbdfa7/bin/python \
  "klayout-tools @ git+https://github.com/2AMLogic/klayout-tools@4cbdfa7698752b720c0e627163867de1e23475f3"
export PATH=/tmp/klt-4cbdfa7/bin:$PATH
export PDK_ROOT=$HOME/.volare PDK=sky130A   # the pinned PDK; a host may default to another install
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json                       # regenerate
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json --check               # reproduce
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json --negative-control XM6:g=vss
python3 layout/bin/magic-signoff.py layout/opamp_core/cell.json                      # exits 3: Magic DRC only, pins equivalent
python3 layout/bin/magic-signoff.py layout/opamp_core/cell.json --negative-control out=oout   # exits 0: pin mismatch caught
klt erc layout/opamp_core/opamp_core.gds layout/opamp_core/erc-spec.json \
  --deck sky130 --findings-only --format json > layout/opamp_core/erc.json   # klt 0.7.0 (rc 4: no antenna limits checked)
```

After a re-route, the committed `drc.json`, `lvs.json`, `extract.json`,
`erc.json` and the `klt pex` record describe the *previous* GDS. Under the
pinned klt that keeps the T1 items `met` with `input_verified: false`, so
`signoff.yml` refuses the record (`design/bin/signoff_input_check.py` names
the item and report) until every cited report is re-run on the committed
GDS, the manifest's pins are updated, and the signoff record is regenerated
— see "Freshness is CI-enforced" in `manifests/README.md`.

## Floorplan and conventions

- Placement is explicit: `opamp_bias` at (0, 0), `opamp_stage1` at (40, 0),
  `opamp_out` at (30, -30), `opamp_comp` at (95, -30). Sub-blocks are not
  mirrored or modified.
- Routed here (route layer): `tail` met2, `d2` met3, `ibias` met1, `out` met2,
  `vdd` met1, `vss` met4 trunk, `inn` met3 and `inp` met2. `d1` and `cz` exist
  only inside their sub-blocks and keep their sub-block labels.
- `vss` joins all four sub-blocks. `rel_vss` is an 8 um li1 rectangle
  overlapping the `stage1` vss stub: it moves the vss via stack 8 um clear of
  the `inn` pin stack (0.4 um away at the stub). Without it klt's router
  rejected `inn`/`inp`.
- `inn`/`inp` use `waypoints_um` to leave the crowded west side of `stage1`
  northwards. Pins: `ibias` west, `inn`/`inp` north, `vss`/`vdd`/`out` east.
- The router is a heuristic and has no obstacle avoidance; the clean DRC and
  the LVS match are the checks, not the floorplan.

## What the checks do and do not establish

- `klt lvs` compares topology; `compose-cell.py` additionally checks `L`/`W`
  of every card from the extraction (see `layout/README.md`). Resistance and
  capacitance values are the extractor's own and are not compared, and LVS
  treats the two `XCc` plates as interchangeable (`opamp_comp/README.md`).
- Rail continuity is established by the LVS match (one `vdd` net, one `vss`
  net, 10/10 nets); no parasitic extraction or IR-drop check was run.
- `--check` does not run Magic or netgen; `magic-signoff/` is regenerated by
  running `magic-signoff.py`. Its ports are the declared `lvs.pins`. The
  original GDS must also carry the correct top-cell label at each declared
  pad's placed coordinates and layer (`boundary_label_errors: []`).
  A routing or child-cell label with the correct name can still supply a
  port after flattening, so the pad check is required alongside netgen's
  pin-list comparison.
- This is a layout-versus-schematic result only. No post-layout simulation
  was run.

## klt 0.10.0 reassembly, not adopted (issue #545, measured 2026-12-22)

Rebuilt in scratch on klt `v0.10.0` (`9152898a2cde84ba0ec2d95b1053ba3274053108`)
with the `opamp_comp` that revision regenerates, which Magic measures clean
(`opamp_comp/README.md`, "klt 0.10.0 evaluated", which also holds the
environment, the baseline and the reproduction commands). `opamp_bias`,
`opamp_stage1` and `opamp_out` are the committed GDS files: `gen/*.import.json`
records the same `source_sha256` for them, and `ad600755...` for `comp`.
Nothing is adopted, and the status at the top of this file is unchanged.

| Check | Committed (klt 0.7.0) | klt 0.10.0 candidate |
|---|---|---|
| Top-cell GDS SHA-256 | `59f900e1dcbb088a7b9da9aad761685def2208f7139a671db2f0fbe5d46bf25a` | `3a250efb1adf05a55e12a9fe658aab44b8e6409d8dcc12dd19b603757b5520ea` |
| `bbox_um` / drawn extent | -20.0 .. 141.5 x -32.41 .. 25.5 / (-20.0, -32.41) .. (141.5, 28.15) | identical |
| Boundary ports | six, as declared | coordinates and layers identical |
| `klt drc --deck sky130` | `clean`, 0 (84 rules) | `clean`, 0 (99 rules) |
| `klt extract` / `klt lvs` | 35 devices, 10 nets; `match` 10/10, 10/10 | the same |
| `compose-cell.py --check` | byte-identical (as committed) | rebuild byte-identical |
| `XM6:g=vss` | `mismatch`, 10 | `mismatch`, 10 (nets 6/10, devices 9/10) |
| Magic pin negative control `out=oout` | pin lists differ | pin lists differ, netlists match, exit 0 |
| Magic 8.3.683 `drc(full)` | **FAIL: `drc_total` 2** (`licon.1c + li.5`, 2 boxes) | **`drc_total` 0**, `drc_by_rule: []` |
| netgen | match, pins equivalent | `Circuits match uniquely.`, `Cell pin lists are equivalent.` |
| `magic-signoff.py` exit | 3 | 0 |

The Magic and netgen rows of the committed column were re-measured in the
candidate's environment on the committed GDS; the klt rows and the two
negative controls are the committed evidence, which was not re-run.

- No port coordinate needed updating: the regenerated `opamp_comp` has the
  same `bbox_um` and the same four placed ports, so `cell.json` was not
  edited.
- The flattened per-layer difference against the committed core lies inside
  the `comp` instance (x 96.755 .. 112.655, y -11.94 .. -5.995 um) only: the
  resistor body, heads and markers, and the `cz` via stack 2.610 um further
  east. No vertex of the hierarchical stream is off the 0.005 um grid (8,080
  vertices), and the drawn extent, hence the footprint, is unchanged.
- The zero is not vacuous: `magic_types_seen` still includes `xpolycontact
  ppolyres`, and Magic still extracts `l=9.765`. The verdict is the same
  under `drc(fast)`, `drc(routing)`, `drc euclidean off` and the `~/.ciel`
  tech.
- The same caveat applies: this is a measured candidate. `klt erc`,
  `klt pex`, `check_area.py` and `klt signoff` were not run on it, and the
  T1 citations still describe the committed stream.
