# DR-008: CMRR target

- **Status**: **ratified** — by the ratification act the original status text
  below names: a separate, operator-approved PR whose only purpose is
  ratification. That is the ratification PR of
  [#361](https://github.com/2AMLogic/sky130-opamp/issues/361),
  [#596](https://github.com/2AMLogic/sky130-opamp/pull/596).
  It flips this line to `ratified`; removes the "OPEN" note on the CMRR row
  and in §5 of `spec/target-spec.md`; drops the `cmrr` declared gap from
  `manifests/sky130-opamp.json`; and cites the two envelopes of record
  `manifests/envelopes/20261223-182940-d9e5d466-9f43a0-cmrr-{mid,window}.klt.json`
  (the evidence PR #557: 45 of 45 Cartesian tuples at or above 50 dB at each
  common-mode point, on the current DR-013 sizing) on item 5. **Nothing here
  is binding until that PR merges.** On merge, everything in "Decision"
  below binds exactly as proposed: the 50 dB floor, the 1 Hz and 1 kHz spots,
  the 45-point grid at both common-mode points and the grading rule are
  unchanged. Ratification covers the **nominal-device, pre-layout** floor
  that "Decision" states. Both item 5 envelopes pass on fleet open_pdks
  `f6eeac7d` with ngspice 47. Compliance on the shipped item 9 pins
  (open_pdks `c6d73a35`, ngspice 42) remains open under
  `item5_pinned_reproduction`. The mismatch-inclusive margin against 50 dB
  is unknown and remains an open T1 item 6 evidence gap.
- **Original status text (2026-10-09 until the ratification PR merged;
  retained as history)**: **proposed**. Drafted by the Builder agent for
  issue #66. It is not ratified. **Merging the PR that introduces this
  record (the issue #66 spec-reconciliation PR) does NOT ratify DR-008 or
  the CMRR target.** This is a deliberate departure from the "Status-line
  wart" convention of [`DR-003`](DR-003-target-spec-ratification.md),
  [`DR-005`](DR-005-io-flavor-not-served.md) and
  [`DR-007`](DR-007-device-resize-gbw-slew-swing.md), under which
  approving the PR that carries a record is its ratification
  ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357)). The
  issue #66 PR is a spec *reconciliation* plus a *proposal*, not a
  ratification PR. A merged copy of this record that reads `proposed`
  therefore means proposed. It is not a drafting artifact.
  **Ratification act:** a separate, later operator-approved PR whose only
  purpose is ratification. That PR flips this Status line to `ratified`,
  and in `spec/target-spec.md` it removes the "OPEN" note on the CMRR row
  and in §5. An operator may instead rule on it in place of such a PR, but
  that ruling must still land as the same Status-line flip. Until that
  act, `spec/target-spec.md`'s CMRR row stays **OPEN** under DR-003, and
  its value is a `[P]` proposal only.
- **Date**: 2026-10-09
- **Decided by**: Loom Builder agent, issue #66 (proposal only)
- **Related**: [`DR-003`](DR-003-target-spec-ratification.md) (left CMRR
  OPEN because no common-mode bench existed),
  [`DR-013`](DR-013-grid-legal-mos-widths.md) (the measured sizing of
  the 45-point grading record `20261011-200341-046fe81-f7ce78`; DR-007 sized
  the historical 15-point slice of the original issue #53 run), issue #53 (the bench and record), issue #66 (this spec
  reconciliation), issue #361 (the ratification PR and the graded envelope
  pair it cites, PR #557)

## Context

`spec/target-spec.md` §2 carried CMRR as `[TBD]`. The reason given was
that the gm/ID device sweep cannot characterize common-mode-to-differential
conversion and that no common-mode AC bench existed. DR-003 therefore left
the row OPEN. Issue #53 has since built that bench and run it over the full
5-corner × 3-temperature grid on the committed DR-007 netlist. The result is
[`sim/opamp-characterization/records/20261009-103006-566b9a5`](../../sim/opamp-characterization/records/20261009-103006-566b9a5.md),
with data in `-cmrr.csv`. The bench measures `CMRR(f) = Adm(f) − Acm(f)` from
two amplifier instances in one deck, at two DC common-mode points: 0.5·VDD,
and 0.956 V, the centre of the ratified 0.888–1.024 V ICMR target window. The
record does not grade CMRR because the row has no target. This record
proposes one.

Measured values, read from `20261009-103006-566b9a5-cmrr.csv` (30 points:
5 process corners × 3 temperatures, each at its paired VDD, at two CM points):

| CM point | Worst CMRR (1 Hz and 1 kHz) | Points below 60 dB | Points below 50 dB |
|---|---|---|---|
| 0.5·VDD (mid-rail) | **55.11 dB @ SS / −40 °C** (VDD = 1.62 V, Vcm = 0.81 V) | 2 / 15 (SS / −40 °C 55.11, SS / 27 °C 58.40) | 0 / 15 |
| 0.956 V (target-window centre) | **69.34 dB @ FS / 125 °C** | 0 / 15 | 0 / 15 |

That grid pairs each process corner with one VDD, so it is a diagonal slice
of the spec's independent 1.62–1.98 V supply range, not a cover of it. The
committed record
[`20261011-200341-046fe81-f7ce78`](../../sim/opamp-characterization/records/20261011-200341-046fe81-f7ce78.json)
(`-cmrr.csv`) runs the same two CM points over the full cartesian grid,
5 process × 3 temperature × {1.62, 1.8, 1.98} V = 45 points per CM point,
on the DR-013 sizing, a DUT whose sha256 (`e954d17d…`) matches `design/netlist/opamp_core.spice`
at this record's head. Re-read from that CSV (worst of the 1 Hz and 1 kHz
values):

