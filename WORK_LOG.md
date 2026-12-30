# Work Log

Chronological record of merged pull requests and closed issues, maintained by the Loom Guide role. Newest entries appear first.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-29

- **PR #633**: refactor: share file hashing across layout tools
- **PR #630**: perf: validate the load-sweep grid once per PVT point
- **PR #621**: sim: offset over temperature and supply at 0.96 V common mode (#614)
- **PR #627**: chore(loom): resync installed Loom to v0.20.203
- **PR #626**: Amend the DR-020 fleet budget and correct nominal-power reporting
- **PR #624**: sim: read each DR-020 class-AB report record once per build
- **PR #623**: feat(offset): record the December 29 B3 headroom stop for #196
- **PR #618**: sim: capacitive-load range of opamp_core in unity feedback (#613)
- **PR #596**: spec: ratify DR-008's CMRR target and cite the graded envelopes on item 5
- **PR #620**: chore(loom): resync installed Loom to v0.20.200
- **PR #619**: chore(loom): resync installed Loom to v0.20.199
- **Issue #631** (closed): Share the bare SHA-256 file helper across layout import and capacitor DRC
- **Issue #629** (closed): Validate the shared capacitive-load frequency grid once per PVT point
- **Issue #614** (closed): Consumer need: untrimmed input offset over temperature and supply on the current netlist
- **Issue #622** (closed): Reuse verified campaign reads in the DR-020 class-AB report
- **Issue #613** (closed): Consumer need: stable capacitive load range for use in a V-to-I bias loop
- **Issue #361** (closed): T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR

### 2026-12-28

- **PR #617**: refactor(pex): derive batch analysis list from the measurement table (#616)
- **PR #615**: refactor(offset-drift): reuse provenance results across the gate and report (#612)
- **PR #611**: Exercise the passive-probe Magic report through its runner
- **PR #608**: refactor(offset): reuse the drift submit adapter and exit-code mapping in the continuation
- **PR #605**: chore(loom): resync installed Loom to v0.20.196
- **PR #571**: Drop the bench READMEs from the T1 item 9 hash inventory
- **PR #603**: refactor(offset): judge the drift submission gate on the pairing evidence
- **Issue #616** (closed): Derive the PEX batch analysis list from its measurement table
- **Issue #612** (closed): Reuse offset-drift provenance results across the gate and report
- **Issue #610** (closed): Exercise the passive-probe Magic report through its runner
- **Issue #607** (closed): Reuse the offset-drift submit adapter and exit-code mapping in the continuation
- **Issue #552** (closed): Drop the bench READMEs from the T1 item 9 hash inventory: prose edits alone caused 12 of 48 re-attestations
- **Issue #602** (closed): Use pairing evidence directly in the offset-drift submission gate

### 2026-12-27

- **PR #600**: fix(layout): scope the passive probe --check rebuild to a TemporaryDirectory
- **PR #598**: refactor: make the append-only guard globs explicit in GUARDED
- **PR #595**: docs(readme): correct the layout status and re-attest item 10
- **PR #594**: chore(loom): resync installed Loom to v0.20.192
- **Issue #599** (closed): Clean up temporary rebuilds from passive probe checks
- **Issue #597** (closed): Make append-only guard globs explicit in GUARDED
- **Issue #307** (closed): README.md still says the full-core layout is pending and `gds` stays null (fix with item-10 re-attestation)
- **PR #592**: refactor(offset): return budget stop tokens from the shared check (#591)
- **Issue #591** (closed): Return offset-drift budget stop reasons directly from the shared check

### 2026-12-26

- **PR #590**: refactor(offset): share the per-condition drift seed comparison (#589)
- **PR #588**: chore(loom): resync installed Loom to v0.20.187
- **PR #587**: refactor(offset): judge only the submitted attempt after a drift submission (#586)
- **PR #585**: refactor(offset): read each drift response once per resolution (#584)
- **PR #581**: chore(loom): resync installed Loom to v0.20.186
- **PR #580**: refactor(offset): judge each continuation gate from the resolved ledger (#579)
- **PR #582**: feat(offset): record the December 26 B3 headroom stops for #196
- **Issue #589** (closed): Share the per-condition offset drift seed comparison
- **Issue #586** (closed): Evaluate only the latest attempt after an offset-drift submission
- **Issue #584** (closed): Read each offset-drift response once per resolution
- **Issue #579** (closed): Reuse the evaluated ledger for offset-drift continuation decisions

