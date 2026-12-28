# opamp_core PVT characterization

Op-amp-**level** (not bare-device) ngspice testbenches that measure
`design/netlist/opamp_core.spice`'s open-loop DC gain, GBW, phase margin,
slew rate, output swing, and quiescent power — the six `[P]`-tagged
performance rows in `spec/target-spec.md` §2 — across the confirmed 5-corner
sky130 1.8 V-core process grid (`tt, ff, ss, sf, fs`) at three temperatures
(`-40 °C, 27 °C, 125 °C`). This is this block's first **circuit-level**
`sim/` evidence; the sibling
[`../gm-id-characterization/`](../gm-id-characterization/README.md) is a
bare-device sweep and does not, and never claimed to, measure any of these
six rows.

Per `CLAUDE.md`'s "no claim without a testbench": every `[P]` row in
`target-spec.md` §2 has, until this issue, been a hand sizing estimate from
[`DR-002`](../../spec/decision-records/DR-002-device-sizing.md), which says
so itself in its own "Open items" — *"No operating point, gain, bandwidth,
phase margin, slew rate, swing, noise or power figure in this record has
been simulated."* This experiment is that simulation. **The result is mixed
by design, not by mistake**: two rows measure close to their DR-002 estimate
(quiescent power, phase margin), and four contradict some part of theirs —
either the predicted worst-case corner, the estimated magnitude, or (for
slew rate) an assumption (rise/fall symmetry) the hand estimate did not even
state as an assumption. Every contradiction is reported below; none is
hidden or softened.

## Headline result

| Row | Target | Worst measured (this sweep) | DR-002 `[P]` estimate | Verdict |
|---|---|---|---|---|
| Open-loop DC gain | ≥ 60 dB | **69.72 dB** @ SS/125°C | 72.8–75.1 dB (named corners) | Target met everywhere; **worst-case corner contradicted** (predicted SS/-40°C, actual SS/125°C) |
| GBW (into CL=2pF) | ≈ 16 MHz | **8.45 MHz** @ SS/125°C | 13.98–17.94 MHz (named corners) | **Contradicted** — SS/-40°C itself measures 9.56 MHz, 53% of its 17.94 MHz estimate |
| Phase margin | ≥ 60° | **64.09°** @ SF/27°C | not separately computed (only `p2/GBW` proxy) | Target met everywhere (margin ≥ 4°); predicted binding corner (FF/125°C) close but not the true worst |
| Slew rate | ≈ 20 V/µs | **1.73 V/µs (fall)** @ SS/-40°C | 20 V/µs (assumed symmetric) | **Contradicted** — fall SR at the worst corner is ~9% of the estimate; rise SR alone stays within ~15% |
| Output swing | ≈ 1.39 V (86%) @ SS/-40°C | **0.855 V (52.8%)** @ SS/-40°C | 0.072–1.464 V (≈86%) at SS/-40°C | Worst-case corner **confirmed**; magnitude **contradicted** (62% of estimate) |
| Quiescent power | ≈ 128.7 µW @ FF/125°C | **130.7 µW** @ FF/125°C | 128.7 µW @ FF/125°C | **Confirmed** (+1.6%), including the binding corner |