| CM point | Worst CMRR, 45-point grid | Points below 60 dB | Points below 50 dB |
|---|---|---|---|
| 0.5·VDD (mid-rail) | **51.37 dB @ FS / −40 °C / VDD = 1.62 V** | 6 / 45 | 0 / 45 |
| 0.956 V (target-window centre) | **62.17 dB @ SF / −40 °C / VDD = 1.62 V** | 0 / 45 | 0 / 45 |

At −40 °C, 1.62 V and mid-rail, the 1 kHz differential/common-mode gains
are 66.94/11.83 dB at SS and 63.11/11.74 dB at FS. The differential gain
falls by 3.83 dB and the common-mode gain falls by only 0.09 dB, so FS
binds on the full grid. Within FS at −40 °C, the common-mode gain rises
from −8.64 dB at 1.98 V to 11.74 dB at 1.62 V. Reduced headroom in the
NMOS tail source (`XM5`) could explain that supply dependence. The cited
record has no `XM5` operating-point data to confirm the hypothesis.
**The 45-point figures are the ones this record grades against.** The
15-point table preserves the earlier diagonal-slice values. The worst
case on the full grid is 51.37 dB, leaving 1.37 dB of schematic margin
over the proposed 50 dB floor.

- The [AC bench](../../sim/opamp-characterization/testbench/opamp_cmrr.spice.tmpl)
  drives one input by 1 V AC and holds the other at AC ground for the
  differential measurement. This applies 1 V differential and 0.5 V
  common mode, so the measured gain is `Ad + Acm/2` in linear units.
  For a measured ratio `R = |Ad/Acm + 1/2|`, the balanced-drive ratio
  `|Ad/Acm|` lies between `R − 0.5` and `R + 0.5`. At the fleet minimum
  of 51.3674 dB this bounds the error below 0.012 dB, within the 1.37 dB
  nominal margin.
- Subtracting each point's 1 Hz value from its other columns over all 90
  rows of the 45-point CSV gives a maximum absolute change of 0.0001 dB
  at 1 kHz, 0.0019 dB at 10 kHz and 0.18 dB at 100 kHz (largest
  at FF / −40 °C / 1.62 V, window centre). At 1 MHz the change runs from
  −7.72 dB (FF / −40 °C / 1.62 V, window centre) to +1.24 dB (TT / −40 °C /
  1.62 V, window centre). The
  [earlier 15-point report](../../sim/opamp-characterization/records/20261009-103006-566b9a5.md)
  claimed at most a 0.4 dB drop at 1 MHz. Its
  [CSV](../../sim/opamp-characterization/records/20261009-103006-566b9a5-cmrr.csv)
  shows a maximum drop of 2.39 dB. A continuous-band minimum would require
  a frequency sweep at both common-mode biases.
