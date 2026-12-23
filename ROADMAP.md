# Roadmap

A two-stage Miller-compensated op-amp on SkyWater sky130 (1.8 V core devices),
designed and verified by AI agents on the open-source xschem + ngspice flow
and klayout-tools, and carried up the klayout-tools design-evidence ladder
with every claim tied to a committed record. It is the sky130 leg of a
three-foundry op-amp twin ([`README.md`](README.md)), so where 1.8 V headroom
makes it diverge from the 3.3 V twins, the divergence is recorded as a finding.
The deliverable in reach is T1 (sim-validated): all 11 items of the committed
`klt signoff` record met against a ratified spec, without relaxing a ratified
row to get there ([`CLAUDE.md`](CLAUDE.md)). The tracker is #3.

Status as of 2026-12-21, `main` @ `0ae91577`.

This file orders the work. [`WORK_PLAN.md`](WORK_PLAN.md) is the generated
view of the tracker's labels;
[`manifests/sky130-opamp.signoff.json`](manifests/sky130-opamp.signoff.json)
is the verdict of record and wins over this file where they disagree, with
the per-item account in [`manifests/README.md`](manifests/README.md) and the
per-row one in [`spec/target-spec.md`](spec/target-spec.md).

## Where it stands

The committed `klt signoff` record (klt 0.8.0) grades **9 of 11 T1 items
met**, tier `null`. The count has not moved since the 2026-11-13 snapshot of
this file; what moved is the evidence under the two unmet items.

| T1 item | Status | Evidence |
|---|---|---|
| 1 Design sources | met | `design/netlist/opamp_core.sources.evidence.json`, regeneration gate in `design-sources.yml` |
| 2 Layout, 3 DRC, 4 LVS, 11 Power delivery | met | `layout/opamp_core/` (`extract.json`, `drc.json`, `lvs.json`, `erc.json`) |
| 5 Corner verification vs the ratified spec | **unmet, `check_failed`** | eight `klt sim` envelopes of campaign `20261113-150556-60489db-8101bf` |
| 6 Monte Carlo evidence | **unmet, `no_evidence`** | no `klt yield` report is cited |
| 7 Post-layout verification | met | `klt pex` of `opamp_core`, 150 delta rows |
| 8 Characterization report | met | `sim/opamp-characterization/records/20261009-103006-566b9a5.characterization.json` |
| 9 Testbenches, 10 Repo hygiene | met | attested inventories, `manifests/envelopes/item{9,10}.attest.json` |

**Item 5** has two failed rows and six declared gaps.

- **Slew rate fails on both edges** at SS / −40 °C / 1.62 V in the
  [paired-grid envelope](manifests/envelopes/20261113-150556-60489db-8101bf-tran-sr.klt.json),
  graded at a 20.0 V/µs floor: rise 19.8773 V/µs (14 of 15 corners pass),
  fall 11.038 V/µs (0 of 15 pass).
  [DR-016](spec/decision-records/DR-016-slew-rate-tolerance.md) proposes a
  19.4 V/µs floor, which would not rescue the fall edge.
- **Quiescent power fails** at 13 of 15 corners under a zero-tolerance reading
  of an "≈" row (worst 66.63 µA against 65.0 µA).
  [DR-017](spec/decision-records/DR-017-quiescent-power-tolerance.md) proposes
  a 63.05–66.95 µA band. It is not ratified.
