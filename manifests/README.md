# Block manifest and tier-verdict record

This directory holds this block's `klt signoff` input and its committed
output — the machine-readable replacement for a hand-maintained
gap-to-T1 checklist. The gap-to-T1 tracker ([#3](https://github.com/2AMLogic/sky130-opamp/issues/3))
points here as the **verdict of record**; the fleet roll-up
([2AMLogic/2am#956](https://github.com/2AMLogic/2am/issues/956)) consumes
the block manifest, and `block: sky130-opamp` is how this block's row is
identified there.

## Files

- **`sky130-opamp.json`** — the block manifest: this block's identity and
  kind, plus per-T1-item evidence citations for
  [`klt signoff --manifest`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/cli/signoff.md).
  - `kind: analog` is confirmed against the block, not taken from the
    filing issue: a two-stage Miller-compensated operational amplifier,
    no digital or mixed-signal partition (see the tracker's "Block kind"
    section and `design/`).
  - `evidence` holds citations for items 9 and 10 (issue
    [#223](https://github.com/2AMLogic/sky130-opamp/issues/223)), 8 (issue
    [#43](https://github.com/2AMLogic/sky130-opamp/issues/43)), 1 (issue
    [#55](https://github.com/2AMLogic/sky130-opamp/issues/55)), 2, 3, 4, 11
    (issue [#222](https://github.com/2AMLogic/sky130-opamp/issues/222)), 7
    (issue [#247](https://github.com/2AMLogic/sky130-opamp/issues/247)) and 5
    (issue [#246](https://github.com/2AMLogic/sky130-opamp/issues/246); a list
    of citations plus the top-level `spec_rows."5"` row set). Item 6 is the only
    uncited T1 item. Each item's citation — and, for item 6, the reason it stays
    uncited — is recorded per item:
    - **Item 1 (design sources)** cites
      [`design/netlist/opamp_core.sources.evidence.json`](../design/netlist/opamp_core.sources.evidence.json)
      — a generic envelope (`"t1_item": 1`) whose `provenance.input` is
      [`design/netlist/opamp_core.pair.json`](../design/netlist/opamp_core.pair.json),
      a record pinning the sha256 of `design/opamp_core.sch` and
      `design/netlist/opamp_core.spice`. The real gate is
      [`.github/workflows/design-sources.yml`](../.github/workflows/design-sources.yml):
      `design/bin/netlist_check.py` re-runs headless xschem and fails when the
      regenerated netlist differs from the committed one (or the pair record is
      stale), with negative controls in `design/bin/test_netlist_check.py`.
      Under the pinned klt 0.7.0 this generic citation grades item 1 `met`.
      (Historical: klt 0.5.0 rendered a generic item-1 citation
      `wrong_kind`, which is why the pin was first raised to 0.7.0.) Like item 8,
      `klt signoff` never re-hashes the cited input
      ([klayout-tools#2196](https://github.com/2AMLogic/klayout-tools/issues/2196)),
      so `signoff.yml`'s re-hash step plus the design-sources workflow are the
      real freshness gates; a tool-produced envelope for this item is requested
      in [klayout-tools#2844](https://github.com/2AMLogic/klayout-tools/issues/2844).
      To refresh after a design change: regenerate the netlist (design/README.md),
      run `python3 design/bin/netlist_check.py --write-record`, copy the new
      record hash into the envelope's `provenance.input.content_hash` and the
      manifest's item-1 `content_hash`, then regenerate the signoff record.
    - **Item 8 (characterization report)** cites
      [`sim/opamp-characterization/records/20261009-103006-566b9a5.characterization.json`](../sim/opamp-characterization/records/20261009-103006-566b9a5.characterization.json)
      — a **generic evidence envelope** (`"kind": "generic"`,
      [klayout-tools#1152](https://github.com/2AMLogic/klayout-tools/issues/1152))
      wrapping the committed ICMR/CMRR characterization record
      [`20261009-103006-566b9a5.md`](../sim/opamp-characterization/records/20261009-103006-566b9a5.md)
      (issue #53; it carries the six earlier rows forward from record
      `20261001-074923-c317ff9`).
      Generic evidence is currently cited on items 1, 8, 9 and 10,
      and nowhere else. Item 8's checklist text names no `klt` verb, so it
      is reachable with no layout and no `klt sim` port. (Historical, klt
      0.5.0: item 8 was the only item accepting generic evidence; that no
      longer describes the pinned 0.7.0, which grades the item-1 generic
      citation `met`. Re-check the pinned klt's behavior for an item before
      citing generic evidence on it.)
      **Read that envelope's `summary`, not just the `met` row**: `klt
      signoff` grades item 8 on the envelope's `status` alone and cannot
      check coverage, so the coverage disclosure (8 of
      `spec/target-spec.md` §2's 12 rows characterized, 4 uncharacterized
      and named, 2 of the characterized 6 measuring below target at their
      binding corner) lives in that `summary` field and is
      claimant-enforced — the same discipline item 3's DRC-coverage and
      item 4's power-connectivity caveats already carry. The `summary`
      is quoted in `sky130-opamp.signoff.json`'s citation block under
      klt 0.7.0 (`artifact_binding.summary`); the envelope file remains
      the source.
    - **Items 2, 3, 4 and 11 (assembled core layout)** cite the tool-produced
      envelopes of [`layout/opamp_core/`](../layout/opamp_core/README.md)
      (issue [#222](https://github.com/2AMLogic/sky130-opamp/issues/222)), all
      pinned to the stream's `provenance.input.content_hash`
      (`opamp_core.gds`): item 2 cites `extract.json` (`klt extract`), item 3
      `drc.json` (`klt drc`), item 4 `lvs.json` (`klt lvs` against
      `opamp_core.ref.spice`, the whole 10-device netlist), and item 11 the
      compound set `erc.json` + `lvs.json` (`klt erc` on
      [`erc-spec.json`](../layout/opamp_core/erc-spec.json)). Verdicts come
      from `klt signoff`; nothing is hand-marked. The stream is the klt 0.10.9
      rebuild (#569), re-routed for #573. What each verdict does and does
      not say:
      - **Item 3 is `unmet` / `partial_coverage`** (it was `met` on the klt
        0.7.0 stream). `drc.json` is `clean_partial`: 0 violations, and
        `coverage.skipped` holds one entry, `drc.unmodeled_family:["capm"]`,
        10 MiM-cap rules klt's deck does not transcribe. The PDK's own KLayout
        decks cover them in
        [`capm-drc.json`](../layout/opamp_core/capm-drc/capm-drc.json) and,
        since the `vdd` re-route of #573, report **0 `capm` violations** (the
        stream before it had 3 `capm.10`). That closes the violation, not the
        coverage gap: the item stays `unmet` because klt's own deck does not
        check the family. Magic `drc(full)` passes
        (`magic-signoff/magic.json`, `drc_total` 0); it does not check
        `capm.10`. The deck holes `layout/README.md` names otherwise stand,
        and the KLayout deck's `licon.7` (2) and `m3.3ab` (1) findings are
        recorded, not adjudicated.
      - **Item 4**: `power_connectivity.status` is `unchecked` (the
        `subckt-call` reference carries its own supply pins, so they take
        part in the ordinary compare) and `body_verification.status` is
        `verified` (8 devices inspected, no findings), both as reported in
        `lvs.json`. netgen on the Magic extraction matches circuits with
        equivalent pin lists (`magic-signoff/netgen.out`).
      - **Item 11**: `vdd` and `vss` each resolve to one island with zero
        unlabelled conductor on their owned roles (`met1`, `met4`); the
        n-well tap tie (`nwell_tap_vdd`, the dedicated `tap` layer under
        `nsdm`, both wells) is checked with zero `erc.missing_tie`;
        `erc_coverage.skipped` is empty. **The p-substrate tie is not
        graded**: the stream draws no pwell, so it is disclosed
        (`ties_disclosure.undeclared_classes`, `p-substrate`) rather than
        declared; the signoff citation carries it as
        `disclosed_undeclared_tie_classes`. The declaration was
        negative-controlled: pointing the tie at `vss` reports
        `erc.missing_tie`.
    - **Item 7 (post-layout)** is `unmet` / `stale_evidence` since the #569
      rebuild; the rest of this entry describes the previous layout. The
      re-run on the re-routed stream (#573) was refused by the batch fleet
      (`batch_no_capacity`, 2am#9936), so the citation is unchanged. It cites
      the `klt pex` report
      [`20261027-pex-opamp_core.pex.json`](../sim/opamp-characterization/records/20261027-pex-opamp_core.pex.json)
      (issue [#247](https://github.com/2AMLogic/sky130-opamp/issues/247)): 150
      `delta[]` rows (10 measurements x 15 PVT points), all `pass`, run with
      `--measure-command` over `sim/opamp-characterization/bin/pex_measure.py`
      (it drives `pvt_sweep.py --fleet --backend batch`; records
      `20261027-011621-653a541-9c077d` schematic leg, `20261027-012720-653a541-83f9a1`
      extracted leg). Rows: DC gain, GBW, phase margin, quiescent power, rise/fall
      slew, output swing (`vpp_v`), ICMR low/high/width. What the `met` does and
      does not say:
      - **`body_bias.status` is `biased`** (0 unbiased devices, 0 unbiased nets), so
        the extracted numbers are comparable to the schematic leg.
      - **`extraction.model` limits** (quoted from the report): quasi-static, one
        frequency-independent R and C per net, lumped star resistance (no
        `--distributed-rc`), vertical-overlap coupling only (no lateral
        coupling: no `--critical-net` was named), no fringe shielding, substrate
        tied through 1e12 ohm. The citation is no evidence about frequency-dependent
        or lateral-coupling effects.
      - **Largest delta per row** (schematic -> extracted): gain +2.24 % (FS/-40 C),
        GBW -3.11 % (SS/-40 C), phase margin +4.11 % (SF/-40 C), Pq +3.68 %
        (SF/-40 C), rise slew +1.05 %, fall slew -9.57 % (SS/-40 C), output swing
        -5.92 % (SS/-40 C), ICMR low -1.21 %, ICMR high -9.05 % and ICMR width
        -17.10 % (SF/-40 C). `met` is the tool's grading that the run completed with
        a biased netlist; it is **not** a claim that every row stays within its spec
        target after extraction. Spec rows are not re-graded or loosened here; the
        extracted ICMR window (0.586 V narrowest) must be read against the target
        window in `spec/target-spec.md`.
      - **Attribution (device-only split).** The rerun
        [`20261030-pex-opamp_core-device-only.pex.json`](../sim/opamp-characterization/records/20261030-pex-opamp_core-device-only.pex.json)
        (`klt pex --device-only-leg`, same layout, same `--measure-command`; 150
        rows, all with `representation_delta_pct` and `parasitic_delta_pct`; records
        `20261030-231341-26b1547-72e42c` schematic, `20261030-233051-26b1547-d56adc`
        extracted, `20261030-234100-26b1547-66bd4e` device-only, all on the batch
        fleet) re-measures the same layout on a third, parasitic-free netlist (same
        fingered devices and AS/AD/PS/PD, no R/C). Its schematic and extracted
        totals reproduce the figures above. `model_mismatch` still stands (35 vs 10
        instances, `res_high_po` vs `res_high_po_1p41`), so the split is: at each
        row's worst-total corner, representation / parasitic (percent, of the total):
        ICMR width -17.10 (SF/-40 C) = -15.80 / -1.55; ICMR high -9.05 (SF/-40 C) =
        -8.47 / -0.64; fall slew -9.57 (SS/-40 C) = -2.41 / -7.34; output swing
        -5.92 (SS/-40 C) = -5.05 / -0.92; GBW -3.11 (SS/-40 C) = -2.31 / -0.82; phase
        margin +4.11 (SF/-40 C) = -0.12 / +4.23; Pq +3.68 (SF/-40 C) = -0.01 / +3.69;
        ICMR low -1.21 (FF/27 C) is representation-dominated
        (-1.43 / +0.22). **Finding:** the ICMR window and output-swing
        deltas are device representation, not R/C; the phase-margin and Pq deltas
        are parasitic; fall slew is mostly parasitic (-7.34 of -9.57) with a
        representation share; gain is representation (+2.22 of +2.24 at FS/-40 C).
        At SF/125 C the ICMR width terms are opposite-signed (+18.35 / -11.17), so the
        attribution is a worst-corner statement. This split does not separate
        fingering from the resistor model, and `--flatten-schematic` was not run.
      - Negative control: `tests/test_pex_measure.py` feeds the wrapper the same
        campaign record on both sides and asserts zero delta on every row, then
        perturbs one side and asserts the delta appears (and that a missing point
        stays an error row, never zero). That covers the measurement path; the
        delta arithmetic is `klt pex`'s own.
    - **Item 5 (corner verification vs a ratified spec)** cites **eight
      `klt sim` envelopes** of one batch-fleet campaign, record
      [`20261113-150556-60489db-8101bf`](../sim/opamp-characterization/records/20261113-150556-60489db-8101bf.json)
      (issue [#246](https://github.com/2AMLogic/sky130-opamp/issues/246)), with
      the item 5 row set declared under the manifest's top-level
      `spec_rows."5"`. `spec/target-spec.md` is **RATIFIED (partial)** (DR-003,
      [#26](https://github.com/2AMLogic/sky130-opamp/issues/26)), so that gate
      has cleared, and item 5's kind restriction to a `sim` envelope is now
      satisfied by the tool's own output rather than by this repo's harness
      records. Historical (measured 2026-10-01 under klt 0.5.0, the pin at that
      time): citing the harness record `20261001-074923-c317ff9.json` on item 5
      rendered `unmet` / **`unrecognized_envelope`** — that record carries no
      `schema_version`, `status` or `provenance`, so it is not a `klt` envelope
      of any kind. What the current citation does and does not say:
      - **The envelopes grade the spec, not just the simulation.** Each
        measurement that corresponds to a ratified row carries that row's
        **unchanged** bound as a klt `limits` pair plus a `spec_row` tag, so the
        envelope itself records per-corner pass/fail and the binding corner
        (`measurements[].worst_case.corner_id`), and `klt signoff` **derives**
        the row coverage from the envelope instead of taking the manifest's
        word: the record's `detail.row_sources` reads `derived` for every
        covered row. Negative control, run against this manifest: adding a row
        to a citation's `rows` that its envelope does not grade puts that row in
        `detail.uncovered_rows` (here on top of the existing `check_failed`
        reason, which a failing citation keeps) — so the coverage really is
        checked against the envelope and not asserted. Every bound is traced to `DR-003`'s per-row
        ratification in the `ITEM5` block of
        [`bin/pvt_sweep.py`](../sim/opamp-characterization/bin/pvt_sweep.py),
        and `tests/test_pvt_sweep.py` asserts each one equals the ratified
        value — the no-relaxation guard `CLAUDE.md` requires.
      - **Item 5 is `unmet` / `check_failed`, and that is the finding, not a
        tooling failure.** `detail.failed_rows` is `["output_swing",
        "quiescent_power", "slew_rate"]` — but the three rows are not the same
        kind of result. **Slew rate is a design miss** and binds at **SS / −40
        °C**, where the 80 %–20 % fall transit measures **11.04 V/µs** against
        the ratified 20 V/µs (the rise edge is also under, at 19.88 V/µs —
        `DR-003` ratified *both* edges against that bound and itself called a
        19.69 V/µs rise "marginally under"). **Output swing is a design miss
        too**, graded natively since klt 0.10.0 (issue
        [#358](https://github.com/2AMLogic/sky130-opamp/issues/358)): the
        unity-buffer run spans **0.943 Vpp at SS / −40 °C / 1.62 V** against
        the ratified 1.392 Vpp, its low edge sits above 0.072 V at 11 of 15
        corners (worst 0.276 V at FS / −40 °C) and its high edge below 1.464 V
        at 6 (worst 1.203 V at SS / −40 °C); 3 corners pass all three bounds.
        **Quiescent power fails only under this pass's own zero-tolerance
        reading of an `≈` row** — see the next bullet. No threshold was
        loosened to make any of them pass.
      - **The quiescent-power `max` of 65.0 µA is a zero-tolerance reading of an
        `≈` row, and the ratified spec currently disposes of the same numbers
        the other way.** The bound's binding corner is
        **FF / 125 °C / 1.98 V**, where Iq measures **66.63 µA** against 65.0 µA
        (131.92 µW vs the ratified ≈ 128.7 µW). But `spec/target-spec.md`'s row
        calls that very measurement "**confirmed on both PVT grids** at
        unchanged bias currents" at **+2.5%** vs. the `DR-002` estimate, and its
        status column reads "measured"; `DR-003` recorded the measured deltas as
        facts and then said explicitly that "this record does **not** convert
        them into a ratification tolerance". Grading the row at exactly 65.0 µA
        is therefore a conservative reading *this pass chose*, not a number the
        spec states — the same kind of undecided graded quantity that keeps
        input-referred noise a declared gap
        ([#274](https://github.com/2AMLogic/sky130-opamp/issues/274)). Under
        that reading the row fails at **13 of the 15 points**, not only at the
        binding corner: **nominal TT / 27 °C included (65.745 µA, 118.34 µW
        against the ≈ 117.0 µW figure)**, with only SS / −40 °C (64.243 µA) and
        SS / 27 °C (64.736 µA) passing. One point shows the reading's edge
        plainly — **SS / 125 °C / 1.62 V fails at 65.148 µA while drawing
        105.54 µW**, below *both* ratified power figures: the row ratifies no
        figure at 1.62 V, and grading it as a current supplies one. So this
        record reports the row as failing **under the stated reading** and
        claims no design verdict for it; reconciling the spec row with the
        grading is a `spec/` decision, not an agent's call
        ([#277](https://github.com/2AMLogic/sky130-opamp/issues/277) carries the
        options).
      - **Four ratified rows pass at every corner of the 15-point grid**:
        open-loop DC gain (worst **61.64 dB @ FS / 125 °C**, bound ≥ 60 dB), GBW
        (worst **17.92 MHz @ SS / 125 °C**, bound ≈ 16 MHz), phase margin (worst
        **63.91° @ SF / 27 °C**, bound ≥ 60°) and input common-mode range (the
        40 dB window contains the ratified 0.888–1.024 V at all 15 points; the
        binding edge is the lowest high edge, **1.1686 V @ SS / −40 °C**).
      - **Which envelope covers which row.** `…-ac` grades gain, GBW and phase
        margin; `…-ac-iq` grades quiescent power; `…-tran-sr` grades slew rate
        (both edges); and the five `…-icmr-<corner>` envelopes grade the input
        common-mode range. The ICMR bench is one request **per process corner**
        by construction — its `.meas` cards need a literal mid-supply, and a
        9-unit grouped request stalled on the fleet (see that bench's README) —
        so its five envelopes together cover the same 15 points. Output swing
        is graded by a ninth envelope, the `…-dc-swing` response of campaign
        `20261223-184343-56ebede1-329804` (issue
        [#358](https://github.com/2AMLogic/sky130-opamp/issues/358)), on the
        same DUT snapshot; see below. CMRR is graded by two more, the
        `…-cmrr-mid` and `…-cmrr-window` responses of campaign
        `20261223-182940-d9e5d466-9f43a0` (DR-008's ratification, issue
        [#361](https://github.com/2AMLogic/sky130-opamp/issues/361)); see below.
      - **Quiescent power is graded as a current, on purpose.** A klt `limits`
        bound is one number across every corner of a request, and the supply
        axis moves with the process corner. The ratified row names two power
        figures — ≈ 128.7 µW at 1.98 V and ≈ 117.0 µW at 1.80 V — which are the
        *same* current (128.7 µW / 1.98 V = 117.0 µW / 1.80 V = 65.0 µA), and
        the row's own text says `I_Q = 65 µA` "is exactly what the row's '≈'
        estimate encodes". Grading Iq is therefore the only single bound that
        reproduces both ratified figures exactly; `pq_w` is reported alongside,
        ungraded, so the envelope still carries the power number.
      - **Output swing's evidence** is the `…-dc-swing` envelope of campaign
        [`20261223-184343-56ebede1-329804`](../sim/opamp-characterization/records/20261223-184343-56ebede1-329804.json),
        cited with `rows: ["output_swing"]`: three `measurements[].slope_band`
        entries (low edge, high edge, span) carrying the ratified limits and a
        `spec_row` tag at all 15 corners, produced on the batch fleet at
        `runner_compatibility: match` (client klt 0.10.9, runner 0.10.0, job
        `klt-sim-97e9e8848b7a`) on the same DUT snapshot and toolchain
        (open_pdks `f6eeac7d`, ngspice 47) as the eight envelopes above. Its
        `-dc-swing.csv` reproduces the campaign of record's bit-for-bit, and
        the record's `spec_row_grading.swing_convention` block states the
        native rule against `swing_row()` at every corner: within 1.199 sweep
        steps on either edge and 1.996 in span. Until klt 0.10.0 the row was an
        expressibility gap
        ([klayout-tools#5518](https://github.com/2AMLogic/klayout-tools/issues/5518),
        filed under the friction protocol): measured by the `…-dc-swing`
        waveform and CSV, graded by no envelope.
      - **CMRR's evidence** is the envelope pair of campaign
        [`20261223-182940-d9e5d466-9f43a0`](../sim/opamp-characterization/records/20261223-182940-d9e5d466-9f43a0.json),
        [`…-cmrr-mid.klt.json`](envelopes/20261223-182940-d9e5d466-9f43a0-cmrr-mid.klt.json)
        and
        [`…-cmrr-window.klt.json`](envelopes/20261223-182940-d9e5d466-9f43a0-cmrr-window.klt.json),
        each cited with `rows: ["cmrr"]`: two `param=` cards per corner,
        `cmrr_1hz_db` and `cmrr_1khz_db`, carrying `limits.min` 50 and a
        `spec_row` tag at all 45 Cartesian tuples of its common-mode point
        (TT/FF/SS/SF/FS × −40/27/125 °C × 1.62/1.80/1.98 V). Both passed 45 of
        45 units on the DR-013 DUT (`sha256:e954d17d…`); the graded minima are
        51.37 dB at FS / −40 °C / 1.62 V mid-rail and 62.17 dB at
        SF / −40 °C / 1.62 V at the 0.956 V window centre. They were produced
        on the batch fleet (runner klt 0.10.0, jobs `klt-sim-8ac55b8c0d87`
        and `klt-sim-7875c16b43e0`) on the same open_pdks `f6eeac7d` /
        ngspice 47 toolchain as the envelopes above, so `cmrr` is listed
        under the pinned-reproduction gap with them. DR-008's target was
        **proposed** when the pair was committed (PR #557) and is
        **ratified** by the separate ratification PR that cites it, issue
        [#361](https://github.com/2AMLogic/sky130-opamp/issues/361). The row
        is nominal-device and pre-layout: no CMRR mismatch campaign has been
        run, so CMRR stays an open item 6 evidence gap.
      - **Four spec-row gaps keep the item unmet independently of the three
        failures** (the record's fifth declared gap,
        `item5_pinned_reproduction`, is the toolchain one, not a spec row), each with its reason and issue in `spec_rows."5"` and quoted
        in the record's `detail.declared_gaps`: **input-referred noise** (thermal-floor compliance remains open.
        The November sampled-minimum diagnostic measured 4 of 15 within
        30 nV/√Hz, with the worst at 47.25 nV/√Hz. Source decomposition
        found the proxy outside a 0.5 dB accuracy budget at ten corners.
        See [DR-018](../spec/decision-records/DR-018-noise-graded-quantity.md));
        **PSRR** and **area** (`[TBD]`, no ratified bound); and
        **input-referred offset** (its target is *proposed* by `DR-009`, not
        ratified, so there is no ratified bound to grade, and its evidence is
        a Monte Carlo campaign, which is item 6, not a corner envelope).
        **CMRR was the fifth spec-row gap** until DR-008's ratification PR
        ([#361](https://github.com/2AMLogic/sky130-opamp/issues/361)) dropped
        it and cited the envelope pair in the same change: a citation naming a
        `gap` row grades `invalid_evidence`, so the gap and the citations
        had to land together.
      - **This campaign reproduces the canonical DR-013 figures.** It ran on the
        batch fleet at `runner_compatibility: match` (klt 0.9.0 both sides, nine
        job ids in the record's `klt_jobs[].remote`), on the same DUT snapshot,
        against the earlier canonical campaigns
        `20261011-140526-04489d4-7e5893` and `20261011-141126-04489d4-b4ac6f`
        (which ran on the fleet's then-ngspice-46): gain, Iq, Pq and all three
        ICMR columns agree **exactly**, and the worst disagreement anywhere is
        **8.5e-4 relative** on the fall slew rate at SS / −40 °C. The record
        also carries a `spec_row_grading` block that cross-checks every klt
        `param=` card against the Python column the harness computes from the
        same response (`klt_vs_python_agrees: true`, worst 2.7e-4 relative —
        the 6-significant-figure print floor), so a silently-ignored request
        option would show up as a disagreement.
    - **Item 6 (Monte Carlo)**: uncited. The offset row now has measured
      mismatch Monte Carlo data (issue #85, N = 300 per corner, sigma about
      8.4-8.7 mV at 27 C / 1.8 V, open-loop; record
      [`campaign-20261009-offset-mc300.md`](../sim/offset-capability/records/campaign-20261009-offset-mc300.md))
      and a numeric target (sigma <= 0.275 mV) **proposed** by
      [DR-009](../spec/decision-records/DR-009-offset-target.md). The row is
      **OPEN**: DR-009 is not ratified, and the measurement does not meet
      the proposed target. Those are `klt sim` and campaign records, not
      the `klt yield` report the item's checklist text names as its
      machine-checkable evidence, so the remaining item-6 gap is an
      evidence-kind one: no `klt yield` report (and no item-6 citation)
      exists. Matching and any other statistical rows are not covered by
      that campaign. CMRR is one of them: its floor is ratified (DR-008,
      issue #361) as a nominal-device, pre-layout figure, and no CMRR
      mismatch campaign has been run, so the mismatch-inclusive margin
      against 50 dB is unknown.
    - **Items 9 and 10 (attested inventories)** cite generic envelopes
      produced by `klt signoff --attest N --inventory
      manifests/inventory/itemN.json` (issue
      [#223](https://github.com/2AMLogic/sky130-opamp/issues/223), design
      in [DR-014](../spec/decision-records/DR-014-t1-attestation-inventories.md)),
      committed as
      [`envelopes/item9.attest.json`](envelopes/item9.attest.json) and
      [`envelopes/item10.attest.json`](envelopes/item10.attest.json).
      Items 9 and 10 have *no* kind restriction at all, so any passing
      envelope would mechanically green them; that is why they are cited
      only on a tool-produced envelope derived from a versioned inventory.
      The tool hashes the inventory and its content-hashed entries, checks
      presence-only entries, and runs the declared PDK-free checks. Item 9's
      cold start runs the harness unit tests. The bench READMEs document the
      full ngspice sweeps and sit outside item 9's hash list (DR-014, issue
      [#552](https://github.com/2AMLogic/sky130-opamp/issues/552)). The item 10
      `hygiene` entries check the three README paths for presence. Item 10
      also runs the unit suite, which checks selected result links and a
      summary count in the offset README. The sweep commands can still
      drift without failing either attestation. CI re-runs `klt signoff
      --attest N --inventory ... --check <envelope>` per envelope (exit 3 =
      drift): edit an inventoried file and regenerate the envelope in the
      same PR. The klt pin moved to 0.10.9 (from 0.8.0, where `--attest` first
      shipped) because `measurements[].slope_band`, which grades the
      output-swing row, first shipped in 0.10.0 (issue #358).
- **`design-evidence-tiers.md`** — the T1-T4 checklist the grader
  parses. Vendored **byte-identical** from
  [`2AMLogic/klayout-tools@31a3e3c`](https://github.com/2AMLogic/klayout-tools/blob/31a3e3c41c08bbd58719e0b99a3b6d19beb9be63/docs/design-evidence-tiers.md)
  `docs/design-evidence-tiers.md` (2026-09-21; upstream is
  [MIT-licensed](https://github.com/2AMLogic/klayout-tools/blob/main/LICENSE)
  — this repo's Apache-2.0 `LICENSE` does not relicense the vendored
  copy). Historical (klt 0.5.0): that
  release bundled a copy that predated checklist item 11 ("Power
  delivery (structural)",
  [klayout-tools#2025](https://github.com/2AMLogic/klayout-tools/issues/2025),
  2026-09-17) — passing `--tiers-doc` at this vendored copy is how the
  report renders the 11-item checklist, including item 11's row. When
  upstream moves, re-vendor the doc and regenerate the record in the
  same PR; the report's `source_doc` field pins which file graded this
  block.
- **`sky130-opamp.signoff.json`** — **the verdict of record**: committed
  output of the regeneration command below. Never hand-edit it.

## Regenerate (cold start)

```console
pip install klayout-tools==0.10.9       # provides the `klt` command
klt signoff --manifest manifests/sky130-opamp.json \
            --tiers-doc manifests/design-evidence-tiers.md \
            --format json > manifests/sky130-opamp.signoff.json
```

`klt signoff --manifest` exits `3` when at least one T1 item is `unmet`
(a valid, clean run — `unmet` with a per-item `reason` is exactly the
honest machine-readable statement of the gap) and `0` when every item is
`met`. Any change that affects the verdict — new evidence, a manifest
edit, a vendored-doc bump, a `klt` version-pin bump — regenerates and
commits the record in the same PR.

## Freshness is CI-enforced

[`.github/workflows/signoff.yml`](../.github/workflows/signoff.yml)
re-runs the regeneration command on every push and byte-compares the
fresh output against the committed record, so a manifest citing an
artifact that has since changed fails the build rather than rotting.

That same workflow carries a second, repo-side step — **"Re-hash every
generic envelope's cited artifact"** — because `klt signoff`'s staleness
gate is *nominal* for a generic citation. The gate compares the
manifest's pinned `content_hash` against the envelope's own
**self-declared** `provenance.input.content_hash`; nothing in any
released `klt` ever re-hashes the artifact that string names. Historical
observation, measured 2026-10-01 under klt 0.5.0 (the pin at that time):
corrupting the manifest's pin flips
item 8 to `unmet` / `stale_evidence`, but **appending a line to the
cited `.md` record leaves item 8 `met`**. The committed pin therefore
proves the manifest and the envelope agree with each other, and nothing
about whether either still describes the record on disk.

Upstream tracked this
([klayout-tools#2196](https://github.com/2AMLogic/klayout-tools/issues/2196),
[#2403](https://github.com/2AMLogic/klayout-tools/issues/2403)) and settled
the contract on purpose: a generic envelope that declares
`provenance.input.path` gets an `input_verified` field, but that field is
**disclosure, never grading**. The committed record shows
`input_verified: true` on both generic citations under the pinned 0.7.0.
Whether a given klt release grades a drifted input as `met` is not
re-measured here; the gate does not rely on it, and has to be ours. The CI
step resolves the envelope's `provenance.input.path` (relative to the
envelope's own directory, matching the upstream resolution order), re-hashes
the file, and fails on any mismatch, missing file, or envelope that omits
either `provenance.input.path` or `provenance.input.content_hash`. Verified
to fail on all three, 2026-10-01 (historical).

The check is the stdlib-only
[`design/bin/generic_evidence_check.py`](../design/bin/generic_evidence_check.py)
(unit-tested in `tests/test_generic_evidence_check.py`). `signoff.yml`
and the local simulator-free runner both call it, so there is a single
implementation. Run it locally, with no `klt` needed:

```console
python3 design/bin/generic_evidence_check.py     # exit 0 = fresh, 1 = drift/malformed
python3 design/bin/check_ci.py                   # default gate; includes the above
```

Evidence must live inside the checkout: envelope and artifact paths are
canonicalised (symlinks followed) and any external absolute path, `..`
traversal or symlink that leaves the repository root is rejected as an
item error, since a fresh checkout would lack that file. When the
envelope-relative candidate escapes, the reference is reported invalid
rather than falling back to the repo-relative lookup. Contained symlinks
and internal `..` segments remain valid; dangling links and unreadable
artifacts are reported per item.

It aggregates every item-specific failure (malformed or unreadable
envelope, missing `provenance.input.path`/`content_hash`, unresolvable
file, hash disagreement). It skips well-formed `{"command": [...]}`
entries (non-empty list of strings) and non-generic envelopes. It also
rejects malformed input instead of passing vacuously: a manifest root
that is not an object, a missing `evidence` key (required; the gate is
only ever run on `manifests/sky130-opamp.json`), a non-object `evidence`
(`null`, `[]`, `""`, `false`, ...), and any entry that is not a non-empty
path string, a `{"file": <non-empty str>[, "content_hash": <str>]}`
object, or a `{"command": [...]}` object (including empty or non-string
`file`/`command`, both keys at once, and non-object entries). An empty
`"evidence": {}` is well-formed and passes with `0` checked. The `klt signoff` render-and-byte-compare step
stays separate. On a hash failure, regenerate in the same PR: re-hash the
artifact (`sha256sum`, prefixed `sha256:`), write it into the envelope's
`provenance.input.content_hash` and the manifest's pinned `content_hash`,
then rerun the `klt signoff` regeneration command above.

A third, repo-side step — **"Reject stale layout evidence in the committed
tier verdict"** — covers the mirror case, a *native* `klt` report.
`klt signoff` does re-hash the input such a report names and fills the
citation's `input_verified` from that comparison, but under the pinned 0.10.9
the flag is **graded on one citation only**: item 4's `lvs` citation renders
`unmet` / `stale_evidence` on an explicit `false` (klayout-tools#9705), while
every other native layout citation — items 2, 3, 7 and both parts of item 11 —
keeps its item `met` beside `input_verified: false`. (The pin gate is
a different comparison: a report *re-run* on a moved input records a new
`provenance.input.content_hash`, which the manifest's pin no longer matches,
and that renders `unmet` / `stale_evidence`. When the artifact moves under
an *old* report, envelope and pin still agree and `klt` sees nothing stale.)
Measured twice, each time with the four top-level `inn`/`inp` text labels
swapped in a disposable GDS and only the GDS digest in
`layout/opamp_core/area.json` refreshed (every measured area identical, so
`check_area.py` and `integrator_check.py validate` both pass). 2026-12-21
under klt 0.8.0 at `7b358751`: a fresh `klt signoff` differed from the
committed record in exactly seven `input_verified` flags — items 2, 3, 4, 7
and item 11's primary citation plus both of its parts — and still graded all
five items `met` (9 of 11). 2026-12-23 under klt 0.10.9, on a `.git`-less
export of this tree graded with `--repo-root`: the same seven flags flip,
item 4 renders `unmet` / `stale_evidence`, and items 2, 3, 7 and 11 stay
`met` (8 of 11). In both runs the byte-compare above catches that first
render, but its remedy ("regenerate the record") is the wrong one for this
drift: the regenerated record passes the compare on stale evidence. The new
step is what refuses it.

The check is the stdlib-only
[`design/bin/signoff_input_check.py`](../design/bin/signoff_input_check.py)
(unit-tested in `tests/test_signoff_input_check.py`). It requires
`input_verified: true` — exactly `true`: `false`, `null` and a missing key
all fail — on every native layout citation (`extract`, `drc`, `lvs`, `pex`,
`erc`) that marks a T1 item `met`, including every part of item 11's
compound citation. Each citation's `content_hash` must also match the SHA-256
of the GDS published in [`integrator.json`](integrator.json). A report can
verify against its own input and still describe a different revision or
a sub-block. Item 11 needs that per-part reading: its primary citation
only mirrors the ERC part, so a stale LVS report renders the primary
`input_verified: true` and the item `met`, with the `false` confined to
`citation.parts[]`. Each failure names the item and the offending report
(the part, for item 11) and aggregates in record order. An `unmet` item is
never inspected — a correctly recorded gap is a valid partial T1 result —
and neither are non-layout kinds (`generic` and the `--attest` envelopes
have the steps above). Malformed input fails rather than passing vacuously
(a non-object root, a missing or non-array `items`, a T1 item without an
integer `id` or a string `status`, a `met` item whose `citation` or
`citation.parts` is not an object / non-empty array, or a part without a
string `kind`). `signoff.yml` runs it twice — on the committed record (what
the integrator manifest's `t1_met` is derived from), and on the fresh render
*before* the byte-compare, so a layout author is told to regenerate the
reports rather than the record — and the local runner calls it too; no `klt`
is needed:

```console
python3 design/bin/signoff_input_check.py     # exit 0 = every cited layout input verified against the published GDS
python3 design/bin/check_ci.py                # default gate; includes the above
```

## Current verdict

**Not-T1 — T1 items 1, 2, 4, 8, 9, 10 and 11 met (7 of 11)** as of this record. Items 3 and 7 moved from
`met` to `unmet` with the klt 0.10.9 layout rebuild (#569). Every item's `reason`
is inside [`sky130-opamp.signoff.json`](sky130-opamp.signoff.json):

- **Item 8 (characterization report) — `met`**, on the generic evidence
  envelope described above (`citation.kind: "generic"`,
  `check_status: "pass"`, with the cited record's `content_hash`
  pinned). `met` here means *an aggregated, current characterization
  report exists and states honestly what it measured* — it is **not** a
  spec-compliance claim (that is item 5) and **not** a statement that
  every spec row is characterized (8 of 12 §2 rows are, and the
  envelope's `summary` names the other 4).
- **Item 1 (design sources) — `met`**, on the generic envelope described
  above; backed by the netlist-drift CI job, not by `klt`.
- **Items 2, 4, 11** — `met` on the `layout/opamp_core/` envelopes
  described above, with the caveats there (the p-substrate tie is disclosed,
  not graded).
- **Item 3 (DRC) — `unmet` / `partial_coverage`**: `capm` rules unchecked by
  klt. The PDK's KLayout decks report no `capm` violation since the `vdd`
  re-route (#573); they reported 3 `capm.10` before it.
- **Items 9 and 10** — `met` on the `--attest` envelopes described above
  (inventory-derived, re-checked in CI).
- **Item 7 (post-layout) — `unmet` / `stale_evidence`**: the `klt pex` report
  described above measured the previous layout (GDS `59f900e1…`), and the
  manifest pins the re-routed one (`76ee614f…`, #573). It has not been
  re-run: on 2026-12-25 the batch fleet refused every launch, both of the
  #569 attempt (08:52–11:09 UTC) and of the #573 attempt on the re-routed
  GDS (18:58–20:08 UTC), with `batch_no_capacity` (0–96 vCPU running
  against 256–992 vCPU "in flight" under `BATCH_MAX_VCPU=224`, 2am#9936).
  The #573 run extracted the netlist but its schematic-side measurement
  never got a runner, and `klt pex` exited 1 when its 4200 s measurement
  cap expired. No grid was run locally.
- **Item 5 (corner verification) — `unmet` / `check_failed`**, cited on eleven
  `klt sim` envelopes that grade the ratified rows themselves.
  `detail.failed_rows` names `output_swing`, `quiescent_power` and
  `slew_rate`, four further spec rows are declared gaps, and
  `item5_pinned_reproduction` declares the toolchain gap. For **slew rate** and
  for **output swing** (0.943 Vpp against 1.392 Vpp at SS / −40 °C / 1.62 V)
  the reason is a **design** gap, not an evidence one. For **quiescent power**
  it is neither: the row fails only
  under this pass's zero-tolerance reading of an `≈` row that
  `spec/target-spec.md` itself records as "confirmed" at +2.5% — an unsettled
  spec question routed to
  [#277](https://github.com/2AMLogic/sky130-opamp/issues/277), not a design
  verdict. See the per-item rationale above.
- **Item 6 (Monte Carlo) — `unmet` / `no_evidence`**, for the reason recorded
  per item above (no `klt yield` report exists).

Known item-level gates on the path forward (partial layout and measured
offset exist, but neither earns an additional item; nothing here claims
full-core signoff or ratification):

- Item 5 (corner verification vs a ratified spec): the evidence gap is
  closed — the campaign of record
  [`20261113-150556-60489db-8101bf`](../sim/opamp-characterization/records/20261113-150556-60489db-8101bf.json)
  (issue [#246](https://github.com/2AMLogic/sky130-opamp/issues/246)) emits
  `klt sim` envelopes that carry each graded row's own bound, so eight of the
  nine ratified §2 rows are now graded by the tool at every corner (output swing since issue
  [#358](https://github.com/2AMLogic/sky130-opamp/issues/358), whose dc-swing
  envelope of campaign `20261223-184343-56ebede1-329804` is the ninth
  citation; CMRR since DR-008's ratification, issue
  [#361](https://github.com/2AMLogic/sky130-opamp/issues/361), whose
  `…-cmrr-mid` and `…-cmrr-window` envelopes are the tenth and eleventh). The
  ninth ratified target, input-referred noise, is not graded: its grading
  convention is still open (`spec/target-spec.md` §5). Two gates remain, and they are different in kind: **(a)** three
  graded rows *fail* at their binding corners (fall slew 11.04 V/µs vs
  20 V/µs at SS / −40 °C, output swing 0.943 Vpp vs 1.392 Vpp at SS / −40 °C,
  and Iq 66.63 µA vs 65.0 µA at FF / 125 °C / 1.98 V). For **slew rate** and
  **output swing** closing that is a design pass, never a threshold edit; for
  **quiescent power** the row fails only against this pass's zero-tolerance
  reading of an `≈` row that `spec/target-spec.md` itself records as
  "confirmed" at +2.5%, so what has to be settled first is that spec question
  ([#277](https://github.com/2AMLogic/sky130-opamp/issues/277)), not the
  design; **(b)** four spec rows are declared gaps (besides
  `item5_pinned_reproduction`) — noise needs a validated
  thermal-floor measurement
  ([#274](https://github.com/2AMLogic/sky130-opamp/issues/274)), and PSRR,
  area and offset stay `[TBD]`, OPEN or proposed in
  `spec/target-spec.md`. See the per-item rationale above.
- Item 6 (Monte Carlo): measured offset data exists against a proposed
  (DR-009), OPEN target, and does not meet it; the remaining gate is a
  `klt yield` report and citation — see the per-item rationale above.
- Item 7 (post-layout): re-run `klt pex` on the re-routed layout and re-cite
  it. The figures and attribution split above describe the previous layout.
- Items 2, 3, 4 and 11 are cited on the assembled core; the open gaps
  there are item 3's partial coverage (klt's deck leaves 10 `capm` rules
  unchecked; the PDK's KLayout decks report no `capm` violation since #573)
  and the ungraded p-substrate tie.

As evidence lands, the manifest's `evidence` map grows one item at a
time — every citation must pin the `content_hash` of the artifact it
cites. For a `klt`-native envelope that pin is machine-checked against the
envelope's own `provenance.input.content_hash` (the hash was computed by
`klt` from the artifact at run time, so a report re-run on a moved input
renders `unmet` / `stale_evidence`); whether that envelope hash still
matches the artifact *on disk* is disclosed beside it as `input_verified`
and, under the pinned 0.10.9, graded on item 4's LVS citation only — which
is what the CI `input_verified` step above exists to enforce on the rest. For
a hand-written generic
envelope `klt` re-hashes nothing, which is exactly what the CI re-hash step
above exists to cover.