- The ICMR bench in the same record gives an independent check, because it
  uses a different loop (output held at mid-rail) and a local DC sensitivity.
  At the binding FS / −40 °C / 1.62 V point its mid-rail DC CMRR is
  51.44 dB against the AC bench's 51.37 dB, a 0.07 dB difference. (The
  0.17 dB figure sometimes quoted is the SS / −40 °C value on the earlier
  15-point slice, not the binding point.)
- The same record's 50 dB ICMR sensitivity columns show that local DC CMRR
  is at least 50 dB over the whole 0.888–1.024 V target window at all 45
  points. The highest 50 dB low edge is 0.8027 V (FS / −40 °C / 1.62 V)
  and the lowest 50 dB high edge is 1.0497 V (SF / −40 °C / 1.62 V).
- The mid-rail point (VDD/2 = 0.81 V at VDD = 1.62 V) is below the 0.888 V
  low edge of the ratified ICMR *target window*, but that window is a
  sizing-estimate target, not the measured range. At the binding FS /
  −40 °C / 1.62 V point, mid-rail is inside the measured ICMR (above the
  0.7408 V and 0.8027 V edges). Mid-rail CMRR is weakest because it is the
  point nearest the 50 dB low edge, not because it is outside the range.

## Decision

Proposed `spec/target-spec.md` §2 CMRR row:

- **Nominal-device, pre-layout target: CMRR ≥ 50 dB at 1 Hz and 1 kHz `[P]`.** It is graded as the
  worst case over both frequencies and the full 45-point process ×
  temperature × supply grid at **both** recorded common-mode points
  (0.5·VDD and the 0.956 V window centre). The bench README names 1 kHz
  as its comparison frequency. Measured worst case:
  51.37 dB (mid-rail, FS / −40 °C / 1.62 V), which leaves 1.37 dB of
  margin. At the window centre the worst case is 62.17 dB
  (SF / −40 °C / 1.62 V). On the earlier 15-point diagonal slice the figures
  were 55.11 dB (SS / −40 °C, 5.1 dB margin) and 69.34 dB (FS / 125 °C).
- **Stretch: ≥ 60 dB `[P]`.** The current sizing does not meet it at 6 of
  the 45 mid-rail points (FS / −40 °C 51.37 dB, FS / 27 °C 54.73 dB,
  SS / −40 °C 55.11 dB, FS / 125 °C 56.81 dB, SS / 27 °C 58.40 dB,
  TT / −40 °C 59.71 dB, all at 1.62 V). It is met at the other 39 of 45
  mid-rail points and at every window-centre point.
- **Statistical basis: deterministic corner worst case.** This is
  nominal-device CMRR only. Mismatch-driven CMRR, which is usually the
  dominant term in silicon, is not covered. See Open items.

The 50 dB figure is set below the measured worst case rather than at it,
for two reasons. First, the two independent methods disagree by about
0.07 dB at the binding point. Second, the post-layout and mismatch effects
listed below are not covered by the schematic grid. Both penalties stay open
pending CMRR-specific mismatch Monte Carlo and extracted measurements. A
random, roughly zero-mean mismatch common-mode gain adds in power to the
systematic one in the mean square, but that does not determine a percentile of
|Adm/Acm| or the direction of a post-layout shift. (A signed mismatch term on
a single device can also cancel the systematic gain.) The penalty
depends on mismatch gain relative to systematic common-mode gain. The
51.37 dB AC minimum and its 1.37 dB margin describe the nominal schematic.
At the same tuple, the local DC bench places mid-rail 7.3 mV above the
50 dB low edge (0.8100 V − 0.8027 V). Finding the common-mode voltage
where AC CMRR reaches 50 dB would require an AC common-mode bias sweep.

At the binding FS / −40 °C mid-rail bias, the 1 kHz CMRR is 72.41 dB at
1.98 V, 66.65 dB at 1.80 V and 51.37 dB at 1.62 V. The average loss per
millivolt of supply reduction increases from 0.032 dB/mV to 0.085 dB/mV
over those two intervals. Applying the latter slope to the 1.37 dB margin
gives about 16 mV below 1.62 V by linear extrapolation. That voltage is
outside the specified and measured supply range.