> **Superseded 2026-10-01 (issue #22 / DR-007).** The headline table and
> "Results by row" grids below describe the **DR-002 sizing** this
> experiment first measured; they are kept verbatim as the pre-resize
> baseline. The DR-007 device resize (input pair gm/ID 17, PMOS group
> L=0.3 µm, NMOS mirror group gm/ID 18, Rz 2.50 kΩ) was measured by
> re-running this bench unchanged: see record
> [`records/20261001-074923-c317ff9`](records/20261001-074923-c317ff9.md)
> for the paired grid. GBW clears its target at all 15 points. The lowest
> rise SR is 19.88 V/µs and fails the 20.0 V/µs floor. At SS / −40 °C, fall SR
> increases 6.4× and swing increases 11%. The instrumented DR-002 baseline
> transient at that corner traces slow falling slew to first-stage tail
> starvation.
> [DR-007, diagnosis](../../spec/decision-records/DR-007-device-resize-gbw-slew-swing.md).
>
> The fall-SR "Not done" bench below remains open and is now better-specified
> by that diagnosis.

Full per-row detail, every one of the 45 measured points, and the exact
DR-002 citations each verdict is checked against, are in "Results by row"
below.

### Erratum to the DR-007 resize record (issue #474)

The [resize record](records/20261001-074923-c317ff9.md) says fall SR
improves at every point. The three exceptions appear when its
[`20261001-074923-c317ff9-tran-sr.csv`](records/20261001-074923-c317ff9-tran-sr.csv)
is joined to the DR-002 baseline
[`20260916-032327-edc9f22-tran-sr.csv`](records/20260916-032327-edc9f22-tran-sr.csv)
on `(corner, temp_c, vdd_v)` (15 matched points, same step levels at every
point). The claim appears in the "every grid point improves" clause of
the Slew rate (fall) row in the "Headline worst/best corner per row" table,
and the no-regression bullet "Slew rate, fall: improves at all 15 points
(smallest gain +0.7 V/us at tt/-40 C, largest +9.3 at ss/-40 C)".
Recomputing `sr_fall_v_per_us` (DR-007) minus `sr_fall_v_per_us` (DR-002)
per point gives a signed change from **-0.5572 V/us** (ff / 125 C) to
**+9.3011 V/us** (ss / -40 C). Twelve values increase and three decrease,
all at ff (1.98 V): -0.4206, -0.5427 and -0.5572 V/us at -40, 27 and 125 C. The
smallest increase is +0.2438 V/us at sf / 125 C and tt / -40 C gains +2.4969
V/us, so the bullet's "smallest gain +0.7 V/us at tt/-40 C" is wrong as
well. Rise SR improves at all 15 points (+1.13 to +3.30 V/us), and output
swing Vpp improves at all 15. Worst-case fall SR improves from 1.73 to
11.03 V/us at ss / -40 C (8.65% to 55% of target). The same three ff rows
are lower on the current (DR-013) sizing
([`20261011-140526-04489d4-7e5893-tran-sr.csv`](records/20261011-140526-04489d4-7e5893-tran-sr.csv):
15.2650, 15.1773 and 14.9669 V/us). The paired grid uses 1.98 V only at FF.
On the [DR-013 independent-supply grid](records/20261011-194651-046fe81-86146b-tran-sr.csv),
falling slew increases with VDD at every process and temperature. This
grid measures one sizing. Identifying the cause of the resize deltas
requires both sizings at matched process, temperature and supply.

The resize record's rise verdict treated 19.88 V/µs at SS / −40 °C as
meeting the approximate sizing target. The current item 5 paired-grid
envelope grades rise as `fail` against its 20.0 V/µs floor (margin
−0.1227 V/µs). Rise passes at 14 of 15 paired points and 40 of 45
independent-supply points.
[Paired-grid grading envelope](../../manifests/envelopes/20261113-150556-60489db-8101bf-tran-sr.klt.json).

The same 15-point join of the [DR-002 AC CSV](records/20260916-032327-edc9f22-ac.csv)
and [DR-007 AC CSV](records/20261001-074923-c317ff9-ac.csv) corrects two
other bullets in the record’s no-regression comparison. GBW increases at
all 15 points, by **1.633× at FF / 125 °C to 2.512× at SS / −40 °C**.
DC gain falls at all 15 points, by **3.52 dB at SF / 27 °C to 9.98 dB at
FS / −40 °C**. The resized gain still exceeds 60 dB at every point.

## Cold-start invocation

Given the pinned PDK (below) is installed and `klt` is on PATH, regenerate the
full evidence set — every analysis is submitted as `klt sim` requests (issue
#278 removed the hand-rolled local `ngspice -b` executor; `klt sim` is the
only executor):

```bash
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend batch
```

Submits one `klt sim` request per analysis over the whole 5 × 3 grid (3 × 15
= 45 units; `ac` is two requests — `ac` and its `ac-iq` Iq companion) to the
resolved backend, and writes a new timestamped record under `records/`
(never overwriting a prior one — append-only, per `CLAUDE.md`). The
effective backend is resolved once per invocation as `--backend` > nonempty
`$KLT_SIM_BACKEND` > `batch` (issue #163's resolution order): `batch`
submits the requests to the shared Spot fleet; `--backend local` (or
`$KLT_SIM_BACKEND=local`) runs them on this host through `klt sim` — the
single-corner debug probe shape, e.g. `--backend local --corners tt --temps
27`. On the batch backend no simulator subprocess is ever started on this
host (not even `ngspice -v`; the record's `tools.ngspice` says `not
invoked`), and a batch response with no `environment.remote` provenance is
refused. A failed unit is reported in the record's `errors` and never
becomes a CSV row.

`--fleet` is a deprecated no-op, kept so saved invocations and existing
callers (`bin/pex_measure.py`, `variants/bias-margin/stage1.sh`) keep
working: the fleet path it opted into (issue #77) became the default and
only path in issue #278.

```bash
python3 sim/opamp-characterization/bin/pvt_sweep.py --check-env   # tool/PDK/backend report, no simulation
python3 sim/opamp-characterization/bin/pvt_sweep.py --corners ss --temps -40,125 --analyses ac
```

### `klt sim` execution of ac / tran_sr / dc_swing, selectable netlist (issues #77, #278)

```bash
# 45 units = 3 analyses x 5 corners x 3 temperatures (paired supplies), on the Spot batch fleet
python3 sim/opamp-characterization/bin/pvt_sweep.py --analyses ac,tran_sr,dc_swing --backend batch
# characterize a candidate without touching the canonical design (flat netlist, ports vdd vss inn inp out ibias)
python3 sim/opamp-characterization/bin/pvt_sweep.py --netlist path/to/candidate.spice
python3 sim/opamp-characterization/bin/pvt_sweep.py --supply-mode cartesian   # 45 points per analysis
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend local --corners tt --temps 27   # single-corner probe only
```

`ac`, `tran_sr` and `dc_swing` run as `klt sim` requests
(`testbench/opamp_{ac,tran_sr,dc_swing}.klt.spice.tmpl` are the circuit
**bodies**), one request per analysis over the whole grid, on the same path
as every other analysis — issue #77 introduced these fleet twins and issue
#278 made them the only executor (the full-deck templates and the
`ngspice -b` loop they fed were removed; committed records and their saved
decks under `netlist-snapshots/` stay replayable with a plain single
`ngspice -b`). Each analysis is one request
(`exclude` encodes the paired supply table; cartesian mode has none), except
`ac`, which is two: `ac` (gain / GBW / phase `.meas` cards) and an `ac-iq`
companion (`dc Vinp 0 1m 1m`, `.meas dc i_vdd_a find i(vdd) at=0`) for
Iq/Pq. A submit that fails (including `BATCH_MAX_CONCURRENT_INSTANCES`
after the retry budget) is reported as errors; there is no local fallback.

Definitions are unchanged (same CSV columns) from the local `ngspice -b`
executor these requests replaced in issue #278, re-expressed where the fleet
requires it:

| Analysis | `klt sim` request form | Unchanged quantity/definition |
|---|---|---|
| `ac` | DC-servo AC sweep `dec 20 1 1g`, `.meas ac` gain@1 Hz / GBW / phase@GBW; Iq from the `ac-iq` companion at the identical bias point; Pq = Iq*VDD | all five measured columns |
| `tran_sr` | 0.3*VDD -> 0.7*VDD step built by behavioural sources, so the levels follow each corner's own VDD (`alter vdd`); `.meas ... when v(out)=v(l20/l80)` crossings; SR = 0.6*span/(t80-t20) | same step, 20-80 % rule, edge/pulse timing, `tran 2n 2.2u` |
| `dc_swing` | `Vsw` 0..1 in 1/360 steps scaled by VDD (`v(inp)` = VDD*k/360, the historical local grid); the sweep is returned as the klt waveform artifact and the **same** `swing_row()` slope-window rule is applied | identical function, the single definition since issue #278 |

Solver settings are DR-006's: the bodies' only `.option` is `scale=1u`, no
`reltol`/`abstol`/`vntol` anywhere; the record's `matrix.execution.solver_settings`
states it and a test asserts it. Each record keeps the DUT snapshot
(`dut.source_path`/`snapshot_path`/`sha256`; with `--netlist` the input file's
bytes), the saved requests/bodies under `netlist-snapshots/<id>/`, the klt
responses and per-corner raw artifacts (log, deck, waveform) under
`records/<id>-logs/`, and the remote provenance (`klt_jobs[].remote`: job id,
instance, runner/client klt versions). A unit that is absent, errored, timed out,
missing a measurement, non-finite, or without a complete waveform is an error and
never a row. A candidate record is not "current" for the canonical design:
`dut_identity.check_current` will report the hash mismatch, by design.

#### Baseline fleet record (issue #77)

Record `20261010-103340-ba1dfa8-0241c1`: `pvt_sweep.py --fleet --backend batch
--analyses ac,tran_sr,dc_swing` (paired supplies, 5 corners x 3 temperatures x 3
analyses) on the Spot batch fleet: **45 of 45 units, 0 failed**, no local
simulator (`tools.ngspice: not invoked`), DUT = `design/netlist/opamp_core.spice`
(`sha256:6efc7494...`, snapshotted). Four batch jobs (`klt_jobs[]`):
`ac` `klt-sim-1b4543f131da` (15 units, 493 s), `ac-iq` `klt-sim-f9dedd139483`
(15 units, 493 s), `tran-sr` `klt-sim-f559608fc9e4` (130 s), `dc-swing`
`klt-sim-884d4fd53766` (161 s); all `c7i.4xlarge` spot, `ngspice-46`.
Raw artifacts (per-corner `corner.cir`, `ngspice.log`, and for `dc-swing` the
`waveform.raw[.json]` sweep) are under `records/<id>-logs/klt-*/`, except the
`waveform.raw.json` dumps dropped by #298 (one golden copy kept; rest in git history).

Supported versions: client `klt 0.7.0+g5e5b55992a7f`; the fleet runner image
reported **klt 0.5.0** (`runner_compatibility: mismatch`, accepted with the
default `--batch-runner-check warn`). The requests therefore use only `.meas`
cards and `options.waveforms` (no `measurements[].expr`, no `analysis_steps`,
which that runner rejects; hence the separate `ac-iq` request).

Comparison with the DR-007 baseline record `20261001-074923-c317ff9` (local
`ngspice-46` on `Darwin arm64`; same PDK commit `c6d73a3`, same 15 points per
analysis; compared per point, no tolerance invented):

| Quantity | max abs difference | max relative |
|---|---|---|
| `gain_dc_db`, `gbw_hz`, `phase_margin_deg` | 0 (identical to print precision) | 0 |
| `iq_a` | 5e-11 A | 7.5e-7 |
| `sr_rise_v_per_us` / `sr_fall_v_per_us` | 0.0009 / 0.0039 V/us | 4.6e-5 / 2.6e-4 |
| `vout_max_v` | 1.1e-5 V | 7e-6 |
| `vout_min_v` / `vpp_v` | 0.0149 V | 7.9e-2 / 1.2e-2 |

Simulator-version effect: none observable -- both are ngspice 46 on the same
PDK commit; the differences are host (x86_64 Linux fleet vs arm64 macOS) and
the measurement route (`.meas` vs the local `print`/`wrdata` parse), and the AC,
power and slew columns agree to <= 3e-4 relative. The only visible difference
is the output-swing **lower edge** at 3 of 15 points (sf -40 C, sf 27 C, fs -40 C;
shifts of 0.003 to 0.015 V, i.e. up to 3 sweep steps of 5 mV): that edge is where
the unity-slope window rule crosses its 0.8 threshold on a nearly flat
transition, so a last-digit difference in the transfer curve moves it by a
step or two. `vout_max_v` does not show this. This is reported, not absorbed
into a tolerance.

#### Tail-clamp candidate for the fall-slew gap (issue #78): negative

[`variants/`](variants/README.md) holds an experimental tail-clamp netlist (one
added device; canonical design untouched), gm/ID-sized at two clamp strengths,
and both measured on the fleet: records `20261010-162948-521c306-f0abf9`
(45/45, 0 failed) and `20261010-162249-c8da429-a1db50` (44 + 1 unit whose
SS/-40 C AC operating point is railed, a circuit result). Compared with the
DR-007 baseline `20261010-103340-ba1dfa8-0241c1`, fall SR is **worse at all 15
points** (worst 10.84 / 8.22 vs 11.03 V/us @ SS/-40 C). Swing and phase margin
are also worse at all 15 points (PM misses >= 60 deg; worst 56.37 deg @ SS/27 C).
Gain and GBW change slightly and Pq is unchanged. See the variants README for
the mechanism and costs.

#### Signal-dependent output sink (issue #79): partial

[`variants/signal-dependent-sink.spice`](variants/README.md) adds a
replica-subtraction boost sink (six devices, all on the 0.005 um grid;
canonical design untouched). Fleet records `20261010-234414-b96590d-ea93d0`
(FS/125 C gain screen) and `20261010-234542-1d6c918-7dfe83` (45/45, 0 failed).
Fall SR improves at all 15 points (worst 11.03 -> 12.03 V/us @ SS/-40 C; TT/27 C
14.64 -> 18.63), but remains below ~20 V/us at 12 of 15 points, and quiescent
power rises 17 % (worst 154.9 uW). Gain, GBW and PM still meet their bounds.
The minimum rise SR is 19.87 V/us.
The topology comparison against the #78 tail-clamp result is the proposed
[DR-012](../../spec/decision-records/DR-012-output-topology-comparison.md).

#### Sink bias-margin study (issue #197): partial, no candidate recommended

Lower-overhead I_C margins of the rebased sink (`ic090` reference, `ic075`, `ic060`) were screened on the
batch fleet; `ic060` stopped on useful-slew. `ic075` (TT/27 ICMR-aware fall edge `inconclusive`) is stopped
under a strict reading of the plan's condition 1, but was expanded to the 15-point paired grid anyway. That off-plan
deviation is disclosed in the study and in an appended PLAN.md note. Power savings
vs the original sink are only 1.1 to 1.9 uW (still ~18 uW over canonical, worst 153.2 uW), fall SR stays below
20 V/us, the TT/27 mismatch probe shows 6/100 samples with static boost > 1 uA, and the FF/125 mismatch
probe was refused by the fleet (unresolved). Plan: [`variants/bias-margin/PLAN.md`](variants/bias-margin/PLAN.md);
report: [`records/sink-bias-study-197.md`](records/sink-bias-study-197.md); regenerate tables with
`python3 sim/opamp-characterization/variants/sink_bias_report.py screen|full ic075|mc ic075|provenance`.
The report rejects records whose DUT hash or snapshot does not match the variant (static and mismatch
records included), records whose bench or model provenance differs from the canonical, and duplicate or
conflicting measurement keys. Agreeing cross-stage replicates are selected last-listed, and all source
record ids are kept.

### Spec-row grading in the `klt sim` requests (issue #246)

Every `klt sim` request this runner writes grades the ratified spec rows it can
express: the measurement that corresponds to a row carries that row's
**unchanged** bound as a klt `limits` pair plus a `spec_row` tag. Three
consequences, all of them the point of T1 item 5:

- the envelope itself records **per-corner pass/fail and the binding corner**
  (`measurements[].worst_case.corner_id`), so a unit's `status` is `fail` when
  the design misses the spec there — not only when the simulation breaks;
- `klt signoff --manifest` **derives** item 5's row coverage from the envelope
  rather than taking the manifest's word (`detail.row_sources: derived`);
- a bound can only change when the spec changes: every value is traced to
  `DR-003`'s per-row ratification in `bin/pvt_sweep.py`'s `ITEM5` block, and
  `tests/test_pvt_sweep.py` asserts each one equals the ratified number.

Which card grades which row, and the one case where the bound is restated:

| Row | Graded measurement | Bound |
|---|---|---|
| `open_loop_dc_gain` | `gain_dc_db` (`ac`) | `min` 60 dB |
| `gbw_cl2pf` | `gbw_hz` (`ac`) | `min` 16 MHz |
| `phase_margin` | `phase_margin_deg` (`ac`) | `min` 60° |
| `slew_rate` | `sr_rise_v_per_us`, `sr_fall_v_per_us` (`tran_sr`) | `min` 20 V/µs, **both** edges |
| `input_common_mode_range` | `lo_40db` / `hi_40db` (`icmr`) | `max` 0.888 V / `min` 1.024 V — the window must *contain* the target |
| `quiescent_power` | `iq_a` (`ac-iq`) | `max` 65.0 µA |
| `output_swing` | `swing_lo_v`, `swing_hi_v`, `swing_vpp_v` (`dc-swing`, `slope_band`) | `max` 0.072 V / `min` 1.464 V / `min` 1.392 V — the window must *contain* 0.072–1.464 V and span its difference |

`phase_margin_deg`, `iq_a`, `pq_w` and both slew rates are ngspice
`.meas … param='…'` cards: arithmetic over the `.meas` results declared above
them, which is how a derived figure of merit gets into the envelope without an
`expr`. Every request stays `.meas`-only except the `dc-swing` request's three
`slope_band` entries (see "Output swing is graded natively" below), which need
klt 0.10.0 or later on the runner as well as the client. Two details worth
knowing before editing them:

- **The slew numerator is read from the circuit, not written as a literal.**
  `SR = 0.6·span/Δt` with `span = 0.4·VDD`, so `0.6·span = 0.24·VDD` is exactly
  `v(l80) − v(l20)`, the two behavioural trigger levels the body already
  derives from `v(vdd)`. A `param=` expression cannot reference a vector and
  `limits` is one number per measurement across every corner of a request, so a
  VDD literal would only be correct for one supply group; reading the level
  difference keeps a single request valid across the whole supply axis.
- **Quiescent power is graded as a current.** The ratified row names ≈ 128.7 µW
  at 1.98 V and ≈ 117.0 µW at 1.80 V, which are the same 65.0 µA; grading Iq is
  the only single bound that reproduces both figures exactly when the supply
  moves with the process corner. `pq_w` is reported ungraded alongside it.
- **…and that 65.0 µA `max` is a zero-tolerance reading of an `≈` row, which
  the spec itself does not state.** `spec/target-spec.md`'s quiescent-power row
  calls the measured result "**confirmed on both PVT grids** at unchanged bias
  currents" at **+2.5%** vs. the `DR-002` estimate, and its status column reads
  "measured"; `DR-003` recorded the measured deltas as facts and said
  explicitly that "this record does **not** convert them into a ratification
  tolerance". Reading the row at exactly 65.0 µA is a conservative *choice this
  harness makes*, not a bound the spec writes down, and it is the one place
  where a `SPEC_*` constant here is not simply a ratified number copied across.
  Under it the row fails at **13 of the 15 points** — nominal TT / 27 °C
  included (65.745 µA, 118.34 µW against the ≈ 117.0 µW figure), only
  SS / −40 °C (64.243 µA) and SS / 27 °C (64.736 µA) passing — and
  **SS / 125 °C / 1.62 V fails at 65.148 µA while drawing 105.54 µW**, below
  *both* ratified power figures, because the row ratifies no figure at 1.62 V
  and a current bound supplies one. Treat a `fail` on this row as "fails under
  the stated reading", not as a design verdict, until the spec question is
  ruled on:
  [#277](https://github.com/2AMLogic/sky130-opamp/issues/277). Changing
  `SPEC_IQ_MAX_A` is that ruling's job, not a tuning knob.

**Output swing is graded natively** (issue #358). Its ratified rule is the
largest contiguous run around mid-supply over which `d(vout)/d(vin)` stays in
`[0.8, 1.2]`. Until klt 0.10.0 no `klt sim` measurement form expressed it
(filed generically as
[klayout-tools#5518](https://github.com/2AMLogic/klayout-tools/issues/5518),
closed 2026-11-17, first released in 0.10.0 after v0.9.2), so the row was a
declared gap. The `dc_swing` request now carries the reduction **natively** as
three `slope_band` entries (low end / high end / difference of the same
mid-supply run) tagged `spec_row: output_swing` and graded against the
ratified row's own numbers (`0.072` / `1.464` / `1.392 Vpp` — containment plus
span). To keep one request valid across every supply rail,
`opamp_dc_swing.klt.spice.tmpl` exposes `v(inp_mid) = v(inp) - 0.5*v(vdd)` and
the entries anchor `x = v(inp_mid)` at `0.0` V — each corner's own active
`VDD/2`, preserving `d(v(out))/d(v(inp_mid)) == d(v(out))/d(v(inp))` in V/V and
unchanged `v(out)` outputs. klt 0.8.0 and 0.9.2 refuse such a request at
validation, and the runner does the reduction, so both sides of a submit need
0.10.0 or later: the CI pin is 0.10.9 and the fleet's published `sim` runner
is 0.10.0. `swing_row()` still reduces the downloaded waveform into
`-dc-swing.csv`, unchanged, as the independent reading the native one is
checked against; the `swing_fixcm` and `tran_sr_icmr` diagnostics reduce
waveforms in Python as they always did.

**Graded result.** The cited envelope is campaign record
[`20261223-184343-56ebede1-329804`](records/20261223-184343-56ebede1-329804.json)
([`…-dc-swing.klt.json`](../../manifests/envelopes/20261223-184343-56ebede1-329804-dc-swing.klt.json)):
the same DUT snapshot as the eight envelopes above (`sha256:e954d17d…`), one
batch job `klt-sim-97e9e8848b7a` (`runner_compatibility: match`, runner klt
0.10.0 and client 0.10.9, `slope_band` in the runner's `supported` request
features, ngspice 47 on open_pdks `f6eeac7d`). The row **fails**: 3 of 15
corners pass and 12 fail, with no errored corner.

| Bound | Worst | Corner | Margin | Corners failing |
|---|---|---|---|---|
| `swing_lo_v` ≤ 0.072 V | 0.27628 V | FS / −40 °C / 1.80 V | −0.2043 V | 12 (all but TT, FF and SF at 125 °C) |
| `swing_hi_v` ≥ 1.464 V | 1.20295 V | SS / −40 °C / 1.62 V | −0.2611 V | 6 |
| `swing_vpp_v` ≥ 1.392 V | 0.94312 V | SS / −40 °C / 1.62 V | −0.4489 V | 6 |

The ratified row's own binding corner, SS / −40 °C / 1.62 V, is where the span
binds: 0.943 Vpp against 1.392 Vpp. The low-edge containment bound is the one
most corners miss — nominal TT / 27 °C tracks down only to 0.0999 V against
0.072 V — so `klt signoff`'s per-row table, which picks the binding
measurement by *relative* margin, quotes `swing_lo_v` at FS / −40 °C
(relative margin −2.84), while the record's `spec_row_grading` block, which
picks by absolute margin, quotes `swing_vpp_v` at SS / −40 °C. Both readings
are in the signoff record; neither bound was tuned. Closing the miss is design
work (#181, #359), not a limit change.

**Native against `swing_row()`.** The two rules read one sweep by different
conventions (klt: central-difference slopes at the sweep points, edges at the
outermost in-band points; `swing_row()`: forward-difference slopes of the
segments), so they cannot agree at the `param=` cards' print-precision
tolerance. The record's `spec_row_grading.swing_convention` block states each
corner's difference in sweep steps (VDD/360) against
`SWING_CONVENTION_TOL_STEPS = 2`: on all 15 corners the native run lies
inside `swing_row()`'s, by at most 1.199 steps on either edge (`at: ss/27C`)
and 1.996 steps in span (`span_at: fs/125C`), `agrees: true`. Both native
edges end in the band at every corner, never at a sweep end. The campaign's
`-dc-swing.csv` reproduces campaign record
`20261113-150556-60489db-8101bf` bit-for-bit at all 15 corners (same DUT,
same fleet toolchain, request identical apart from the measurements), which is
also where Phase A's offline cross-check of the same native values comes from.

Each record carries a `spec_row_grading` block: per row, the bound, the worst
value with **its** corner, the binding measurement, and a cross-check of every
`param=` card against the Python column the row builders compute from the same
response (`klt_vs_python_agrees`). Agreement is relative
(`KLT_VS_PYTHON_REL_TOL = 1e-3`) because both paths consume the same
6-significant-figure `.meas` output and the slew cards divide a difference of
two such times; a real disagreement is orders of magnitude larger. The native
swing is checked apart from those cards, in sweep steps
(`spec_row_grading.swing_convention`), because its rule differs from
`swing_row()`'s by construction.

`--export-envelopes DIR` writes each response envelope into `DIR`
(append-only, committed) instead of the git-ignored stage, for the campaign
whose envelopes a manifest cites. An exported envelope is never also handed to
the artifact store — committing bytes the store already holds is what
`sim/lib/check_artifact_manifests.py` refuses. The item-5 campaign of record is
`records/20261113-150556-60489db-8101bf.json`, with its eight cited
envelopes under `manifests/envelopes/`; output swing is cited from the
dc-swing envelope of `records/20261223-184343-56ebede1-329804.json`, the ninth.
See `manifests/README.md` item 5.

#### CMRR against DR-008's proposed floor (issue #361)

The `cmrr` request ends with two ngspice `param=` cards, `cmrr_1hz_db` and
`cmrr_1khz_db`, each `adm_<spot>_db - acm_<spot>_db` read from the same AC
solve of the two-instance deck. They carry `limits.min` 50 dB
(`SPEC_CMRR_MIN_DB`) and `spec_row: cmrr`; the component gains, the other five
spots and GBW stay ungraded. That floor is DR-008's **proposed** target, not a
ratified one: `cmrr` stays in `ITEM5_UNGRADED_ROWS` and `"ratified": false`
in the block manifest until DR-008's separate ratification act, and the
manifest does not cite these envelopes on item 5 (a citation naming a `gap`
row grades `invalid_evidence`). `spec_row_grading` cross-checks both cards
against the CSV's Python `Adm - Acm` per (process, temperature, supply,
common-mode bias).

**Envelope campaign**: record
[`20261223-182940-d9e5d466-9f43a0`](records/20261223-182940-d9e5d466-9f43a0.json)
— `--analyses cmrr --backend batch --supply-mode cartesian --export-envelopes
manifests/envelopes`, two batch requests of 45 units (TT/FF/SS/SF/FS ×
−40/27/125 °C × 1.62/1.80/1.98 V), one per DC common-mode point, **90 / 90
units passed**, on the canonical DR-013 DUT snapshot (`sha256:e954d17d…`, the
DUT of the item-5 campaign of record). The client was pinned to the fleet
image's runner (`KLT_CMD='uvx --from klayout-tools==0.10.0 klt'`):
`runner_compatibility: match`, klt 0.10.0 on both sides, fleet ngspice 47 and
open_pdks `f6eeac7d` on image `ami-001472b34c8e75632` — the November item-5
toolchain's engine and models under a newer runner, not the item 9 pin
(#488). Envelopes:
[`…-cmrr-mid.klt.json`](../../manifests/envelopes/20261223-182940-d9e5d466-9f43a0-cmrr-mid.klt.json)
(job `klt-sim-8ac55b8c0d87`) and
[`…-cmrr-window.klt.json`](../../manifests/envelopes/20261223-182940-d9e5d466-9f43a0-cmrr-window.klt.json)
(job `klt-sim-7875c16b43e0`).

| CM point | Minimum at 1 Hz | Minimum at 1 kHz | Units ≥ 50 dB | Units ≥ 60 dB (stretch) |
|---|---|---|---|---|
| 0.5·VDD | 51.3675 dB @ FS / −40 °C / 1.62 V | **51.3674 dB @ FS / −40 °C / 1.62 V** | 45 / 45 | 39 / 45 |
| 0.956 V | 62.1666 dB @ SF / −40 °C / 1.62 V | **62.1665 dB @ SF / −40 °C / 1.62 V** | 45 / 45 | 45 / 45 |

- **Every graded value is at or above the proposed floor**, at both spots and
  both biases: 180 values (45 tuples × 2 biases × 2 spots), smallest margin
  **+1.3674 dB** at mid-rail FS / −40 °C / 1.62 V, 1 kHz. Each tuple carries
  exactly one result per spot; the envelope's `param=` values equal the CSV's
  `Adm − Acm` to within 1e-4 dB (the 6-significant-figure print floor), and the
  record's own `klt_vs_python` check agrees at 90 points per spot (worst 1.9e-6
  relative).
- **The stretch (≥ 60 dB) is unmet at 6 of 45 mid-rail points, all at
  1.62 V**: TT / −40 °C 59.71 dB, SS / −40 °C 55.11 dB, SS / 27 °C 58.40 dB,
  FS / −40 °C 51.37 dB, FS / 27 °C 54.73 dB and FS / 125 °C 56.81 dB. Every
  window-centre point is at or above 60 dB (best 97.79 dB; mid-rail best
  77.47 dB).
- **CMRR is flat across the proposed band**: |1 Hz − 1 kHz| ≤ 0.0001 dB at all
  90 bias-tuples, so the 1 kHz minimum is the lower one by a print digit.
- **The values are those of the ungraded Cartesian record**: at both spots the
  90 bias-tuples equal `20261011-200341-046fe81-f7ce78` to every printed digit
  (that record ran the fleet's ngspice-46 under runner klt 0.5.0). The graded
  minima are therefore the 51.37 dB and 62.17 dB that record already reported,
  now carried by envelopes that grade them.
- **The row stays a declared gap.** This is nominal-device, schematic (R+C
  typical, pre-layout) CMRR against a proposed target: the corner grid does
  not model mismatch, and post-layout CMRR is unmeasured. Both are disclosures
  for DR-008's ratification, not results of this campaign.

Getting the campaign onto the fleet took four attempts. The first was
refused by the fleet's shared vCPU budget before any unit ran and is recorded
as such ([`20261223-173826-7b824fd8-70e07c`](records/20261223-173826-7b824fd8-70e07c.json);
both staged jobs cancelled). The next two are not committed: one lost a
request to the dispatch host's credential blip (2am#9953) and had the other
refused capacity, the other ran the window-centre request (job
`klt-sim-7092dd24ac2e`, identical values) and lost the mid-rail one to the
blip — a record with one failed request does not satisfy the committed-record
shape test, and the earlier one's revision stamp was taken after HEAD had
moved. Both failure modes are now retried by
`_timed_klt_submit`: a capacity refusal (`is_capacity_refusal`, the shared vCPU
budget as well as the concurrency cap) and a blip before any launch
(`is_prelaunch_credential_blip`, guarded by the absence of klt's
`batch-receipt.json`, so an accepted launch is never submitted twice).

### PSRR and noise benches (issue #54)

```bash
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py --check-env
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py          # all three benches, 15 corners each
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py --benches noise --backend batch   # the 15-corner noise record (2026-10-30; sampled-minimum diagnostic added 2026-11-19)
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py --benches noise --backend batch --export-envelopes manifests/envelopes   # export the diagnostic envelope
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py --benches psrr_vdd,psrr_vss --runner-version-check warn
python3 sim/opamp-characterization/bin/psrr_noise_sweep.py --backend local --corners tt --temps 27 --benches noise   # single-corner debug probe only
python3 sim/opamp-characterization/bin/validate_psrr_noise.py       # four single-corner cross-checks (local)
```

Unlike `pvt_sweep.py`, this runner never drives `ngspice` itself: it writes
one `klt sim` corner-matrix request per bench and lets `klt sim` choose the
backend (`$KLT_SIM_BACKEND=batch` on a fleet dispatch host, so the 15-corner
grids run on the Spot batch fleet; the job ids are in the record's
`environment.remote`). It does **not** fall back to a local grid when a batch
submit fails: it exits non-zero and writes nothing. `KLT_CMD` overrides the
`klt` launcher (e.g. `uvx --from klayout-tools==X.Y.Z klt`) without touching
the host install. See "PSRR and input-referred noise" below for the results
(the noise grid was blocked on the fleet runner until 2026-10-30; see
"Result: noise PVT grid").

### ICMR and CMRR benches (issue #53)

```bash
python3 sim/opamp-characterization/bin/pvt_sweep.py --check-env --analyses icmr,cmrr   # also reports klt + backend
python3 sim/opamp-characterization/bin/pvt_sweep.py --analyses icmr,cmrr --supply-mode paired --timeout-s 600  # historical 15-point slice, batch fleet
python3 sim/opamp-characterization/bin/pvt_sweep.py --analyses icmr,cmrr --backend local --corners tt --temps 27   # single-corner debug probe only
```

`icmr` and `cmrr` are **opt-in**: the default analysis set stays
`ac,tran_sr,dc_swing` (so a bare run is unchanged in output and runtime).
Their templates are `klt sim` circuit **bodies** (`testbench/opamp_icmr.spice.tmpl`,
`opamp_cmrr.spice.tmpl`); the runner writes `klt sim` requests (one per corner
for ICMR, because VDD is tied to the corner and `klt` sweeps arrays together by
index; one per CM bias point for CMRR), submits them on the effective
backend (`--backend` > nonempty `$KLT_SIM_BACKEND` > `batch`) and maps the
response into
`records/<id>-{icmr,cmrr}.csv`. It never loops `ngspice` for these points and
does not fall back to a local grid if a batch submit fails. Expected wall-clock
on the fleet: about 11 min for both analyses (record below: 639 s). These
analyses run on the same `klt sim` path as everything else. The three legacy
analyses were not retrofitted and
their records and CSV columns are
unchanged. The `.include` of the R+C typical files is satisfied by the
`.lib <sky130.lib.spice> <corner>` section klt appends, which stages correctly
on the batch backend (verified by the passing fleet record).

For [DR-008](../../spec/decision-records/DR-008-cmrr-target.md) ratification
evidence, run CMRR on the canonical DUT at every combination of TT/SS/FF/SF/FS,
−40/27/125 °C and 1.62/1.80/1.98 V. The evidence PR in
[#361](https://github.com/2AMLogic/sky130-opamp/issues/361) adds the two
limit-bearing measurements to the requests before exporting the envelopes.

```bash
python3 sim/opamp-characterization/bin/pvt_sweep.py --analyses cmrr --backend batch \
  --supply-mode cartesian --export-envelopes manifests/envelopes
```

Verify that each bias (VDD/2 and 0.956 V) has exactly one successful result for
each of the 45 PVT tuples. At every tuple, check both `cmrr_1hz_db` and
`cmrr_1khz_db` against the same-tuple `Adm − Acm` in the campaign CSV within
measurement print precision. Each of the 180 values must meet the proposed
50 dB floor and carry `limits.min: 50` and `spec_row: cmrr` in its envelope.
Report the minimum and its frequency, process, temperature and VDD for each
bias. A missing, failed or sub-50 dB result stops the ratification handoff.

### Fixed-input-common-mode swing diagnostic (issue #181)

```bash
# 45 units = (dc_swing + swing_fixcm) x 15 points, plus icmr (5 requests x 3) -- all on the Spot batch fleet
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend batch --analyses dc_swing,swing_fixcm,icmr --timeout-s 600
```

`swing_fixcm` is **opt-in** and klt-only, like
`icmr`); the default analysis set and the `dc_swing` bench, rule and CSV are
unchanged. Run it in the same campaign as `dc_swing` and `icmr`: the record's
`swing_fixcm_comparison` only joins rows of **this** campaign (same DUT
snapshot, same fleet, same grid) and lists any point it cannot match. Method,
validity and extraction rules: "Fixed-input-common-mode swing diagnostic" under
Methodology; result: "Output-swing attribution (issue #181)" below.

### ICMR-aware slew diagnostic (issue #185)

```bash
# single-point method probe (one point of each; local klt backend runs the requests on this host)
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend local --corners ss --temps -40 --analyses icmr,tran_sr,tran_sr_icmr
# canonical 15-point paired-supply campaign: icmr (5 requests) + tran_sr (1) + tran_sr_icmr (<= 15 single-unit requests), Spot batch fleet
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend batch --analyses icmr,tran_sr,tran_sr_icmr --timeout-s 600
# the same diagnostic on the 45-point independent-supply grid (issue #497): icmr (15 requests) + tran_sr (1) + tran_sr_icmr (<= 45)
python3 sim/opamp-characterization/bin/pvt_sweep.py --backend batch --supply-mode cartesian --analyses icmr,tran_sr,tran_sr_icmr --timeout-s 600
```

`tran_sr_icmr` is **opt-in**, klt-only, and needs `icmr` (and, for the standard
reference, `tran_sr`) in the **same campaign**, so the ICMR window, the standard
slew and the diagnostic share one DUT snapshot and one supply point. The
standard `tran_sr` bench, definition and CSV are unchanged. Rules: "ICMR-aware
slew diagnostic" under Methodology.

### Independent supply mode (issue #110)

The default **paired** mode is unchanged: one VDD per process (TT/SF/FS 1.80 V,
SS 1.62 V, FF 1.98 V; 15 points per analysis), so it never tests every process at
both supply extremes of the spec's 1.8 V +/-10 % range. The opt-in **cartesian**
mode treats the supply as an independent axis:

```bash
# 5 processes x 3 temperatures x 3 supplies = 45 tuples per analysis
# (135 units: 4 batch requests, or --backend local to run them on this host)
python3 sim/opamp-characterization/bin/pvt_sweep.py --supply-mode cartesian --analyses ac,tran_sr,dc_swing
python3 sim/opamp-characterization/bin/pvt_sweep.py --supply-mode cartesian --analyses icmr,cmrr,tran_step   # klt request(s)
# cheap probe: any subset of processes / temperatures / supplies
python3 sim/opamp-characterization/bin/pvt_sweep.py --supply-mode cartesian --supplies 1.98 --corners ss --temps 27 --analyses ac   # one unit: fine with --backend local, or one batch request
```

`--supplies` defaults to `1.62,1.8,1.98`. In cartesian mode the actual point
voltage drives every stimulus (Vcm = VDD/2, slew step 0.5 VDD +/- 0.2 VDD, swing
sweep step VDD/360, ICMR mid-supply literals); decks, logs and snapshots are named
`<analysis>-<corner>-<T>C-<VDD>V` (paired names are unchanged); klt `cmrr` /
`tran_step` requests carry the full supply axis with no `exclude`, `icmr` is one
request per (process, supply) (`icmr-<corner>-<VDD>V`), and responses are keyed by
(process, temperature, supply) so supplies at one process/temperature cannot
overwrite each other. A missing unit is reported in `errors`, never silently dropped.

The record's `matrix` gains `supply_mode`, `supplies_v`, `expected_tuples` (the
explicit (corner, temp_c, vdd_v) set) and `n_expected_tuples_per_analysis`. Author
the matching `supply: {"mode": "cartesian", "values": [...]}` matrix in
`manifests/spec-section2-figures.json` (already supported by
`design/bin/spec_figures_check.py`) before any spec figure cites a cartesian record.
A subset or failed run is coverage evidence only; it supports no "met across the
supply range" claim.

**Baseline campaign (issue #110)**: record
[`20261011-194651-046fe81-86146b`](records/20261011-194651-046fe81-86146b.json)
— `--supply-mode cartesian --fleet --analyses ac,tran_sr,dc_swing`, 135 units
over 4 batch jobs (ac-iq 45, ac 45, tran-sr 45, dc-swing 45), **0 failed**, no
local simulator (`tools.ngspice: not invoked`), on the Spot batch fleet
(m6i/m7i.4xlarge, ngspice-46). DUT = the canonical
`design/netlist/opamp_core.spice` snapshot (`sha256:e954d17d...`, the same DUT
as the DR-013 paired records), same PDK pin; 45 tuples per analysis, no
`exclude`. A first attempt at this campaign (2026-10-11 19:26 UTC) was
aborted mid-run by a session crash before its tran-sr submit and produced no
record; it was re-run in full rather than resumed.

Comparison with the paired DR-013 baseline
([`20261011-140526-04489d4-7e5893`](records/20261011-140526-04489d4-7e5893.json)):
the 15 paired-tuple points reproduced inside the cartesian campaign are
**identical to the last digit** with the paired fleet record (every column of
the ac / tran-sr / dc-swing CSVs), so every difference below comes from the 30
tuples the paired grid never measured. The new binding points cluster at
**FS at 1.62 V** (the paired grid ran FS only at its 1.8 V pairing) and, for
power, SF at 1.98 V:

| Quantity | paired worst (15 pts) | cartesian worst (45 pts) | binding-point change |
|---|---|---|---|
| Open-loop DC gain | 61.64 dB @ FS / 125 °C / 1.8 V | 61.25 dB @ FS / 125 °C / 1.62 V | same corner, 1.8 → 1.62 V |
| GBW | 17.92 MHz @ SS / 125 °C / 1.62 V | 17.58 MHz @ FS / 125 °C / 1.62 V | SS → FS |
| Phase margin | 63.94° @ SF / 27 °C / 1.8 V | 63.90° @ SF / 27 °C / 1.62 V | same corner, 1.8 → 1.62 V |
| Rise slew | 19.88 V/µs @ SS / −40 °C / 1.62 V | 19.79 V/µs @ FS / −40 °C / 1.62 V | SS → FS |
| Fall slew | 11.03 V/µs @ SS / −40 °C / 1.62 V | **9.13 V/µs @ FS / −40 °C / 1.62 V** | SS → FS, −17% |
| Output swing | 0.948 Vpp @ SS / −40 °C / 1.62 V | **0.897 Vpp @ SF / −40 °C / 1.62 V** | SS → SF, −5.4% |
| Quiescent power | 131.92 µW @ FF / 125 °C / 1.98 V | 132.03 µW @ SF / 125 °C / 1.98 V | FF → SF |

Gain ≥ 60 dB, GBW ≥ 16 MHz and phase margin ≥ 60° hold at **all 45 points**.
Worst-case rise slew reaches **98.93% of target** at FS / −40 °C / 1.62 V.
On the paired grid, 14 of 15 rise measurements meet the current 20.0 V/µs
floor, and the [grading envelope](../../manifests/envelopes/20261113-150556-60489db-8101bf-tran-sr.klt.json)
reports a rise failure at SS / −40 °C. On the cartesian grid, 40 of 45 meet
that floor and 44 of 45 reach 99% of target. [DR-016](../../spec/decision-records/DR-016-slew-rate-tolerance.md)
proposes a 19.4 V/µs floor, which rise would meet on both grids.
At the new supply extremes, fall slew drops from 55% to 46% of target
and swing from 58.5% to 55.4% of the 1.62 V rail. All 135 units
passed (no convergence or headroom failures — the record's `errors` list is
empty), so this grid is complete coverage; a complete grid with two unmet
rows still supports no "met across the supply range" claim for those rows,
and none is made. The spec's section 2 rows cite these worst cases as
independent-supply figures validated by `design/bin/spec_figures_check.py`
(matrices `s110-*` in `manifests/spec-section2-figures.json`).

**Cartesian ICMR and CMRR campaign (issue #110)**: record
[`20261011-200341-046fe81-f7ce78`](records/20261011-200341-046fe81-f7ce78.json)
— `--supply-mode cartesian --analyses icmr,cmrr,tran_step` (the klt-native
analyses), 180 units (icmr 45, cmrr 45 points × 2 CM bias points, tran-step
45), **0 failed**, same DUT snapshot and PDK pin. This record supplies the
section 2 ICMR and CMRR figures and the nominal-device grading basis in
DR-008. The paired DR-013 record
[`20261011-141126-04489d4-b4ac6f`](records/20261011-141126-04489d4-b4ac6f.json)
is the historical 15-point slice. The committed Cartesian CSV supplies the
measured baseline. Issue #361 tracks the limit-bearing envelopes for ratification.
The ICMR target window is covered at **45 / 45** points (narrowest 0.423 V @
SF / −40 °C / 1.62 V vs 0.452 V paired). The 40 dB low edge binds at FS /
−40 °C / 1.62 V and the high edge binds at SF / −40 °C / 1.62 V. The 0.73 V
bandgap-consumer sense point is **not
covered at FS / −40 °C at any of the three supplies** (low edges 0.7408 /
0.7388 / 0.7372 V at 1.62 / 1.8 / 1.98 V; the paired grid saw only its 1.8 V
point), and mid-rail CMRR drops to **51.37 dB @ FS / −40 °C / 1.62 V**
(paired worst 55.11 dB @ SS / −40 °C) — still above DR-008's *proposed*
50 dB at all 45 points, with less margin; the window-centre worst is
62.17 dB @ SF / −40 °C / 1.62 V (paired 69.34 dB). Worst 1 % settling
lengthens slightly, 40.5 → 41.4 ns @ FS / 125 °C / 1.62 V.

**PDK pin**: [`pdk.json`](pdk.json) — sky130A, open_pdks commit
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`, the **same pin** as
[`../gm-id-characterization/pdk.json`](../gm-id-characterization/pdk.json)
and confirmed installed and matching in this environment (2026-09-15).
`bin/pvt_sweep.py` resolves the 5-corner MOS grid from that sibling
experiment's own `pdk.json`/`corners/model-files.json` directly (reads them,
does not duplicate or re-derive them, per this issue's acceptance criteria)
and adds only the R+C ("typical") corner choice this experiment introduces
in its own `pdk.json` — see "R+C corner" below. The *code* that performs that
resolution is likewise shared rather than copied: it lives once in
[`../lib/spice_harness.py`](../lib/spice_harness.py), and `bin/pvt_sweep.py`
subclasses its `Pdk` only to add this experiment's R+C includes (issue #23).

```bash
volare enable --pdk sky130 c6d73a35f524070e85faff4a6a9eef49553ebc2b
```

## Layout of this directory

| Path | Contents |
|---|---|
| `pdk.json` | This experiment's own addition to the PDK pin: the R+C ("typical") corner include files, and why both are required together |
| `testbench/opamp_ac.klt.spice.tmpl` | Open-loop AC gain/phase/Iq testbench, `klt sim` circuit body (DC-servo bias) |
| `testbench/opamp_tran_sr.klt.spice.tmpl` | Unity-gain-buffer large-step slew-rate testbench, `klt sim` circuit body |
| `testbench/opamp_dc_swing.klt.spice.tmpl` | Unity-gain-buffer DC transfer (output swing) testbench, `klt sim` circuit body |
| `bin/pvt_sweep.py` | The sweep runner — the one cold-start command above (every analysis as `klt sim` requests) |
| `bin/_pvt_tran_step.py`, `_pvt_swing_fixcm.py`, `_pvt_tran_sr_icmr.py` | Private siblings of the runner (issue #432): the constants, `.meas` cards and reduction rules of the three opt-in waveform diagnostics (`tran_step`, `swing_fixcm`, `tran_sr_icmr`). The runner imports and re-exports their public names (`pvt.step_metrics`, `pvt.fixcm_extract`, ...), keeps the `klt sim` requests and the waveform loader; the siblings never import the runner back, so the import graph is acyclic |
| `manifests/envelopes/<record_id>-<tag>.klt.json` | Unmodified `klt sim` response envelopes of an `--export-envelopes` campaign: committed evidence, cited per spec row by `manifests/sky130-opamp.json` (issue #246) |
| `testbench/opamp_icmr.spice.tmpl`, `opamp_cmrr.spice.tmpl` | `klt sim` circuit-body benches: input common-mode range (output held at mid-rail) and CMRR (Adm and Acm in one deck) (issue #53) |
| `records/<id>-{icmr,cmrr}.csv` | Per-point ICMR edges / CMRR(f) for the issue #53 benches; `<id>-logs/` holds the klt requests, responses and per-corner decks |
| `testbench/opamp_tran_sr_icmr.spice.tmpl`, `records/<id>-tran-sr-icmr.csv` | `klt sim` circuit body and per-point result of the opt-in ICMR-aware slew diagnostic (issue #185); the record JSON's `tran_sr_icmr_summary` counts the verdicts |
| `testbench/opamp_swing_fixcm.spice.tmpl`, `records/<id>-swing-fixcm.csv` | `klt sim` circuit body and per-point result of the fixed-input-common-mode output-swing diagnostic (issue #181); the record JSON's `swing_fixcm_comparison` sets it against `dc_swing` and `icmr` |
| `testbench/psrr_vdd.cir`, `psrr_vss.cir`, `noise.cir` | Circuit-body benches (no `.control`/`.end`) for `klt sim`: PSRR+ , PSRR-, input-referred noise (issue #54) |
| `bin/psrr_noise_sweep.py` | Writes the three `klt sim` requests, runs them on the configured backend, writes the PSRR/noise records |
| `bin/validate_psrr_noise.py` | Four independent single-corner cross-checks of those benches (DC finite difference, band-limited noise, negative control) |
| `records/<id>-psrr-{vdd,vss}.csv`, `<id>-noise.csv` | One row per (corner, T): window figures plus the full curve at 4 points/decade; `.klt.json` is the unmodified `klt sim` response, `.request.json` the request that produced it |
| `../lib/spice_harness.py` | Shared (not per-experiment) PDK resolution, deck rendering, tool-version and git-SHA helpers `bin/pvt_sweep.py` imports |
| `netlist-snapshots/<record_id>/` | Every rendered deck for that record (45 files), for provenance. Records written since issue #104 also hold `opamp_core.spice`, the immutable DUT copy every deck includes (legacy snapshots only point at a live file; see the clarification record) |
| `../lib/dut_identity.py` | Stdlib checker for the recorded DUT snapshot and current-design binding (below) |
| `records/<record_id>-{ac,tran-sr,dc-swing}.csv` | Every measured quantity at every (corner, temperature) point — the primary evidence artifacts |
| `records/<record_id>-logs/` | The raw ngspice stdout/stderr for every one of the 45 runs, so a claimed measurement can be spot-checked against the actual simulator output (per this issue's own test plan) |
| `records/<record_id>.json` / `.md` | Machine-readable / human-readable record metadata and headline table |

## DUT identity (issue #104)

`bin/pvt_sweep.py` copies the DUT bytes once, into
`netlist-snapshots/<record_id>/opamp_core.spice`, before scheduling any
analysis, and runs every local and `klt sim` analysis against that copy
(editing `design/netlist/opamp_core.spice` mid-campaign changes nothing). The
record JSON carries `dut.{source_path,snapshot_path,sha256}`. Saved ngspice
decks include the repo-relative snapshot path (replay from the repo root); saved
klt bodies include `opamp_core.spice` by bare name, which `klt sim` resolves
against the request's directory and stages with the job (klt stages the
`.include` closure at submit; it does not capture it by saving the request), so
replay needs the request, body and snapshot copied side by side. The PDK is
governed separately by the pin policy.

Reproduce (no simulator needed):

    python3 sim/lib/dut_identity.py validate   # every record with a dut block: snapshot present, hash matches, decks include only the snapshot
    python3 sim/lib/dut_identity.py current    # the report cited for T1 item 8 must record the current netlist's hash
    python3 sim/lib/dut_identity.py current --require-verified   # additionally reject a legacy (identity-less) record

### PSRR/noise DUT identity (issue #151)

`bin/psrr_noise_sweep.py` captures the DUT once (`capture_dut`) into
`netlist-snapshots/<id>-psrr-noise/opamp_core.spice` *before* preparing any
request, renders each selected bench (`psrr-vdd.spice`, `psrr-vss.spice`,
`noise.spice`) with its include pointed at that sibling copy, and saves a
replayable `<tag>.request.json` beside each body. All benches therefore share
one hash even if `design/netlist/opamp_core.spice` is edited mid-campaign. The
metadata `records/<id>-psrr-noise.json` carries the common `dut` block and, per
bench, `rendered_body` / `request_snapshot`; `records/<id>-<tag>.request.json`
points at the rendered body. Bodies, requests and the DUT copy are written
before submission, so they exist whether or not the backend returns deck
artifacts. `bin/validate_psrr_noise.py` follows the same discipline in
`netlist-snapshots/<id>-psrr-noise-validation/` (its no-Cinp and fixed-Vcm
variants are derived from the snapshot body), with `dut` in the validation record
and one retained `<run>.request.json` per run.

`dut_identity.py validate` discovers both record kinds and rejects a missing or
corrupt snapshot, a missing rendered body or request, a request that does not
point into the snapshot, and any body that includes the live DUT. Records that
predate this change have no `dut` block and are reported UNVERIFIED, never
inferred.

`--dry-run` keeps its snapshot in a scratch directory outside the repo and prints
the path. For a noise run, the campaign checks each deck's `en_floor` against
the minimum of its nine reported spots. A missing, invalid or disagreeing floor
is a measurement error. The runner exits nonzero and discards the campaign by
default. With `--allow-errors` it also writes the evidence. The CSV and campaign
summary count each affected corner as an error, and the envelope preserves the
backend's status. The CSV reports the deck result in `en_floor_deck_nv_rthz`
alongside the independently computed `en_floor_nv_rthz`. The campaign summary
and console report how many verified floors are within (including equality)
or above 30 nV/√Hz and how many are unverified. The comparison has no effect
on campaign status or exit code.

Current versus historical: `validate` is historical -- a record stays valid
after the design changes. `current` fails with a "DUT mismatch (stale design)"
diagnostic when the cited record measured different bytes than the committed
netlist. Records written before this check have no recorded identity and are
reported UNVERIFIED rather than inferred (see
`records/20261009-200000-ca03ee8-dut-identity-clarification.md`); until the
cited report is rerun, `current` passes them with that warning, and
`--require-verified` is the strict mode. This is complementary to the
report-integrity re-hash in `.github/workflows/signoff.yml` and says nothing
about spec compliance.

### Commit anchor of a record id (issue #510)

Every record id is `<UTC timestamp>-<git revision>-<token>`, and the record
JSON repeats the revision as `git.sha`. That revision is the record's only
link back to the source tree that produced it, and it is a durable link only
if it was pushed: a stamp taken from a local HEAD that was never pushed, or
that was rewritten before it was, resolves to no commit once the branch is
gone. Nothing else in a record depends on it. The DUT snapshot is the
surviving anchor: `dut.sha256` plus the committed
`netlist-snapshots/<record_id>/opamp_core.spice` it hashes, re-verified by
`dut_identity.py validate` (16 of the records below, all OK as of `6666f4c7`,
2026-12-08; the four `sink-*` records carry the same `dut` block but are not
enumerated by `validate`, so their hashes were checked directly, 4 / 4). The
artifact manifests verify too (`sim/lib/check_artifact_manifests.py`). No
measurement is in doubt; what these records lack is commit-level provenance.

Records whose embedded revision resolves to no commit, neither in a full
clone nor on GitHub, as of `6666f4c7` (2026-12-08):

- revision `15762af`, 18 records:
  `20261011-222545-15762af-d91a55`, `20261011-223345-15762af-bee234`,
  `20261011-224035-15762af-1a8397`, `20261011-224157-15762af-43d291`,
  `20261011-224426-15762af-2dc678`, `20261011-224549-15762af-8e3ebb`,
  `20261011-225131-15762af-debb19`, `20261011-233316-15762af-e16336`,
  `20261011-234601-15762af-f94c3c`, `20261011-234754-15762af-323841`,
  `20261011-234918-15762af-a85078`, `20261011-235606-15762af-ad1494`,
  `20261012-000050-15762af-59a462`, `20261012-000320-15762af-9ec5de`,
  `20261012-000557-15762af-9cc668`, `20261012-001158-15762af-3b9642`,
  `20261012-001421-15762af-52ee39`, `20261012-001826-15762af-46d2b6`
- revision `7d10f60`, 2 records: `20261012-002038-7d10f60-12f3e2`,
  `20261012-013032-7d10f60-375ebb`

Two more were added after that date by issue #497's in-ICMR slew campaigns
(PR #504), and resolve to no commit either:

- revision `68b38da5`, 2 records: `20261207-213132-68b38da5-461b09`,
  `20261207-215917-68b38da5-1d00c3` (same surviving anchor, verified)

The
records are not rewritten (`sim/` is append-only). Regenerate the list from
any revision; it prints `<timestamp>-<revision>` for every record whose
revision does not resolve:

    git ls-tree -r --name-only HEAD sim/opamp-characterization/records/ \
      | sed -n 's#.*/records/\([0-9]\{8\}-[0-9]\{6\}-[0-9a-f]\{7,8\}\)-.*#\1#p' | sort -u \
      | while read -r id; do rev="${id##*-}"; git cat-file -e "$rev^{commit}" 2>/dev/null || echo "$id (rev $rev)"; done

Since issue #510 the stamp says so itself. `git_sha()` in
`../lib/spice_harness.py` (the label every runner puts in the id and in
`git.sha`) returns `<rev>-unpushed` when HEAD is not an ancestor of any
remote-tracking ref, plus `-dirty` when a tracked file differs from HEAD
(untracked files do not count: a campaign's own outputs are untracked when
its record is written). Either marker means the revision may resolve to no
commit later, so read such a record through its `dut` block. Commit and push
the branch before a campaign to get an unmarked id.

## Methodology

`design/netlist/opamp_core.spice` is xschem's **flat top-level** netlist for
this block — its `.subckt opamp_core ...`/`.ends` lines are commented out in
the committed file, because `opamp_core.sch` is this repo's top schematic,
not a hierarchical leaf cell (confirmed directly: `grep '^\*\*\.subckt'
design/netlist/opamp_core.spice` matches, i.e. those lines start with `*`,
SPICE's comment character). Every testbench in this experiment therefore
`.include`s that file directly and drives its own node names (`vdd`, `vss`,
`inn`, `inp`, `out`, `ibias`) straight from the testbench, with **no** `X`
subcircuit instantiation wrapper — confirmed necessary and sufficient by
directly running a minimal `.op` deck against the included netlist before
any testbench in this experiment was written.

**Bias**: `ibias` is driven by `Iref vdd ibias dc 5u`, a current source from
`vdd` into the `ibias` node — matching `design/opamp_core.sch`'s header
("5 µA sunk into the block") and [`DR-002`](../../spec/decision-records/DR-002-device-sizing.md)
(a)'s adopted reference-branch current. `MB1`'s diode connection then turns
that current into the gate bias for `M5`/`M7`.

**R+C corner**: sky130's resistor/capacitor process corner is an axis
orthogonal to the 5-corner MOS grid (like temperature is orthogonal to it in
[`../gm-id-characterization/corners/README.md`](../gm-id-characterization/corners/README.md)'s
"What is not a corner axis here"). Every MOS corner in this experiment's 5×3
grid is run at the same **typical** R+C corner
(`libs.tech/ngspice/r+c/res_typical__cap_typical{.spice,__lin.spice}`) — a
stated methodology choice, not a re-derivation of `Rz`/`Cc`'s own process
spread (`DR-002`'s own Consequences section already flags "`Rz` does not
track `gm2` over PVT" as an open question for a future compensation-specific
bench, out of scope here). **Both** R+C include files are required together:
the base file defines the `tol_m3`/`rm3`/`rcvia3`-class parameters
`sky130_fd_pr__res_high_po_1p41`'s model needs, the `__lin` file separately
defines `camimc`/`cpmimc`/`*_var_mult` parameters `sky130_fd_pr__cap_mim_m3_1`'s
model and the resistor's own process-variation terms need — confirmed by
directly running ngspice against `design/netlist/opamp_core.spice` with each
file included alone (both fail with `Undefined parameter` errors on `Rz`/`Cc`'s
own model expressions) and together (converges). See `pdk.json` for the
full note.

**Supply voltage per corner**: `tt/sf/fs` run at nominal `VDD = 1.80 V`;
`ss` at the worst-case-low `1.62 V`; `ff` at the worst-case-high `1.98 V` —
matching [`DR-002`](../../spec/decision-records/DR-002-device-sizing.md)
§(f)'s own pairing. `sf`/`fs` have no such named voltage pairing in either
`DR-002` or `target-spec.md`; nominal `VDD` is used for both, a **stated**
methodology choice, not a claim that mixed-speed corners cannot occur at a
rail extreme too (a future bench could cross the two axes fully — 5 corners
× 3 supply points × 3 temps = 45 points instead of 15 — if that turns out to
matter; not done here to keep this issue's scope to the 5×3 grid its
acceptance criteria name explicitly).

### Open-loop AC bench (`opamp_ac.klt.spice.tmpl`)

**Method, stated as the acceptance criteria require**: a DC operating-point
servo — a very large resistor (`Rfb = 1 TΩ`) from `out` to `inn`, with a
large capacitor (`Cfb = 1 F`) from `inn` to ground — sets the correct
closed-loop DC bias point (corner frequency `1/(2π·Rfb·Cfb) ≈ 1.6×10⁻¹³ Hz`,
many decades below this sweep's 1 Hz start) while presenting an effectively
open circuit at every frequency actually swept, so the AC response from 1 Hz
upward is the amplifier's **true open-loop response**, not a closed-loop
one. This is the standard "DC servo" open-loop AC testbench technique. (A
large-inductor variant of this same idea was tried first and rejected: at
`L = 1×10⁹ H` the measured DC gain came out near 0 dB, i.e. still
closed-loop at 1 Hz — the R+C servo's corner frequency is far easier to place
many decades below the sweep than the inductor's, so it was used instead.)

The AC excitation (`ac 1`) is applied only at `inp` (the non-inverting
input, per `design/opamp_core.sch`'s header), so `vdb(out)`/`vp(out)`
directly report open-loop gain/phase. **ngspice's `vp()` output is in
radians**, confirmed against a trivial R-C low-pass testbench whose
high-frequency phase asymptote lands at exactly `-π/2`; `bin/pvt_sweep.py`
converts to degrees before recording. Phase margin is computed as
`180° + phase_at_gbw_deg` (the phase at the unity-gain crossover is negative
for a stable two-pole system, so this is `180°` minus its magnitude).
Quiescent current/power (`Iq`, `Pq = Iq × VDD`) is read from the same
deck's initial `.op` solve, before the AC sweep — `-i(vdd)`, i.e. the total
current pulled from the supply.

### Slew-rate bench (`opamp_tran_sr.klt.spice.tmpl`)

A genuine unity-gain-buffer connection (`inn` wired to `out` through a
1 mΩ resistor, standing in for a literal wire ngspice's TRAN engine accepts
more readily than a true short in every configuration) — not the AC bench's
DC-servo artifice, since this is a real large-signal closed-loop transient.
`inp` steps between `0.5·VDD ∓ 0.2·VDD` (a step scaled to each corner's own
`VDD`, kept comfortably inside the wide linear input range this experiment's
own DC-swing bench independently confirms — see "Stimulus choices" below)
with a 1 ns edge. `.meas tran` times the 20%-80% (rise) and 80%-20% (fall)
transit of `v(out)` between the step's low and high levels — the textbook
slew-rate convention — and `bin/pvt_sweep.py` converts the measured times to
`V/µs`.

### Output-swing bench (`opamp_dc_swing.klt.spice.tmpl`)

The same real unity-gain-buffer connection, with `inp` DC-swept `0 → VDD`.
While the loop holds (`v(out)` tracks `v(inp)` at unity slope), the
amplifier is in its linear region; wherever the local slope
`d(v(out))/d(v(inp))` falls outside `[0.8, 1.2]`, some device has left
saturation. `bin/pvt_sweep.py` walks outward from the point nearest
mid-supply and reports the largest contiguous unity-slope run's `v(out)`
bounds as the output swing; since klt 0.10.0 the same request also reduces
that run natively (`measurements[].slope_band`), which is the reading the
signoff manifest cites (see "Output swing is graded natively"). **Stated
limitation, not hidden**: this is a
combined output-swing/closed-loop-compliance measurement (both the input
pair's own valid common-mode range and the output stage's own saturation
headroom can bound it — whichever binds first). It is **not** an independent
measurement of the *open-loop* input-common-mode range `DR-002` separately
estimates in `target-spec.md`'s Input-common-mode-range row — that row is
outside this issue's explicit scope (see the issue body's "Explicitly Out
of Scope": this issue covers the six listed performance rows only). The committed `tt/27°C` point in
`records/*-dc-swing.csv` (`0.178 V`–`1.491 V`, see "Output swing" below)
already shows the real unity-buffer linear region is markedly wider than
`DR-002`'s separately-estimated `≈ 136 mV` input-common-mode window at the
`ss/-40°C` corner — itself a discrepancy worth a future ICM-specific bench,
but out of scope for the six rows this issue measures.

**Stimulus choices**: the slew-rate step (`0.5·VDD ∓ 0.2·VDD`, e.g.
`0.54 V`–`1.26 V` at nominal `1.8 V`) is a large-signal transient stimulus
by design — its purpose is to force full differential-pair current steering,
which necessarily drives the input node outside any narrow small-signal
common-mode range for the duration of the transient. This is standard
practice for a slew-rate measurement (see, e.g., any two-stage-Miller-OTA
slew-rate testbench in the literature) and is not evidence about the
closed-loop small-signal common-mode range, which the dc-swing bench above
addresses on its own terms.

### ICMR bench (`opamp_icmr.spice.tmpl`, issue #53)

Question: over what input common-mode range does the *input stage* work?
The unity-gain follower of the dc-swing bench cannot answer it (output equals
input, so input and output limits are inseparable). This bench instead holds
the output at mid-rail with an inverting unity-gain loop (`Rin = Rf = 100 k`)
whose summing source is forced to `2*Vcm - VDD/2`, while both amplifier inputs
sit at the swept `Vcm` (DC sweep 0..VDD, 5 mV steps). Two copies of the
amplifier at `Vcm` and `Vcm + 10 mV` give the local common-mode sensitivity
`|d vid / d Vcm|` (= 1/local DC CMRR) at every `Vcm` in one sweep.

**Criterion (fixed before any result existed)**: ICMR = contiguous range of
`Vcm` containing `VDD/2` over which local DC CMRR >= **40 dB**; 30 dB and 50 dB
are recorded as a sensitivity band (`*_30db`, `*_50db` columns). The knee is
sharp (tail source / input pair leave saturation), so the edge moves by tens of
mV across that band. 40 dB was chosen as 1 percent input-referred shift per volt of
CM, small against the ~0.14 V target-window scale. `low_limiter`/`high_limiter`
record `input_stage` when the edge is a real crossing and `rail` when the
criterion held to 0 or VDD; the output is held at mid-rail so an output-stage
limit is excluded by construction.

**Caveat, stated**: this is a CMRR-degradation definition, not a
device-saturation one. The fleet runner (klt 0.5.0) has no
`measurements[].expr`, so `@m.x[vdsat]` was not probed and which device leaves
saturation is not recorded. The 40 dB edge is therefore a proxy for
saturation, not a proof of it.

### CMRR bench (`opamp_cmrr.spice.tmpl`, issue #53)

One deck, two instances of the op-amp with the `opamp_ac` DC servo
(`Rfb = 1e12`, `Cfb = 1 F`). Instance D drives AC on `inp` only
(`vdb(out) = Adm`); instance C returns `Cfb` to the AC-driven `inp` node so the
same AC reaches `inn` and `inp` together (`vdb(out) = Acm`). Both share the
corner solve, temperature and tool versions, so `CMRR(f) = Adm(f) - Acm(f)` is
a same-deck quantity. Run at two DC common-mode points: `0.5*VDD` and
`0.956 V` (centre of the 0.888..1.024 V target window). Reported at 1 Hz, 10 Hz,
100 Hz, 1 kHz, 10 kHz, 100 kHz and 1 MHz plus GBW; the spot frequency named for
comparison is 1 kHz.

### Fixed-input-common-mode swing diagnostic (`opamp_swing_fixcm.spice.tmpl`, issue #181)

Question: is the unity-buffer swing edge set by the **output stage**, or by the
**input common mode** moving with the output? The follower cannot say (its
input CM *is* its output). This bench sweeps the output and holds the input CM.

**Method.** One amplifier, `CL = 2 pF`, `Iref = 5 uA`, no DC load on `out`.
`v(cm) = 0.5*v(vdd)`; the inputs are driven **symmetrically** about it,
`inp = cm + vid/2`, `inn = cm - vid/2`, so `(inp + inn)/2 = Vcm` exactly at every
point. A behavioural DC servo sets
`vid = 0.25 V * tanh((v(set) - v(out)) / 0.25 V)` (gain 1, smooth clamp at
+-0.25 V); `v(set) = VDD * k/360`, `k = 0..360` (the `dc_swing` input grid). The
servo node is carried as `e = 100 * vid` so micro-volt `vid` steps sit far above
ngspice's default `vntol` (DR-006: the body's only `.option` is `scale=1u`). The
sweep is returned as the klt waveform; `fixcm_extract()` in `bin/pvt_sweep.py`
applies the rules below. `Vcm = VDD/2` lies inside the 40 dB ICMR window at all
15 points of record `20261009-103006-566b9a5` (closest: FS/-40 C, 0.90 V in
0.739..1.505 V; SS/-40 C, 0.81 V in 0.717..1.169 V); each campaign re-checks it
against its own `icmr` rows (`vcm_inside_icmr`).

**Extraction.** Local open-loop gain `A_i = d out / d vid` by central
difference. From the point whose `v(out)` is nearest `VDD/2`, walk outward over
valid points while `A >= floor`; each edge is interpolated in dB between the
last passing and the first failing point (stop `gain_floor`), or is the last
swept point if the gain holds to the end of the sweep (stop `sweep_end`, i.e. a
rail edge). Floors: **12.04 dB (A = 4) is primary**: a follower's slope
`A/(1+A)` is then 0.8, the `dc_swing` rule's own threshold, so the primary
edges are directly comparable with the unity-buffer edges. 40 dB and 60 dB (the
ratified gain target, not edited) form a sensitivity band (`*_40db`,
`*_60db`; `nan` when the mid-supply gain is below that floor). Also reported:
the required `vid` at mid-supply (the input offset) and at both primary edges.

**Validity (stated before the 15-point campaign; fixed after the SS/-40 C and
TT/27 C method probes below).** A point is valid when `|vid| <= 50 mV` (input
pair in its small-signal regime, far below the 0.25 V clamp, so a valid point is
never a clamped one) and `out` and `vid` both increase across it. A unit
**fails** (an error in the record, no row) when: the waveform is missing,
unreadable, non-finite or short; its supply is not the point's VDD; the set-point
sweep does not cover 0..VDD; the input CM deviates from `Vcm` by more than 1 uV
anywhere; `v(inp) - v(inn)` differs from `v(e)/100`; the mid-supply point is
invalid or has `A` below the primary floor ("invalid operating interval"); or a
primary walk reaches an invalid point while the gain is still above the floor
(non-convergence or a broken assumption is a reported failure, never a limit).
Batch responses without `environment.remote` are refused.

**Headroom indicators (labelled proxies).** The fleet runner (klt 0.5.0) takes
`.meas` cards only, so no `@m...[vdsat]`/`[id]` is probed; the waveform does
carry every node voltage and source current. Reported at mid-supply and at both
primary edges: `m6_vsg = VDD - v(d2)` (output PMOS gate drive; at fixed current
it rises when M6 leaves saturation), `m2_vds = v(d2) - v(tail)` (input-pair
headroom on the d2 side), `tail = v(tail)` (tail-source VDS), `m3_vsg =
VDD - v(d1)` (mirror diode, tracks the tail current), `iq = -i(vdd)` (with no DC
load on `out`, its change from mid is the output-branch M6 = M7 current change).
`v(out)` itself is M7's VDS and `VDD - v(out)` M6's VSD. These are **proxies**:
a saturation claim is never made from them alone. The same proxies are read from
the same-campaign `dc_swing` waveform at that bench's own edges
(`buffer_headroom`); the `dc_swing` CSV is untouched.

**Attribution rule** (`swing_fixcm_comparison`, per side, primary floor,
tolerance 0.02 V = 4 sweep steps at 1.8 V): buffer edge inside the fixed-CM edge
by more than the tolerance -> `input_cm` (the output stage still has gain there,
so the follower's moving input CM binds first); within the tolerance ->
`output_stage`; fixed-CM edge inside the buffer edge -> `inconsistent`. A side
is `conclusive` only when `Vcm` lies inside that point's ICMR window and the
result is not `inconsistent`. `buffer_edge_cm_outside_icmr` records whether the
follower's CM at its edge (= its output) lies outside the same point's 40 dB
ICMR window -- corroboration, not part of the rule (the ICMR is a 40 dB CMRR
criterion, the follower's a 20 % slope criterion).

**Not** a rail-clipped open-loop transfer: every reported edge is a local
small-signal gain crossing at a valid, servo-held operating point.

### ICMR-aware slew diagnostic (`opamp_tran_sr_icmr.spice.tmpl`, issue #185)

Question: how much of the falling-slew gap to the standard unity-buffer step is
**input-range loss** (the standard step's low level, `0.3*VDD`, lies below the
point's measured ICMR) rather than output-current limitation? The standard
stimulus is kept as the reference; this is an additional step, never a
replacement.

**Amplitude selection** (`select_icmr_step`, per point, from that point's `icmr`
row: the 40 dB window): the step is the standard stimulus (`0.3..0.7*VDD`)
intersected with `[ICMR_low + 0.05 V, ICMR_high - 0.05 V]` (guard band
`ICMR_SR_GUARD_V`). If the intersection is narrower than `0.20 V` the point is
reported `no_useful_step` (reason in the CSV, nothing simulated, nothing
clamped). A window that already contains the standard stimulus gives
`standard_inside_icmr` (the diagnostic repeats the standard step; no input-range
attribution is possible).

**Measurement.** Same unity buffer (Rshort 1 mOhm), CL = 2 pF, pulse timing
(200 ns delay, 1 ns edges, 1 us width) and `tran 2n 2.2u` as `tran_sr`; the
levels are literal per point so each point is its own single-unit request. The
waveform artifact is analysed in `icmr_sr_extract`: levels are taken from the
**settled endpoints** (20 %/80 % of the measured settled change; offset-immune).

**Validity rules** (each edge; failure -> `invalid`, no SR number is recorded
in `*_sr_avg`/`*_sr_claim`):
1. the settled output change must equal the commanded step within 10 %;
2. settled: the output moves < 1 % of the step over the last 10 % of the region
   (the rise region ends 10 ns before the falling edge);
3. both the 20 % and the 80 % crossing exist, in order;
4. segment shape: dv/dt (6 ns window) is sampled across the 20-80 % transit;
   the fraction of it spent at >= 90 % of the peak rate is >= 0.40 ->
   `slew_limited`; < 0.15 -> `linear` (a single-pole response spends ~0.08 there);
   otherwise `inconclusive`.
Only `slew_limited` edges fill `*_sr_claim_v_per_us`; a smaller amplitude alone
never counts as improved slew.

**Headroom/current records** (proxies, not proof of saturation; klt on the fleet
takes `.meas` cards only, so device currents are not probed): `*_i_load_peak_ua` =
`CL*dv/dt` at the peak rate (a lower bound on the output sink/source current; the
Cc current is excluded), `*_i_supply_excess_{peak,pre}_ua` = `-i(vdd) - Iref` at
the peak rate and before the edge (tracks the tail + mirror + output-branch
current), `*_tail_min_v` (M5 VDS), `*_pair_vds_min_v` (min of M1/M2 VDS),
`*_m3_vsg_peak_v` (mirror diode VSG, tracks the tail current), over the 20-80 %
transit. `*_input_headroom_loss` = 1 when the tail VDS < 0.10 V or the pair VDS
< 0.10 V (both thresholds are method constants, `ICMR_SR_TAIL_VDS_LOSS_V`,
`ICMR_SR_PAIR_VDS_LOSS_V`).

**Verdict per point** (falling edge; `icmr_sr_verdict`): `input_range_contributes`
when the ICMR-step fall is `slew_limited`, the standard stimulus lies outside the
ICMR window, and its SR is >= 1.10x the same point's standard fall SR;
`no_input_range_effect` for a ratio in [0.90, 1.10); otherwise `inconclusive`
(linear / inconclusive / invalid fall, or ratio < 0.90), `no_useful_step`,
`standard_inside_icmr` or `no_standard_reference`. It is a diagnostic metric: no
target closure, spec change or topology adoption follows from it.

## Results by row

Every row below cites the exact `DR-002`/`target-spec.md` number it checks
against, gives the full 15-point grid, and states plainly whether the
measurement confirms or contradicts the hand estimate — a contradiction is
reported the same way a confirmation is, per `CLAUDE.md` and this issue's
own instruction not to fudge or hide one.

### Open-loop DC gain

Target: `≥ 60 dB` [P]. `DR-002` §(f): 74.2 dB (tt/27°C), 75.1 dB (ss/-40°C),
72.8 dB (ff/125°C) — predicted binding corner in `target-spec.md`: **SS/-40°C**.

| Corner | -40°C | 27°C | 125°C |
|---|---|---|---|
| tt | 73.04 | 72.22 | 71.15 |
| ff | 74.23 | 73.39 | 72.29 |
| ss | 71.43 | 70.73 | **69.72** |
| sf | 71.97 | 71.29 | 70.43 |
| fs | 73.47 | 72.47 | 71.09 |

All 15 points are dB, `.meas ac gain_dc_db find vdb(out) at=1` (the 1 Hz
low-frequency asymptote of the open-loop AC response).

**Verdict**: the `≥ 60 dB` target is met at every corner with ≥ 9.7 dB of
margin. Gain falls monotonically with **increasing temperature at every
process corner** — a clean, consistent trend the hand estimate did not
predict a direction for. The worst measured point is **SS/125°C (69.72 dB)**,
not the predicted SS/-40°C (71.43 dB measured, 1.7 dB better) — **the
predicted binding corner's process family (SS) is confirmed, but its
temperature extreme is contradicted**: SS is worst at hot, not cold. Every
named `DR-002` point measures 1.1–3.7 dB below its hand estimate
(tt/27°C: 72.22 vs. 74.2 measured/estimated; ss/-40°C: 71.43 vs. 75.1;
ff/125°C: 72.29 vs. 72.8), consistent with `DR-002`'s own caveat that its
loaded-parallel-resistance model omits finite tail/mirror loading effects a
real circuit includes.

### GBW (into CL = 2 pF)

Target: `≈ 16 MHz` [P]. `DR-002` §(f): 15.92 MHz (tt/27°C), 17.94 MHz
(ss/-40°C), 13.98 MHz (ff/125°C) — predicted binding corner: **SS/-40°C/low VDD**.

| Corner | -40°C | 27°C | 125°C |
|---|---|---|---|
| tt | 14.78 | 12.69 | 10.85 |
| ff | 16.36 | 13.94 | 11.86 |
| ss | 9.56 | 9.17 | **8.45** |
| sf | 15.62 | 13.41 | 11.49 |
| fs | 13.18 | 11.43 | 9.80 |

All values MHz, `.meas ac gbw_hz when vdb(out)=0 cross=1` (first 0 dB
crossing).

**Verdict**: **contradicted**, and by the largest margin of any row here.
`DR-002` predicted SS/-40°C to have the *highest* GBW of its three named
points (17.94 MHz, faster than even tt/27°C's 15.92 MHz) because its
bare-device gm/ID model shows `gm1` increasing at that corner. The real
circuit shows the opposite: **SS is the slowest corner at every
temperature**, and GBW falls with increasing temperature at every corner
(same direction as the gain row) — so SS/-40°C measures **9.56 MHz, only
53% of its own 17.94 MHz hand estimate**, and the true worst point,
SS/125°C at 8.45 MHz, is 47% of that estimate. `tt/27°C` (12.69 MHz) is
closer to its own estimate (80%) but still measures below it. This is the
clearest case in this sweep of a hand estimate's *qualitative* trend (which
corner is fastest/slowest) being reversed by simulation, not just its
magnitude being off — worth flagging prominently for anyone using `DR-002`'s
GBW numbers for further hand analysis.

### Phase margin (at GBW, same CL)

Target: `≥ 60°` [P]. `DR-002` does not compute phase margin directly (only
the proxy ratio `p2/GBW ≈ 2.5`); predicted binding corner in `target-spec.md`:
**FF/125°C** (fastest devices, most peaking risk).

| Corner | -40°C | 27°C | 125°C |
|---|---|---|---|
| tt | 66.81 | 66.83 | 66.72 |
| ff | 66.15 | 66.20 | 65.98 |
| ss | 73.36 | 71.66 | 70.45 |
| sf | 64.10 | **64.09** | 64.18 |
| fs | 70.09 | 69.92 | 69.59 |

All values degrees, `180° + phase_at_gbw_deg` (see "Methodology" above for
the radians-to-degrees conversion and sign convention).

**Verdict**: the `≥ 60°` target is met at every corner, with the smallest
margin being 4.09° (SF/27°C, 64.09°). The predicted binding corner
(FF/125°C, 65.98° measured) is close to the true worst but not it — **SF**
(slow-NMOS/fast-PMOS), essentially flat across temperature (64.09–64.18°),
is the actual worst process corner, ~1.9° below FF/125°C. Directionally,
`p2/GBW ≈ 2.5` at `tt/27°C` per `DR-002`'s appendix would predict a
comfortable margin, consistent with what is measured (66.83° there) — the
proxy ratio's qualitative prediction (margin comfortably above 60°) holds,
even though the named worst corner does not.

### Slew rate

Target: `≈ 20 V/µs` [P], assumed symmetric (`SR = I_SS/Cc`). Predicted
binding corner: **SS/-40°C/low headroom**.

| Corner | Rise -40°C | Rise 27°C | Rise 125°C | Fall -40°C | Fall 27°C | Fall 125°C |
|---|---|---|---|---|---|---|
| tt | 19.05 | 18.94 | 18.59 | 12.02 | 13.59 | 14.02 |
| ff | 19.69 | 19.65 | 19.46 | 15.69 | 15.72 | 15.52 |
| ss | 17.26 | 17.22 | **16.88** | **1.73** | 4.86 | 9.03 |
| sf | 18.83 | 18.87 | 18.72 | 14.32 | 14.75 | 14.80 |
| fs | 18.90 | 18.70 | 18.17 | 6.53 | 10.98 | 12.58 |

All values V/µs, `0.6·(V_HIGH − V_LOW) / measured 20%-80% (or 80%-20%)
transit time`.

**Verdict**: **contradicted**, on an assumption `DR-002` never stated
explicitly (rise/fall symmetry) but that its single-number `SR = I_SS/Cc`
formula implies. **Rise SR** stays within ~15% of the 20 V/µs estimate at
every corner (worst: SS/125°C, 16.88 V/µs, 84% of estimate) — reasonably
consistent with the hand model, since the first stage's Miller-cap-charging
mechanism the formula describes does drive the rising edge. **Fall SR** is
a different story entirely: it varies **9×** across the grid (1.73–15.72
V/µs) and collapses at cold/slow corners — most severely at **SS/-40°C,
1.73 V/µs — under 9% of the DR-002 estimate (8.65% of the 20 V/µs target),
and ≈ 10% of the rise SR at the same point (17.26 V/µs;
1.7306/17.2561 = 10.0%)**. The mechanism is not fully diagnosed here (out of
scope for this issue — see "Not done" below), but the qualitative picture is
that `M7` (the fixed-current NMOS output-stage sink, gate tied to the
bias-mirror node, not signal-modulated) sets an independent ceiling on how
fast `out` can be pulled down, unlike the rising edge where `M6`'s
gate *is* the signal path and can source well above its quiescent current
when overdriven — and that ceiling is evidently far more corner-sensitive
than `DR-002`'s symmetric `I_SS/Cc` model assumed. **This is the single
most significant, and most actionable, finding in this sweep.**

### Output swing

Target: `≈ 1.39 V (≈86% of 1.62 V)` [P] at the stated corner (`DR-002` §(f):
`0.072–1.464 V` at SS/-40°C/1.62V). Predicted binding corner:
**SS/-40°C/low VDD**.

| Corner | -40°C (Vmin/Vmax/Vpp/%) | 27°C | 125°C |
|---|---|---|---|
| tt | 0.300/1.413/1.113/61.8% | 0.178/1.491/1.313/72.9% | 0.004/1.569/1.565/86.9% |
| ff | 0.270/1.629/1.360/68.7% | 0.146/1.709/1.563/78.9% | 0.002/1.770/1.768/89.3% |
| ss | **0.328/1.184/0.855/52.8%** | 0.194/1.266/1.073/66.2% | 0.018/1.353/1.335/82.4% |
| sf | 0.260/1.309/1.049/58.3% | 0.133/1.386/1.254/69.6% | 0.004/1.490/1.486/82.6% |
| fs | 0.340/1.509/1.169/64.9% | 0.217/1.578/1.361/75.6% | 0.081/1.619/1.539/85.5% |

Units V/V/V/% of that corner's own VDD; `Vmin`/`Vmax` are the unity-buffer
DC transfer curve's linear-region bounds (see "Methodology" above).

**Verdict**: the worst-case **corner is confirmed** — SS/-40°C is indeed the
narrowest swing in the grid, and swing widens monotonically with increasing
temperature at every process corner (same direction as the gain/GBW rows,
consistently — cold is the harder corner throughout this experiment, not
just at this row). The **magnitude is contradicted**: measured `0.855 V`
(52.8% of `1.62 V`) is **62% of `DR-002`'s `1.39 V` (86%) estimate at that
exact corner** — the real circuit's usable output range at the worst
corner is meaningfully narrower than the hand headroom calculation
predicted, consistent with the same "narrower real linear range than
Vov-only headroom suggests" effect noted in "Methodology" above for the
input side.

### Quiescent power

Target: `≈ 128.7 µW` at FF/125°C/1.98V [P] (`≈ 117.0 µW` at nominal
1.8 V). `I_Q = 65 µA` per `DR-002` (a): `I_SS = 10 µA + ID2 = 50 µA` (two
signal branches) `+ 5 µA` (reference branch).

| Corner | Iq (µA) / Pq (µW), -40°C | 27°C | 125°C |
|---|---|---|---|
| tt | 64.29 / 115.72 | 64.60 / 116.27 | 64.87 / 116.76 |
| ff | 65.77 / 130.22 | 65.88 / 130.45 | **66.01 / 130.71** |
| ss | 59.67 / 96.67 | 60.75 / 98.42 | 61.71 / 99.96 |
| sf | 65.04 / 117.07 | 65.26 / 117.46 | 65.47 / 117.85 |
| fs | 62.99 / 113.37 | 63.46 / 114.23 | 63.87 / 114.96 |

**Verdict**: **confirmed**, the cleanest result in this sweep. The worst
measured point, **FF/125°C at 130.71 µW**, matches both the predicted
binding corner *and* the magnitude (`DR-002`: 128.7 µW, measured: 130.71 µW,
**+1.6%**) — well within the precision a first-order hand estimate should be
expected to hit. The nominal point (`tt/27°C`, 116.27 µW) is likewise within
0.6% of `DR-002`'s 117.0 µW nominal estimate. `Iq` ranges 59.67–66.01 µA
across the full grid, bracketing `DR-002`'s 65 µA figure closely at every
corner except SS (which runs consistently ~2–5 µA lower — the slow corner's
lower device currents at a fixed `gm/ID` bias point, expected and benign).

## PSRR and input-referred noise (issue #54)

> **Pre-layout.** Every number in this section is from the schematic netlist
> `design/netlist/opamp_core.spice` (`netlist_source: "schematic"`): no
> routing parasitics, no layout, supply wiring resistance of zero. Nothing
> here is a post-layout or silicon claim.

### Benches

- **PSRR+ / PSRR-** (`testbench/psrr_vdd.cir`, `psrr_vss.cir`): a real
  unity-gain buffer (`inn` tied to `out` through 1 mΩ, as in the slew-rate
  bench), `ac 1` on the `vdd` source (PSRR+) or the `vss` source (PSRR-, `vss`
  held at DC 0 V), signal input AC-grounded. The closed-loop gain is 1 to
  within 1/(1+1/A) < 0.01 dB (open-loop gain is ≥ 61.6 dB at every corner),
  so the supply-to-output gain `vdb(out)` is also the input-referred supply
  gain: **PSRR = −vdb(out)**. The input common mode is `VDD/2` from a divider
  off `vdd` (so `klt sim`'s per-corner `alter vdd=…` moves the bias point
  with the rail); a 1 F shunt (`Cinp`, corner ≈ 3×10⁻⁷ Hz) makes the input
  an AC ground so the divider contributes no supply-to-input path. `ibias` is
  an **ideal** 5 µA current source (AC open): this is the amplifier core's
  supply rejection under an ideal reference, not a bias generator's.
  Sweep `dec 20  0.1 Hz … 1 GHz`.
- **Input-referred noise** (`testbench/noise.cir`): the same buffer,
  `noise v(out) Vinp dec 20 0.1 1g` with `Vinp` the series source at the
  non-inverting input, so `inoise_spectrum` is the amplifier's input-referred
  voltage density. The same `Cinp` shunt removes the divider's own thermal
  noise (a 250 kΩ divider would otherwise add ≈ 64 nV/√Hz at the input).
  1/f comes from the PDK BSIM4 `kf`/`af` flicker model of the pinned open_pdks
  commit; this bench reports what that model produces and makes no claim about
  silicon flicker noise.
- **Grid**: the same 5 MOS corners × (−40, 27, 125 °C) as the rest of this
  experiment, with the same corner-paired `VDD` (tt/sf/fs 1.80 V, ss 1.62 V,
  ff 1.98 V), expressed as one `klt sim` request per bench with a 3-value
  supply axis and `exclude` entries keeping only the 5 paired points × 3
  temperatures = 15 corners. R+C typical (the `tt`/`ss`/… `.lib` section of
  `sky130.lib.spice` pulls in `res_typical__cap_typical{,__lin}` exactly as
  the other benches' explicit includes do). The pairing is a methodology
  choice, as stated under "Methodology" above; the supply axis is not crossed.
- **Bands**: the consumer-imposed PSRR window is **DC–1 kHz** (the
  sky130-bandgap ratified PSRR row, `spec/target-spec.md` "Consumers"); the
  amp has no PSRR row of its own (`[TBD]`, unset), so no pass/fail is graded
  against a local target and the 60 dB consumer figure is stated as the
  *consumer's loop-level requirement*, not an allocation to this amplifier.
  As of the November re-run (#282), §2 reports both window minima and the
  PSRR row stays OPEN. The separate DC proposal and comparison to the 0.1 Hz
  readings are in [DR-019](../../spec/decision-records/DR-019-psrr-target.md).
  The noise band is the spec row's DR-003-ratified **100 Hz – 1 MHz**; the
  row states no integrated-noise limit, so only the thermal-floor estimate
  (≈ 30 nV/√Hz) is a comparison point. The spec row also discloses the
  November campaign's total integrated figure over that band (62.49–82.19 µV
  rms, a measurement, not a verdict); no 1/f corner is in the spec.

### Result: PSRR (full 15-corner grid, batch fleet)

Record `20261009-073254-e06f2fc`
([`psrr-vdd.csv`](records/20261009-073254-e06f2fc-psrr-vdd.csv),
[`psrr-vss.csv`](records/20261009-073254-e06f2fc-psrr-vss.csv)), both benches
`pass` with 15/15 corners, run on the Spot batch fleet
(`psrr_vdd`: job `klt-sim-9ec838f70172`; `psrr_vss`: job
`klt-sim-942a6609c696`; ngspice 46). **Worst PSRR over DC–1 kHz, dB**
(`psrr_window_min_db`; larger is better):

| PSRR+ (vdd) | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| tt | 67.94 | 67.72 | 66.82 |
| ff | 66.91 | 66.54 | 65.50 |
| ss | 66.19 | 67.05 | 66.85 |
| sf | 69.38 | 69.54 | 69.00 |
| fs | 65.07 | 64.70 | **63.57** |

| PSRR− (vss) | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| tt | 74.38 | 75.17 | 75.15 |
| ff | 83.69 | 83.64 | 82.88 |
| ss | **54.90** | 58.65 | 61.49 |
| sf | 78.12 | 78.97 | 79.21 |
| fs | 69.05 | 70.08 | 70.07 |

- **PSRR+ is flat across DC–1 kHz** (the window minimum is at 1 kHz, ≤ 0.06 dB
  below the 0.1 Hz value at every corner) and **≥ 60 dB at every corner with
  ≥ 3.5 dB of margin** (worst: FS / 125 °C, 63.57 dB). It crosses 60 dB at
  14.8–28 kHz (FS/125 °C lowest) and decays 20 dB/decade above that to
  ≈ 26–30 dB at 1 MHz, reaching 0 dB near the 20–30 MHz closed-loop
  bandwidth.
- **PSRR− is the weaker side at one corner**: SS / −40 °C reads **54.90 dB
  (< 60 dB)** and SS / 27 °C 58.65 dB; the other 13 points are ≥ 61.4 dB. PSRR−
  is flat from DC to well past 1 kHz, so the DC–1 kHz window figure is the DC
  figure. Whether PSRR− matters depends on a consumer's ground-referencing; the
  only consumer PSRR row in `spec/target-spec.md` (sky130-bandgap, > 60 dB
  DC–1 kHz) is a supply (+) rejection requirement on the bandgap loop.
- **This is not a verdict against the consumer.** The bandgap's 60 dB is a
  whole-loop requirement (amplifier PSRR is one term, with the core's own
  supply path); the amplifier numbers above are inputs to that budget, which
  is the consumer's to evaluate. The bandgap also runs the amp at 3.3 V on
  thick-oxide devices, a rail this block does not serve (`DR-005`), so the
  consumer table's verdict for that edge remains "not met (different
  contract)" regardless of these figures. Consequently
  `manifests/integrator.json` is **unchanged**: no consumer row moved from
  unknown to a measured verdict.
- **Finding, not hidden**: the DC–1 kHz window is flat, but PSRR+ falls
  steeply above ≈ 20 kHz (≈ 26–30 dB at 1 MHz). A consumer with switching
  ripple above the window is not covered by the 60 dB figure.

### Result: PSRR, current-DUT re-run (appended 2026-11-14, issue #282; earlier text unchanged)

The grid above was taken at `e06f2fc` on 2026-10-09. That record carries
**no `dut` block** (`"dut": null`) and predates [`DR-013`](../../spec/decision-records/DR-013-grid-legal-mos-widths.md)'s
grid-legal widths (2026-10-11), and `records/20261009-200000-ca03ee8-dut-identity-clarification.md`
(issue #104) forbids back-filling a hash onto it. So it could not bind a PSRR
claim to the committed netlist, and issue #282 re-ran both benches rather than
re-cite it. The old record is untouched.

Record `20261114-032827-96d9fbc-288af8`
([`psrr-vdd.csv`](records/20261114-032827-96d9fbc-288af8-psrr-vdd.csv),
[`psrr-vss.csv`](records/20261114-032827-96d9fbc-288af8-psrr-vss.csv),
[`psrr-noise.json`](records/20261114-032827-96d9fbc-288af8-psrr-noise.json) metadata,
decks and DUT snapshot in `netlist-snapshots/20261114-032827-96d9fbc-288af8-psrr-noise/`),
both benches `pass` with 15/15 corners and 0 failed, run on the Spot batch
fleet (`psrr_vdd`: job `klt-sim-98f59c885da6`, 27 s; `psrr_vss`: job
`klt-sim-cbeb5c357c71`, 30 s; both m7i.4xlarge, ngspice 47, runner klt 0.9.0
against client 0.9.2.dev1022, `runner_compatibility: match`). Its
`dut.sha256` is `e954d17d085642d1d384694fc3c7799382b6d9ea777b650d60e6125fe918ce79`,
equal to the committed `design/netlist/opamp_core.spice`, so
`design/bin/spec_figures_check.py` reports both figures among those "verified
against the canonical DUT". **Worst PSRR over DC–1 kHz, dB**
(`psrr_window_min_db`; larger is better):

| PSRR+ (vdd) | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| tt | 67.94 | 67.72 | 66.82 |
| ff | 66.91 | 66.54 | 65.50 |
| ss | 66.19 | 67.05 | 66.85 |
| sf | 69.38 | 69.54 | 69.00 |
| fs | 65.07 | 64.69 | **63.57** |

| PSRR− (vss) | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| tt | 74.38 | 75.17 | 75.15 |
| ff | 83.69 | 83.64 | 82.88 |
| ss | **54.90** | 58.65 | 61.49 |
| sf | 78.12 | 78.97 | 79.21 |
| fs | 69.05 | 70.08 | 70.07 |

- **The figures reproduce the pre-DR-013 grid to within 0.002 dB** at every
  one of the 30 points (max |Δ| 0.0019 dB on `psrr_vdd`, 0.0006 dB on
  `psrr_vss`), across both a netlist change and an ngspice version change
  (46 → 47). The DR-013 edit is grid-legality rounding at the 1 nm level
  (W 4.634 → 4.635 µm, 7.819 → 7.820 µm, Rz L 9.763 → 9.765 µm), so this
  is the expected outcome. It is a cross-check, not the basis of the claim:
  the new record is what binds the numbers to this DUT.
- **PSRR+ worst case 63.57 dB @ FS / 125 °C**; ≥ 60 dB at all 15 points.
  Flat across the window (the minimum is within 0.08 dB of the 0.1 Hz value
  everywhere), then crossing 60 dB at **14.8–28.0 kHz** and decaying
  ≈ 20 dB/decade to **26.05–29.57 dB at 1 MHz**.
- **PSRR− worst case 54.90 dB @ SS / −40 °C**, with SS / 27 °C at 58.65 dB;
  the other 13 points are ≥ 61.4 dB. Flat to within 0.0001 dB across the
  window, and it stays above 60 dB out to **0.74–3.54 MHz** at those 13
  points.
- **The two polarities bind at opposite ends of both axes** — PSRR+ at
  FS / 125 °C, PSRR− at SS / −40 °C, 8.7 dB apart — so neither is a proxy
  for the other. Above the window the ordering inverts: PSRR+ is the side
  that falls.
- The §2 PSRR row reports both measured window minima and leaves its target
  and stretch unset. The two `scope: "current"` figures in
  `manifests/spec-section2-figures.json` bind those minima to this DUT.
  [DR-019](../../spec/decision-records/DR-019-psrr-target.md) uses the
  separate 0.1 Hz column to evaluate its proposed DC target.
- **Bench limits, unchanged from the first grid and now carried into the spec
  row**: `ibias` is an **ideal current source** (the reference's own supply
  path is outside the measurement) and the netlist is **pre-layout** (no
  extracted parasitics, no rail IR drop, no package or board impedance).
  Supply rejection with a physical bias generator and routed rails remains unmeasured.
- **`manifests/integrator.json` is still unchanged.** No consumer row moved:
  the bandgap's `PSRR > 60 dB DC–1 kHz` remains a whole-loop requirement on
  the bandgap, at a 3.3 V rail this block does not serve (`DR-005`).

### Result: noise (bench verified; PVT grid NOT recorded)

**The 15-corner noise grid has no record.** `klt sim`'s only route from a
`.noise` analysis to a number is `measurements[].expr` (ngspice's `.meas`
has no `noise` analysis type). The Spot batch fleet's runner image ran
**klt 0.5.0** on 2026-10-09, which rejects any `measurements[].expr`
(`each request.measurements[] entry requires 'name' and 'spice'`; batch job
`klt-sim-c911be7c7b93`, 15/15 corners `batch_job_failed`; known upstream as
klayout-tools#2877, new gap filed as klayout-tools#2938). Per the host
rule that a failed batch submit is reported and **not** worked around by a
local ngspice grid, the noise grid was not run elsewhere. The bench itself is
unchanged and ready: re-running `psrr_noise_sweep.py --benches noise` on a
fleet image carrying klt ≥ the release that added `expr` produces the 15-corner
record with no edits.

**Re-attempt log (appended 2026-10-09, after the above; earlier text unchanged).**
`psrr_noise_sweep.py --benches noise` was re-run. The first submit was refused
before any job ran (`batch-fleet-provision.sh`: 8 instances already running,
`BATCH_MAX_CONCURRENT_INSTANCES=8`); the second submit ran as batch job
`klt-sim-b1c3b34522bc` and failed 15/15 corners: the runner still reports klt
0.5.0 against client 0.7.0 (`runner_version_check: enforce`, request not run).
No record was written and no local grid was run. The grid remains outstanding
until the fleet runner image carries a klt that supports `measurements[].expr`.

**Second re-attempt (appended 2026-10-09; earlier text unchanged).**
`psrr_noise_sweep.py --benches noise` was re-run once more on the batch
backend: batch job `klt-sim-a4471a54c69d` failed 15/15 corners with the same
runner/client mismatch (runner klt 0.5.0, client 0.7.0+g4cbdfa769875, request
not run). No record written, no local grid run. Status unchanged: blocked on
the fleet runner image (see klayout-tools#2938).

**Third re-attempt (appended 2026-10-09; earlier text unchanged).**
`psrr_noise_sweep.py --benches noise` on the batch backend: batch job
`klt-sim-2d893a22c1f3` failed 15/15 corners with the same runner/client
mismatch (runner klt 0.5.0, client 0.7.0+g4cbdfa769875; request not run). No
record written, no local grid run. Still blocked on the fleet runner image
(klayout-tools#2938).

What does exist is evidence that the bench measures the right thing, all
single-corner and run locally (permitted for one corner / one operating point):

| Check | Result |
|---|---|
| Band-limited vs full-sweep integrated noise, SS/125 °C/1.62 V: ngspice-native `inoise_total` over a 100 Hz–1 MHz sweep vs the bench's trapezoid post-processing of the full 0.1 Hz–1 GHz sweep | 82.177 µV vs 82.191 µV rms, **1.7×10⁻⁴ relative** |
| Single-corner probe, **TT / 27 °C / 1.80 V** (record `20261009-073753-e06f2fc`, [`noise.csv`](records/20261009-073753-e06f2fc-noise.csv); *not PVT evidence*) | 100 Hz: 1500 nV/√Hz; 1 kHz: 541; 10 kHz: 200; 100 kHz: 79.7; 1 MHz: 42.4; white floor (min over 100 kHz–10 MHz): **35.8 nV/√Hz** (hand estimate ≈ 30: +19%); 1/f corner (psd = 2× floor²) ≈ 442 kHz; integrated 100 Hz–1 MHz: **70.1 µV rms** |

So on the one probed corner the input-referred noise over the proposed band
is flicker-dominated: the 1/f corner (≈ 440 kHz) lies near the top of the
proposed 100 Hz – 1 MHz band, which `spec/target-spec.md` §2a does not model
(it states a thermal floor only). That is a **spec finding** for the
ratified-target-only noise row, flagged here, not an edit to it. The spec row
does state a band (100 Hz – 1 MHz), so no missing-band finding applies; what
it lacks is any flicker or integrated-noise number to compare against. The
same single-corner data is a preview, not a grid-worst-case claim: other
corners (ss/−40…) are expected to differ and are not measured.

### Result: noise PVT grid (appended 2026-10-30; earlier text unchanged)

The fleet runner image now carries klt 0.8.0, so the grid blocked above ran.
`psrr_noise_sweep.py --benches noise --backend batch` (client
0.8.1.dev758+g8ca3f4951d15) ran as batch job `klt-sim-08a110bc4ee6`
(Spot m7i.4xlarge, 94 s): **15/15 corners pass, 0 failed**, record
`20261030-050623-0fa5c15-950b9f`
([`noise.csv`](records/20261030-050623-0fa5c15-950b9f-noise.csv),
[`noise.klt.json`](records/20261030-050623-0fa5c15-950b9f-noise.klt.json) raw
response, [`noise.request.json`](records/20261030-050623-0fa5c15-950b9f-noise.request.json),
[`psrr-noise.json`](records/20261030-050623-0fa5c15-950b9f-psrr-noise.json) metadata,
decks in `netlist-snapshots/20261030-050623-0fa5c15-950b9f-psrr-noise/`).
The response reports `runner_compatibility=match` (runner 0.8.0) with
`measurements[].expr` and `options.ngspice_init` in `supported` request
features. No local grid was run. All values are **pre-layout** (schematic
netlist, no parasitics, no package or board noise) and finite in all 15 rows.

Band 100 Hz – 1 MHz (the spec row's proposed `[P]` band); VDD paired with the
corner as in the other grids. Spot density in nV/√Hz, integrated noise in µV rms:

| Corner | T (°C) | VDD | 100 Hz | 1 kHz | 100 kHz | white floor | 1/f crossing (kHz) | Integrated 100 Hz–1 MHz |
|---|---|---|---|---|---|---|---|---|
| tt | −40 | 1.80 | 1439 | 520 | 74.8 | 29.2 | 639 | 65.26 |
| tt | 27 | 1.80 | 1500 | 541 | 79.7 | 35.8 | 442 | 70.11 |
| tt | 125 | 1.80 | 1625 | 585 | 88.8 | 45.4 | 304 | 78.97 |
| ff | −40 | 1.98 | 1399 | 505 | 72.7 | 28.2 | 651 | 63.42 |
| ff | 27 | 1.98 | 1453 | 524 | 77.2 | 34.6 | 444 | 67.94 |
| ff | 125 | 1.98 | 1567 | 565 | 85.8 | 43.9 | 304 | 76.27 |
| ss | −40 | 1.62 | 1485 | 535 | 76.9 | 30.5 | 605 | 67.20 |
| ss | 27 | 1.62 | 1561 | 561 | 82.3 | 37.1 | 434 | 72.54 |
| ss | 125 | 1.62 | 1704 | 611 | 92.2 | 47.3 | 302 | **82.19** |
| sf | −40 | 1.80 | 1386 | 498 | 71.4 | 28.4 | 597 | **62.49** |
| sf | 27 | 1.80 | 1449 | 520 | 76.3 | 34.9 | 418 | 67.37 |
| sf | 125 | 1.80 | 1575 | 564 | 85.6 | 44.8 | 285 | 76.45 |
| fs | −40 | 1.80 | 1502 | 543 | 78.1 | 29.8 | 681 | 68.06 |
| fs | 27 | 1.80 | 1567 | 566 | 83.1 | 36.5 | 467 | 73.00 |
| fs | 125 | 1.80 | 1696 | 611 | 92.3 | 46.1 | 324 | 81.87 |

(spot columns are the grid points nearest each frequency; the full 4 points/decade
curves are in the CSV.)

- **Integrated input-referred noise, 100 Hz – 1 MHz: 62.5 – 82.2 µV rms**
  across the 15 corners. Binding (worst) corner: **ss / 125 °C / 1.62 V,
  82.19 µV rms**, with fs/125 °C (81.87) next; best: sf/−40 °C (62.49).
  Noise rises monotonically with temperature at every process corner.
- **White floor: 28.2 – 47.3 nV/√Hz** (min over the high-frequency span, as in
  the single-corner probe); worst again ss/125 °C. The floor is a minimum of
  the sampled curve, not a fitted thermal term.
- **Spot density**: worst at 100 Hz is 1704 nV/√Hz (ss/125 °C); at 1 kHz,
  611 nV/√Hz (fs/125 °C and ss/125 °C).
- **1/f crossing is present at every corner** (psd = 2× floor²): 285 kHz
  (sf/125 °C) to 681 kHz (fs/−40 °C), i.e. inside the 100 Hz – 1 MHz band
  everywhere. The band is therefore flicker-dominated at all 15 corners, which
  confirms the single-corner preview above and sharpens the spec finding that
  `spec/target-spec.md` §2a models a thermal floor only. The crossing falls
  with temperature at every process corner.
- **Cross-check**: the TT/27 °C row reproduces the earlier local single-corner
  probe (`20261009-073753-e06f2fc`: 70.1 µV rms, floor 35.8 nV/√Hz, crossing
  ≈ 442 kHz) to the printed digits (70.1065 µV, 35.754 nV/√Hz, 441.8 kHz), even
  though the worker runs ngspice-46 and the client has ngspice-42 (the response
  flags the build-banner difference). The band-limited-vs-full-sweep check
  above still stands (1.7×10⁻⁴).
- **No target is passed or failed**: the spec row is ratified as a target
  without an integrated-noise or flicker limit, so these are measurements, not
  verdicts. Failed or missing values would be recorded as such; none occurred.
- `manifests/integrator.json` is **unchanged**: no consumer row moved from
  unknown to a measured verdict, because no consumer row states a noise limit
  to compare against. Consumer loop PSRR requirements are not amplifier
  allocations.
- Limitation: pre-layout schematic only; the response's PDK stamp comparison is
  `not_comparable` (client stamp unavailable), and the fleet job-ceiling check
  warned (job bound above 3600 s) but the job completed in 94 s.

### November noise campaign and source comparison

The November batch run on the 2 pF follower compared the minimum of nine
reported total input-noise densities (100 kHz through 10 MHz) with
30 nV/√Hz. The deck and the independent minimum agree at all 15 corners.
Four cold corners were within the limit, 11 corners exceeded it, and none
errored. The October and November minima agree to the printed digits at
14 corners. At SF / −40 °C they round to 28.4421 and 28.4422 nV/√Hz.
[November CSV](records/20261119-030444-02cc663-b6d61e-noise.csv) ·
[October CSV](records/20261030-050623-0fa5c15-950b9f-noise.csv)

The recorded envelope carries the original request's `input_referred_noise`
tag and 30 nV/√Hz limit. The signoff manifest treats the thermal floor as a
declared gap. New requests omit both the limit and the tag. The published
envelope omits the client executable location and retains binary and model
hashes. The DUT snapshot resolves to the byte-identical, append-only October DUT.
[November envelope](../../manifests/envelopes/20261119-030444-02cc663-b6d61e-noise.klt.json)

The November 25 source check separates thermal and flicker power at each
selected spot and checks the total density at both neighboring frequencies.
To reproduce the November worker, use ngspice 47 and set `PDK_ROOT` to the
directory containing the SKY130A installation for open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The worker recorded that
revision in its executed PDK stamp. The replay verifies the top-level model
library hash and compares the spectra to the November CSV. From the repository
root, run

```sh
python3 sim/opamp-characterization/bin/check_noise_floor.py \
    "$PDK_ROOT/sky130A/libs.tech/ngspice/sky130.lib.spice" > /tmp/noise-floor-source-check.csv
diff sim/opamp-characterization/records/20261125-noise-floor-source-check.csv /tmp/noise-floor-source-check.csv
```

The TT / 27 °C thermal split by device group (input pair, mirror, tail and bias
sinks `XMB1`/`XM5`, second stage `XM6`/`XM7`) at the nine sampled spots comes from the same replay:

```sh
python3 sim/opamp-characterization/bin/check_noise_floor.py --device-split \
    "$PDK_ROOT/sky130A/libs.tech/ngspice/sky130.lib.spice" > /tmp/noise-tt27-device-split.csv
diff sim/opamp-characterization/records/20261205-noise-tt27-device-split.csv /tmp/noise-tt27-device-split.csv
```

The in-band replay writes 17 quarter-decade spots per paired corner from
100 Hz through 1 MHz. It checks each total against the fleet CSV (5 ppm)
and checks thermal plus flicker power against total output power (1 ppm).
Read the 1 MHz rows for the band-edge comparison in DR-018. The pair control
uses the same follower at TT / 1.80 V / 27 °C and 100 kHz. It substitutes the
BSIM4v5 default RNOIA on XM1 and XM2 in memory and reports their channel and
total thermal terms, operating-point transconductances and the signal gain.

```sh
lib="$PDK_ROOT/sky130A/libs.tech/ngspice/sky130.lib.spice"
python3 sim/opamp-characterization/bin/check_noise_floor.py --in-band "$lib" > /tmp/noise-in-band.csv
diff sim/opamp-characterization/records/20261207-noise-in-band.csv /tmp/noise-in-band.csv
python3 sim/opamp-characterization/bin/check_noise_floor.py --pair-control "$lib" > /tmp/noise-rnoia.csv
diff sim/opamp-characterization/records/20261207-noise-tt27-rnoia-control.csv /tmp/noise-rnoia.csv
```

All five 10 MHz endpoint minima are bracketed, including the 17.78 MHz
neighbor outside the search window. The total spectrum is locally flat at
all 15 minima, but only five estimates agree with thermal-only density within
0.5 dB. [DR-018](../../spec/decision-records/DR-018-noise-graded-quantity.md)

### Validation of the benches (`bin/validate_psrr_noise.py`)

Record [`20261009-072806-e06f2fc-psrr-noise-validation.json`](records/20261009-072806-e06f2fc-psrr-noise-validation.json)
(local, single corner each):

| Check | Result |
|---|---|
| PSRR+ by DC finite difference (`.op` at vdd 1.79 / 1.81 V, input held at a fixed 0.9 V) vs the AC bench at 0.1 Hz, TT / 27 °C / 1.8 V | 67.7590 dB vs 67.7594 dB (**0.0004 dB**) |
| Negative control: the PSRR+ bench with the `Cinp` shunt removed | 6.02 dB (the divider passes half the ripple into the input) — the shunt is load-bearing and the bench does notice a supply-to-input leak |
| Noise integration | see the table above (1.7×10⁻⁴) |

**Acceptance criteria (issue #98).** Future validation records carry a
`criteria` list (name, threshold, observed, verdict, detail) and `passed`;
`validate_psrr_noise.py` exits nonzero if any criterion fails. The evaluator
(`evaluate()`) is simulator-free and tested in `tests/test_validate_psrr_noise.py`.
Criteria: every run status `pass`; exactly the expected corners; required
measurements present and finite; then

| Criterion | Tolerance | Committed value | Rationale |
|---|---|---|---|
| \|AC PSRR(0.1 Hz) - DC finite-difference PSRR\| | 0.05 dB | 0.0004 dB | DC difference resolution (~11 printed digits on ~8 uV, ~1e-5 dB), step curvature and 0.1 Hz-vs-DC are all < 0.01 dB; 0.05 dB is 0.6 % amplitude, still far below a real supply-to-input leak |
| \|vn_int_band / native inoise_total - 1\| | 1e-3 | 1.7e-4 | trapezoid-in-ln(f) error at 100 pts/dec is ~(0.023)^2/12 of local curvature; native total printed to 8 digits; ~6x margin |
| Negative control (no Cinp) PSRR | < 10 dB | 6.02 dB | unchanged |

Invalid inputs (zero dvout for the logarithm, non-positive native noise for the
ratio) become failed criteria rather than exceptions. Tolerances were set from
bench precision, not tuned to hide disagreement; committed records are unchanged.

### Limits of this evidence

- Schematic netlist, ideal `ibias`, no layout parasitics or supply
  resistance.
- `VDD` is tied to the process corner, not independently crossed (as for the
  other rows); R+C typical only.
- PSRR is measured with the unity-buffer connection and referred to the input
  assuming Acl = 1 (error < 0.01 dB). PSRR with other closed-loop gains, or
  against a real bias generator, is not measured.
- The fleet runner was klt 0.5.0 and the client 0.7.0
  (`runner_version_check: "warn"`); PSRR requests therefore use `.meas` cards
  only (0.5.0-compatible), and the record's `environment.remote` carries
  `runner_compatibility: "mismatch"`. The local single-corner PSRR probe on
  ngspice 42 reproduced the fleet's ngspice 46 value at SS/125 °C
  (66.9021 dB) to the printed digits.

## ICMR and CMRR (historical paired campaign, issue #53)

> **Pre-layout**, schematic netlist, R+C typical, `VDD` tied to corner; fleet
> runner klt 0.5.0 vs client 0.7.0 (`runner_compatibility: "mismatch"`, benches
> use `.meas` only). Record:
> [`records/20261009-103006-566b9a5.md`](records/20261009-103006-566b9a5.md) (data `-icmr.csv`, `-cmrr.csv`; batch job ids in the
> record, e.g. `klt-sim-f41e6e881853`; 45 units passed, 0 failed, 0 `batch_*`
> diagnostics, 639 s).

**ICMR (40 dB criterion), 15 points**

| Quantity | Value | Binding corner |
|---|---|---|
| Highest low edge | 0.7388 V | FS / -40 C |
| Lowest high edge | 1.1686 V | SS / -40 C |
| Narrowest window | 0.452 V (0.717 .. 1.169 V) | SS / -40 C |
| Widest window | 1.178 V (0.619 .. 1.797 V) | FF / 125 C |

- **Target window 0.888 .. 1.024 V: met at all 15 points** (the highest
  low edge is 0.739 V against 0.888 V; the lowest high edge 1.169 V against
  1.024 V). The ratified target was not edited.
- **Consumer sense point 0.73 V: not met at FS / -40 C** (low edge 0.7388 V, 8.8 mV
  above 0.73 V, so 0.73 V lies outside the range); covered at the other 14 points. With the 50 dB criterion the low edge
  rises to 0.80 V at the worst point, so the 0.73 V sense point is
  criterion-sensitive. Not relaxed.
- Every edge is input-stage limited; none is rail-limited.

**CMRR (Adm - Acm), 30 points**

| CM point | Worst CMRR @ 1 Hz (= 1 kHz) | Best |
|---|---|---|
| 0.5*VDD | 55.11 dB SS / -40 C | 75.22 dB SF / -40 C |
| 0.956 V | 69.34 dB FS / 125 C | 81.76 dB SS / 27 C |

CMRR is flat from 1 Hz to 10 kHz (agreement within 0.001 dB at every point) and
within 0.03 dB at 100 kHz. The spec CMRR row was `[TBD]` when this record was
written, so the record graded nothing against a target.

**Erratum (issue #71) to record `20261009-103006-566b9a5`**: the record's
statement that CMRR is "<= 0.4 dB lower at 1 MHz" is not supported by its own
`20261009-103006-566b9a5-cmrr.csv`. Recomputing `cmrr_1mhz_db - cmrr_1hz_db` over
all 30 rows gives a signed change from **-2.3900 dB** (SS / 27 C / window,
Vcm = 0.956 V) to **+0.9034 dB** (SS / -40 C / window, Vcm = 0.956 V); 29 rows
fall and one (the latter) rises. These two points bind. The record and CSV are
unchanged (append-only evidence); this note is the correction. This is a
re-reading of archived data, not a new simulation. 1 MHz CMRR should not be
treated as flat relative to 1 Hz.

[`DR-008`](../../spec/decision-records/DR-008-cmrr-target.md) proposes a CMRR
target of >= 50 dB at the 1 Hz and 1 kHz spot frequencies, partly for this
reason. DR-008 is
**proposed, not ratified**: the CMRR row in `spec/target-spec.md` stays OPEN until
a separate ratification PR, so no ratified CMRR target exists yet.

**Cross-checks (pass)**: Adm(1 Hz) from the CMRR deck equals `gain_dc_db` in the
committed `20261001-074923-c317ff9-ac.csv` to 0.0000 dB at 15 points (tolerance
0.05 dB; GBW identical); the ICMR bench's mid-point quiescent current agrees with
the committed `iq_a` to 7e-5 relative (tolerance 1 percent), confirming the held-at-mid-rail
loop is at the same operating point as the open-loop servo bench.

Two earlier fleet attempts (`20261009-095419-72db8ef`, `20261009-101813-72db8ef`)
each had 7 failed units (fleet-side non-convergence in the per-supply-group
layout) and are not committed; the per-corner layout with `.nodeset` seeding at
566b9a5 passed 45 / 45.

## ICMR-aware slew attribution (issue #185)

Fleet record `20261011-201913-046fe81-7c5771` (batch backend, 15 paired-supply
points, one DUT snapshot; `icmr`, `tran_sr` and `tran_sr_icmr` share it; every
unit carries `environment.remote`). Method probes beforehand on the local klt
backend: `20261011-201453-046fe81-c857e5` (SS/-40 C) and
`20261011-201655-046fe81-7349fb` (TT/27 C) reproduce the fleet rows to the digit
shown. Rules: "ICMR-aware slew diagnostic" under Methodology.

| Result | Value |
|---|---|
| Usable ICMR-contained steps | 15 / 15 (all steps >= 0.35 V) |
| Fall edge class | 15 slew_limited, 0 linear / inconclusive / invalid |
| `input_range_contributes` (fall SR >= 1.10x standard) | 1: **SS/-40 C**, 13.94 vs 11.02 V/us (x1.26) |
| `no_input_range_effect` | 14 (ratio 0.993 .. 1.053; largest: SS/27 C x1.053, FS/-40 C x1.052) |
| `*_input_headroom_loss` flag (tail or pair VDS < 0.10 V) | 0 of 15 |

Reading: the standard step's low level lies below the measured ICMR at every
point (by 0.025..0.23 V), yet only at SS/-40 C does moving it
inside the window raise the falling slew rate (+26 %); the SS/-40 C fall tail VDS
dips to 0.110 V, just above the proxy threshold. At the other 14 points the
falling slew is output-current limited to within 5 %. Input-range loss therefore
explains the SS/-40 C part of the falling-slew gap only; it does not explain the
remaining gap at the other corners. This is a diagnostic metric: no target is
claimed closed, no topology adopted, and independent supply expansion remains
issue #110.

### In-ICMR regrade on both grids (issue #497)

The EE-key review of PR #304 (finding F1) requested in-ICMR fall evidence
for `DR-016` because the standard step's low endpoint lies below the
measured ICMR at nearly every point.
Both grids were re-run with the opt-in ICMR-aware step above on the canonical
DUT (`sha256:e954d17d...`, the DR-013 sizing) — `--backend batch --analyses
icmr,tran_sr,tran_sr_icmr --timeout-s 600`, plus `--supply-mode cartesian` for
the independent-supply grid — on the Spot batch fleet (fleet runner klt 0.10.0,
`match`; ngspice-47): paired record
[`20261207-213132-68b38da5-461b09`](records/20261207-213132-68b38da5-461b09.json)
(**45 / 45 units, zero execution failures**, 3649.8 s) and independent-supply record
[`20261207-215917-68b38da5-1d00c3`](records/20261207-215917-68b38da5-1d00c3.json)
(**135 / 135 units, zero execution failures**, 5892.0 s). Every job entry carries
`klt_jobs[].remote`, sourced from klt's `environment.remote`. The raw
per-unit outputs are in the artifact store (`manifests/artifacts/`).
The fleet used open_pdks `f6eeac7d` and ngspice 47. The records'
`pdk.matches_pin` describes the local PDK install. Equivalence to the
T1 item 9 pin (`c6d73a35`, ngspice 42) remains unverified.
[`DR-021` (item 5 evidence toolchain)](../../spec/decision-records/DR-021-item5-evidence-toolchain-provenance.md)
records how off-pin evidence is declared and compares an ngspice 46 campaign on
`c6d73a35` with an ngspice 47 campaign on `f6eeac7d`; it does not cover these
two records or ngspice 42, and it claims no equivalence.
The `68b38da5` revision embedded in both record ids and `git.sha` resolves to
no commit object; the DUT snapshot hash `sha256:e954d17d...` is the surviving
tie to the tree. Both ids are marked under
[Commit anchor of a record id](#commit-anchor-of-a-record-id-issue-510) (#510).
Graded against the active 20.0 V/us minimum, the standard step fails on both
edges in both records (`spec_row_grading` grades rise and fall `fail`): rise
is below 20 at 1 / 15 and 5 / 45 points (minima 19.88 and 19.79 V/us), fall at
15 / 15 and 45 / 45. The standard-step `tran_sr` job returned exit 3 for that
measured failure and produced all expected rows. The standard
`tran_sr` columns of both records
reproduce the DR-013 (`20261011-140526-04489d4`) and issue #110
(`20261011-194651-046fe81-86146b`) values to within 0.0011 (rise) / 0.01 (fall)
V/us — the fleet simulator moved from ngspice-46 to -47 in between — and the
15 points the two grids share have identical in-ICMR CSV values apart
from elapsed time.

| Result | Paired (15 points) | Independent supply (45 points) |
|---|---|---|
| Standard low endpoint below ICMR low | 15 / 15 (25–231 mV) | 44 / 45 (25–255 mV); SF / 125 C / 1.98 V inside |
| Usable in-ICMR step; `slew_limited` on both edges | 15 / 15; 15 / 15 | 45 / 45; 45 / 45 |
| `no_useful_step` / `invalid` / `linear` / `inconclusive` | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| In-ICMR rise worst 20–80 % average (standard worst, same campaign) | **18.40 V/us @ SS / −40 C** (92.0 % of 20; 19.88) | **17.72 V/us @ FS / 125 C / 1.62 V** (88.6 %; 19.79 @ FS / −40 C / 1.62 V) |
| In-ICMR fall worst 20–80 % average (standard worst, same campaign) | **13.80 V/us @ SS / 125 C** (69.0 %; 11.04 @ SS / −40 C) | **13.22 V/us @ FS / 125 C / 1.62 V** (66.1 %; 9.14 @ FS / −40 C / 1.62 V) |
| Rise average, in-ICMR vs standard, per point | −1.6 % … −8.5 % | −0.8 % … −11.4 % |
| In-ICMR rise worst peak slope | 19.00 V/us @ SS / −40 C | 18.72 V/us @ FS / 125 C / 1.62 V |
| In-ICMR rise points below the proposed 19.4 V/us floor (average; peak) | 4 / 15; 3 / 15 | 16 / 45; 8 / 45 |
| `input_range_contributes` (fall) | 1: SS / −40 C ×1.26 | 3: SS / −40 C / 1.62 V ×1.26, FS / −40 C / 1.62 V ×1.51, TT / −40 C / 1.62 V ×1.14 |
| `no_input_range_effect` (fall ratio to standard) | 14 (0.993 … 1.053) | 41 (0.991 … 1.080) |
| `standard_inside_icmr` | 0 | 1: SF / 125 C / 1.98 V |

The fall edge's in-ICMR worst case is 25 % (paired) / 45 %
(independent supply) above the standard-step worst case, and its binding
corner moves from −40 C to 125 C on both grids. That compares different
corners: at the new binding points the in-ICMR fall equals the standard fall
within 1 % (SS / 125 C: 13.80 vs 13.74 V/us, x1.0043; FS / 125 C / 1.62 V:
13.22 vs 13.31 V/us, x0.9935), so the in-ICMR step does not make the fall
edge faster where it binds. The diagnostic flags
fall headroom loss at the three 1.62 V, −40 C points. Fall remains a
design miss on either step (69.0 % / 66.1 % of target on the in-ICMR step).

The standard-step rise average clears the proposed 19.4 V/us floor at every
point. Both steps drive a 2 pF load. The in-ICMR step is smaller (0.35–0.72 V
paired, 0.32–0.75 V independent supply, against 0.65–0.79 V for the standard
step) and the 20–80 % average includes more settling. The fraction of
samples at ≥90 % of peak slope is 0.97–1.00 at 1.98 V, 0.88–0.99 at 1.8 V
and 0.76–0.90 at 1.62 V. All 60 entries have `rise_input_headroom_loss = 0`,
a low-side tail / pair-VDS proxy over an in-range step that cannot fire, so it
does not corroborate the rise averages. The in-ICMR rise figures are
stimulus-dependent, not device limits. The mechanism of the rise binding-corner
move is settling time: at FS / 1.62 V the 125 C point has the larger in-ICMR
step (0.39 V against 0.34 V at −40 C) and still the lower average (17.72 against
18.22 V/us). Solving t(20–80) = 0.6·ΔV/SR + τ for each point from its
standard-step and in-ICMR rise transits gives SR 24.99 V/us with τ 3.9 ns at
125 C and SR 21.92 V/us with τ 1.9 ns at −40 C (two transits and two unknowns:
an exact solve under that model, not a test of it). Across each grid the slopes
also correlate with step span (Pearson r 0.94 rise average and 0.96 rise peak on
both grids; 0.81–0.87 for the fall slopes). The in-ICMR rise binding corners are
not device claims (FS / 125 C / 1.62 V measures 20.00 V/us on the standard step,
faster than FS / −40 C / 1.62 V). The peak slope
and plateau fraction use a centered 6 ns finite difference
(`ICMR_SR_RATE_WINDOW_S`), 27.5–56.4 % of the rise 20–80 % transit on the
cartesian grid (28.6–52.3 % paired; 44.9 % at its rise-average worst point).
The peak is therefore smoothed and the plateau fraction alone is a coarse
evidence of slew limiting, not of settling; the 20–80 % average comes
directly from the crossings.

At SF / 125 C / 1.98 V the standard stimulus already lies inside
the ICMR window and the 50 mV guard still lifts the step's low level by 38 mV
(0.594 → 0.632 V): the point carries a valid in-ICMR number but no attribution
(`same_as_standard` is 0 at all 60 points).

No method probes were needed. Spot check: `icmr_sr_extract` re-run on the raw
waveform artifacts of SS / −40 C / 1.62 V and SS / 125 C / 1.62 V (paired) and
FS / −40 C / 1.62 V, FS / 125 C / 1.62 V and SF / 125 C / 1.98 V (independent
supply) reproduces the CSV rows bit for bit, and an independent 20–80 %
transit of the same samples agrees to within 0.03 %. A first attempt at both
campaigns (2026-12-07 21:13 UTC) lost 2 of 6 first-phase submits per grid to
`batch_no_capacity` on a fleet running over its vCPU budget and was aborted
before any record was written: `_timed_klt_submit` did not then recognise that
refusal as retryable. The committed campaigns were run after a retry change on
the campaign branch, most `tran_sr_icmr` submits using klt's 600 s capacity wait
plus one or two outer retries. `main` has since gained its own retry for this
refusal, and the branch's version is not part of the driver now.

**Code identity.** Neither record stores a content hash of the driver, the
extractor or any module they import, and `68b38da5` resolves to no commit, so
**the code bytes that produced these CSVs cannot be identified**. For reference
only, the two files as committed together with the records (commit `a438e651`)
hash to:

| File (under `bin/`) | sha256 at `a438e651` |
|---|---|
| `pvt_sweep.py` (driver) | `28c993a17ad0faba1f7298b492bcd1a0948b7c75409269d38b8f71aada38eb9b` |
| `_pvt_tran_sr_icmr.py` (extractor) | `0edee9f2f034792397f2b21527fadaa06813d7e4ee9d1f30d33a3a0684947efd` |

These are not evidence of what executed. The working tree at campaign time was
not recorded.

## Output-swing attribution (issue #181)

> Record [`records/20261011-101231-39ac614-274895.md`](records/20261011-101231-39ac614-274895.md):
> `--fleet --backend batch --analyses dc_swing,swing_fixcm,icmr`, one DUT snapshot
> (`sha256:feb7cff4...`, canonical design), **45 / 45 units on the Spot batch fleet, 0 failed**
> (jobs `klt-sim-56fb89e886aa` dc-swing, `klt-sim-7f3722a6aa01` swing-fixcm, five icmr jobs;
> runner klt 0.5.0). Report only: no sizing, topology, target or `dc_swing` figure is changed.

**Method probes first.** Before the grid, the body was run as single-unit local `klt sim`
probes at SS / -40 C and TT / 27 C (not committed; both points are in the fleet record): the
servo converged at default tolerances with 0 invalid points, a smooth local gain (67.0 / 65.8 dB at
mid-supply, equal to the AC bench's `gain_dc_db`), and edge `|vid|` of a few mV, which fixed the
validity constants above before the 15-point campaign.

**Result** (12.04 dB = follower-equivalent floor; full table, 40 / 60 dB columns and proxies in the
record):

| Point | Unity buffer | Fixed-CM output stage, A >= 4 | 40 dB | 60 dB | ICMR (40 dB) |
|---|---|---|---|---|---|
| SS / -40 C / 1.62 V | 0.254 .. 1.203 V (0.948 Vpp) | 0.003 .. 1.597 V (1.594 Vpp) | 0.053 .. 1.536 V | 0.133 .. 1.442 V | 0.717 .. 1.169 V |
| TT / 27 C / 1.80 V | 0.126 .. 1.531 V (1.405 Vpp) | 0.004 .. 1.778 V (1.775 Vpp) | 0.066 .. 1.709 V | 0.160 .. 1.602 V | 0.667 .. 1.472 V |

- **High side: `input_cm` at 15 / 15 points.** The output stage holds A >= 4 to within 19-27 mV of
  VDD at fixed common mode; the follower stops 0.07-0.44 V lower, where `v(d2) - v(tail)` is only
  57-127 mV (input pair out of drain headroom).
- **Low side: `input_cm` at 11 / 15**, `output_stage` (both benches within 8 mV of 0 V: the rail) at
  TT/FF/SS/SF 125 C. At every `input_cm` low edge the tail node is at ~0 V and the mirror-diode VSG
  has collapsed (tail current starved).
- **SS / -40 C, the DR-007 open item**: the 0.948 Vpp unity-buffer swing is an input-stage
  common-mode limit on both sides. A local single-corner device-parameter check of the same bodies
  (record `-ss-n40-device-check/`) shows M5 in triode with ~0 drain current at the low edge and
  M1 / M2 entering triode at the high edge while M6 / M7 stay saturated; at fixed `Vcm` the output
  stage reaches 1.48 Vpp at 40 dB and 1.31 Vpp at 60 dB, bracketing DR-002's ~1.39 Vpp estimate.
- Reproduction: the same-campaign `dc_swing` matches the fleet baseline `0241c1` (`vout_max_v` within
  8 uV; `vout_min_v` identical except TT/27 C, +0.026 V, and SF/-40 C, +0.015 V, the known flat
  0.8-slope crossing) and the `icmr` 40 dB edges match record `566b9a5` exactly.

## Closed-loop small-step bench: AC phase margin cross-check (issue #86)

The AC bench reads phase margin at a DC-servo loop break; nothing else
checked it against the real unity-gain connection. `opamp_tran_step.spice.tmpl`
is the independent second bench: the same follower wiring, `ibias` and
CL = 2 pF as `opamp_tran_sr.klt.spice.tmpl`, driven by a **+-20 mV (40 mV) rising
step about VDD/2** (linear regime, no slewing), as a `klt sim` circuit body
like icmr/cmrr. Reported per (corner, temperature):

- **overshoot %** = (peak - settled) / (settled - initial step level);
- **1 % settling time** = last exit from a +-1 % (of the 40 mV step) band
  around the settled level, from the edge midpoint. The band is centred on
  the ideal level plus the follower's static offset (sampled before the edge
  by a track-then-hold node), so offset is not mistaken for settling error.

Overshoot and settling are derived in `step_metrics` in `bin/pvt_sweep.py`
from raw `.meas` levels/crossings. A run that is missing a quantity, shows no
step, is outside the band at the 4 us window end, or has inconsistent
crossings **fails** (listed in the record's `errors`, absent from the CSV) --
it is never reported as 0 % / 0 ns. A monotonic (overdamped) response is a real
0 % overshoot.

```bash
python3 sim/opamp-characterization/bin/pvt_sweep.py --analyses tran_step   # whole 5x3 grid = ONE klt batch request
```

Like icmr/cmrr there is no local ngspice loop; a failed batch submit is an
error, not a fallback. The record gets `<id>-tran-step.csv` plus, when an AC
reference exists (this run's `ac` analysis, else the newest earlier committed
`-ac.csv` whose `dut` identity is verified and equal to this run's DUT hash;
legacy identity-unverified or different-DUT records are never used and the
reason is recorded as `unavailable_reasons`/`skipped_candidates`; points match
on process, temperature and supply, and missing/duplicate/ambiguous points are
reported, not counted as agreement), a `tran_step_pm_crosscheck` object: for each point the AC phase margin, the
overshoot a standard second-order unity-feedback loop with that PM would show
(`pm_to_overshoot_pct`), the measured overshoot, and the difference, flagged
when it exceeds **5 percentage points** (`STEP_PM_TOL_PP`). It is a
consistency report only; no spec target is edited or gated by it. The
second-order model ignores the third pole / RHP zero, so small systematic
differences are expected; a large one means the AC loop break and the real
follower disagree.

### Status of the PVT record

Full 5x3 PVT grid recorded as `20261009-180955-8473615-5e318a` (one `klt sim`
batch request on the fleet; 15 / 15 points, 0 failed). AC reference:
`20261001-074923-c317ff9-ac.csv`. All 15 points agree with the AC phase margin
within the 5 pp tolerance (max |delta| 0.66 pp); the measured overshoot sits
slightly below the second-order estimate at nearly every point, as expected from
the ignored third pole / RHP zero. Worst measured overshoot 4.87 % (sf, 27 C);
worst 1 % settling 40.5 ns (ss, 125 C). Report only; no spec target edited.

| corner | T (C) | AC PM (deg) | implied OS (%) | measured OS (%) | delta (pp) | 1% settle (ns) |
|---|---|---|---|---|---|---|
| tt | -40 | 67.5 | 2.95 | 2.83 | -0.13 | 27.3 |
| tt | 27 | 65.4 | 4.40 | 3.93 | -0.46 | 31.7 |
| tt | 125 | 64.3 | 5.26 | 4.67 | -0.60 | 38.1 |
| ff | -40 | 68.4 | 2.36 | 2.35 | -0.01 | 25.6 |
| ff | 27 | 66.0 | 4.01 | 3.60 | -0.41 | 30.4 |
| ff | 125 | 64.1 | 5.41 | 4.75 | -0.65 | 36.9 |
| ss | -40 | 66.3 | 3.80 | 3.69 | -0.11 | 31.2 |
| ss | 27 | 64.6 | 5.00 | 4.57 | -0.43 | 34.8 |
| ss | 125 | 64.6 | 5.05 | 4.61 | -0.44 | 40.5 |
| sf | -40 | 65.4 | 4.42 | 3.95 | -0.47 | 27.3 |
| sf | 27 | 63.9 | 5.53 | 4.87 | -0.66 | 31.3 |
| sf | 125 | 64.1 | 5.37 | 4.78 | -0.59 | 36.8 |
| fs | -40 | 68.8 | 2.09 | 2.20 | +0.11 | 27.5 |
| fs | 27 | 66.5 | 3.60 | 3.30 | -0.29 | 32.5 |
| fs | 125 | 64.6 | 4.99 | 4.44 | -0.56 | 39.5 |

### Grid-legal canonical widths (issue #120, DR-013)

[`DR-013`](../../spec/decision-records/DR-013-grid-legal-mos-widths.md) moves
`XM3`/`XM4`/`XM6` 4.634 -> 4.635 um and `XMB1`/`XM5`/`XM7` 7.819 -> 7.820 um
(the 0.005 um manufacturing grid), superseding only those DR-007 width
numbers. Fleet records on the new canonical netlist (DUT `sha256:e954d17d...`,
paired supplies, 0 failed units, jobs listed in each record's `klt_jobs[]`):

- `20261011-140526-04489d4-7e5893` -- `pvt_sweep.py --fleet --backend batch
  --analyses ac,tran_sr,dc_swing`, 45/45. Every binding corner is unchanged
  from the DR-007-width baseline `20261010-103340-ba1dfa8-0241c1`: gain 61.64 dB
  @ FS/125, GBW 17.92 MHz @ SS/125, PM 63.94 deg @ SF/27, SR rise/fall
  19.88/11.03 V/us @ SS/-40, swing 0.9485 Vpp @ SS/-40, Pq 131.9 uW @ FF/125.
  Non-binding FS swing points show +/-0.02 V `vout_min` jitter (see DR-013).
- `20261011-141126-04489d4-b4ac6f` -- `pvt_sweep.py --backend batch --analyses
  icmr,cmrr,tran_step`, 60/60 (ICMR width 0.4519 V @ SS/-40; CMRR@100 Hz worst
  55.11 / 69.34 dB mid / window; overshoot 4.87 % @ SF/27; settle 40.5 ns).

## What this experiment does not do

- **Does not touch `spec/target-spec.md` or the gap-to-T1 tracker
  (issue #3)** — per this issue's explicit scope, this PR commits raw
  testbenches and results only; reconciling the six rows above against the
  spec table (updating `[P]` estimates, binding-corner columns, or Status
  cells) is a follow-on issue.
- **Does not measure input-referred offset** (still `[TBD]`; mismatch Monte
  Carlo, issue #52) and **does not reconcile the spec**: ICMR and CMRR are now
  measured (see "ICMR and CMRR (issue #53)") and PSRR/noise are benched (issue
  #54), but `spec/target-spec.md` is untouched; reconciling those rows is a
  follow-on issue. The ICMR figure is a CMRR-degradation (40 dB) range, not a
  device-saturation one.
- **Does not diagnose the fall-slew-rate collapse's root cause** beyond the
  qualitative hypothesis in "Slew rate" above (a fixed-current, non-signal
  -modulated `M7` sink) — a dedicated bench probing `M7`'s actual bias
  current vs. corner directly (rather than inferring it from the output
  transient) would be needed to confirm that hypothesis, and is a natural
  follow-up issue.
- **Does not cross the corner/temperature grid with a full 3-point supply
  sweep** — `VDD` is tied to process corner per "Supply voltage per corner"
  above, not independently swept at every corner.
- **Does not run layout, DRC, LVS, or post-layout simulation** — gated on
  layout, which does not exist yet (gap-to-T1 tracker items 2–4/7).

## Sources

- `design/netlist/opamp_core.spice`, `design/opamp_core.sch` (issue #13 /
  PR #15) — the netlist under test.
- [`DR-002`](../../spec/decision-records/DR-002-device-sizing.md) (issue #13,
  status `proposed`) — every hand estimate this experiment checks against.
- [`DR-001`](../../spec/decision-records/DR-001-topology-and-cl.md) — `CL = 2 pF`.
- `spec/target-spec.md` §2 — the six `[P]` rows and their predicted binding
  corners this experiment confirms or contradicts.
- [`../gm-id-characterization/pdk.json`](../gm-id-characterization/pdk.json),
  [`../gm-id-characterization/corners/model-files.json`](../gm-id-characterization/corners/model-files.json)
  (issue #6 / PR #7) — the pinned PDK and the confirmed 5-corner MOS
  model-file resolution this experiment reuses directly.