### 2026-12-25

- **PR #578**: feat(offset): accept klt 0.10.0 / ngspice 47 for the #196 drift continuation; B2 refused twice by the fleet, B3 and B4 not submitted
- **PR #577**: layout: route vdd clear of the MiM capacitor; capm.10 cleared (#573)
- **PR #576**: chore(loom): resync installed Loom to v0.20.184
- **Issue #573** (closed): opamp_core: met1 route under the MiM capacitor violates capm.10
- **PR #574**: layout: rebuild opamp_comp/opamp_core on klt 0.10.9 (Magic-clean resistor heads) (#569)
- **Issue #569** (closed): Adopt the Magic-clean resistor heads: rebuild opamp_comp and opamp_core and regenerate the layout evidence
- **PR #499**: docs: regrade DR-008 CMRR and clarify post-layout evidence
- **Issue #498** (closed): DR-008 still says "no layout exists" — stale since layout/opamp_core landed

### 2026-12-24

- **PR #515**: fix(manifests): declare item 5 evidence toolchain per envelope
- **PR #567**: refactor(sim): drop the unused row_misses() class-AB report helper
- **Issue #488** (closed): T1 item 9's pin block names a PDK revision and ngspice version no cited item-5 envelope was produced with
- **Issue #566** (closed): Remove unused row_misses() helper from the class-AB report script
- **PR #564**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #562**: docs: correct output-swing low-edge failing-corner count to 11 of 15
- **Issue #560** (closed): ROADMAP: output-swing low-edge failing-corner count should be 11 of 15, not 12
- **PR #559**: feat(signoff): grade output swing natively and pin klt 0.10.9
- **PR #558**: feat(sim): add class-AB fleet evidence and mismatch driver
- **PR #557**: feat: commit CMRR envelopes graded against DR-008's proposed floor
- **Issue #358** (closed): T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed
- **PR #555**: feat(offset): add PE1-first drift continuation driver and records

### 2026-12-22

- **PR #553**: chore(loom): resync installed Loom to v0.20.165
- **PR #547**: docs: record klt 0.10.0 Magic-clean regeneration of both layout cells
- **Issue #545** (closed): Test the upstream resistor-head fix on opamp_comp and opamp_core
- **PR #548**: chore(loom): resync installed Loom to v0.20.164

### 2026-12-21

- **PR #544**: fix: promote only declared lvs.pins to Magic ports in signoff
- **PR #543**: fix: reject stale layout evidence in the regenerated signoff record
- **PR #537**: docs: refresh the roadmap to 2026-12-21
- **PR #539**: chore: prune 262 spent entries from the append-only allowlist
- **Issue #540** (closed): Use the six declared core pins for Magic extraction
- **Issue #541** (closed): Reject stale GDS evidence when regenerating the T1 verdict
- **Issue #536** (closed): Remove the 262 spent #298 entries from sim/append-only-allowlist.txt: each is a standing edit/delete exemption for a path that no longer exists
- **Issue #188** (closed): Auditor: refine worktree-write-confinement for sweep checkpoint writes
- **PR #304**: Layout: record the measured opamp_core extent and validate its published GDS
- **Issue #178** (closed): Auditor Capability Request: Python interpreter for simulator-free local validation

### 2026-12-19

- **Issue #367** (closed): Ratification-lane verdict comments are truncated at posting, losing findings

### 2026-12-18

- **PR #528**: Bump Repo Skills 0.27.8 -> 0.29.20

### 2026-12-17

- **PR #531**: refactor: write PVT klt responses and job entries in one function
- **Issue #530** (closed): Write PVT response envelopes and job records through one function

### 2026-12-16

- **PR #525**: chore(loom): resync installed Loom to v0.20.144

### 2026-12-15

- **PR #516**: feat(spec-figures): map integrated noise range to the November noise CSV
- **Issue #506** (closed): Map the integrated input-noise range in spec_figures_check

### 2026-12-13

- **PR #520**: chore(loom): resync installed Loom to v0.20.125
- **PR #522**: docs(sim): record ac-iq bias-current reconciliation and replay tests
- **Issue #521** (closed): T1 item 5 — reconcile the AC bias-current failures with the quiescent-power reduction

