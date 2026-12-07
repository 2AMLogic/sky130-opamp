# DR-008: Proposed CMRR target

- **Status**: **proposed**. Drafted by the Builder agent for issue #66. It
  is not ratified. **Merging the PR that introduces this record (the
  issue #66 spec-reconciliation PR) does NOT ratify DR-008 or the CMRR
  target.** This is a deliberate departure from the "Status-line wart"
  convention of [`DR-003`](DR-003-target-spec-ratification.md),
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
  [`DR-007`](DR-007-device-resize-gbw-slew-swing.md) (the sizing that was
  measured), issue #53 (the bench and record), issue #66 (this spec
  reconciliation)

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
on a DUT whose sha256 (`e954d17d…`) matches `design/netlist/opamp_core.spice`
at this record's head. Re-read from that CSV (worst of the 1 Hz and 1 kHz
values):

| CM point | Worst CMRR, 45-point grid | Points below 60 dB | Points below 50 dB |
|---|---|---|---|
| 0.5·VDD (mid-rail) | **51.37 dB @ FS / −40 °C / VDD = 1.62 V** | 6 / 45 | 0 / 45 |
| 0.956 V (target-window centre) | **62.17 dB @ SF / −40 °C / VDD = 1.62 V** | 0 / 45 | 0 / 45 |

The binding process moves from SS to FS. At FS / −40 °C / 1.62 V the
mid-rail point (V<sub>cm</sub> = 0.810 V) lies *above* both measured ICMR
low edges for that point (0.7408 V at the 40 dB criterion, 0.8027 V at 50 dB),
so it is inside the measured ICMR, but only 7 mV above the 50 dB edge. The
ratified target-window edge of 0.888 V is a different quantity and is not
the edge involved here. A plausible explanation is that the NMOS tail source
(`XM5`) loses V<sub>ds</sub> headroom at this point, raising its
g<sub>ds</sub> and hence the common-mode gain. That is a hypothesis: no
`XM5` operating-point data is cited here to confirm it. **The 45-point figures are the ones this record
grades against.** The 15-point figures above and in the bullets below are
the superseded diagonal-slice values, kept so the derivation stays
traceable. The 50 dB value itself still holds: 51.37 dB ≥ 50 dB, with
1.37 dB of margin.

- CMRR is flat over the proposed band. At every point the 1 Hz, 1 kHz and
  10 kHz values agree within 0.001 dB, and 100 kHz is within 0.03 dB. At
  1 MHz the CSV shows changes from 0.90 dB *higher* to 2.39 dB *lower* than
  1 Hz; the largest drop is at SS / 27 °C, window centre. The record's prose
  says "<= 0.4 dB lower at 1 MHz", which its own CSV does not support. That
  is why this record limits the target band to DC – 1 kHz and does not
  rely on the 1 MHz figure.
- The ICMR bench in the same record gives an independent check, because it
  uses a different loop (output held at mid-rail) and a local DC sensitivity.
  At the binding FS / −40 °C / 1.62 V point its mid-rail DC CMRR is
  51.44 dB against the AC bench's 51.37 dB, a 0.07 dB difference. (The
  0.17 dB figure sometimes quoted is the SS / −40 °C value on the earlier
  15-point slice, not the binding point.)
- The same record's 50 dB ICMR sensitivity columns show that local DC CMRR
  is at least 50 dB over the whole 0.888–1.024 V target window at all 15
  points. The highest 50 dB low edge is 0.8009 V and the lowest 50 dB high
  edge is 1.1311 V.
- The mid-rail point (VDD/2 = 0.81 V at VDD = 1.62 V) is below the 0.888 V
  low edge of the ratified ICMR *target window*, but that window is a
  sizing-estimate target, not the measured range. At the binding FS /
  −40 °C / 1.62 V point, mid-rail is inside the measured ICMR (above the
  0.7408 V and 0.8027 V edges). Mid-rail CMRR is weakest because it is the
  point nearest the 50 dB low edge, not because it is outside the range.

## Decision

Proposed `spec/target-spec.md` §2 CMRR row:

- **Target: CMRR ≥ 50 dB, DC – 1 kHz `[P]`.** It is graded as the worst
  case over the full 45-point process × temperature × supply grid at
  **both** recorded common-mode points (0.5·VDD and the 0.956 V window
  centre). The spot frequencies are 1 Hz and 1 kHz, and 1 kHz is the
  comparison frequency named in the bench README. Measured worst case:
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
listed below are not covered by the schematic grid. Their signed
contribution can reinforce or cancel the systematic common-mode gain, so
the direction of their effect on the 1.37 dB margin is left open: it is a
schematic margin only. A 50 dB floor is also consistent with the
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

## Spec lines affected

- `spec/target-spec.md` §2, **CMRR** row: Target, Stretch, Binding corner
  and Status cells. `[TBD]` / `not started` becomes `≥ 50 dB [P]` /
  `measured; target proposed (DR-008), not ratified`.
- `spec/target-spec.md` §5, OPEN bullet: notes the bench and this proposal.
  CMRR stays OPEN.
- No other row changes. In particular, no ratified target is relaxed.

## Consequences

- Once this record is ratified, the CMRR row binds. The current DR-007
  sizing meets it at every grid point. That claim rests on schematic-level
  simulation only (R+C typical, pre-layout).
- A future resize, or a topology change through a DR superseding DR-001,
  must re-run the issue #53 CMRR bench at both CM points and keep the
  worst case ≥ 50 dB.
- The target is derived from the measurement it is graded against, so
  meeting it is not independent evidence of good design. It records a
  floor that future changes must not cross. A reviewer should read it that
  way.

## Open items

- **Mismatch CMRR is not covered.** Real CMRR is usually limited by
  input-pair and mirror mismatch, which the corner grid does not model. A
  statistical CMRR figure would need the mismatch Monte Carlo pass
  (issue #52 / gap-to-T1 item 6). This record proposes no statistical
  basis for it.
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
