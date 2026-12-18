# Target specification — sky130-opamp

- **Status**: **RATIFIED (partial)** — per
  [`DR-003-target-spec-ratification.md`](decision-records/DR-003-target-spec-ratification.md)
  (2026-09-21 ratification pass, issue #26): 13 of this table's 17 rows
  are **RATIFIED** with per-row dispositions recorded in that record (all
  five §1 operating-condition rows, plus §2's open-loop DC gain, GBW,
  phase margin, slew rate, input-referred noise, input common-mode range,
  output swing, and quiescent power); §2's input-referred offset, CMRR,
  PSRR, and area rows stay **OPEN**, explicitly, not silently. Per the
  ratification-via-PR standing policy
  ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357)), the
  ratification act is the approval of the PR that carries DR-003, not
  this file's edit alone. **No row's numeric value changed in
  ratification**: six ratified §2 rows carry measured evidence, two are
  ratified as targets with explicitly no "met" claim, and the measured
  non-compliance (GBW, fall slew rate, output swing) keeps its targets
  un-lowered per `CLAUDE.md`'s no-relaxation rule — the compliance path
  is the resize pass (#22), never a spec edit. This table was DRAFT from
  its 2026-09-06 bootstrap (issue #2) until this pass. The two earlier
  decision records keep their own status lines unchanged:
  [`DR-001-topology-and-cl.md`](decision-records/DR-001-topology-and-cl.md)
  (`submitted for ratification` — it covers the two-stage topology's
  input-pair polarity, first-stage load, output-stage class, compensation
  scheme, and the `CL` row below) and
  [`DR-002-device-sizing.md`](decision-records/DR-002-device-sizing.md)
  (`proposed` — device sizing). See §5 below for the current per-row
  ratification map.
- **Date**: 2026-09-06 (bootstrap); **2026-09-15 sizing pass** — every §2
  performance row is now either a proposed `[P]` sizing estimate cited to
  `sim/gm-id-characterization/records/20260909-062847-35a9d46-{summary,full-sweep}.csv`
  (per `CLAUDE.md`'s "gm/ID first" rule) and to
  [`DR-001`](decision-records/DR-001-topology-and-cl.md)'s topology/
  structural ratios, or an explicit `[TBD]` with a stated reason it cannot
  yet be filled from that data. This pass performs **no schematic
  capture, no layout, no simulation beyond the already-committed gm/ID
  device sweep** — every number below is a sizing estimate under DR-001's
  chosen topology, not a measured or simulated result. See
  [§2a](#2a-sizing-basis-for-the-2026-09-15-pass-illustrative-non-binding)
  for the shared assumptions and per-row derivation.
- **2026-09-16 reconciliation pass (issue #20)**: the six `[P]`-tagged §2
  performance rows (open-loop DC gain, GBW, phase margin, slew rate, output
  swing, quiescent power) are now reconciled against measured, PVT-cornered
  circuit-level evidence —
  [`sim/opamp-characterization/records/20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)
  (issue #17 / PR #19) — in place of, or alongside, the `DR-002` hand
  estimates those rows previously cited alone. Two rows (phase margin,
  quiescent power) **confirm** their `DR-002` estimate; four (open-loop
  gain's binding corner, GBW, slew rate, output swing magnitude)
  **contradict** some part of it, most severely GBW (measured worst-case
  ≈53% of target) and fall slew rate (measured worst-case under 9% of
  target). Per `CLAUDE.md`, this pass does **not** lower either target to
  match the measurement, does **not** touch `DR-002`, the schematic, or
  device sizing, and does **not** itself ratify anything (the `Status`
  field above was still `DRAFT` when this pass was written; ratification
  is `DR-003`'s separate pass, issue #26 — see §5) — see each row below
  and the note following §2's table.
- **2026-10-01 resize reconciliation pass (issue #22)**: the same six rows
  are re-reconciled against a second full PVT grid —
  [`sim/opamp-characterization/records/20261001-074923-c317ff9`](../sim/opamp-characterization/records/20261001-074923-c317ff9.md)
  — measured on the **DR-007 device resize**
  ([`DR-007`](decision-records/DR-007-device-resize-gbw-slew-swing.md),
  which supersedes `DR-002`'s sizing per its own superseding-record
  convention). GBW clears its target at every point. Rise slew improves at all
  15 points, and its 19.88 V/µs minimum fails the 20.0 V/µs grading floor. Fall slew rate and
  output swing **partially close** (targets unmet at the
  worst corners; output swing improves at all 15 grid points, but fall
  slew improves at only 12 of 15 and decreases at the three FF points at
  1.98 V — corrected per issue #474, see the resize reconciliation
  summary below §2). Phase margin passes. Quiescent power stays close to
  the sizing estimate, while 13 of 15 points exceed the 65 µA current ceiling.
  Open-loop gain stays met everywhere but its worst case drops 69.72 → 61.64 dB
  (margin 9.7 → 1.6 dB — the recorded cost of DR-007's PMOS
  channel-length trade). Per `CLAUDE.md`, no target is changed by this
  pass either; the compliance deltas below cite the new record per cell.
- **2026-10-09 ICMR / CMRR reconciliation pass (issue #66)**: the input
  common-mode range and CMRR rows are reconciled against
  [`sim/opamp-characterization/records/20261009-103006-566b9a5`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md)
  (issue #53), the first ICMR and common-mode AC benches. ICMR moves from
  target-only to **measured, met at every corner** (target unchanged).
  CMRR moves from `[TBD]` to **measured**, with a numeric target
  **proposed** as `[P]` by
  [`DR-008`](decision-records/DR-008-cmrr-target.md) (status *proposed*);
  it stays OPEN under DR-003 until DR-008's named ratification act (a
  separate operator-approved PR; merging this PR is not it). No ratified target is
  changed. PSRR and input-referred noise are left for issue #54's
  follow-on.
- **2026-10-09 offset reconciliation pass (issue #108)**: the
  input-referred offset row is reconciled against the N = 300 mismatch
  Monte Carlo campaign (issue #85, record
  [`campaign-20261009-offset-mc300.md`](../sim/offset-capability/records/campaign-20261009-offset-mc300.md)).
  Offset moves from `[TBD]` to **measured, not met**: the numeric target
  σ ≤ 0.275 mV is the consumer-derived `sky130-bandgap` allocation,
  **proposed** as `[P]` by
  [`DR-009`](decision-records/DR-009-offset-target.md) (status *proposed*),
  kept rather than lowered to the measured σ ≈ 8.4–8.7 mV. It stays OPEN
  under DR-003 until DR-009's named ratification act (a separate
  operator-approved PR; merging this PR is not it). No ratified target is
  changed.
- **Assembled by**: Loom Builder agent, issue #2 (bootstrap/scaffolding
  pass); issue #10 (2026-09-15 sizing pass); issue #20 (2026-09-16
  reconciliation pass)
- **Scope**: 1.8 V primary variant only. The 3.3 V I/O-device flavor is named
  but explicitly not opened here — per `CLAUDE.md`'s "1.8 V primary; 3.3 V
  I/O-device flavor only via decision record," opening it requires its own
  `spec/` decision record, never a silent addition alongside this table.

This file is the block's single consolidated target-spec table, following
the twin-row structure `CLAUDE.md` and `README.md` already name for this
program: a two-stage Miller-compensated op-amp specced on its own classic
rows (gain, GBW/PM into a stated `CL`, slew, noise, offset with a statistical
basis, CMRR/PSRR, swing, power), matching the row set the sky130-opamp's
same-topology twin
[`gf180-opamp/spec/target-spec.md`](https://github.com/2AMLogic/gf180-opamp/blob/main/spec/target-spec.md)
uses. Before this file existed, that row set lived only as prose in
`CLAUDE.md`/`README.md`. At the original 2026-09-06 bootstrap pass, nothing
performed circuit design, schematic capture, or simulation, and every
numeric target was either an engineering placeholder proposal `[P]` or
explicitly `[TBD]` pending sky130 device data that did not exist in this
repo yet (`design/`, `sim/`, `layout/`, and `measurements/` all held only
placeholder `README.md` files, verified against `main` @ `491adc3`,
2026-09-06). The 2026-09-15 sizing pass (issue #10) has since committed
device data (`sim/gm-id-characterization/`) and a topology decision
(`DR-001`) and used both to size most §2 rows — but still performs **no
circuit design, schematic capture, or simulation of its own**: `design/`,
`layout/`, and `measurements/` remain placeholder-only, and every `[P]`
value below is a sizing estimate, not a measured result (see §2a).

## How to read this table

**Value tags** — every non-definitional value carries one, following
[`gf180-temp-por/spec/target-spec.md`](https://github.com/2AMLogic/gf180-temp-por/blob/main/spec/target-spec.md)'s
convention (already adopted by this block's twin,
[`gf180-opamp/spec/target-spec.md`](https://github.com/2AMLogic/gf180-opamp/blob/main/spec/target-spec.md)),
so a future reviewer can tell a carried decision from a new proposal at a
glance:

| Tag | Meaning |
|---|---|
| **[DR-n]** | Carried unchanged from a decision record `n`. [`DR-001`](decision-records/DR-001-topology-and-cl.md) (status `submitted for ratification`) is the only one so far, and it tags the `CL` row below. |
| **[P]** | **Proposed by this bootstrap pass, by the 2026-09-15 sizing pass (issue #10), reconciled against the schematic-level device sizing of issue #13 / [`DR-002`](decision-records/DR-002-device-sizing.md) (issue #16), or (six §2 performance rows) reconciled against measured PVT-cornered circuit-level evidence from `sim/opamp-characterization` (issue #17 / PR #19, reconciled into this table by issue #20)** — an engineering placeholder or sizing estimate with no PVT-cornered testbench evidence behind it yet (e.g. carried from this repo's own `README.md`/`CLAUDE.md` framing, a structural convention borrowed from a same-PDK sibling's ratified spec, a §2 performance target sized from the committed gm/ID device sweep under [`DR-001`](decision-records/DR-001-topology-and-cl.md)'s topology — see [§2a](#2a-sizing-basis-for-the-2026-09-15-pass-illustrative-non-binding) — or a later re-estimate from `DR-002`'s drawn device widths, itself still a hand calculation, not a simulated result), **or**, as of issue #20, a value now cited to a measured `sim/` PVT-cornered testbench record instead of (or alongside) a hand estimate. The tag is unchanged in either case, because the *target itself* remains a proposal pending ratification — a measured citation is stronger evidence than a hand estimate, but is not itself a ratification act. Needs an explicit ratification decision before it binds. |
| **[TBD]** | Deliberately unset — no sky130 device data exists yet to propose even a placeholder number, or the committed gm/ID sweep (bare-device DC characterization only) has no basis for this row (e.g. offset/mismatch, CMRR/PSRR small-signal behavior, area — each has a one-line reason at its row, or in [§2a](#2a-sizing-basis-for-the-2026-09-15-pass-illustrative-non-binding)). Filled in once the relevant device/PVT-cornered testbench evidence exists. Tracked collectively under the gap-to-T1 tracker, [#3](https://github.com/2AMLogic/sky130-opamp/issues/3) (item 5, "Full PVT corner simulation vs a ratified spec"), rather than one issue per row. |

**Status** column values: `not started` (no `sim/` evidence exists for this
row at all), or, as of issue #20's reconciliation pass, `measured` (a
`sim/` record's full PVT grid exists and its worst-case value/corner is
cited at the row) — the six rows `sim/opamp-characterization` (issue #17 /
PR #19) measures (open-loop DC gain, GBW, phase margin, slew rate, output
swing, quiescent power) now carry `measured`, as, since issue #66, do the
input common-mode range and CMRR rows (issue #53's benches). Issue #282
adds measurements from both PSRR benches. There is still no `ratifiable` or `conditional` row, unlike the
more mature same-PDK siblings (`sky130-bandgap`, `sky130-ldo`) this table's
shape is borrowed from — `measured` is **not** a synonym for `ratifiable`:
it states only that PVT-cornered testbench evidence now backs the row's
cited number, not that the row is ratified. Which rows are ratified is
recorded separately, by `DR-003` (issue #26) — see §5.

**Binding corner** — the corner at which a row's hard edge is expected to
bind, reasoned from the topology's *generic* behavior (a two-stage
Miller-compensated op-amp on a 1.8 V-core process) since no schematic exists
yet to simulate. This is a **prediction**, not a measurement —
`CLAUDE.md`'s "no claim without a testbench" applies to any future
*pass/fail* verdict on these rows, not to this placeholder prediction of
where the number will eventually bind. A `sim/` record's full PVT grid
supersedes the prediction once it exists.

## 1. Global operating conditions

| Parameter | Value | Notes |
|---|---|---|
| Supply voltage, VDD | **1.8 V ±10% → 1.62–1.98 V** [P] | Primary variant per `CLAUDE.md`'s "1.8 V primary" framing — sky130's 1.8 V core device flavor (`sky130_fd_pr__nfet_01v8` / `pfet_01v8`). This is the **low-voltage member of the three-foundry op-amp twin** (gf180-opamp: 3.3 V primary; sg13g2-opamp: to be confirmed) — headroom-driven divergences from those twins (cascoding choices, swing-row bounds) are expected and will be documented as findings, not hidden, per `CLAUDE.md`. |
| Supply voltage, VDD (I/O-device flavor) | **3.3 V — not opened** [P] | sky130's I/O-tolerant device flavor (`sky130_fd_pr__nfet_g5v0d10v5` / `pfet_g5v0d10v5`, used at 3.3 V per `sky130-ldo`'s [DR-001](https://github.com/2AMLogic/sky130-ldo/blob/main/spec/decision-records/DR-001-pass-device-supply-framing.md) precedent for using this flavor below its full 5.0 V/10.5 V rating). Per `CLAUDE.md`, opening this row requires its own decision record; it is named here only so a future DR has a place to point at, not to imply the row is in scope. [`DR-005`](decision-records/DR-005-io-flavor-not-served.md) records the standing decision that this block does not serve a 3.3 V-rail amplifier position — a superseding DR is the only path to opening the flavor. Never mixed with 1.8 V core-flavor devices in one variant. |
| Operating temperature | **−40…+125 °C** [P] | Matches the fleet-wide convention (`sky130-bandgap`, `sky130-ldo`) for a commercial-grade PDK part. No sky130-specific device data has been checked against this range yet for this topology — proposed by analogy, not measured. |
| Corner grid | **`tt, ff, ss, sf, fs` (sky130 1.8 V-core MOS process corners) — confirmed [P]** | Same *shape* `sky130-bandgap`'s ratified corner set uses, now confirmed specifically for the `_01v8` (1.8 V-core) device flavor against the pinned PDK checkout, rather than assumed by analogy from that 3.3 V-primary sibling — see [`sim/gm-id-characterization/corners/model-files.json`](../sim/gm-id-characterization/corners/model-files.json) and [`corners/README.md`](../sim/gm-id-characterization/corners/README.md) (issue #6), which resolve each corner to its literal `sky130_fd_pr__{nfet,pfet}_01v8__<corner>.*.spice` model file. Still `[P]`, not ratified — this row's binding-corner predictions and pass/fail behavior are decided independently, once a topology exists (see [`porting-plan.md`](porting-plan.md) §4). |
| Load capacitance, CL | **2 pF [DR-001]** | GBW/phase-margin targets are stated "into stated CL" per the twin-row convention. Chosen in [`DR-001`](decision-records/DR-001-topology-and-cl.md) to match `sg13g2-opamp`'s own `CL` decision for cross-PDK comparability across the three-foundry twin set; `gf180-opamp` has no `CL` decision yet to compare against. |

## 2. Performance targets

| Parameter | Target | Stretch | Statistical basis | Binding corner (predicted) | Status |
|---|---|---|---|---|---|
| Open-loop DC gain | **≥ 60 dB [P]** — met at every measured corner of both PVT grids. On the current (DR-013) sizing: worst-case **61.64 dB @ FS / 125 °C**, 1.6 dB of margin (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision)) — the deliberate cost of DR-007's PMOS-group `L` 0.6 → 0.3 µm trade that closes GBW. On the 45-point independent-supply (cartesian) grid — 5 processes × 3 temperatures × {1.62, 1.8, 1.98} V, issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json) — the current (DR-013) sizing's worst case is **61.25 dB @ FS / 125 °C / 1.62 V** (the paired grid ran FS only at 1.8 V); the ≥ 60 dB target is met at all 45 points. That minimum is 8.75 dB below the 70 dB minimum specified for the 3.3 V SKY130 high-gain op-amp. The comparator publishes a CACE limit without a measured gain at that revision. [S2 gain specification](https://github.com/tdextrous/sky130_td_ip__opamp_hp/blob/05198f3136350ab9a887ce563b086c287d2ab79b/cace/sky130_td_ip__opamp_hp.txt#L438-L445) On the superseded DR-002 sizing the worst case was 69.72 dB @ SS / 125 °C with 9.7 dB of margin (record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)); on the 15 paired points the DR-007 resize reduces gain by **3.52 dB (SF / 27 °C) to 9.98 dB (FS / −40 °C)**. All 15 still clear 60 dB. DR-007 §(b) records the narrower gain margin as a cost of the resize | ≥ 65 dB [P] | — (deterministic corner-worst-case candidate) | **FS / 125 °C (measured worst-case on the current DR-013 sizing, unchanged from DR-007)** — moved from SS / 125 °C (the DR-002 sizing's measured worst): the shorter PMOS channel costs gm/gds most where the pfet is already weak (FS) and hot. Full 15-point grid at the cited record; on the 45-point independent-supply grid (issue #110) the same corner binds at 1.62 V (FS / 125 °C / 1.62 V, record `20261011-194651-046fe81-86146b`) | **measured** — `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19); ratified by `DR-003` (see §5) |
| GBW (into stated CL = 2 pF, per `DR-001`) | **≈ 16 MHz [P]** — self-consistent sizing example (§2a). **Met by the current (DR-013) sizing on both schematic grids**. The 15-point paired-grid minimum is **17.92 MHz @ SS / 125 °C, 112% of target** (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision); grid 17.92–27.07 MHz). On the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's worst case is **17.58 MHz @ FS / 125 °C / 1.62 V** — the binding process moves SS → FS at the 1.62 V extreme the paired grid never ran — met at all 45 points; in the [paired post-layout report](../sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json) (toolchain: [PEX provenance note](#pex-provenance-note)) the extracted minimum is **17.46 MHz @ SS / 125 °C / 1.62 V** (the schematic value at that corner is the paired-grid minimum above), still above the ≈ 16 MHz target, and the report applies no tolerance; closed from the superseded DR-002 sizing's **8.45 MHz @ SS / 125 °C (≈53% of target)** (record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)) by DR-007's input-pair gm/ID 10 → 17 at unchanged `I_SS`, with the PMOS group's L 0.6 → 0.3 µm holding phase margin ≥ 60° everywhere at the higher crossover. Per `CLAUDE.md` the target was never lowered; it is now met | — | — | **Paired grid: SS / 125 °C / 1.62 V** (unchanged by the resize). **45-point independent-supply grid: FS / 125 °C / 1.62 V** (record `20261011-194651-046fe81-86146b`) | **measured, target met at every corner** — `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19) |
| Phase margin (at GBW, same CL) | **≥ 60° [P]** — **confirmed on both PVT grids**: on the current (DR-013) sizing, measured worst-case **63.94° @ SF / 27 °C**, ≥ 3.9° of margin at every corner (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision)); on the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's worst case is **63.90° @ SF / 27 °C / 1.62 V**, ≥ 3.9° of margin at all 45 points; on the superseded DR-002 sizing the worst case was 64.09° at the same corner (record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)) — the worst corner and margin are essentially unchanged by the resize, which is DR-007's design constraint working: the GBW ×2.12 increase is held against `p2` by the PMOS group's shorter channel (higher `fT6`) and the 2.50 kΩ over-nulled `Rz` | ≥ 45° at the FF/hot corner if 60° is unreachable there — not exercised; target met at every measured corner of both grids | — (deterministic corner-worst-case) | **SF / 27 °C (measured worst-case, both grids)** — SF (slow-NMOS/fast-PMOS), essentially flat across temperature, remains the actual worst process corner ≈1.9° below FF / 125 °C. Full 15-point grid at the cited record; the 45-point independent-supply grid (issue #110) keeps SF / 27 °C worst, at 1.62 V (record `20261011-194651-046fe81-86146b`) | **measured** — `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19); ratified by `DR-003` (see §5) |
| Slew rate | **≈ 20 V/µs [P]** — self-consistent sizing example (§2a), assumed rise/fall-symmetric (`SR = I_SS/Cc`). The unity buffer drives a 2 pF capacitive load as its input steps between 0.3·VDD and 0.7·VDD. On the 15-point paired grid the current (DR-013) sizing has a minimum **rise SR** of **19.88 V/µs @ SS / −40 °C (99.4% of target)**, grid 19.88–20.89 (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision)). On the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's rise worst case is **19.79 V/µs @ FS / −40 °C / 1.62 V** — binding process SS → FS at that 1.62 V extreme — **98.93% of target**. Rise meets the current 20.0 V/µs floor at 14 of 15 paired points and 40 of 45 independent-supply points. The [paired-grid grading envelope](../manifests/envelopes/20261113-150556-60489db-8101bf-tran-sr.klt.json) grades rise as `fail` (margin −0.1227 V/µs). [DR-016](decision-records/DR-016-slew-rate-tolerance.md) proposes a 19.4 V/µs floor that rise would clear on both grids. DR-016 is the decision record for any change to the current grading floor. **Fall SR is partially closed**: on the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's fall worst case is **9.13 V/µs @ FS / −40 °C / 1.62 V — 46% of target** (FS at 1.62 V is outside the paired grid; the SS / −40 °C / 1.62 V point reproduces the paired-grid value exactly); on the 15-point paired grid the measured worst case is **11.03 V/µs @ SS / −40 °C — 55% of target**, up ×6.4 from the superseded DR-002 sizing's **1.73 V/µs (under 9% of target)** at the same corner (record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)). Joined to that DR-002 grid on (corner, temperature, VDD), the resize improves rise SR at **15 / 15** points but fall SR at **12 / 15**: fall SR **decreases at the three FF points at 1.98 V** — 15.69 → 15.27 V/µs at −40 °C, 15.72 → 15.18 V/µs at 27 °C and 15.52 → 14.97 V/µs at 125 °C (DR-013 record; the DR-007-width record gives the same three decreases) — so the ×6.4 worst-case gain is not an all-points result (issue #474). The paired grid uses 1.98 V only at FF. On the [DR-013 independent-supply grid](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b-tran-sr.csv), falling slew increases with VDD at every process and temperature. Those data cover the resized design and leave the cause of the resize deltas open. [DR-007's instrumented DR-002 baseline](decision-records/DR-007-device-resize-gbw-slew-swing.md#context) found a 3.6 mV tail node and first-stage current starvation at SS / −40 °C. At this same paired-grid corner (1.62 V), narrowing the falling input step from 1.134 → 0.486 V to 1.1186 → 0.7668 V placed both endpoints inside the measured input common-mode range and raised falling slew by 26% to 13.95 V/µs. On the reverse step, rising slew fell 7.5%, from 19.877 to 18.394 V/µs. [DR-013 step comparison](../sim/opamp-characterization/records/20261011-201453-046fe81-c857e5-tran-sr-icmr.csv) **Stimulus definition:** the graded step is the harness's standard input step, 0.3·VDD → 0.7·VDD (0.486 → 1.134 V at 1.62 V). At all 15 paired points at least one endpoint lies 25–231 mV outside the measured input common-mode range. The in-range step was run on the full 15-point paired grid with the same canonical DR-013 netlist (record [`20261011-201913-046fe81-7c5771-tran-sr-icmr.csv`](../sim/opamp-characterization/records/20261011-201913-046fe81-7c5771-tran-sr-icmr.csv); 15/15 usable steps, none equal to the standard step, both edges `slew_limited` throughout). The one-corner SS / −40 °C / 1.62 V run (`…201453-046fe81-c857e5…`) was the method probe. On the in-range step, schematic rise spans **18.39–20.52 V/µs** (below the harness 20 V/µs at 9/15 points; below DR-016's proposed 19.4 V/µs floor at 4/15: SS at −40, 27 and 125 °C at 1.62 V, and FS / 125 °C / 1.80 V) and fall spans **13.80–15.35 V/µs** (below both at 15/15). Any statement that rise passes the proposed floor therefore applies to the standard (out-of-range) step only. In-range coverage of the independent-supply grid remains open in [#497](https://github.com/2AMLogic/sky130-opamp/issues/497). With the standard step, the [paired post-layout report](../sim/opamp-characterization/records/20261030-pex-opamp_core-device-only.pex.json) (toolchain: [PEX provenance note](#pex-provenance-note)) gives worst rise/fall of **20.05/9.97 V/µs** with extracted RC and a device-only falling minimum of **10.76 V/µs**, all at SS / −40 °C / 1.62 V. With RC, all 15 falling edges also miss DR-016’s proposed 19.4 V/µs floor. [DR-016](decision-records/DR-016-slew-rate-tolerance.md) proposes a tolerance pending ratification. Per `CLAUDE.md` the target is **not** lowered; the honest partial-close statement is this row's current verdict | — | — | **SS / −40 °C for both edges (measured worst-case on the DR-007 sizing; on the 45-point independent-supply grid, issue #110, both edges bind at FS / −40 °C / 1.62 V, record `20261011-194651-046fe81-86146b`)** — rise's worst moves from SS / 125 °C (DR-002 grid) to SS / −40 °C; fall’s paired-grid minimum remains at the instrumented SS corner. Full 15-point grid at the cited record | **measured, both edges fall below the current grading floor at their worst corners. Fall limits bidirectional slew (11.03 V/µs @ SS / −40 °C on the paired grid, 9.13 V/µs @ FS / −40 °C / 1.62 V on the 45-point independent-supply grid, where fall is 46% of rise)** — `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19) |
| Input-referred noise | **≈ 30 nV/√Hz thermal floor, band 100 Hz – 1 MHz [DR-003]** — the ratified target and band are DR-003's and are unchanged. The measurement convention in [DR-018](decision-records/DR-018-noise-graded-quantity.md) (diagnostic-only sampled minimum, thermal-floor signoff left open) is **(status *proposed*, not ratified)**. At TT / 1.80 V / 27 °C the in-band thermal density is **32.6665–32.6860 nV/√Hz**, about 9% above target. At each of the 17 in-band spots, the five cold corners are below 30 and the ten room-temperature and hot corners exceed 30. [In-band source breakdown](../sim/opamp-characterization/records/20261207-noise-in-band.csv) Total integrated input-referred noise of the current (DR-013) sizing over 100 Hz–1 MHz is **62.49–82.19 µV rms** across the 15 paired PVT corners, lowest at SF / −40 °C / 1.80 V and highest measured on that grid at SS / 125 °C / 1.62 V (next highest FS / 125 °C / 1.80 V at 81.87 µV rms; the grid has no FS / 1.62 V point), measured by the November noise campaign (record [`20261119-030444-02cc663-b6d61e`](../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-psrr-noise.json): schematic unity-gain follower with a 2 pF load, input common mode set by two 500 kΩ resistors from the supply to ground at VDD/2, with the divider midpoint bypassed to ground by 1 F to suppress its in-band thermal noise (0.81 V at the 1.62 V maximum, below the 0.888 V lower edge of the target input common-mode window in the Input common-mode range row), `.noise` sweep, trapezoid in ln f of S²·f over 100 Hz–1 MHz, the integration method was cross-checked separately, in the October validation record `20261009-072806-e06f2fc`, against ngspice's native `inoise_total` on a band-limited SS / 125 °C run at a relative difference of 1.7×10⁻⁴; that record carries no DUT hash, committed snapshot or PDK/engine pin, so it is not T1-grade provenance and is cited for the method check only). At the SS / 125 °C / 1.62 V maximum, integrating the 17 in-band spots of the [in-band source breakdown](../sim/opamp-characterization/records/20261207-noise-in-band.csv) gives approximately 71% flicker and 29% thermal of the integrated noise power. DR-003 states no integrated limit, so the figure is a disclosed measurement, not a verdict. [Noise CSV](../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-noise.csv) · [Integration cross-check](../sim/opamp-characterization/records/20261009-072806-e06f2fc-psrr-noise-validation.json) | — | n/a — deterministic pre-layout device noise | SS / 125 °C / 1.62 V on the **paired grid only** (43.89 nV/√Hz maximum in-band thermal, 47.25 nV/√Hz total sampled minimum). Claiming the worst case across the full 45-point grid needs a noise run with independent supply and process axes, because the GBW and slew rows show the binding process moving from SS to FS at 1.62 V there | **T1 item 5 gap.** These schematic results apply to the November campaign (open_pdks `f6eeac7d`, ngspice 47). Equivalence to the item 9 pin (`c6d73a35`, ngspice 42) remains unverified. The thermal component at the 5.623 or 10 MHz minima spans 26.42–44.90 nV/√Hz. The nine-spot total minimum over 100 kHz–10 MHz spans 28.19–47.25 nV/√Hz (4/15 within 30). Only the five hot corners meet the 0.5 dB source-purity criterion. In the stated band, 0/15 total minima are within 30. At TT / 27 °C the total densities at 1 and 10 kHz are 541.18 and 199.77 nV/√Hz. [Campaign record](../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-psrr-noise.json) · [DR-018](decision-records/DR-018-noise-graded-quantity.md) |
| Input-referred offset | **σ ≤ 0.275 mV (3σ ≤ 0.825 mV) [P]** — the **consumer-derived** number: the tighter end of `sky130-bandgap`'s input-referred amplifier allocation (≈ 0.275–0.369 mV σ, Consumers section), proposed by [`DR-009`](decision-records/DR-009-offset-target.md) (status *proposed*, not ratified) and **kept, not lowered to match the measurement**. **Measured, not met** (gap vs the consumer allocation), on the previous DUT (DR-007 widths) — the five-corner N = 300 mismatch Monte Carlo campaign (issue #85, record [`campaign-20261009-offset-mc300.md`](../sim/offset-capability/records/campaign-20261009-offset-mc300.md) with summary `20261009-154748-campaign-offset-mc300-final-5fbc07.campaign.json`) gives σ from 8.38 mV @ SF / 27 °C to 8.69 mV @ SS / 27 °C across the five corners, 3σ from 25.15 mV @ SF / 27 °C to 26.08 mV @ SS / 27 °C, and \|mean\| + 3σ up to 26.59 mV @ SS / 27 °C — about 23× to 32× the allocation in σ. On DR-013, the [TT drift study](../sim/offset-capability/records/offset-drift-study-196.md) measured raw reference σ = 7.560 mV at 27 °C / 1.8 V (N = 100). A comparable five-corner N = 300 raw-offset campaign is still missing. At this untrimmed spread the block cannot serve the bandgap’s precision input. None of the five [surveyed SKY130 designs](prior-art.md) publishes a comparable measured offset distribution. The packaged TLV9061 specifies ±0.3 mV typical and ±1.6 mV maximum at 5 V and 25 °C. Those are device offset specifications, while the simulations here report mismatch σ. [TI TLV9061, electrical characteristics](https://www.ti.com/lit/ds/symlink/tlv9061.pdf) Caveats from the DR-007 record: 27 °C and VDD = 1.8 V only; sweep bracket ±30 mV (extremes at ±27–28 mV); Vos is the open-loop V(inp) − V(inn) at the v(out) = 0.9 V crossing, not a closed-loop offset. The closing lever is not identified (attribution is issue #107). Until DR-009's named ratification act (a separate operator-approved PR flipping DR-009's Status line to `ratified` and removing this note; merging the issue #108 PR is **not** that act) this row stays **OPEN** under DR-003 (§5); the number is a proposal, not a binding target. Earlier `[TBD]` reason (no mismatch MC pass existed) is discharged by the cited record | — | **3σ, mismatch MC N≥300 + process corners [P]** — matches `sky130-bandgap`'s ratified statistical-basis convention; N = 300 per corner now run at TT/SS/FF (+ SF/FS), paired seeds, all 300/300 samples ok; the basis itself stays proposed (DR-009) | SS / 27 °C (widest σ, measured; 27 °C / 1.8 V only — no temperature or VDD grid) | measured; target proposed (DR-009), not ratified; not met |
| CMRR | **≥ 50 dB, DC – 1 kHz [P]** — proposed by [`DR-008`](decision-records/DR-008-cmrr-target.md) (status *proposed*, not ratified), graded as the worst case over the full 15-point grid at **both** recorded common-mode points (0.5·VDD and 0.956 V, the centre of the ICMR target window). Basis: the common-mode AC bench (`Adm − Acm` in one deck) measures, on the current (DR-013) sizing, a worst case of **55.11 dB @ SS / −40 °C at mid-rail common mode** (0.81 V, which at VDD = 1.62 V lies below the ICMR target window), 5.1 dB of margin; at the target-window centre the worst case is **69.34 dB @ FS / 125 °C** (`sim/opamp-characterization` record [`20261011-141126-04489d4-b4ac6f`](../sim/opamp-characterization/records/20261011-141126-04489d4-b4ac6f.json), issue #120's canonical DR-013 campaign; the DR-007-width record [`20261009-103006-566b9a5`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md), issue #53, gives the same values at the printed precision). CMRR is flat to within 0.001 dB from 1 Hz to 10 kHz at every point (the 1 MHz values are not used for grading). Until DR-008's named ratification act (a separate operator-approved PR flipping DR-008's Status line to `ratified` and removing this note; merging the issue #66 PR that introduced DR-008 is **not** that act) this row stays **OPEN** under DR-003 (§5); the number is a proposal, not a binding target. Earlier `[TBD]` reason (no common-mode bench existed; the gm/ID sweep has no basis for it, §2a) is discharged by the cited record | ≥ 60 dB [P] (DR-008) — not met at SS / −40 °C (55.11 dB) and SS / 27 °C (58.40 dB) at mid-rail; met at the other 28 of 30 points | — (deterministic corner-worst-case) | **SS / −40 °C / VDD = 1.62 V, mid-rail common mode (measured worst-case)**; at the window-centre point the worst corner is FS / 125 °C. Full 15-point grid at both common-mode points in the cited record's `-cmrr.csv` | **measured; target proposed (DR-008), not ratified** — `sim/opamp-characterization` record `20261011-141126-04489d4-b4ac6f` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261009-103006-566b9a5`, issue #53); spec reconciliation issue #66 |
| PSRR | **OPEN** under DR-003 (§5). [DR-019](decision-records/DR-019-psrr-target.md) proposes a DC target for separate ratification. | — | Deterministic, 15 paired PVT points per rail | On the current (DR-013) sizing, the measured DC–1 kHz minima are **PSRR+ 63.57 dB @ FS / 125 °C / 1.80 V** and **PSRR− 54.90 dB @ SS / −40 °C / 1.62 V**. | **measured** in the unity-buffer supply-AC benches. The 0.1 Hz sample represents DC. The pre-layout netlist uses an ideal current source for `ibias` and excludes bias-generator supply coupling, extracted parasitics, rail IR drop, and package and board impedance. [Record `20261114-032827-96d9fbc-288af8`](../sim/opamp-characterization/records/20261114-032827-96d9fbc-288af8-psrr-noise.json) |
| Input common-mode range | **≈ 0.888 – 1.024 V (≈ 136 mV window) at the worst-case corner [P]** — sizing estimate from `DR-002` §(f)/§(d), computed from the drawn input-pair and PMOS-mirror `Vov`/`Vth` at that corner. No `[TBD]`-to-`[P]` history for this row: it did not exist before this issue, because no device widths existed to size it from until `DR-002` (issue #13). The window sits *above* mid-rail (0.81 V) rather than spanning it, and is markedly narrower than the twins' topology would suggest — `DR-002` traces this to `DR-001`'s NMOS-input-pair / PMOS-mirror choice meeting sky130's PMOS threshold magnitude (`Vth_p` = 1.1065 V at `ss / −40 °C`), which alone would cap the window near ≈ 0.29 V even at zero PMOS-mirror overdrive. This is left as a recorded finding, not a design decision: `DR-002`'s own "Alternatives considered" names the knob to turn if it binds (biasing the PMOS group at `gm/ID = 12.5 V⁻¹` instead of 10, for ≈ 189 mV of window at ≈ 76 dB gain), but states — and this issue does not override that — that the choice between the current sizing and that alternative belongs against a *simulated* phase margin and common-mode sweep, not another hand calculation. If a future PVT-cornered bench confirms the window does not cover this block's intended input range, reopening `DR-001`'s input-pair polarity requires a **new** decision record superseding `DR-001`, per `DR-001`'s own superseding-record rule — not a silent edit to `DR-001` or to this row. **Measured on the current (DR-013) sizing (issue #120; first measured by issue #53 on the DR-007 widths): met at every corner.** The ICMR bench (output held at mid-rail; ICMR = the contiguous common-mode range containing VDD/2 over which local DC CMRR ≥ 40 dB — a CMRR-degradation criterion, not a device-saturation one; see the bench's README caveat) records a **paired-grid narrowest window of 0.7168 – 1.1686 V (0.452 V) @ SS / −40 °C**, which covers the 0.888 – 1.024 V target at **15 / 15 points**; the binding edges are the highest low edge 0.7388 V @ FS / −40 °C and the lowest high edge 1.1686 V @ SS / −40 °C, every edge input-stage limited (`sim/opamp-characterization` record [`20261011-141126-04489d4-b4ac6f`](../sim/opamp-characterization/records/20261011-141126-04489d4-b4ac6f.json); the DR-007-width record [`20261009-103006-566b9a5`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md) gives the same values at the printed precision). The 45-point independent-supply grid (record [`20261011-200341-046fe81-f7ce78`](../sim/opamp-characterization/records/20261011-200341-046fe81-f7ce78-icmr.csv), `-icmr.csv`) also covers the target at **45 / 45 points**, narrowest window 0.6625 – 1.0853 V @ SF / −40 °C / 1.62 V. The measured window is roughly 3× wider than the ≈ 136 mV hand estimate and extends below mid-rail at every point. The sky130-bandgap consumer's 0.73 V sense point (Consumers section) is **not met at FS / −40 °C** — low edge 0.7388 V, 8.8 mV above 0.73 V — and is covered at the other 14 points; that is a consumer requirement, not this row's target, and neither is relaxed | — | — (deterministic corner-worst-case) | SS / −40 °C / VDD = 1.62 V (the PMOS mirror's threshold magnitude `Vth_p` and the NMOS current-source `Vov` both bind hardest at this corner) — **confirmed for the narrowest window and the high edge on the paired grid (SS / −40 °C, measured)**; the low edge binds at FS / −40 °C instead. Full 15-point grid in the cited record's `-icmr.csv` | **measured, target met at every corner (40 dB criterion)** — `sim/opamp-characterization` record `20261011-141126-04489d4-b4ac6f` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261009-103006-566b9a5`, issue #53; spec reconciliation issue #66); ratified by `DR-003` (see §5) |
| Output swing | **≈ 0.072 – 1.464 V (≈ 1.39 Vpp, ≈ 86% of the 1.62 V worst-case-low rail) [P]** — sizing estimate from `DR-002` §(f)'s device-level (drawn-width) `Vov` headroom at the worst-case-low rail (SS / −40 °C / 1.62 V), superseding §2a's earlier ≈ 0.17–1.45 V estimate, computed before any device width existed. **Partially closed by the current (DR-013) sizing**: the unity-buffer DC-swing bench measures **0.254 – 1.203 V (0.948 Vpp, 58.5% of the 1.62 V rail) at that same corner (SS / −40 °C)**. On the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's worst case is **0.897 Vpp @ SF / −40 °C / 1.62 V** (55.4% of that 1.62 V rail; the paired grid never ran SF at 1.62 V). The DR-002 baseline at the paired SS / −40 °C point was **0.328 – 1.184 V (0.855 Vpp, 52.8%)**. The resize improves the span at **all 15 paired points**. The ≈ 1.39 Vpp DR-002 estimate remains **unmet** (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision); prior record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)). The unity-buffer DC bench measures the range as the contiguous span around mid-supply where the local tracking slope stays within [0.8, 1.2] into 2 pF. At SS / −40 °C / 1.62 V, the [fixed-common-mode diagnostic](../sim/opamp-characterization/README.md#output-swing-attribution-issue-181) (record `20261011-101231-39ac614-274895`, run on the pre-DR-013 DR-007-width canonical netlist, DUT `sha256:feb7cff4…`, not the DR-013 sizing behind the swing figures above) spans 1.594 Vpp at the equivalent gain threshold and identifies input-stage limits at both follower edges. The data establish the improvement in tracking span. Its cause remains open. Per `CLAUDE.md`, the target is **not** lowered to match either measurement. The 55.4% worst-case linear span limits applications requiring rail-to-rail output. In the [paired post-layout report](../sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json) (toolchain: [PEX provenance note](#pex-provenance-note)) the extracted worst case is **0.892 Vpp @ SS / −40 °C / 1.62 V** (the schematic value at that corner is the paired-grid figure above), below both printed schematic figures; the report applies no tolerance. This unity-buffer sweep uses a 2 pF load. The 3.3 V [Efabless SKY130 driver (S1)](prior-art.md) reports 0 to 3.3 V into 100 MΩ, and TI specifies output within 20 mV of either rail at 5.5 V into 10 kΩ. Their output-voltage tests use different loads and criteria. [TI TLV9061, electrical characteristics](https://www.ti.com/lit/ds/symlink/tlv9061.pdf) | — | — | **Paired grid: SS / −40 °C / 1.62 V**. **45-point independent-supply grid: SF / −40 °C / 1.62 V** (record `20261011-194651-046fe81-86146b`) | **measured, partially closed (0.948 Vpp @ SS / −40 °C vs ≈1.39 Vpp estimate; every grid point improved vs the DR-002 grid; 45-point independent-supply worst 0.897 Vpp @ SF / −40 °C / 1.62 V)** — `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19) |
| Quiescent power | **≈ 128.7 µW at the stated binding corner (1.98 V); ≈ 117.0 µW at nominal 1.8 V [P]** — the simulated power is close to the sizing estimate at unchanged bias currents. On the current (DR-013) sizing, measured **131.92 µW @ FF / 125 °C / 1.98 V (+2.5% vs. the `DR-002` estimate, +0.9% vs. the DR-002 grid's 130.71 µW at the same point)**, with `Iq` 64.24–66.63 µA across the 15-point grid (`sim/opamp-characterization` record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), issue #120's canonical DR-013 campaign (the DR-007-width record `20261001-074923-c317ff9`, issue #22, gives the same worst case at the printed precision)); on the 45-point independent-supply (cartesian) grid (issue #110, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)) the current (DR-013) sizing's worst case is **132.03 µW @ SF / 125 °C / 1.98 V** (binding process FF → SF at the same 1.98 V / hot extreme; `Iq` ≤ 66.68 µA at all 45 points); the prior grid measured 130.71 µW @ FF / 125 °C / 116.27 µW @ TT / 27 °C on the DR-002 sizing (record [`20260916-032327-edc9f22`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)). DR-007 changes device sizes only — `I_Q = 65 µA` (`I_SS = 10 µA + ID2 = 50 µA + 5 µA` reference branch) is exactly DR-002 §(a)'s budget, which sets the approximate power estimate. The [paired-grid item 5 envelope](../manifests/envelopes/20261113-150556-60489db-8101bf-ac-iq.klt.json) grades `fail` against the 65 µA ceiling at 13 of 15 points. [DR-017](decision-records/DR-017-quiescent-power-tolerance.md) proposes a tolerance for separate ratification | — | — (deterministic corner-worst-case) | **Paired grid: FF / 125 °C / 1.98 V**. **45-point independent-supply grid: SF / 125 °C / 1.98 V** (record `20261011-194651-046fe81-86146b`) | **Measured.** The item-5 harness grades current against a 65 µA ceiling. Schematic current exceeds it at 13/15 paired and 39/45 independent-supply points, including nominal TT / 27 °C / 1.8 V (65.74 µA). The maxima are 66.63 µA and 66.68 µA respectively. In the [paired post-layout report](../sim/opamp-characterization/records/20261030-pex-opamp_core-device-only.pex.json) (toolchain: [PEX provenance note](#pex-provenance-note)), dividing `pq_w` by each corner’s VDD gives a device-only maximum of 66.62 µA. With extracted interconnect RC, all 15 points exceed 65 µA and 12/15 exceed the proposed 66.95 µA ceiling, with a maximum of **68.84 µA @ FF / −40 °C / 1.98 V**. The excess is entirely extracted-interconnect parasitics (`parasitic_delta_pct` +2.50 to +3.69%); the representation term (the schematic/extracted resistor-model difference) is only −0.12 to −0.01%, too small and the wrong sign to explain it. The lumped-star extraction (`distributed_rc: false`) gives the 1× mirror reference a 536.6 Ω source leg against 143–270 Ω for the 10× sink fingers, which a back-of-envelope estimate puts at roughly +2.4% of Iq. That attribution is **not verified**: it is an estimate, not a re-extraction, and its cold-to-hot trend check is not reproduced (measured TT ratio 1.441 against 1.708 predicted). Whether the extracted 68.84 µA / 12-of-15 figure is an extractor star-topology artifact or a circuit effect is **open** until a `--distributed-rc --critical-net vss,ibias` re-extraction is run (not yet run; tool gap: 2AMLogic/klayout-tools#9407). [DR-017](decision-records/DR-017-quiescent-power-tolerance.md) remains proposed. Evidence from `sim/opamp-characterization` record `20261011-140526-04489d4-7e5893` (issue #120 / DR-013 canonical campaign; DR-007-width record `20261001-074923-c317ff9`, issue #22; superseded DR-002 record `20260916-032327-edc9f22`, issue #17 / PR #19); ratified by `DR-003` (see §5) |
| Area | **[TBD]** — DR-003 leaves the area target OPEN. The bounding box of the routed `opamp_core` GDS spans (−20.0, −32.41) to (141.5, 28.15) µm, including pin stubs. Its measured extent is **161.5 µm × 60.56 µm = 9780.44 µm² (0.00978044 mm²)**. GDS SHA-256 `59f900e1dcbb088a7b9da9aad761685def2208f7139a671db2f0fbe5d46bf25a`. [Layout measurement](../layout/opamp_core/README.md); [`area.json`](../layout/opamp_core/area.json) pins the GDS hash and footprint. The [geometry check](../layout/opamp_core/check_area.py) recomputes both secondary areas from that GDS | — | n/a (not a PVT line) | n/a | measured extent recorded (layout exists); target stays [TBD] — row OPEN. The bounding box is a reporting convention proposed by [DR-021](decision-records/DR-021-area-definition.md), pending ratification. Summing the merged polygon area on each GDS layer gives 2668.48 µm² and counts overlapping layers repeatedly. The union of all projected polygons covers 1205.30 µm². Magic reports two DRC errors and netgen reports a pin mismatch on this layout. |

The [DR-013 schematic sweep](../sim/opamp-characterization/README.md#result-noise-pvt-grid-appended-2026-10-30-earlier-text-unchanged)
reports `en_floor_nv_rthz`, the minimum sampled **total input-referred noise
density** from 100 kHz to 10 MHz at each PVT point. At TT / 27 °C / 1.80 V
the minimum is 35.7536 nV/√Hz at 5.623 MHz, above the proposed band's
1 MHz upper edge. The largest minimum is 1.58× the 30 nV/√Hz reference.
The minima span a factor of 1.68 and rise with temperature at all five
process corners (1.56× from −40 to 125 °C at TT).

The [noise bench](../sim/opamp-characterization/testbench/noise.cir) includes
flicker noise and refers output noise to the input using the closed-loop gain
at each frequency. At 1 kHz the total is 541.18 nV/√Hz at TT / 27 °C, about 1.93× the
280 nV/√Hz typical target for the 3.3 V Efabless SKY130 op-amp. Its CACE
report leaves the measured noise value blank. [S1 noise target](https://github.com/RTimothyEdwards/sky130_ef_ip__opamp/blob/e3ae288bad8407e96cf14d6169d6bf7c10c5eb7d/docs/sky130_ef_ip__opamp_rcx.md)
The reduction derives its reported 1/f corner from the frequency where this
same spectrum crosses √2 times its sampled minimum. Using that crossing to
estimate thermal noise would assume a flat thermal spectrum plus a 1/f
term. Grading the thermal target still requires evidence for the thermal
component. [Noise reduction](../sim/opamp-characterization/bin/psrr_noise_sweep.py)

Integrating total noise over 100 Hz–1 MHz gives **62.49–82.19 µV RMS**
across the 15 points (70.11 µV RMS at TT / 27 °C). A pass/fail grade for
that integral would require a separately ratified RMS limit.

Apart from PSRR, which records measurements with its target OPEN, the rows
above carry either a `[P]` sizing estimate (issue #10,
sized from the committed gm/ID device sweep under `DR-001`'s topology —
see §2a immediately below for the shared assumptions and per-row
derivation), an explicit `[TBD]` with a one-line reason it cannot yet be
filled from that data (area only; offset was `[TBD]` until issue #108 and
PSRR until issue #282), or — for the six rows
below — a `[P]` value now reconciled against measured PVT-cornered
circuit-level evidence (issue #20, from `sim/opamp-characterization`,
issue #17 / PR #19). CMRR was `[TBD]` on the same grounds until issue #66,
which fills it with a `[P]` target proposed by `DR-008` against issue #53's
measured common-mode AC bench; the input common-mode range row is likewise
reconciled against issue #53's ICMR bench by issue #66. Issue #282 re-ran
issue #54's two supply-AC benches on the current DUT. The separate DC proposal is in
[DR-019](decision-records/DR-019-psrr-target.md).

**Reconciliation summary (issue #20, 2026-09-16), stated plainly per
`CLAUDE.md`'s "no claim without a testbench" and this issue's own
instruction not to fudge or hide a contradiction**: of the six rows
measured, two (**phase margin**, **quiescent power**) **confirm** their
`DR-002` hand estimate at both the predicted binding corner and its
magnitude. The other four **contradict** some part of theirs: **open-loop
DC gain**'s predicted binding corner's *process family* (SS) is confirmed
but its *temperature extreme* is not (worst is 125 °C, not −40 °C — the
`≥ 60 dB` target itself is still met everywhere); **GBW** is contradicted
on both the binding corner's temperature extreme *and* the qualitative
fastest/slowest trend across corners, and is **not met by the current
sizing** at its measured worst case (8.45 MHz, ≈53% of the ≈16 MHz target);
**slew rate** is contradicted on an unstated rise/fall-symmetry
assumption — rise SR stays close to target, but fall SR is **not met by
the current sizing**, and badly (1.73 V/µs measured worst case, under 9%
of the ≈20 V/µs target); **output swing**'s binding corner is confirmed
but its magnitude is **not met by the current sizing** (0.855 Vpp
measured vs. ≈1.39 Vpp estimated at the same corner, 62%). **Per
`CLAUDE.md`, this reconciliation does not lower any target to match a
measurement** — the `≥ 60 dB`, `≈ 16 MHz`, `≈ 20 V/µs`, and `≈ 1.39 Vpp`
figures above are unchanged from the 2026-09-15 sizing pass; where the
current `DR-002` device sizing does not achieve them, the row says so
explicitly rather than silently relaxing the number. Closing the GBW/
slew-rate/output-swing gaps is a device-resizing exercise against this
now-reconciled baseline, and is an explicitly out-of-scope follow-on for
this issue (tracked separately, not by this table edit) — as is a
dedicated bench diagnosing the fall-slew-rate collapse's root cause
(`sim/opamp-characterization/README.md`'s own stated hypothesis: `M7`'s
fixed, non-signal-modulated bias current). This reconciliation also does
**not** itself ratify the table or any individual row — `measured` (see
"How to read this table" above) states only that PVT-cornered evidence now
exists. Ratification is `DR-003`'s separate pass (issue #26), recorded in
§5.

**Resize reconciliation summary (issue #22, 2026-10-01), same plain-spoken
rule**: the `DR-007` device resize was measured by re-running issue #17's
bench unchanged (record
[`20261001-074923-c317ff9`](../sim/opamp-characterization/records/20261001-074923-c317ff9.md),
same PDK pin, same runner) against the resized netlist. **GBW clears
16 MHz at all 15 points** (minimum 17.92 MHz). Rise slew increases at
each point. Its 19.88 V/µs minimum fails the 20.0 V/µs grading floor, which
14 of 15 paired points meet.
**Fall slew rate and output swing partially close** — 1.73 → 11.03 V/µs (×6.4) and 0.855 → 0.948 Vpp
at their SS / −40 °C worst corners. DR-007 traced first-stage tail
starvation under differential overdrive on the DR-002 baseline at that point.
To compare the resize point by point (issue #474), join the
record's `-tran-sr.csv` and `-dc-swing.csv` to the DR-002 record on
(corner, temperature, VDD), which gives 15 paired points, at which output swing
Vpp improves at **all 15** and rise slew at **all 15** (+1.13 to
+3.30 V/µs). Fall slew improves at **12 of 15** and **decreases at the three
FF points at 1.98 V**, the fastest fall-SR corner of the DR-002 grid:

| FF at 1.98 V | DR-002 fall SR | DR-007 fall SR | DR-013 fall SR | DR-007 − DR-002 |
|---|---:|---:|---:|---:|
| −40 °C | 15.69 | 15.27 | 15.27 | −0.42 |
| 27 °C | 15.72 | 15.17 | 15.18 | −0.54 |
| 125 °C | 15.52 | 14.97 | 14.97 | −0.56 |

All values V/µs; the DR-013 column is the current sizing (record
`20261011-140526-04489d4-7e5893`), which reproduces the same three
decreases. The paired-grid worst case still moves 1.73 → 11.03 V/µs at
SS / −40 °C (1.62 V) and both targets stay unmet at their worst corners.
The record's own "every grid point improves" wording is corrected by the
[characterization erratum](../sim/opamp-characterization/README.md#erratum-to-the-dr-007-resize-record-issue-474).
**Phase margin passes** with a measured minimum of 63.94° at SF / 27 °C.
The original prediction was FF / 125 °C. **Quiescent power is close to the
sizing estimate**, peaking at 131.92 µW (66.63 µA) at FF / 125 °C / 1.98 V
on the paired grid. The 65 µA grading ceiling is exceeded at 13 of 15
paired points. **Open-loop DC gain remains met everywhere
but pays for the resize**: worst case 69.72 → 61.64 dB (margin 9.7 →
1.6 dB, worst corner SS/125 → FS/125 °C) — the recorded cost of
`DR-007`'s PMOS channel-length trade, accepted deliberately and stated
here per the same no-fudge rule. No target value changed in this pass
either.

None of the remaining `[TBD]` rows (then offset, CMRR, PSRR, area, and the
separately-estimated input-common-mode-range `[P]` row, as they stood on
2026-10-01) is affected by this reconciliation — the three testbench types `sim/opamp-characterization`
introduces (open-loop AC, unity-buffer slew-rate transient, unity-buffer
DC-swing) do not characterize any of them; each still needs the testbench
type named at its own row. Filling those rows, and closing the four
contradicted rows' gap to target, requires the testbenches named at each
row (tracked in [`porting-plan.md`](porting-plan.md) and the gap-to-T1
tracker, [#3](https://github.com/2AMLogic/sky130-opamp/issues/3)).

**ICMR / CMRR reconciliation summary (issue #66, 2026-10-09), same rule**:
issue #53 added the two benches named at those rows (an ICMR bench with the
output held at mid-rail, and a same-deck `Adm − Acm` common-mode AC bench),
measured on the unchanged DR-007 netlist in record
[`20261009-103006-566b9a5`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md).
**Input common-mode range is met at every corner**: the narrowest window,
0.7168 – 1.1686 V @ SS / −40 °C, covers the ratified 0.888 – 1.024 V target
at 15 / 15 points (40 dB local-CMRR criterion; a CMRR-degradation range,
not a device-saturation one). The consumer sense point 0.73 V is **not
met at FS / −40 °C** (low edge 0.7388 V, 8.8 mV short) — recorded in the
Consumers section, not relaxed. **CMRR is measured**: worst 55.11 dB @
SS / −40 °C at mid-rail common mode, 69.34 dB worst at the target-window
centre (FS / 125 °C). Because the row had no target, `DR-008` *proposes*
one (≥ 50 dB, DC – 1 kHz, `[P]`); ratifying it is a separate operator
step, and the row stays OPEN under DR-003 until then. No ratified target
changed in this pass.

### PEX provenance note

The post-layout figures in the GBW, slew, output-swing and quiescent-power rows come from two committed reports built with different toolchains, and neither matches the pins in the item-9 inventory ([`manifests/inventory/item9.json`](../manifests/inventory/item9.json): PDK `c6d73a35`, klt `0.8.0`). Equivalence of either setup to the signoff pin is **unverified**, so these figures are evidence on the stated setup, not signoff numbers.

| Report | Rows citing it | open_pdks | klt | Deck |
|---|---|---|---|---|
| [`20261027-pex-opamp_core`](../sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json) (extracted RC) | GBW, output swing | `f6eeac7d` | `0.8.1.dev55` | `released: true` |
| [`20261030-pex-opamp_core-device-only`](../sim/opamp-characterization/records/20261030-pex-opamp_core-device-only.pex.json) (device-only and with RC) | slew rate, quiescent power | `f6eeac7d` | `0.8.1.dev849` | `released: false` |

## 2a. Sizing basis for the 2026-09-15 pass (illustrative, non-binding)

**Superseded for six rows, 2026-09-16 (issue #20).** This section's
derivations predate even `DR-002`'s device-level re-estimate (they work
directly from the bare gm/ID CSV, before any device width existed) and are
now further superseded, for the six rows §2's table cites to measured
data, by `sim/opamp-characterization`'s PVT-cornered circuit-level
evidence — see the "Reconciliation summary" immediately above §2a and
each row's own citation. This section is kept as-is below, unedited, as
the historical illustrative derivation trail issue #10's own acceptance
criteria required; it is not itself updated by issue #20.

This section is the citation trail the acceptance criteria for issue #10
require: every `[P]` value in the table above is derived here from a
literal, quoted row of
[`sim/gm-id-characterization/records/20260909-062847-35a9d46-summary.csv`](../sim/gm-id-characterization/records/20260909-062847-35a9d46-summary.csv)
(grep either that file or
[`-full-sweep.csv`](../sim/gm-id-characterization/records/20260909-062847-35a9d46-full-sweep.csv)
directly to reproduce any number below), plus the structural ratios
`DR-001`'s own "Appendix — illustrative (non-binding) first-cut
compensation budget" already names (`Cc ≈ (0.2–0.3) × CL`, `gm2/gm1 ≈ 10`).
**No device width, mirror ratio, or absolute bias current is chosen
anywhere in this repo yet** (`DR-001`'s own "Open items" leaves all three
open) — the bias currents below are this pass's own proposed sizing
example, explicitly flagged as a choice rather than a value read off a
CSV, used to turn `DR-001`'s ratio-only appendix into concrete GBW/slew/
power numbers. A future schematic-level sizing pass may choose different
absolute currents; the ratios (`Cc`, `gm2/gm1`) are the more durable part
of this estimate.

**Shared sizing assumptions (this pass's proposal, not CSV-derived):**

- `Cc = 0.5 pF` — the midpoint of `DR-001`'s own `Cc ≈ (0.2–0.3) × CL`
  range at `CL = 2 pF`, and the exact value `DR-001`'s own worked example
  uses (`(2/0.5) × 2.5 ≈ 10` for the `gm2/gm1` ratio).
- Input-pair tail current `I_SS = 10 µA` (`ID1 = 5 µA` per side), at the
  same `gm/ID = 10 V⁻¹` design point every device in `DR-001` is cited at.
- Output-stage bias current `ID2`, set by `DR-001`'s `gm2/gm1 ≈ 10` ratio
  at the same `gm/ID = 10 V⁻¹` target for the output-stage devices (so
  `ID2/ID1 = gm2/gm1 = 10` when both stages share one `gm/ID` target):
  `ID2 = 50 µA`.
- A 1:1 first-stage mirror ratio (input NMOS drain current = PMOS mirror
  device current) and a matched-current output-stage current-source load
  (`DR-001`'s own framing: "matched-headroom bias branch") — both biased
  at the same `gm/ID = 10 V⁻¹` target as the device they share a node
  with, so the two devices at a shared small-signal node carry equal `gm`
  when their currents are equal (used in the DC-gain parallel-resistance
  calculation below).
- Bias currents are assumed PVT-invariant in this simplified model (no
  bias-generator design exists yet to say otherwise) — flagged as a
  modeling limitation, not a claim about a real bias generator's PSRR/PVT
  behavior.

**Open-loop DC gain.** First-stage output resistance is the parallel
combination of the input NMOS's own `ro` and the PMOS mirror device's
`ro`; because both carry equal current at the same `gm/ID` target (1:1
mirror), their `gm` values are equal, so the stage gain reduces to the
harmonic-mean-style parallel combination of the two devices' `gm/gds`
figures: `A1 = (gm_gds_n1 × gm_gds_p,mirror) / (gm_gds_n1 + gm_gds_p,mirror)`.
The same reduction applies to the second stage (`A2`), between the PMOS
gain device and its matched-current NMOS current-source load. At the
table's stated binding corner (`SS / −40 °C`):
`nfet,ss,0.15,-40.0,10.0,0.11065760695501746,23.055890095214018,53499354550.85566`
(input pair, `gm/gds = 23.056`) and
`pfet,ss,0.3,-40.0,10.0,0.16313970704600889,59.884981649589385,3519118888.054376`
(mirror load, `gm/gds = 59.885`) give `A1 ≈ 16.65`; and
`pfet,ss,1.2,-40.0,10.0,0.17374527049866112,391.3798627647017,279700538.2027164`
(output gain device, `gm/gds = 391.38`) and
`nfet,ss,1.2,-40.0,10.0,0.17338892591692476,147.9923717947348,1199214917.0636318`
(output current-source load, `gm/gds = 147.99`) give `A2 ≈ 107.4` —
`A_v = A1 × A2 ≈ 1788` (`≈ 65.1 dB`). Repeating at `TT / 27 °C`
(`nfet,tt,0.15,27.0,10.0,0.08251096420151932,17.812185903821444,50310997967.09632`;
`pfet,tt,0.3,27.0,10.0,0.14565187191474413,57.8640597462792,3365681803.31053`;
`pfet,tt,1.2,27.0,10.0,0.15633370223321472,394.29946200230614,240374428.32014117`;
`nfet,tt,1.2,27.0,10.0,0.1779772321718718,150.34338894034482,923694282.0334392`)
gives `A_v ≈ 1483` (`≈ 63.4 dB`), and at `FF / 125 °C`
(`nfet,ff,0.15,125.0,10.0,0.07637849840036044,14.890830794752453,48130572647.863014`;
`pfet,ff,0.3,125.0,10.0,0.08012418418989142,51.9412838369931,2379111683.245384`;
`pfet,ff,1.2,125.0,10.0,0.11079070052309993,393.3747331737141,173631100.59244695`;
`nfet,ff,1.2,125.0,10.0,0.196416094071378,153.89886135344202,691484917.1382074`)
gives `A_v ≈ 1280` (`≈ 62.1 dB`). **Finding**: under this simplified
loaded-parallel-resistance model, `FF / 125 °C` (≈ 62.1 dB) trends
slightly lower than the table's stated predicted binding corner
`SS / −40 °C` (≈ 65.1 dB) — the predicted-binding-corner column is left
unchanged here (it is a topology-level prediction, not a `[TBD]` row this
issue fills), but a future corner sweep should confirm which corner
actually binds once a schematic exists. The `Target: ≥ 60 dB` is set
conservatively below all three corner estimates to leave margin for
effects this simplified two-device-parallel model omits entirely
(non-unity mirror ratios, finite tail-current-source loading of the first
stage, layout mismatch).

**GBW, slew rate, and the phase-margin cross-check.** With
`gm1 = (gm/ID) × ID1 = 10 V⁻¹ × 5 µA = 50 µS`:
`GBW ≈ gm1 / (2π·Cc) = 50 µS / (2π × 0.5 pF) ≈ 15.9 MHz`. Slew rate for a
two-stage Miller topology is set by the tail current fully diverting into
`Cc` during a large-signal step: `SR = I_SS / Cc = 10 µA / 0.5 pF = 20 V/µs`.
As a self-consistency check against `DR-001`'s own appendix (which assumed
`p2 / GBW ≈ 2.5` to derive its `gm2/gm1 ≈ 10` ratio): with
`gm2 = 10 × gm1 = 500 µS`, the non-dominant pole
`p2 = gm2 / CL = 500 µS / 2 pF ≈ 2.5 × 10⁸ rad/s ≈ 39.8 MHz`, giving
`p2 / GBW ≈ 39.8 / 15.9 ≈ 2.50` — an exact match to `DR-001`'s own assumed
ratio, i.e. this pass's chosen `Cc`/current values are internally
consistent with the phase-margin budget `DR-001` already named, not an
independent coincidence. Feasibility against device speed: the input
pair's own `fT` at the GBW-binding corner
(`nfet,ss,0.15,-40.0,10.0,...,53499354550.85566` → `fT ≈ 53.5 GHz`) is
~3400x the ~16 MHz GBW target, leaving no plausibility concern at this
level of estimate.

**Quiescent power.** Total quiescent current
`I_Q = I_SS + ID2 = 10 µA + 50 µA = 60 µA`. At the table's stated binding
corner (`FF / 125 °C / 1.98 V`): `P_Q = 60 µA × 1.98 V ≈ 118.8 µW`; at
nominal `1.8 V`: `P_Q = 60 µA × 1.8 V ≈ 108 µW`. This
uses the same `I_SS`/`ID2` sizing choice as the GBW/slew-rate estimate
above (not separately re-derived), under the PVT-invariant-bias-current
simplification stated in "Shared sizing assumptions."

**Input-referred thermal noise, September sizing estimate.** With a long-channel
noise factor of 2/3 for both the NMOS input pair and the PMOS mirror, the
first-stage estimate is `en² = (16kT / 3gm1) × (1 + gm3/gm1)`. The original
equal-`gm` assumption (`gm1 = gm3 = 50 µS`) at 27 °C gives 29.7 nV/√Hz.
DR-003 ratified the rounded ≈ 30 nV/√Hz target and the 100 Hz–1 MHz band.

**Reconciliation with the November DUT.** DR-007 sized the pair at 17 V⁻¹
and the mirror at 14 V⁻¹, at a design current of 5 µA per branch. On the
grid-legal DR-013 follower at TT / 1.80 V / 27 °C, the operating point gives
`ID1 = 4.72 µA`, `gm1 = 83.42 µS` and `gm3 = 66.83 µS`. With these values
the same first-stage model gives **21.85 nV/√Hz**. It includes only pair and
mirror channel noise under the assumed noise factor. The full BSIM4 circuit
replay gives **33.25 nV/√Hz thermal** at the 5.623 MHz minimum, where the
source transfer functions also depend on frequency.
At 100 kHz the input pair supplies 27.98 nV/√Hz (effective noise factor 1.97)
and the mirror supplies 16.86 nV/√Hz (0.89). Substituting the BSIM4v5 default
`RNOIA=0.577` for the TT card's 0.94 on XM1/XM2 alone reduces their channel
thermal density to 16.02 nV/√Hz, close to the pair sizing estimate of 16.28.
The pair transconductances and the signal gain agree between runs. This
comparison applies to the November campaign model (open_pdks `f6eeac7d`,
ngspice 47).
[Controlled TT comparison](../sim/opamp-characterization/records/20261207-noise-tt27-rnoia-control.csv) ·
[DR-007 sizing](decision-records/DR-007-device-resize-gbw-slew-swing.md) ·
[DR-013 widths](decision-records/DR-013-grid-legal-mos-widths.md) ·
[Operating-point record, grid0](../sim/offset-capability/records/20261010-135058-sizing144-op-33e160.json) ·
[DR-018 source comparison](decision-records/DR-018-noise-graded-quantity.md)

**Output swing.** At the output stage's candidate devices
(`pfet,ss,1.2,-40.0,10.0,0.17374527049866112,391.3798627647017,279700538.2027164`,
`Vov,p2 ≈ 0.174 V`; `nfet,ss,1.2,-40.0,10.0,0.17338892591692476,147.9923717947348,1199214917.0636318`,
`Vov,n2 ≈ 0.173 V`) at the worst-case-low rail
(`VDD = 1.62 V`, per `target-spec.md` §1): `Vout,min ≈ Vov,n2 ≈ 0.173 V`
and `Vout,max ≈ VDD − Vov,p2 ≈ 1.62 − 0.174 ≈ 1.446 V`, giving a
peak-to-peak swing of `≈ 1.27 V` (`≈ 79%` of the `1.62 V` rail) — this is
a saturation-headroom estimate only (each device needs `Vds`/`Vsd` ≥ its
own `Vov` to stay in saturation), not a full large-signal swing/settling
simulation.

**Rows left `[TBD]`.** Offset, PSRR, and area each had a one-line
reason directly in their table cell (CMRR was also left `[TBD]` by
this pass; issue #66 later filled it from a measured bench, and issue #108
filled offset from the mismatch Monte Carlo campaign, not from this
section); none is a gm/ID-derivable
quantity with the committed sweep's data (bare single-device DC
operating points only — no mismatch coefficients, no supply-sweep axis,
no layout). Per this issue's explicit scope, no new device-characterization
sweep is performed to fill them.

## 3. What this table is not

- **Not ratified.** `spec/decision-records/DR-001-topology-and-cl.md` exists
  ([status `submitted for ratification`](decision-records/DR-001-topology-and-cl.md),
  via the PR that lands this 2026-09-15 sizing pass), but the record's own
  author (a Builder agent) cannot ratify it — this PR is the ratification
  *draft*, per the 2026-08-19 canary spec/DR ratification-via-PR standing
  policy ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357))
  and the two-key mechanism epic
  ([2AMLogic/2am#372](https://github.com/2AMLogic/2am/issues/372)): a
  non-author EE key and a non-author market key (or, per the standing
  policy, direct operator PR approval where the two-key rollout has not
  yet reached this repo) are what perform the ratification act, not this
  commit. The same applies to every `[P]` sizing estimate this pass adds
  to §2 — proposed on the evidence shown in §2a, not self-ratified.
- **Not a commitment that every `[TBD]` row will end up non-trivial.** Some
  rows (e.g. the corner grid) may turn out to be determined jointly with a
  topology decision rather than independently — `CL` above is now resolved
  via `DR-001`, and most §2 performance rows now carry a `[P]` sizing
  estimate (§2a); PSRR and area remain `[TBD]`, each with a
  stated reason at its row (CMRR carries a `[P]` target proposed by
  `DR-008`, issue #66; offset carries a `[P]` target proposed by
  `DR-009`, issue #108).
- **Not opening the 3.3 V I/O-device-flavor row.** It is named, not scoped
  in.
- **Not a schematic, layout, or simulation pass (2026-09-15).** The
  2026-09-15 sizing pass (issue #10) added no files under `design/`,
  `layout/`, or `measurements/`, and ran no new simulation — every `[P]`
  value it added to §2 was a sizing estimate computed from the
  already-committed gm/ID device sweep and `DR-001`'s structural ratios
  (§2a), not a measured or simulated result. The later 2026-09-16
  reconciliation pass (issue #20) is different in kind: it cites *already-
  committed* measured evidence (`sim/opamp-characterization`, issue #17 /
  PR #19) into six §2 rows, but is itself still a `spec/`-only edit — it
  adds no new `design/`, `layout/`, or `sim/` files of its own, runs no new
  simulation, and changes no device sizing (see next bullet).
- **Not a resizing pass, and not `DR-002`'s ratification (2026-09-16).**
  Issue #20 explicitly does not modify `design/opamp_core.sch`,
  `design/netlist/opamp_core.spice`, or `DR-002` — the four rows its
  reconciliation finds are not met by the current sizing (GBW's binding
  corner and value, slew rate, output-swing magnitude) are reported as
  gaps against the *unchanged* target, not closed. Closing them is a
  future device-resizing issue against this reconciled baseline. Issue #20
  also does not itself ratify the table or promote any row past `measured`
  (see "How to read this table"); ratification is `DR-003`'s separate pass
  (issue #26, §5).

## 4. Sources

- The [DR-013 independent-supply standard-step data](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b-tran-sr.csv) place the falling-slew minimum at FS / −40 °C / 1.62 V (9.13 V/µs). All three corrected FF comparisons remain above both this minimum and the paired-grid minimum.
- `CLAUDE.md` (this repo) — the twin-row set, the 1.8 V-primary/3.3 V-I/O
  scope rule, and the gm/ID-first ordering.
- [`gf180-opamp/spec/target-spec.md`](https://github.com/2AMLogic/gf180-opamp/blob/main/spec/target-spec.md) — this block's identical-topology, same-bootstrap-issue twin on GF180MCU; the direct structural model for this file (value-tag convention, row set, "not ratified" framing), verified 2026-09-06.
- [`sky130-bandgap` README](https://github.com/2AMLogic/sky130-bandgap#readme) (see its "Target specification" section, ratified per DR-005/issue #1, PSRR row amended by DR-006/issue #123) — ratified target-spec table shape (Target/Stretch columns), the `3σ, mismatch MC N≥300 + process corners` statistical-basis wording, and the Iq binding-corner convention this table borrows. Note this sibling's own ratified Supply row is 3.3 V, not 1.8 V — its device flavor does not transfer directly to this block's 1.8 V-primary scope (see `porting-plan.md` §2).
- [`sky130-ldo/spec/target-spec.md`](https://github.com/2AMLogic/sky130-ldo/blob/main/spec/target-spec.md) — DRAFT-status target-spec precedent on this same PDK (per-row `Src` citation discipline, explicit "nothing here is ratified" banner, ratification gated on a dedicated issue rather than folded into the bootstrap issue) and [DR-001](https://github.com/2AMLogic/sky130-ldo/blob/main/spec/decision-records/DR-001-pass-device-supply-framing.md) for the `pfet_g5v0d10v5`/`nfet_g5v0d10v5` I/O-flavor-at-3.3V precedent cited above.
- [`klayout-tools/docs/design-evidence-tiers.md`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md) — the T1 checklist this spec's eventual evidence trail (`sim/`, `layout/`) will need to satisfy, tracked in the gap-to-T1 tracker, [#3](https://github.com/2AMLogic/sky130-opamp/issues/3).
- `sim/gm-id-characterization/records/20260909-062847-35a9d46-{summary,full-sweep}.csv` (issue #6 / PR #7) — the device data every `[P]` value added in the 2026-09-15 sizing pass (issue #10, §2a) is cited from directly.
- `spec/decision-records/DR-001-topology-and-cl.md` (issue #8 / PR #9) — the topology decision and structural compensation ratios (`Cc ≈ (0.2–0.3) × CL`, `gm2/gm1 ≈ 10`) the 2026-09-15 sizing pass builds on.
- [2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357) and [2AMLogic/2am#372](https://github.com/2AMLogic/2am/issues/372) — the canary spec/DR ratification-via-PR standing policy and two-key mechanism this pass's DR-001 status promotion follows.
- `spec/decision-records/DR-002-device-sizing.md` (issue #13 / PR #15, status `proposed` — not ratified) — the schematic-level device sizing (`design/opamp_core.sch`) this issue (#16) reconciles the DC-gain, output-swing, and quiescent-power §2 rows against, and the source of the new input-common-mode-range row's numbers and finding.
- `spec/decision-records/DR-003-target-spec-ratification.md` (issue #26) — the 2026-09-21 ratification pass whose per-row dispositions this table's `Status` field and §5 below record; its primary measured input is `sim/opamp-characterization`'s committed record (issue #17 / PR #19).
- [`sim/opamp-characterization/records/20260916-032327-edc9f22.md`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md) / `.json` and [`sim/opamp-characterization/README.md`](../sim/opamp-characterization/README.md) (issue #17 / PR #19) — the PVT-cornered, circuit-level measured evidence (open-loop AC, slew-rate transient, DC-swing testbenches against `design/netlist/opamp_core.spice`) this issue (#20) reconciles into the six `[P]`-tagged §2 performance rows (open-loop DC gain, GBW, phase margin, slew rate, output swing, quiescent power), confirming two and contradicting four against `DR-002`'s hand estimates — and the evidence behind those six rows' `DR-003` dispositions (§5).
- [`sim/opamp-characterization/records/20261009-103006-566b9a5.md`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md) (data `-icmr.csv`, `-cmrr.csv`; issue #53) — the PVT-cornered ICMR and common-mode AC benches issue #66 reconciles into the input-common-mode-range and CMRR rows.
- [`spec/decision-records/DR-009-offset-target.md`](decision-records/DR-009-offset-target.md) (issue #108, status `proposed` — not ratified) — the proposed consumer-derived offset target, kept, with the measured N = 300 Monte Carlo gap from [`sim/offset-capability/records/campaign-20261009-offset-mc300.md`](../sim/offset-capability/records/campaign-20261009-offset-mc300.md) (issue #85).
- [`spec/decision-records/DR-008-cmrr-target.md`](decision-records/DR-008-cmrr-target.md) (issue #66, status `proposed` — not ratified) — the proposed numeric CMRR target and its measured basis.

## 5. Ratification status (2026-09-21 pass — issue #26 / DR-003)

As of [`DR-003`](decision-records/DR-003-target-spec-ratification.md), this
table's rows divide as follows — dispositions below are DR-003's, take
effect when the two-key PR carrying that record merges, and are recorded
per row in the record itself. **No row's numeric value changed in
ratification** — DR-003 disposes each row's *status* only:

- **RATIFIED — measured evidence attached (6 §2 rows)**: open-loop DC gain
  (target met at every grid point — worst 69.72 dB @ SS/125 °C, ≥ 9.7 dB
  margin, stretch bound met everywhere), GBW (**not met** by the current
  sizing — worst 8.45 MHz @ SS/125 °C vs. the unchanged ≈ 16 MHz target),
  phase margin (met everywhere — worst 64.09° @ SF/27 °C), slew rate
  (**not met on the falling edge** — worst 1.73 V/µs @ SS/−40 °C, under
  9% of the unchanged ≈ 20 V/µs target, which DR-003 makes explicitly
  both-edge), output swing (**not met** — worst 0.855 Vpp @ SS/−40 °C vs.
  the unchanged ≈ 1.39 Vpp target; that binding-corner prediction itself
  is confirmed), quiescent power (confirmed — 130.71 µW @ the confirmed
  FF/125 °C/1.98 V binding corner, +1.6% vs. the estimate). Evidence:
  [`sim/opamp-characterization/records/20260916-032327-edc9f22.md`](../sim/opamp-characterization/records/20260916-032327-edc9f22.md)
  — full 5-corner × 3-temperature grid, per-row verdicts in that
  experiment's README.
- **RATIFIED — measured evidence attached since ratification (1 §2 row,
  issue #66)**: input common-mode range (≈ 0.888–1.024 V window at the
  worst-case corner). DR-003 ratified it as target-only, because no
  ICMR-specific bench existed (the dc-swing bench measures closed-loop
  compliance, which its own README states is not an ICMR measurement).
  Issue #53's ICMR bench has since measured it: **met at all 15 grid
  points** — narrowest window 0.7168 – 1.1686 V @ SS / −40 °C, 40 dB
  local-CMRR criterion (record
  [`20261009-103006-566b9a5`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md)).
  The ratified target value is unchanged; only the evidence behind it is
  new.
- **RATIFIED as a target (DR-003); measurement convention PROPOSED (DR-018, 1 §2 row).**
  DR-003 set the ≈ 30 nV/√Hz thermal-floor target and 100 Hz–1 MHz band
  before a noise bench was available. The November schematic replay gives
  **32.6665–32.6860 nV/√Hz thermal at TT / 1.80 V / 27 °C**, about 9% above
  target. At each of the 17 in-band spots, all ten room-temperature and hot
  corners exceed 30 and all five cold corners are below it. The nine-spot
  total-density minimum lies above the band at all 15 paired corners.
  These results apply to open_pdks `f6eeac7d` and ngspice 47. Equivalence to
  item 9's `c6d73a35` and ngspice 42 remains unverified. Thermal-floor
  signoff stays open in T1 item 5. The ratified part is DR-003's target and
  band. DR-018's diagnostic-only treatment of the sampled minimum is
  (status *proposed*, not ratified) until the DR is accepted.
  [DR-018](decision-records/DR-018-noise-graded-quantity.md)
- **RATIFIED — operating conditions (all 5 §1 rows)**: 1.8 V ±10% supply;
  the 3.3 V I/O-flavor row stays named-not-opened; −40…+125 °C; the
  confirmed 5-corner `_01v8` MOS grid; CL = 2 pF (carried from DR-001).
  Grading caveats carried from the committed evidence: VDD is tied to
  process corner in the committed grid (not an independent supply sweep
  per corner), and the R+C (resistor/capacitor process) axis is
  "typical" only — both stated methodology choices in that record's
  README, not ratified claims of coverage.
- **OPEN — explicitly, not silently (4 §2 rows)**: input-referred offset,
  CMRR, PSRR (at DR-003 each needed a bench that did not exist yet —
  mismatch Monte Carlo, common-mode AC, supply AC respectively; the offset
  row's `[P]` *statistical basis* — 3σ, MC N≥300 + process corners —
  stays proposed; the MC pass now exists, see below, but T1 item 6's
  signoff status is unchanged), and area. The routed GDS supplies the footprint
  measurement that was missing at ratification. Section 2 records 9780.44 µm²
  including pin stubs. The area target remains OPEN (`[TBD]`) pending a
  ratified area definition and limit. See the [gap-to-T1 tracker](https://github.com/2AMLogic/sky130-opamp/issues/3).
  PSRR carried `[TBD]` until issue #282 (see below).
  **CMRR now has its bench** (issue #53; worst 55.11 dB @ SS / −40 °C,
  mid-rail common mode) and a numeric target **proposed** by
  [`DR-008`](decision-records/DR-008-cmrr-target.md) (≥ 50 dB, DC – 1 kHz,
  `[P]`, issue #66). It stays OPEN until DR-008's named ratification act:
  a separate, later operator-approved PR that flips DR-008's Status line to
  `ratified` and removes this OPEN note and the one on the CMRR row (see
  DR-008's Status line). Merging the issue #66 PR that introduced DR-008
  does **not** ratify it, unlike the DR-003/DR-005/DR-007 convention. This
  table does not self-ratify it.
  **Offset has historical DR-007 mismatch Monte Carlo data** (issue #85: N = 300 per
  corner, σ 8.38–8.69 mV at 27 °C / 1.8 V, open-loop; record
  [`campaign-20261009-offset-mc300.md`](../sim/offset-capability/records/campaign-20261009-offset-mc300.md))
  and a numeric target **proposed** by
  [`DR-009`](decision-records/DR-009-offset-target.md) (σ ≤ 0.275 mV, the
  consumer-derived `sky130-bandgap` allocation, `[P]`, issue #108). The
  measurement does **not** meet it (about 23–32× the allocation); the
  target is kept, not relaxed. It stays OPEN until DR-009's named
  ratification act: a separate, later operator-approved PR that flips
  DR-009's Status line to `ratified` and removes this OPEN note and the one
  on the offset row. Merging the issue #108 PR does **not** ratify it.
  **PSRR is measured and OPEN.** Issue #282 re-ran both supply-AC benches on
  the DR-013 netlist. Section 2 reports the measured window minima and leaves
  the target and stretch unset. [DR-019](decision-records/DR-019-psrr-target.md)
  proposes a DC floor for separate operator ratification. The measured gap
  is tracked in [#396](https://github.com/2AMLogic/sky130-opamp/issues/396).

The six measured row lines above are deliberately untouched by this pass:
their measured-value *citations* are issue #20's reconciliation, whose
PR (#21) is open and blocked as of this writing — its row-text edits and
this pass's ratification dispositions are complementary (citation axis
vs. binding-status axis), and their diffs are disjoint, so the two PRs
compose in either merge order. Consequently the `[P]` tag's "needs an
explicit ratification decision before it binds" clause is now
**discharged for the 13 ratified rows by DR-003 itself**, while the tag
itself keeps marking each value's *provenance* (a sizing-pass proposal),
not its binding status — which is what this section records. The rows
carry their measured citations at the cell since PR #21 (issue #20)
landed.

## Consumers (2am reuse rule 9 — this block's end of the edge)

[`2am/repos.yml`](https://github.com/2AMLogic/2am/blob/main/repos.yml) records
`consumes: [sky130-opamp]` on two fleet repos (read live 2026-09-22):
**sky130-ldo** (`consumes: [sky130-opamp, sky130-bandgap]`) and
**sky130-bandgap** (`consumes: [sky130-opamp]`). Cross-cutting reuse rule 9
([2AMLogic/2am#899](https://github.com/2AMLogic/2am/issues/899), widened
2026-09-21 to same-PDK sub-blocks) makes that dependency edge a recorded
fact on *both* ends — this section is this repo's end. It names each
consumer, the requirement rows it imposes on an amplifier in its position,
and whether this block's ratified §1/§2 rows meet them. **"Unknown" is a
legitimate row value** (the consumer states no explicit requirement for
that axis); unnamed is the only invalid value.

**Verdict stamp.** Every verdict below was evaluated at this repo's
`b7a941ac` (2026-12-07, the last commit on PR #304 that changed the §2 figures these verdicts read; later commits on the PR change §2 wording only) against the [DR-003](decision-records/DR-003-target-spec-ratification.md)-ratified rows,
with each consumer read at its own pinned commit. Verdicts **will drift**
when this repo's sizing or ratified rows move and when a consumer edits
its tree — the pinned commits in each row are what make that drift
detectable rather than silent. Re-evaluate on either head moving. The
consumers' pinned commits were **not** re-read in this pass; their
requirement columns stand as recorded at the pins shown. Both Input range verdicts use the DR-013 paired and
independent-supply ICMR grids cited in their cells.

Findings about a consumer's own block belong on the **consumer's** tracker,
not here: each consumer's adopt-or-record evaluation of this block is
already filed on its own side — [sky130-ldo#123](https://github.com/2AMLogic/sky130-ldo/issues/123)
and [sky130-bandgap#286](https://github.com/2AMLogic/sky130-bandgap/issues/286).
This section carries links out, not their findings. The machine-parseable
integrator view (top cell, ports, netlist/GDS, area, maturity rung) lives at
a fixed path: [`manifests/integrator.json`](../manifests/integrator.json) —
not in this prose.

### sky130-ldo — pinned @ `a0ff95b` (2026-09-22)

Spec of record: [`spec/target-spec.md`](https://github.com/2AMLogic/sky130-ldo/blob/a0ff95b/spec/target-spec.md)
(RATIFIED per its DR-006/#1). The error amplifier is embedded, not
standalone, so most rows below read Unknown — that is the LDO's spec shape,
not a research gap here.

| Requirement row | Consumer's requirement (source @ `a0ff95b`) | This block's verdict (vs §1/§2 @ `b7a941ac`) |
|---|---|---|
| Port list | **Unknown** — the error amplifier is embedded inside `design/ldo_3v3in_1v8out.sch`; no standalone amplifier port contract exists to compare against. | unknown — nothing to meet yet; this block publishes `vdd vss inn inp out ibias` ([netlist](../design/netlist/opamp_core.spice) @ `04489d4`). |
| Rails | Error-amp position spans the 3.3 V input rail (2.97–3.63 V) to ground; the whole amplifier/bias/protection chain runs on 5 V-gate `*_g5v0d10v5` devices (ratified framing A, its [DR-001](https://github.com/2AMLogic/sky130-ldo/blob/a0ff95b/spec/decision-records/DR-001-pass-device-supply-framing.md); schematic header comments @ `a0ff95b`). | **not met** — §1's ratified supply row is 1.8 V ±10% on `_01v8` core devices; the 3.3 V I/O flavor is named-not-opened (§1 row — opening it requires its own decision record). Standing decision recorded in [`DR-005`](decision-records/DR-005-io-flavor-not-served.md): this block does not serve a 3.3 V-rail amplifier position. |
| Input range | **Unknown** — the ratified table states no error-amp input common-mode row; the feedback-divider tap voltage is not fixed there. | unknown — DR-013 covers its own 0.888–1.024 V target at 40 dB local CMRR on both schematic grids. The narrowest window on the [paired grid](../sim/opamp-characterization/records/20261011-141126-04489d4-b4ac6f-icmr.csv) is 0.7168–1.1686 V at SS / −40 °C (15/15 cover the target). On the [independent-supply grid](../sim/opamp-characterization/records/20261011-200341-046fe81-f7ce78-icmr.csv) it is 0.6625–1.0853 V at SF / −40 °C / 1.62 V (45/45). |
| Speed (GBW/SR) | **Unknown** — no explicit amp GBW/SR row. Nearest imposing rows are loop-level: Stability (PM ≥ 45°, GM ≥ 10 dB over 0–50 mA and the ratified C_out/ESR window) and Load transient (recover to ±1% in ≤ 20 µs). | unknown — the LDO gives no standalone amplifier speed allocation. DR-013 **meets** its own ≈ 16 MHz GBW target into 2 pF. The schematic minimum is 17.92 MHz at SS / 125 °C / 1.62 V over [15 paired points](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893-ac.csv) and **17.58 MHz at FS / 125 °C / 1.62 V** over [45 independent-supply points](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b-ac.csv) (about 110% of target). |
| Offset | **Unknown** — no explicit amp-offset row. Nearest accuracy rows: Line regulation < 5 mV/V and Load regulation < 1% (18 mV), counted inside the ±2% output window. | unknown — the LDO gives no amplifier offset limit. The [DR-007 campaign](../sim/offset-capability/records/campaign-20261009-offset-mc300.md) measured raw σ = 8.38–8.69 mV at 27 °C / 1.8 V (N = 300 per process corner). The [DR-013 drift study](../sim/offset-capability/records/offset-drift-study-196.md) measured raw reference σ = 7.560 mV at TT under the same conditions (N = 100). An equivalent five-corner N = 300 raw-offset campaign on DR-013 is outstanding. The §2 target remains OPEN. |
| Noise | **Not imposed** — its Output-noise row reads "not specified — waived unless a consumer states a requirement". | n/a — nothing to meet; this block's noise row is ratified as target-only. |
| Area budget | **Unknown** — its ratified Area row (< 0.1 mm² total core, pass FET included) is a whole-LDO budget; no error-amp share is allocated. | unknown — the [routed GDS](../layout/opamp_core/README.md) occupies **9780.44 µm² (0.00978044 mm²)** including pin stubs, or 9.78% of the 0.1 mm² whole-LDO ceiling. This bounding-box convention is provisional. The bounding box is not a legal placement boundary, pad-ring footprint, keepout budget or area target (the convention `sg13g2-opamp` `0007-area-definition` attaches to its bbox): an integrator must still add spacing, guard rings, routing channels and keepout allowances, so the percentage is a lower bound on the share of budget consumed. Magic reports two DRC errors and netgen reports a pin mismatch. The LDO assigns no amplifier share and the §2 area target is OPEN. |
| Iq / power | **Explicitly open** — "No number set"; its DR-003 declined to set an Iq figure (the ≈ 24.9 µA @ 50 mA loop-gain-sized draw is a data point, not a target); its own [#121](https://github.com/2AMLogic/sky130-ldo/issues/121) tracks ratifying the row. | unknown — no consumer number to compare; for reference this block's ratified quiescent-power row is I_Q = 65 µA (≈ 117.0 µW @ 1.8 V nominal). |

**Not the same block (recorded once, by name).** sky130-ldo's error
amplifier is a single-stage current-mirror ("symmetric") OTA embedded in
`design/ldo_3v3in_1v8out.sch` — its second gain stage is the LDO's
common-source pass device, and a two-stage Miller standalone second-gain-stage
candidate was explicitly screened and rejected during that repo's own #22
(schematic header comments @ `a0ff95b`). This block **is** a two-stage
Miller-compensated standalone OTA. Not a drop-in; that fact is recorded
here so no reader re-derives it.

### sky130-bandgap — pinned @ `4ac0c24` (2026-09-22)

Spec of record: the ratified target-specification table in its
[README](https://github.com/2AMLogic/sky130-bandgap/blob/4ac0c24/README.md)
(DR-005/#1; PSRR row amended by DR-006/#123). Its amplifier is a named
sub-block with a fixed pin list, so more rows below are citable.

| Requirement row | Consumer's requirement (source @ `4ac0c24`) | This block's verdict (vs §1/§2 @ `b7a941ac`) |
|---|---|---|
| Port list | Fixed pin list `VB VA GDRV TAIL VDD VSS` — `design/error_amp.sch`, instantiated by `bandgap_core.sch` as `XAMP`; TAIL is an external current input (the amp has no internal bias network — its tail comes from the core's MPAMP), and AOUT drives the core's PMOS mirror gate GDRV. | **not met (different contract)** — this block publishes `vdd vss inn inp out ibias`: a self-contained cell whose `ibias` is the on-chip diode-connected reference node (DR-002 §(a)), vs the bandgap amp's external-tail-in / gate-drive-out contract. |
| Rails | Supply 3.3 V ±10% (stretch: 1.8 V-core Banba variant); the amp is all 5 V thick-oxide `*_g5v0d10v5` — "no 1.8 V core devices anywhere" per its [DR-001](https://github.com/2AMLogic/sky130-bandgap/blob/4ac0c24/spec/decision-records/DR-001-supply-flavor-scope.md) scope. | **not met** — same shape as the LDO row: this block's ratified rail is 1.8 V ±10% on `_01v8`; the 3.3 V flavor is named-not-opened. Standing decision recorded in [`DR-005`](decision-records/DR-005-io-flavor-not-served.md). |
| Input range | The amp senses the core's nodes at ≈ 0.73 V (one V_EB, which is what forces its PMOS input pair) — fixed by the core (`design/error_amp.sch` header @ `4ac0c24`). | **not met** — at 40 dB local CMRR the [paired grid](../sim/opamp-characterization/records/20261011-141126-04489d4-b4ac6f-icmr.csv) covers 0.73 V at 14/15 points. The low edge at FS / −40 °C / 1.8 V is 0.7388 V (0.8009 V at 50 dB). The [independent-supply grid](../sim/opamp-characterization/records/20261011-200341-046fe81-f7ce78-icmr.csv) covers 0.73 V at 42/45 points and misses it at all three supplies at FS / −40 °C. |
| Speed (GBW/SR) | **Unknown** — no amp GBW/SR row. Nearest imposing rows are loop-level: PSRR > 60 dB DC–1 kHz (frequency-qualified, its DR-006) and Startup < 1 ms. | unknown. |
| Offset | Amp input-referred allocation ≈ 0.275–0.369 mV σ (by temperature) — derived as "what is left after the fixed terms" of the output-accuracy row, via the measured Kuijk offset gain of 9.65 ([`design/error-amp-offset-budget.md` §3](https://github.com/2AMLogic/sky130-bandgap/blob/4ac0c24/design/error-amp-offset-budget.md)); its §10 re-derivation against the ratified ±2% row reads MET with 19–21% margin (N = 300 MC). | **not met** — the [DR-007 campaign](../sim/offset-capability/records/campaign-20261009-offset-mc300.md) measured open-loop raw σ = 8.38–8.69 mV at 27 °C / 1.8 V (N = 300 per corner), about 23–32× the allocation. In the [DR-013 drift study](../sim/offset-capability/records/offset-drift-study-196.md), raw σ = 7.560 mV at TT / 27 °C / 1.8 V (N = 100) also exceeds the allocation. The B1 paired cold-minus-reference drift σ was 1.006 mV at −40 °C / 1.62 V. B2–B4 are unmeasured, and DR-013 lacks a comparable five-corner N = 300 raw-offset campaign. [DR-009](decision-records/DR-009-offset-target.md) proposes σ ≤ 0.275 mV. The §2 target remains OPEN. |
| Noise | **Not imposed** — its ratified table carries no output-noise row. | n/a. |
| Area budget | Ratified Area < 0.08 mm² whole block, drawn MCC cap included (its DR-007); no amp share is allocated. | unknown — the [routed GDS](../layout/opamp_core/README.md) occupies **9780.44 µm² (0.00978044 mm²)** including pin stubs, or 12.23% of the 0.08 mm² whole-bandgap ceiling. This bounding-box convention is provisional. The bounding box is not a legal placement boundary, pad-ring footprint, keepout budget or area target (the convention `sg13g2-opamp` `0007-area-definition` attaches to its bbox): an integrator must still add spacing, guard rings, routing channels and keepout allowances, so the percentage is a lower bound on the share of budget consumed. Magic reports two DRC errors and netgen reports a pin mismatch. The bandgap assigns no amplifier share and the §2 area target is OPEN. |
| Iq / power | Ratified Iq < 50 µA, whole block (README table @ `4ac0c24`). | **not met** — this block's ratified quiescent-power row is I_Q = 65 µA (≈ 117.0 µW @ 1.8 V nominal; measured worst **131.92 µW @ FF / 125 °C / 1.98 V** on the current (DR-013) sizing, record [`20261011-140526-04489d4-7e5893`](../sim/opamp-characterization/records/20261011-140526-04489d4-7e5893.json), and **132.03 µW @ SF / 125 °C / 1.98 V** on the 45-point independent-supply grid, record [`20261011-194651-046fe81-86146b`](../sim/opamp-characterization/records/20261011-194651-046fe81-86146b.json)). The minimum current on the 45-point grid is 64.05 µA. The amplifier alone exceeds the whole-bandgap 50 µA ceiling throughout the characterized 1.62–1.98 V range. The bandgap's 3.3 V rail is outside §1. |

**Not the same block (recorded once, by name).** sky130-bandgap's error
amplifier is a single-stage current-mirror OTA (`design/error_amp.sch` /
`.sym` @ `4ac0c24`: PMOS input pair, external tail, fixed 6-pin contract) —
not a two-stage Miller standalone op-amp. Recorded here so no reader
re-derives it.