### 2026-12-12

- **PR #477**: docs: qualify the resize fall-slew claim as 12 of 15 paired points
- **Issue #474** (closed): Correct the all-corners falling-slew improvement claim for the DR-002 resize

### 2026-12-11

- **PR #518**: docs: record both slew-rate misses in roadmap item 5
- **PR #502**: docs: add the integrated input-noise figure to the noise spec row
- **Issue #517** (closed): ROADMAP item 5 names only the fall edge for the slew-rate miss; the committed envelope also grades rise fail at SS / -40 C
- **Issue #503** (closed): Stale README clause: characterization README says no integrated noise figure is in the spec, but row 5 now discloses one
- **Issue #501** (closed): Add a buyer-comparable total integrated noise figure beside the row-5 noise gap

### 2026-12-10

- **PR #494**: fix: pass GITHUB_TOKEN to volare in the netlist-drift PDK step
- **Issue #493** (closed): CI flake: Install pinned sky130 PDK hits GitHub rate limit in netlist-drift

### 2026-12-09

- **PR #514**: ci: pin volare==0.20.6 in design-sources netlist-drift
- **PR #508**: docs: point DR-014 item-10 checks at item10.json and check_ci.py
- **PR #509**: chore(loom): resync installed Loom to v0.20.112
- **Issue #513** (closed): netlist-drift: pin volare like the other tools in the job
- **Issue #345** (closed): DR-014 describes item-10 checks as the tests.yml gates after the move to check_ci.py

### 2026-12-08

- **PR #511**: fix: mark record revisions that were unpushed or dirty when stamped
- **PR #507**: fix(sim): keep ungraded corners out of floor agrees aggregate
- **Issue #510** (closed): Campaign record ids embed git revisions that resolve to no commit (22 records, 3 revisions)
- **Issue #356** (closed): Cross-check 'agrees' aggregate reads False when a corner errors (pvt_sweep.py, psrr_noise_sweep.py)

### 2026-12-07

- **PR #355**: Characterize the sampled noise minimum and keep thermal-floor signoff open
- **PR #344**: ci: single-source the simulator-free gate in check_ci.py; drop the workflow-parity tests
- **PR #496**: chore(loom): resync installed Loom to v0.20.103
- **PR #348**: ci: run append-only check in the merge queue, failing closed on an unresolvable base
- **Issue #274** (closed): Grade the input-referred white-noise floor on T1 item 5
- **Issue #342** (closed): Single-source the simulator-free gate: tests.yml calls design/bin/check_ci.py; drop the workflow-comparison tests
- **Issue #347** (closed): Merge queue: add the merge_group trigger and adapt the PR-metadata gates
- **Issue #336** (closed): xschem pin migration: migrate sky130-opamp to the fleet 3.4.7
- **Issue #490** (closed): Use shared corner and temperature normalization for spec figure binding
- **PR #337**: ci: build fleet-pinned xschem 3.4.7 from source instead of noble apt 3.4.4
- **PR #491**: fix: key spec figure binding on the shared point identity

### 2026-12-06

- **Issue #415** (closed): check-main-clean.sh exits 3 on the daemon-written .loom/account-ranking.codex (gitignore block predates it)

### 2026-12-05

- **PR #485**: chore(loom): resync installed Loom to v0.20.92
- **PR #482**: chore(loom): resync installed Loom to v0.20.87
- **PR #478**: docs: correct the falling slew rate comparison in DR-007
- **Issue #476** (closed): Correct the all-points fall-SR clause in DR-007 section (b) (same claim as #474)

### 2026-12-04

- **PR #484**: Install Repo Skills 0.27.8
- **PR #481**: feat: screen AC-coupled output drive at two slew corners

### 2026-12-03

