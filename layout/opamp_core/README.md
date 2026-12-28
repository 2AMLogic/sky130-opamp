# layout/opamp_core: assembled op-amp core (issue #220)

`opamp_core` is the four committed sub-block GDS files placed and routed in
one cell through `layout/bin/compose-cell.py`: `opamp_bias` (`XMB1`/`XM5`),
`opamp_stage1` (`XM1`-`XM4`), `opamp_out` (`XM6`/`XM7`) and `opamp_comp`
(`XRz`/`XCc`), imported with `blocks[].cell` (#210). The LVS reference is the
whole of `design/netlist/opamp_core.spice` (all 10 device cards) with pins
`vdd vss inn inp out ibias`; `d1`, `d2`, `tail` and `cz` are
`lvs.internal_nets`.

**Status: the PDK's Magic `drc(full)`, netgen, klt extraction and LVS pass;
klt DRC is `clean_partial` (0 violations, 10 `capm` rules unchecked); the
PDK's KLayout decks report no `capm` violation.** This layout is Magic
DRC clean and, since the `vdd` re-route of issue #573, clean under the
`capm` rules of both KLayout decks the PDK ships. It is **not** clean under
every rule of every deck the PDK ships (klt's deck leaves 10 `capm` rules
unchecked, and the KLayout deck's `licon.7` and `m3.3ab` findings are not
adjudicated), so it must not be described as foundry-DRC-clean. T1 item 3
grades `unmet` / `partial_coverage` on `drc.json`. The stream was rebuilt on
klt 0.10.9 (issue #569), which draws the resistor heads Magic accepts, and
re-routed on the same build for #573. No schematic, spec or sizing changed.
`manifests/sky130-opamp.json` cites `extract.json`, `drc.json`, `lvs.json`
and `erc.json` for T1 items 2, 3, 4 and 11.

## Result

| Step | Result | Evidence |
|---|---|---|
| `klt drc --deck sky130` | **`status: "clean_partial"`**, `violation_count: 0`, 100 rules run; skipped: `drc.unmodeled_family:["capm"]` (10 rules) | `drc.json` |
| PDK KLayout decks, front-end checks on (`capm-drc.py`) | **0 `capm` violations in both decks** (`capm_status: "clean"`), `capm.10` included. The `.lydrc` run also reports `licon.7` (2) and `m3.3ab` (1), which are recorded, not adjudicated. See "MiM-capacitor rules" below | `capm-drc/capm-drc.json` |
| `klt extract --deck sky130` | `extracted`: 35 unit devices (10 + 3 + 20 + 2 from the sub-blocks), 10 nets | `extract.json`, `opamp_core.spice` |
| Geometry checks (`compose-cell.py`) | every reference card's `L`, summed `W` (MOS), resistor and capacitor geometry match the extraction | run it |
| `klt lvs` vs the full `opamp_core` reference | `status: "match"`: devices 10/10, nets 10/10; boundary pins `vdd vss inn inp out ibias` | `lvs.json` |
| LVS negative control (`XM6` gate `d2` -> `vss`) | `status: "mismatch"`, `mismatch_count: 10` | `negative-control/` |
| `klt erc` (`erc-spec.json`, `--deck sky130 --pdk sky130`) | `status: "clean_partial"`, `erc_status: "clean"`, no findings; all 5 gates `pass_partial`. See "Antenna" below | `erc.json` |
| `compose-cell.py --check` | rebuild is byte-identical (SHA-256 of `opamp_core.gds`, every `gen/*.gds`, import records, reference, verdicts) | run it |
| Magic 8.3.683 `drc(full)`, `sky130A.tech` | **PASS: `drc_total` 0**, `drc_by_rule: []`. Non-vacuous: types seen include `nmos pmos xpolycontact ppolyres mimcap metal1-4` | `magic-signoff/magic.json` |
| netgen 1.5.133 + `sky130A_setup.tcl` (Magic extraction vs the same reference) | `Circuits match uniquely.`, `Cell pin lists are equivalent.` | `magic-signoff/netgen.out`, `magic-signoff/opamp_core.magic.spice` |
| Magic pin negative control (`--negative-control out=oout`) | **Rejected**: netgen pin lists differ; the control command exits 0 | `magic-signoff/negative-control/` |

The layout verification used klt `0.10.9`
(`af4268097dde4c1abbd3bc862dd3fa95b6c5e952`), KLayout 0.30.14 (the Python
module klt runs on; the KLayout binary used for the Magic flatten and the PDK
decks is 0.30.12) and sky130A open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b` (`layout/pdk.json`). The PDK was
installed with `volare enable` into a scratch root, whose `SOURCES` file
names that commit, so the pin check ran and `--allow-unpinned` was not used.
The SHA-256 of [the top-cell GDS](opamp_core.gds) is
`76ee614f36744c4abed96a66de1204ce84431fc55f7f2dac2b311c25c1ee00ee`.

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
each layer and summing yields 2752.45 µm². Merging again across layers counts
each covered location once and yields 1231.35 µm².

## Regenerate and check

```
uv venv /tmp/klt-0.10.9
uv pip install --python /tmp/klt-0.10.9/bin/python "klayout-tools==0.10.9"
export PATH=/tmp/klt-0.10.9/bin:$PATH
export PDK_ROOT=/tmp/pdk-c6d73a35 PDK=sky130A
uvx volare enable --pdk sky130 --pdk-root "$PDK_ROOT" c6d73a35f524070e85faff4a6a9eef49553ebc2b
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json                       # regenerate
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json --check               # reproduce
python3 layout/bin/compose-cell.py layout/opamp_core/cell.json --negative-control XM6:g=vss
python3 layout/bin/magic-signoff.py layout/opamp_core/cell.json                      # exits 0
python3 layout/bin/magic-signoff.py layout/opamp_core/cell.json --negative-control out=oout   # exits 0: pin mismatch caught
python3 layout/bin/capm-drc.py layout/opamp_core/cell.json                           # exits 0
python3 layout/bin/capm-drc.py layout/opamp_core/cell.json --negative-control        # exits 0: seeded capm.1 caught
klt erc layout/opamp_core/opamp_core.gds layout/opamp_core/erc-spec.json \
  --deck sky130 --pdk sky130 --format json > layout/opamp_core/erc.json
```

`capm-drc.py --negative-control` needs the KLayout Python bindings (run it
with the venv's `python`).

After a re-route, the committed `drc.json`, `lvs.json`, `extract.json`,
`erc.json`, `capm-drc/` and the `klt pex` record describe the *previous* GDS.
`signoff.yml` refuses a `met` item on a stale report
(`design/bin/signoff_input_check.py` names it) until every cited report is
re-run on the committed GDS, the manifest's pins are updated, and the signoff
record is regenerated; see "Freshness is CI-enforced" in
`manifests/README.md`.

## MiM-capacitor rules

klt 0.10.9's sky130 deck transcribes `capm.1`, `capm.2a`, `capm.3`, `capm.4`
and `capm.5` and reports the other ten checks it lacks, so `drc.json` is
`clean_partial`. `layout/bin/capm-drc.py` covers them with the PDK's own
decks, front-end checks enabled: `sky130A_mr.drc` (includes `capm.2b`,
`capm.2b_a`, `capm.11`) and `sky130A.lydrc` (adds `capm.6`, `capm.7`,
`capm.8`, `capm.10`; its `FEOL` constant is flipped in a scratch copy).

**Finding, and its fix (#573).** Until the `vdd` re-route, the met1 leg from
`out.vdd` to the `vdd` pin ran east at y = −27.27 µm, straight under the
`XCc` plate, then north across the plate's right edge: 3 `capm.10`
violations ("capm must not straddle … met1"). The standalone `opamp_comp`
cell never had any. The stream committed before #569 (klt 0.7.0) reported
the same 3, so no check that ran at the time saw them. Magic's deck and
klt's deck still do not check `capm.10`, so this script remains the check.

The leg is now steered through `connectivity[].legs` waypoints: it leaves
`out.vdd`, runs 2 µm east into the channel between `opamp_out` and
`opamp_comp`, north at x = 84.5 µm to the y = 10.21 µm trunk, then east
along that trunk to the `vdd` pin, which the `stage1.vdd` leg already uses.
No met1 remains under the plate, both decks report 0 `capm` violations, and
the leg is the same 94.98 µm long as before. Nothing else in the stream
changed: the `stage1.vdd` leg is the same path, and every sub-cell is the
committed one.

The `.lydrc` run also reports `licon.7` (2, on the resistor head contacts)
and `m3.3ab` (1). They are recorded in `capm-drc.json` `other_violations` and
have not been adjudicated; `sky130A_mr.drc` reports nothing on this stream.

## Antenna

`erc.json` checks the published sky130 antenna limits on the five gates
(nets `d2`, `ibias`, `d1`, `inn`, `inp`):

| Level | Verdict, each of the 5 gates |
|---|---|
| poly | **unchecked** (gate reference level, no published limit applied) |
| li1, met1, met2 | pass |
| met3, met4 | **unchecked** (`missing_antenna_limit`) |

So each gate is `pass_partial` and the run is `clean_partial`.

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
- `vdd` is met1, and its `out.vdd` → `vdd` pin leg takes `legs[].waypoints_um`
  north through the `opamp_out`/`opamp_comp` channel (x = 84.5 µm), because
  the router's default backbone for that leg ran under the `XCc` plate
  (`capm.10`, #573). The `stage1.vdd` leg is the default backbone.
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

## klt version choice (#569)

The head fix is in every release from klt 0.10.0 (measured on a scratch
reassembly under #545). 0.10.9 is used because it is the release
`signoff.yml` grades with, and its deck says which `capm` rules it does not
check. The trade-off: 0.10.0 reports `clean` on the same recipe, which would
have kept item 3 `met`, but its report is silent about rules it does not run,
including the `capm.10` rule this layout violated until #573. 0.10.9 also routes the
`cz` via stack about 0.5 um differently from the 0.10.0 candidate.
`opamp_bias`, `opamp_stage1` and `opamp_out` are unchanged klt 0.7.0 streams.
