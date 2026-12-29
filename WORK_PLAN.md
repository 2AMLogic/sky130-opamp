# Work Plan

The generated sections below report Loom labels as of the snapshot time. The Operator Attention list and the Backlog Balance hold count include only holds marked with `loom:blocked` or `loom:operator`. An approved PR without a hold label can enter auto-merge only after any separate ratification hold is released. [Champion’s current hold digest](https://github.com/2AMLogic/sky130-opamp/issues/1)

At the 2026-12-04 04:40 UTC snapshot, the label count was zero. Two Judge-approved PRs still required operator ratification. The operator retained the hold on [#304 (consumer verdicts and measured area)](https://github.com/2AMLogic/sky130-opamp/pull/304#issuecomment-7400785955) and on [#355 (sampled noise, listed as approved under issue #274)](https://github.com/2AMLogic/sky130-opamp/pull/355#issuecomment-7400970238).

<!-- guide:plan-body:start -->
_Generated: 2026-12-29T17:35:48Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#504**: sim: record in-ICMR slew campaigns on both grids and regrade the section 2 slew row *(held: champion ratification hold)*
- **#621**: sim: offset over temperature and supply at 0.96 V common mode (#614) *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)

## Important

`loom:important`; taken before unlabelled work.

- **#196**: Measure paired offset drift before prototyping foreground trim *(held)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(held)*
- **#614**: Consumer need: untrimmed input offset over temperature and supply on the current netlist

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids
- **#614**: Consumer need: untrimmed input offset over temperature and supply on the current netlist

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#625**: feat(offset): record a second December 29 B3 headroom stop for #196
- **#627**: chore(loom): resync installed Loom to v0.20.203

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#504**: sim: record in-ICMR slew campaigns on both grids and regrade the section 2 slew row — closes #497 *(held: champion ratification hold)*
- **#621**: sim: offset over temperature and supply at 0.96 V common mode (#614) — closes #614 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(curated)* *(held)*
- **#196**: Measure paired offset drift before prototyping foreground trim *(curated)* *(held)*
- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839) *(curated)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(curated)* *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(curated)*
- **#497**: Regrade slew rate on an in-ICMR step across both PVT grids *(curated)*
- **#614**: Consumer need: untrimmed input offset over temperature and supply on the current netlist *(curated)*

## Proposed (Architect / Hermit)

- **#583**: Drop the duplicate committed-verdict validation from the signoff job *(hermit)* *(held)*
- **#601**: Retire the unused helper re-exports from the offset sizing CLI *(hermit)* *(held)*
- **#604**: Exercise DUT validation through its CLI and retire the per-kind wrappers *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 2 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 2 |
| Curated | 7 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