- **PR #470**: chore(loom): resync installed Loom to v0.20.82
- **Issue #432** (closed): Split the three opt-in diagnostic subsystems out of pvt_sweep.py into sibling modules
- **PR #468**: refactor: move the tran_step, swing_fixcm and tran_sr_icmr diagnostics into _pvt_* sibling modules
- **Issue #466** (closed): Skip redundant offset-attribution submissions after non-capacity failures
- **PR #469**: fix: retry offset attribution chunks only on capacity refusals
- **Issue #425** (closed): spec_row_grading's klt_vs_python join is supply-blind: multi-supply cartesian campaigns grade against the wrong report unit
- **PR #463**: fix: key the PVT klt-vs-Python grading join by supply in cartesian campaigns
- **PR #370**: refactor(sim): key the remaining PVT point joins through sim/lib/point_identity
- **Issue #369** (closed): Consolidate the remaining six (corner, temp_c, vdd_v) point-key copies in pvt_sweep.py and pex_measure.py onto sim/lib/point_identity.py
- **PR #403**: fix: normalize PVT report lookups and ICMR coverage checks
- **Issue #402** (closed): Use shared point identity for PVT report lookups, Cartesian supplies and ICMR row matching
- **PR #372**: docs: re-ground DR-017's −0% rejection on the exact-bound argument
- **Issue #353** (closed): DR-017 lower-side rationale cites the superseded DR-002 grid without saying so
- **PR #455**: fix: fail sizing_check validate on unreproducible populated rows
- **Issue #454** (closed): Remove the silent skip for unreproducible DR-002 sizing rows

### 2026-12-02

- **PR #452**: fix: reject unsupported flags on dut_identity current-offset
- **Issue #394** (closed): Drop the two ignored options from the current-offset DUT check
- **PR #451**: refactor: extract the sizing probe and campaign summary
- **Issue #449** (closed): Split the operating-point probe and post-campaign summary subsystems out of sim/offset-capability/bin/sizing_feasibility.py
- **PR #448**: refactor: extract paired-stats math from offset_drift.py
- **Issue #444** (closed): Split the pure-math paired-statistics subsystem out of sim/offset-capability/bin/offset_drift.py
- **PR #439**: refactor: extract GDS import and extraction-verify helpers from compose-cell.py
- **Issue #438** (closed): Split GDS import helpers and extraction verification out of layout/bin/compose-cell.py

### 2026-11-30

- **Issue #434** (closed): spec_figures_check: record_exists() is dead production code after resolve_record() landed
- **PR #430**: refactor: consolidate record/replicate helpers into _records.py
- **Issue #426** (closed): Consolidate duplicated variant replicate-merging and DUT-check helpers across sink_bias_report.py and input-stage/collate.py
- **PR #429**: refactor: scope PVT campaign options and step plans to explicit parameters
- **Issue #428** (closed): Remove the remaining seven process-wide mutable globals and post-#278 dead code from pvt_sweep.py
- **PR #287**: feat(spec): record measured PSRR and propose a 70 dB DC target in DR-019
- **PR #374**: docs(dr-017): list DR-007 in the Related entries
- **Issue #282** (closed): Reconcile the PSRR spec row against the committed PSRR benches and propose a target
- **Issue #373** (closed): DR-017 cites DR-007 inline but omits it from the Related list

### 2026-11-26

- **PR #420**: fix: scope PVT grading reports to each campaign
- **Issue #408** (closed): Remove the process-wide PVT report list so each campaign grades only its own measurements
- **PR #418**: fix: strip end-of-line comments in the Pelgrom geometry reader
- **Issue #417** (closed): Share SPICE end-of-line comment handling with the Pelgrom geometry reader
- **Issue #413** (closed): Remove the unused ICMR supply-group planner and test the emitted requests
- **PR #414**: refactor: drop unused ICMR VDD-group planner, test emitted requests
- **PR #407**: feat: record M3/M4/M5 length candidate for DC PSRR and reject on GBW/slew regression
- **Issue #396** (closed): Improve DC PSRR on both rails toward the proposed 70 dB floor
- **PR #411**: refactor: route dc_swing_row through shared load_wave
- **Issue #410** (closed): Remove duplicate pvt_sweep.load_sweep and route dc_swing_row through load_wave
- **PR #406**: fix: share MOS card parsing across op-amp variants
- **Issue #405** (closed): Consolidate duplicated variant MOS-card helpers, continuation parsers, and dead bindings onto variants/_gmid.py
- **PR #401**: fix: reject mc-only CLI flags on sink_bias_margin static subcommand
- **Issue #400** (closed): Drop the four ignored mc-only flags from sink_bias_margin.py static
- **PR #399**: fix: log fleet capacity waits from the ICMR-aware slew submitter too
- **Issue #395** (closed): Share the PVT capacity-retry loop so ICMR-aware slew logs its waits
- **PR #398**: fix: reuse the shared gm/ID sweep loader in input-stage sizing
- **Issue #397** (closed): Restore input-stage sizing by reusing the shared gm/ID sweep loader
- **PR #393**: perf: compute buffer headroom only for fixed-CM comparisons
- **Issue #391** (closed): Skip buffer headroom extraction when the fixed-common-mode comparison is disabled

