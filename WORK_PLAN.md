# Work Plan

Snapshot of the repository's Loom label state at the generating Guide tick — see this file's last commit date. Rows may have moved since; the live label state is authoritative.

<!-- guide:plan-body:start -->
_Generated: 2026-12-04T01:24:44Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#304**: spec: re-evaluate Consumers verdicts on DR-013 evidence, record measured opamp_core extent *(held: champion ratification hold)*
- **#355**: Characterize the sampled noise minimum and keep thermal-floor signoff open *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)

## Important

`loom:important`; taken before unlabelled work.

- **#196**: Measure paired offset drift before prototyping foreground trim *(held)*
- **#274**: Grade the input-referred white-noise floor on T1 item 5
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#274**: Grade the input-referred white-noise floor on T1 item 5 — open PR #355 (held)
- **#347**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates — open PR #348 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839)
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence
- **#336**: xschem pin migration: migrate sky130-opamp to the fleet 3.4.7
- **#342**: Single-source the simulator-free gate: tests.yml calls design/bin/check_ci.py; drop the workflow-comparison tests

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#337**: ci: build fleet-pinned xschem 3.4.7 from source instead of noble apt 3.4.4 *(held)*
- **#344**: ci: single-source the simulator-free gate in check_ci.py; drop the workflow-parity tests *(held)*
- **#348**: ci: run append-only check in the merge queue, failing closed on an unresolvable base *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#304**: spec: re-evaluate Consumers verdicts on DR-013 evidence, record measured opamp_core extent — closes #284 *(held: champion ratification hold)*
- **#355**: Characterize the sampled noise minimum and keep thermal-floor signoff open *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(curated)* *(held)*
- **#188**: Auditor: refine worktree-write-confinement for sweep checkpoint writes *(curated)* *(held)*
- **#196**: Measure paired offset drift before prototyping foreground trim *(curated)* *(held)*
- **#268**: main red a third time: item-10 attestation drifted on the 1263 resync's .gitignore — drop Loom-managed files from the inventory (klt#4839) *(curated)*
- **#274**: Grade the input-referred white-noise floor on T1 item 5 *(curated)*
- **#284**: Record the measured opamp_core area in the spec and refresh the Consumers verdicts to current evidence *(curated)*
- **#336**: xschem pin migration: migrate sky130-opamp to the fleet 3.4.7 *(curated)*
- **#342**: Single-source the simulator-free gate: tests.yml calls design/bin/check_ci.py; drop the workflow-comparison tests *(curated)*
- **#347**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)*
- **#358**: T1 item 5: grade the output-swing row with klt sim's slope_band form now that klayout-tools#5518 is closed *(curated)* *(held)*
- **#360**: Design iteration: screen a power-neutral class-AB output candidate for the output-current-limited fall slew *(curated)*
- **#361**: T1 item 5: commit a CMRR klt sim envelope with DR-008's proposed limits on the current DUT, then open DR-008's ratification PR *(curated)* *(held)*
- **#415**: check-main-clean.sh exits 3 on the daemon-written .loom/account-ranking.codex (gitignore block predates it) *(curated)* *(held)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 7 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 2 |
| Curated | 13 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
