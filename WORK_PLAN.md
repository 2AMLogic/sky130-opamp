# Work Plan

The generated sections below report Loom labels as of the snapshot time. The Operator Attention list and the Backlog Balance hold count include only holds marked with `loom:blocked` or `loom:operator`. An approved PR without a hold label can enter auto-merge only after any separate ratification hold is released. [Champion’s current hold digest](https://github.com/2AMLogic/sky130-opamp/issues/1)

At the 2026-12-04 04:40 UTC snapshot, the label count was zero. Two Judge-approved PRs still required operator ratification. The operator retained the hold on [#304 (consumer verdicts and measured area)](https://github.com/2AMLogic/sky130-opamp/pull/304#issuecomment-7400785955) and on [#355 (sampled noise, listed as approved under issue #274)](https://github.com/2AMLogic/sky130-opamp/pull/355#issuecomment-7400970238).

<!-- guide:plan-body:start -->
_Generated: 2026-12-07T06:17:12Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#355**: Characterize the sampled noise minimum and keep thermal-floor signoff open *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)

## Important

`loom:important`; taken before unlabelled work.

- **#196**: Measure paired offset drift before prototyping foreground trim *(held)*
- **#274**: Grade the input-referred white-noise floor on T1 item 5
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#274**: Grade the input-referred white-noise floor on T1 item 5 — open PR #355 (held)
- **#342**: Single-source the simulator-free gate: tests.yml calls design/bin/check_ci.py; drop the workflow-comparison tests — open PR #344 (held)
- **#347**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates — open PR #348 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence
- **#474**: Correct the all-corners falling-slew improvement claim for the DR-002 resize
- **#493**: CI flake: Install pinned sky130 PDK hits GitHub rate limit in netlist-drift

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#344**: ci: single-source the simulator-free gate in check_ci.py; drop the workflow-parity tests *(held)*
- **#348**: ci: run append-only check in the merge queue, failing closed on an unresolvable base *(held)*
- **#492**: chore(loom): resync installed Loom to v0.20.101
- **#494**: fix: pass GITHUB_TOKEN to volare in the netlist-drift PDK step

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#304**: spec: re-evaluate Consumers verdicts on DR-013 evidence, record measured opamp_core extent — closes #284
- **#355**: Characterize the sampled noise minimum and keep thermal-floor signoff open *(held: champion ratification hold)*
- **#477**: docs: qualify the resize fall-slew claim as 12 of 15 paired points — closes #474

## Proposed

Issues carrying `loom:curated`.

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(curated)* *(held)*
- **#188**: Auditor: refine worktree-write-confinement for sweep checkpoint writes *(curated)* *(held)*
- **#196**: Measure paired offset drift before prototyping foreground trim *(curated)* *(held)*
- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839) *(curated)*
- **#274**: Grade the input-referred white-noise floor on T1 item 5 *(curated)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(curated)*
- **#336**: xschem pin migration: migrate sky130-opamp to the fleet 3.4.7 *(curated)* *(held)*
- **#342**: Single-source the simulator-free gate: tests.yml calls design/bin/check_ci.py; drop the workflow-comparison tests *(curated)*
- **#347**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(curated)* *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(curated)* *(held)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(curated)* *(held)*
- **#474**: Correct the all-corners falling-slew improvement claim for the DR-002 resize *(curated)*
- **#493**: CI flake: Install pinned sky130 PDK hits GitHub rate limit in netlist-drift *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 8 |
| PRs awaiting review | 4 |
| Approved PRs awaiting merge | 3 |
| Curated | 14 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