### 2026-11-25

- **PR #365**: sim: input-stage icmr-rebias screen — 17-point fleet evidence, collation, DR-015 (proposed)
- **Issue #359** (closed): Design iteration: screen an input-stage candidate that widens the common-mode range, against the ratified output-swing row (and the SS / -40 C fall-slew share)

### 2026-11-24

- **PR #363**: feat(sim): emit the ratified output-swing row natively as gated slope_band entries
- **PR #378**: refactor: remove the local ngspice executor from pvt_sweep.py, klt sim becomes the only executor
- **Issue #278** (closed): Remove the hand-rolled local ngspice executor from pvt_sweep.py: every record since 2026-10-10 used the klt path
- **PR #384**: chore: drop 262 uncited waveform.raw.json dumps from sim records
- **Issue #298** (closed): Drop the 263 legacy waveform.raw.json blobs: 116 MiB (72% of tracked bytes) that no record cites
- **PR #386**: refactor: derive stage_reference logical_lines from shared spice_text joiner
- **Issue #385** (closed): Fold layout stage_reference.logical_lines into shared lib/spice_text.join_continuations

### 2026-11-23

- **PR #381**: refactor: consolidate SPICE continuation joining into lib/spice_text.py
- **Issue #301** (closed): Consolidate the two comment-unaware SPICE continuation parsers in sim/offset-capability (the #237 remainder)
- **Issue #383** (closed): Guide doc-maintenance appended 87 foreign work-log entries to WORK_LOG.md (PR #382)
- **PR #380**: refactor: extract shared gm/ID helpers into variants/_gmid.py
- **Issue #377** (closed): Consolidate duplicated gm/ID sweep and grid-sizing helpers across sim/opamp-characterization/variants/

### 2026-11-22

- **PR #375**: refactor: consolidate duplicate check_toolchain into layout/bin/_klt_common.py
- **Issue #371** (closed): Consolidate compose-cell.py and probe-passives.py's duplicate check_toolchain into layout/bin/_klt_common.py (the #227 remainder)
- **PR #350**: spec: propose DR-016 grading band for the slew-rate row
- **Issue #289** (closed): The ratified slew row is also an "≈" row: item 5 grades rise SR at zero tolerance (19.88 vs 20.0 V/µs) while the spec calls it met
- **PR #320**: manifests: attest sim/lib/corners.py in the item-9 inventory
- **Issue #302** (closed): T1 item 9: no sim/lib module is attested, so the ratified corner table leaves the hashed surface once it has an owner module
- **PR #352**: spec: propose DR-017 grading band for the quiescent-power row
- **Issue #277** (closed): Propose a quiescent-power tolerance and report the T1 item-5 grade under it

### 2026-11-17

- **Issue #339** (closed): WORK_PLAN's Ready bucket reports 0 while #302 carries loom:issue
- **PR #333**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #327**: chore(loom): resync installed Loom to v0.19.1302

### 2026-11-15