- **Declared gaps:** output swing (measured, not graded by the tool, #358);
  noise (thermal floor 32.67–32.69 nV/√Hz at TT / 1.80 V / 27 °C against a
  30 nV/√Hz target, signoff left open by proposed
  [DR-018](spec/decision-records/DR-018-noise-graded-quantity.md)); and the
  four OPEN rows: offset, CMRR, PSRR and area.

**Item 6.** The offset row is OPEN: the target (σ ≤ 0.275 mV, DR-009) is
proposed, the N = 300 campaign measured σ ≈ 8.4–8.7 mV, and that campaign ran
on the DR-007 widths, not the current DR-013 netlist.

**Spec.** 13 of 17 rows are ratified (DR-003). Of 21 decision records, five
are ratified (DR-003 to DR-007), DR-001 is submitted for ratification, and 15
are `proposed`. Since the last snapshot the PSRR row gained measurements:
the minimum over 0.1 Hz–1 kHz is 63.57 dB for PSRR+ and 54.90 dB for PSRR−.
[DR-019](spec/decision-records/DR-019-psrr-target.md) proposes a 70 dB floor
on the DC proxy (the 0.1 Hz shelf) and none on that window. The DC proxy's
measured minima are 63.5971 dB and 54.9009 dB. The area row gained a measured
extent (161.5 µm × 60.56 µm = 9780.44 µm², pin stubs included, the convention
DR-021 proposes). Both rows stay OPEN.

**Layout caveat.** The PDK's Magic `drc(full)` still fails on the assembled
core (`drc_total` 2, `licon.1c`, inherited from the `opamp_comp` resistor
heads), so the layout is not foundry-DRC-clean. Regenerating on klt 0.8.0 was
measured and rejected under #281
([`layout/opamp_comp/README.md`](layout/opamp_comp/README.md)). The upstream
generator fix for the head extension has merged since
([klayout-tools#6356](https://github.com/2AMLogic/klayout-tools/pull/6356))
and has not been run on this layout. That test is under Next.

## Now

Every open pull request is held (`loom:blocked` or `loom:changes-requested`).
The work in flight is to land these, not to open more.

1. **Take Loom-managed files out of the item 10 hash inventory** (#268, PR
   #447). The operator ruled on 2026-12-02: drop `.gitignore` and `CLAUDE.md`
   from the content-hash inventory, amend DR-014, re-attest once. PR #447 is
   red and needs the owner's re-attestation. It frees those two files for
   ordinary edits. `README.md` stays in the inventory, so #307 (under Next)
   does not ride on it.
2. **State the toolchain each cited item 5 envelope was produced with** (#488,
   PR #515). Item 9 pins open_pdks `c6d73a35` and ngspice 42; the eight
   item 5 envelopes record `f6eeac7d` and ngspice 47. The operator's
   2026-12-19 ruling keeps PR #515 parked. That hold is separate from
   PR #504's and is the operator's to release.
3. **Regrade slew on an in-ICMR step across both PVT grids** (#497, PR #504).
   The graded step starts below the measured input common-mode low edge at
   all 15 paired points. DR-016 should not bind a band before this lands.
   PR #504 is parked on #488, per the 2026-12-21 correction to its park
   record: the EE reviewer's finding F2 asks for the `f6eeac7d` / ngspice 47
   results to be shown equivalent to the item 9 pin. Finding F3 was gated on
   #510, which closed on 2026-12-08, and whether it is resolved is the EE
   reviewer's to confirm. This is why #488 is ordered ahead of it.
4. **Correct DR-008's post-layout CMRR reason** (#498, PR #499).
5. **Refresh the Consumers verdicts to current evidence** (#284, PR #533).
   The measured-area half landed in PR #304. PR #533 also holds DR-016 and
   DR-017 for a ruling. #465 (keeping the verdict stamp current) follows it.

## Next

- **Grade output swing in the tool** (#358). Phase A landed in PR #363.
  Once the hold below clears, update the klt pin from 0.8.0, enable native
  `slope_band` grading by default, and run the paired 15-corner swing
  campaign. Done when its graded envelope with limits and a `spec_row` tag
  is cited on item 5.
- **Commit a CMRR envelope carrying DR-008's proposed limits on the current
  DUT, over the 45-point grid, then open DR-008's ratification PR** (#361).
- **Measure paired offset drift** (#196). The operator approved the PE1-first
  campaign and its ceilings on 2026-12-06; B2 to B4 are still `NOT_MEASURED`.
- **Offset Monte Carlo on the current netlist, as a `klt yield` report** cited
  on item 6. No issue is filed for this yet; it needs a ratified offset target.
- **Root `README.md` still says the full-core layout is pending** (#307).
  PR #447 keeps `README.md` in the item 10 hash inventory, so this does not
  wait on Now 1. It needs its own owner action: the README correction paired
  with an item 10 re-attestation.
- **Test a klt revision containing
  [klayout-tools#6356](https://github.com/2AMLogic/klayout-tools/pull/6356)
  on the composed `opamp_comp` block and the assembled `opamp_core`.**
  [klayout-tools#5659](https://github.com/2AMLogic/klayout-tools/issues/5659)
  closed on 2026-11-17 and #6356 merged on 2026-11-20 with 2.16 µm end heads.
  Upstream's Magic run of that fix reported no errors on the standalone
  reproducer. That is not yet a result for this layout: the committed
  [`magic.json`](layout/opamp_core/magic-signoff/magic.json) still reports
  `drc_total: 2`. The fix is in klt v0.10.0 and later, and this repo pins
  0.8.0. The layout evidence is updated only after both cells have been
  re-run. No issue is filed for this yet.

## Later

- **Close the fall-slew gap.** Three screens are on `main`, none ratified:
  DR-012 carries a signal-dependent sink forward, DR-015 keeps the canonical
  input stage, and DR-020 keeps the DR-013 output stage after an AC-coupled
  candidate measured 7.16 V/µs at SS / −40 °C against the canonical 11.03.
  #360's fleet screen confirmed the standard slew at all 15 paired points;
  that candidate's AC sweep and most ICMR-aware points were refused by the
  fleet and stay open. Adoption of
  any change means a ratified record, a new netlist, a re-run of every item 5
  campaign and a new layout.
- **Close the offset gap.** DR-011 (proposed) finds sizing alone
  insufficient; #196 measures whether foreground trim is viable.
- **Ratify the four OPEN rows** (offset DR-009, CMRR DR-008, PSRR DR-019, area
  DR-021) so item 5 can reach full row coverage. Each ratification is a
  separate operator-approved PR; merging a proposal is not ratifying it.
- **Clear the Magic resistor-head failure and reassemble `opamp_core`**, then
  re-cite items 2, 3, 4, 7 and 11. This follows the Next test of the upstream
  head fix on both cells.

## Blocked and waiting

| Issue | Waiting on |
|---|---|
| #268 | the owner's item 10 re-attestation in PR #447 |
| #307 | its own owner action: the `README.md` correction paired with an item 10 re-attestation. PR #447 keeps `README.md` in the inventory, so merging it does not release this |
| #497 | #488. PR #504 is parked on it for the PDK and simulator equivalence that EE finding F2 asks for, and F3 is the EE reviewer's to confirm. `loom:blocked` and `loom:operator` stay on PR #504 |
| #488 | the operator's separate hold on PR #515 (ruling of 2026-12-19) |
| #358 | the recorded hold on [klayout-tools#6897](https://github.com/2AMLogic/klayout-tools/issues/6897), whose remaining acceptance work includes a clean-install batch place-and-route smoke test. The [v0.10.0 release](https://github.com/2AMLogic/klayout-tools/releases/tag/v0.10.0) carries `slope_band`, the matching runner was [provisioned on 2026-12-15](https://github.com/2AMLogic/2am/issues/9238#issuecomment-7722598034), and a [sky130A simulation passed on 2026-12-21](https://github.com/2AMLogic/2am/issues/9353#issuecomment-7908170561) with runner version 0.10.0 |
| #361, #360 | the recorded hold on [2AMLogic/2am#9353](https://github.com/2AMLogic/2am/issues/9353): rollout verification of the `batch-runner-submit` profile and artifact-broker access. Passing simulation jobs are recorded, and checks of crew worker and role-session coverage remain open |
| #196 | gate G0: a fresh fleet capacity observation from the operator before the PE1 probe is submitted |
| DR-016, DR-017 | an operator ruling on the slew and quiescent-power tolerance bands (PR #533) |

## Not planned

- A 3.3 V I/O-device flavor: not served, per
  [DR-005](spec/decision-records/DR-005-io-flavor-not-served.md).
- Relaxing a ratified spec row to make a result pass
  ([`CLAUDE.md`](CLAUDE.md)). A tolerance band is a decision record, ratified
  on its own.
- Hand-drawing the resistor heads in place of generator output, which would
  replace the geometry DR-010 rests on.

## Open direction questions

1. Fall slew measures 11.04 V/µs against a ratified ≈ 20 V/µs row, and the
   two most recent screens (DR-015, DR-020) both propose keeping the canonical
   design. Is the next step adopting DR-012's signal-dependent sink, screening
   another candidate, or an operator-ratified change to the slew row?
2. Fifteen decision records are `proposed`. Which should be put up for
   ratification first, and may the tolerance bands (DR-016, DR-017) be ratified
   before the in-ICMR slew regrade (#497) lands?
3. The in-band thermal noise floor is about 9% above the ratified 30 nV/√Hz
   target at TT / 27 °C and DR-018 leaves signoff open. Is that row to be
   closed by a design change or by a spec decision?
4. Should the offset Monte Carlo be re-run on the current DR-013 netlist
   before DR-009's target is put up for ratification, or after an offset
   technique (DR-011) is chosen?
5. Should root `README.md` stay in the item 10 content-hash inventory, where
   every edit needs an owner re-attestation (#307), or be taken out so an
   ordinary PR can edit it? This is a scope decision separate from #268:
   PR #447 removes only `.gitignore` and `CLAUDE.md`.