**Mismatch-inclusive margin.** The nominal 1.37 dB over the schematic
50 dB floor is smaller than the measured DC mismatch penalties in both
twins. [GF180 DR-0006](https://github.com/2AMLogic/gf180-opamp/blob/5849b49d/spec/decision-records/0006-cmrr-psrr-bounds.md)
measured a 16.5–18.3 dB penalty using linear-domain 3σ with 300 samples
per process corner at 27 °C / 3.30 V. [SG13G2 DR-0004](https://github.com/2AMLogic/sg13g2-opamp/blob/aaa753cf/spec/decision-records/0004-cmrr-mismatch-inclusive-ratification.md)
measured a 1.77–25.48 dB penalty with 300 samples per PVT point and
re-ratified its floor to ≥ 26.68 dB. A penalty of even 1.77 dB would leave
−0.40 dB of margin. The SKY130 mismatch-inclusive margin is still unknown.

The nominal minimum binds at FS / −40 °C / 1.62 V, mid-rail, where the
1 kHz common-mode gain is +11.74 dB, near the top of the grid's
−34.48 to +11.83 dB range. An added mismatch term can have a larger
relative effect where the systematic common-mode gain is small, as at
FF / −40 °C / 1.62 V, window centre (−34.48 dB common-mode gain, 97.79 dB
nominal CMRR at 1 kHz).
The mismatch-inclusive minimum may bind at a different tuple. GF180
proposes a mismatch-inclusive bound and SG13G2 ratified one after measuring
its own device population. For SKY130, the operator accepted a schematic
floor based on the two available nominal sweeps. It gives future sizing
changes a measured regression limit. The matching specification remains
open under T1 item 6. [Operator ruling](https://github.com/2AMLogic/sky130-opamp/pull/596#issuecomment-8159338431)

**Supersession.** Before collecting SKY130 mismatch data, specify the
statistic and sample count. Use recorded seeds, a mismatch-disabled
control, and the same device draw for the differential and common-mode
measurements. Cover both biases and both spots across the 45 PVT tuples.
Report per-point common-mode gain, the mismatch-inclusive statistic, its
binding tuple and its signed margin against 50 dB. Cite the campaign and
its `klt yield` report on item 6. A separate operator-approved decision
can then establish a mismatch-inclusive floor and supersede DR-008. A
negative measured margin is recorded as a miss against 50 dB. [T1 item 6](../../manifests/design-evidence-tiers.md)

A 50 dB floor is also consistent with the
block's own ICMR definition. ICMR is defined by a 40 dB local-CMRR edge, and
the 50 dB sensitivity band already covers the target window at every point.

## Alternatives considered

- **Leave the row `[TBD]`.** Not chosen. The bench exists and has a full
  grid, so `[TBD]` would understate the evidence that the T1 item 5 grader
  reads.
- **Target at the measured worst case (51.37 dB, 45-point grid).** Not
  chosen. It leaves essentially no margin (0.00 dB by construction), and
  the two benches already differ by 0.07 dB at the binding point
  (51.44 dB local DC vs 51.37 dB AC). The 50 dB target leaves 1.37 dB on
  the 45-point grid.
- **≥ 60 dB as the target.** Not chosen as the target. It is a common
  textbook figure for a two-stage Miller OTA and is kept as the stretch.
  As a target it would be unmet at 6 of 45 mid-rail points under the
  current sizing (2 of 15 on the earlier diagonal slice). Choosing it
  would be a design-driving decision (it would need a first-stage
  tail-impedance change), not a reconciliation. It remains open to the
  ratifying operator if a consumer needs it.
- **Grade only at the window centre (≥ 65 dB).** Not chosen. It would hide
  the weaker mid-rail behaviour, and mid-rail is the bias point most users
  assume. Grading at both points is the conservative choice.

## Spec lines affected by the original proposal (2026-10-09)

- `spec/target-spec.md` §2, **CMRR** row: Target, Stretch, Binding corner
  and Status cells. `[TBD]` / `not started` becomes
  `≥ 50 dB at 1 Hz and 1 kHz [P]` / `measured; target proposed (DR-008), not ratified`.
- At that pass §5 recorded the new bench and kept CMRR OPEN pending
  ratification. The current disposition is in §5's DR-008 entry.
- No other row changes. In particular, no ratified target is relaxed.

## Consequences

- **Bandgap input-range miss carried forward.** In the cited 45-point
  ICMR sweep at the 40 dB criterion, the bandgap's 0.73 V sense point is
  outside the measured range at FS / −40 °C at all three supplies
  (3 of 45 points). The largest miss is 10.8 mV at 1.62 V, where the low
  edge is 0.7408 V. rjwalters accepted carrying this miss forward on
  2026-12-18 in [the operator ruling](https://github.com/2AMLogic/sky130-opamp/pull/499#issuecomment-7855101829)
  (round `decide-20261218T201909Z`, question `r3-f9`).
- On ratification the CMRR row binds. The fleet envelopes show that the
  DR-013 schematic (nominal devices, R+C typical, pre-layout) meets it at
  every required point. Establishing compliance on the shipped toolchain
  requires either a rerun of both biases and spots on the full grid using
  the item 9 pins, or a block-specific comparison covering both the PDK
  and the simulator. See [DR-021](DR-021-item5-evidence-toolchain-provenance.md).
- A future resize, or a topology change through a DR superseding DR-001,
  must re-run the issue #53 CMRR bench on the full 45-point grid at both
  CM points and keep the worst case ≥ 50 dB at the two spot frequencies.
- The target is derived from the measurement it is graded against, so
  meeting it is not independent evidence of good design. It records a
  floor that future changes must not cross. A reviewer should read it that
  way.

## Open items

- **Mismatch CMRR is not covered.** Real CMRR is usually limited by
  input-pair and mirror mismatch, which the corner grid does not model. A
  statistical CMRR figure requires a CMRR-specific mismatch Monte Carlo
  campaign and a documented statistical basis (T1 item 6). The completed
  seeded-mismatch and offset probe in
  [#52](https://github.com/2AMLogic/sky130-opamp/issues/52) establishes
  prerequisites. On 2026-12-28, [rjwalters accepted the 50 dB schematic-only
  floor](https://github.com/2AMLogic/sky130-opamp/pull/596#issuecomment-8159338431)
  measured on the fleet toolchain. The effect of device mismatch remains
  unknown. Compliance on the shipped item 9 pins stays open under item 5
  and mismatch evidence stays open under item 6.
- **Post-layout CMRR** is not measured. A layout does exist
  (`layout/opamp_core/`), but the committed device-only PEX comparison
  [`20261030-pex-opamp_core-device-only.pex.json`](../../sim/opamp-characterization/records/20261030-pex-opamp_core-device-only.pex.json)
  has no CMRR row. It covers 15 paired PVT corners in 150
  comparisons over ten quantities (`gain_dc_db`, `gbw_hz`,
  `phase_margin_deg`, `pq_w`, `sr_rise_v_per_us`, `sr_fall_v_per_us`,
  `vpp_v`, `icmr_low_v`, `icmr_high_v`, `icmr_width_v`). Three of those
  (`icmr_low_v`, `icmr_high_v`, `icmr_width_v`) are defined by the 40 dB
  local-DC-CMRR criterion, so the record carries post-layout
  common-mode-rejection evidence of that indirect kind; whether it counts
  as post-layout CMRR is a ratification-time judgement, and this record
  does not count it. Caveat: that record carries a non-null
  `model_mismatch` (reference `sky130_fd_pr__res_high_po_1p41`, extracted
  `sky130_fd_pr__res_high_po`, the Miller nulling resistor), which its own
  `detail` says can make `delta[]` rows compare unrelated devices, so the
  150 comparisons are not clean parasitic-only deltas.
- **No consumer imposes a CMRR row.** Neither sky130-ldo nor sky130-bandgap
  does (see the Consumers section of `spec/target-spec.md`), so the 50 dB
  figure is not consumer-driven.
- **Ratification** of this record, and therefore of the row, is the
  separate ratification act named in the Status line: an operator-approved
  PR that flips this Status line to `ratified` and removes the CMRR "OPEN"
  notes in `spec/target-spec.md`. Merging the issue #66 PR is not that act.