- **PR #325**: fix(sim): gate psrr_noise_sweep's batch block on the backend, not --runner-version-check
- **Issue #315** (closed): psrr_noise_sweep emits its batch block only with --runner-version-check, so the default fleet submit carries no capacity_wait_s
- **PR #323**: docs: drop stale T1-item-2-unmet and GDS-null clauses from sub-block READMEs
- **Issue #319** (closed): Three sibling sub-block READMEs still say T1 item 2 is `unmet` and the integrator GDS is null
- **PR #322**: refactor: import BATCH_CAPACITY_WAIT_S from spice_harness in pvt_sweep
- **Issue #321** (closed): Remove pvt_sweep's duplicate BATCH_CAPACITY_WAIT_S: #297 landed, grandfathering is over
- **PR #305**: fix(sim): plumb batch.capacity_wait_s (600) into the remaining klt sim request builders
- **Issue #293** (closed): Plumb batch.capacity_wait_s into the remaining klt sim campaign runners
- **PR #318**: docs: drop integrator-null and item-2-unmet prose overtaken by PR #310
- **Issue #311** (closed): ROADMAP.md 'Now 3' and layout/opamp_out/README.md still say the integrator GDS is null
- **PR #317**: fix: single-source the last two escaped corner-list copies into sim/lib/corners.py
- **Issue #296** (closed): Two more re-typed copies of the ratified corner list escaped #288's scope: offset_probe.py and sizing_check.py
- **PR #314**: docs: label Magic drc_total separately from drc listall why box counts in layout evidence
- **Issue #294** (closed): layout/: Magic drc_total and per-rule box counts are presented as if additive in evidence READMEs
- **PR #306**: refactor: single-source DUT-include rewrite and validate report loop in dut_identity
- **Issue #295** (closed): Consolidate the duplicated DUT-include rewriting and the triplicated validate loop into sim/lib/dut_identity.py
- **PR #310**: manifests: populate integrator gds and area from the assembled core layout
- **Issue #283** (closed): Bring manifests/integrator.json and the status prose up to the assembled opamp_core layout
- **PR #297**: refactor(sim): give the ratified PVT corner/temp/supply table one owner
- **Issue #288** (closed): Single-source the PVT corner/temp/supply table into sim/lib: four copies, one with the DR citation
- **PR #312**: docs: replace WORK_PLAN currency claim with snapshot wording
- **Issue #303** (closed): WORK_PLAN.md asserts 'current' label state but carries no generation timestamp
- **PR #308**: test: hold pin-sync negative control to 1:1 anchor/location correspondence
- **PR #300**: refactor(sim): give the PVT point-identity convention one owner that both validators share
- **Issue #299** (closed): Pin-sync negative control: make the 1:1 anchor invariant a distinctness check, not a count check
- **Issue #291** (closed): Single-source the (corner, temp_c, vdd_v) point-identity convention: three copies, and the two validating copies already disagree

### 2026-11-14

- **PR #292**: docs(opamp_comp): record klt 0.8.0 as measured-and-rejected for the resistor-head DRC blocker
- **PR #290**: test: extract the shared pin-sync harness and deepen the PDK negative control
- **PR #280**: docs: roadmap as of 2026-11-13
- **Issue #286** (closed): Consolidate the duplicated pin-sync test harness: test_pdk_pin_sync and test_klt_pin_sync have drifted
- **Issue #281** (closed): Clear the Magic resistor-head DRC failure in opamp_comp now that klayout-tools#3077 is closed

### 2026-11-13

- **PR #275**: feat(item5): grade the ratified spec rows inside the klt sim envelopes and cite them
- **Issue #246** (closed): T1 item 5 (corner verification): re-run the PVT characterization through klt sim envelopes and cite them per ratified row
- **Issue #273** (closed): Follow-on: Work identified in PR #272

### 2026-11-06

- **PR #269**: refactor: share sha256 and SPICE continuation helpers in design/bin/_common.py
- **Issue #237** (closed): Consolidate duplicated logical_lines and sha256 helpers across flow scripts

### 2026-11-03

- **Issue #263** (closed): main red: klt signoff drifted on T1 item 10 (.gitignore hash) after Loom resync

### 2026-11-02

- **PR #264**: docs(offset): propose costed B2/B3/B4 drift continuation plan
- **Issue #265** (closed): signoff red on main: T1 item 10 attest envelope drifted (.gitignore hash)

### 2026-10-31

- **PR #260**: feat(sim): split item-7 pex deltas into representation vs parasitic terms
- **Issue #250** (closed): pex: attribute item-7 deltas (run --device-only-leg) and add negative control

### 2026-10-30

- **PR #258**: feat(sim): record 15-corner batch noise grid (62.5-82.2 uVrms, 100 Hz-1 MHz)
- **PR #257**: refactor: remove unused identity-unchecked latest_ac_csv
- **Issue #256** (closed): Remove dead pvt_sweep.latest_ac_csv (superseded by select_ac_reference)
- **Issue #54** (closed): Add PSRR and input-referred noise benches to the PVT characterization

