# Work Plan

The generated sections below report Loom labels as of the snapshot time. The Operator Attention list and the Backlog Balance hold count include only holds marked with `loom:blocked` or `loom:operator`. An approved PR without a hold label can enter auto-merge only after any separate ratification hold is released. [Champion’s current hold digest](https://github.com/2AMLogic/sky130-opamp/issues/1)

At the 2026-12-04 04:40 UTC snapshot, the label count was zero. Two Judge-approved PRs still required operator ratification. The operator retained the hold on [#304 (consumer verdicts and measured area)](https://github.com/2AMLogic/sky130-opamp/pull/304#issuecomment-7400785955) and on [#355 (sampled noise, listed as approved under issue #274)](https://github.com/2AMLogic/sky130-opamp/pull/355#issuecomment-7400970238).

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T22:14:20Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)

## Important

`loom:important`; taken before unlabelled work.

- **#196**: Measure paired offset drift before prototyping foreground trim *(held)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(held)*
- **#545**: Test the upstream resistor-head fix on opamp_comp and opamp_core

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#545**: Test the upstream resistor-head fix on opamp_comp and opamp_core

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)
- **#488**: T1 item 9's pin block names a PDK revision and ngspice version no cited item-5 envelope was produced with
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids
- **#498**: DR-008 still says "no layout exists" — stale since layout/opamp_core landed
- **#540**: Use the six declared core pins for Magic extraction

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#544**: fix: promote only declared lvs.pins to Magic ports in signoff

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(curated)* *(held)*
- **#196**: Measure paired offset drift before prototyping foreground trim *(curated)* *(held)*
- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839) *(curated)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(curated)* *(held)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(curated)* *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(curated)* *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(curated)* *(held)*
- **#488**: T1 item 9's pin block names a PDK revision and ngspice version no cited item-5 envelope was produced with *(curated)*
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids *(curated)*
- **#498**: DR-008 still says "no layout exists" — stale since layout/opamp_core landed *(curated)*
- **#545**: Test the upstream resistor-head fix on opamp_comp and opamp_core *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 3 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 11 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
