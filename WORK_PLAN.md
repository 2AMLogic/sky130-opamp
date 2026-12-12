# Work Plan

The generated sections below report Loom labels as of the snapshot time. The Operator Attention list and the Backlog Balance hold count include only holds marked with `loom:blocked` or `loom:operator`. An approved PR without a hold label can enter auto-merge only after any separate ratification hold is released. [Champion’s current hold digest](https://github.com/2AMLogic/sky130-opamp/issues/1)

At the 2026-12-04 04:40 UTC snapshot, the label count was zero. Two Judge-approved PRs still required operator ratification. The operator retained the hold on [#304 (consumer verdicts and measured area)](https://github.com/2AMLogic/sky130-opamp/pull/304#issuecomment-7400785955) and on [#355 (sampled noise, listed as approved under issue #274)](https://github.com/2AMLogic/sky130-opamp/pull/355#issuecomment-7400970238).

<!-- guide:plan-body:start -->
_Generated: 2026-12-11T01:56:55Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#477**: docs: qualify the resize fall-slew claim as 12 of 15 paired points *(held: champion ratification hold)*
- **#516**: feat(spec-figures): map integrated noise range to the November noise CSV *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)

## Important

`loom:important`; taken before unlabelled work.

- **#196**: Measure paired offset drift before prototyping foreground trim *(held)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence
- **#474**: Correct the all-corners falling-slew improvement claim for the DR-002 resize
- **#488**: T1 item 9's pin block names a PDK revision and ngspice version no cited item-5 envelope was produced with
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids
- **#498**: DR-008 still says "no layout exists" — stale since layout/opamp_core landed
- **#506**: Map the integrated input-noise range in spec_figures_check

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#477**: docs: qualify the resize fall-slew claim as 12 of 15 paired points — closes #474 *(held: champion ratification hold)*
- **#516**: feat(spec-figures): map integrated noise range to the November noise CSV — closes #506 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(curated)* *(held)*
- **#188**: Auditor: refine worktree-write-confinement for sweep checkpoint writes *(curated)* *(held)*
- **#196**: Measure paired offset drift before prototyping foreground trim *(curated)* *(held)*
- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839) *(curated)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(curated)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(curated)* *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(curated)* *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(curated)* *(held)*
- **#474**: Correct the all-corners falling-slew improvement claim for the DR-002 resize *(curated)*
- **#488**: T1 item 9's pin block names a PDK revision and ngspice version no cited item-5 envelope was produced with *(curated)*
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids *(curated)*
- **#498**: DR-008 still says "no layout exists" — stale since layout/opamp_core landed *(curated)*
- **#506**: Map the integrated input-noise range in spec_figures_check *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 7 |
| Held, no other bucket | 5 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 2 |
| Curated | 13 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
