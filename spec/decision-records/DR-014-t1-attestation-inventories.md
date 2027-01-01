# DR-014: T1 items 9 and 10 — commit attestation inventories now, produce envelopes when a klt release has `--attest`

- **Status**: **proposed** — drafted by the Builder agent (issue #221). Ratification is approval of the PR that carries this record. No ratified spec figure is touched.
- **Date**: 2026-10-17
- **Decided by**: Loom Builder agent, issue #221
- **Related**: #221, `manifests/design-evidence-tiers.md` (T1 items 9, 10), klayout-tools#2844

## Context

Items 9 (Testbenches shipped) and 10 (Repo hygiene) of `manifests/sky130-opamp.signoff.json` are `unmet` / `no_evidence`: `manifests/sky130-opamp.json` cites evidence only for items 1 and 8. These items must cite a tool-produced generic envelope from `klt signoff --attest {9,10} --inventory FILE`. That flag is in no released klayout-tools: PyPI latest is 0.7.0 (checked 2026-10-17) and `signoff.yml` pins `==0.7.0`; only a post-0.7.0 dev build has it.

## Decision

1. Commit the two inventories now: `manifests/inventory/item9.json` and `manifests/inventory/item10.json` (`schema_version` 1, `kind` `t1-attestation-inventory`, read from the dev build's `klayout_tools/signoff_attest.py`).
2. **Wait** for a klt release containing #2844 before producing envelopes, citing them, bumping the `signoff.yml` pin or adding `--check` steps. Envelopes are not hand-written and CI is not pinned to a dev build.
3. Phase B (one command per item once released): `uvx --from "klayout-tools==X.Y.Z" klt signoff --attest N --inventory manifests/inventory/itemN.json -o <envelope>`, cite the envelope hashes in `manifests/sky130-opamp.json`, bump the pin (`tests/test_klt_pin_sync.py` must stay green) and the `pins.tools.klayout-tools` value in `item9.json`, add `--check <envelope>` steps to `signoff.yml`, regenerate `manifests/sky130-opamp.signoff.json`.

### Inventory content choices

- Every command is run by `--check` on the `signoff.yml` runner, which has no PDK, no xschem and no ngspice. Only commands that pass there are listed.
- **Item 9 cold start** is `python3 -m unittest discover -s tests -p 'test_*sweep.py'` (the PDK-free harness tests of the three sweep drivers). It does **not** regenerate the 45-run PVT or 120-run gm/ID evidence; those cold starts need the pinned PDK and ngspice and stay documented in `sim/*/README.md`. The item-9 attestation therefore claims "benches are shipped, hashed and pinned, and the harness logic passes", not "measurements were reproduced" — and not "harness bytes are hashed": the `sim/lib/` modules a bench imports stay outside the hash, and only their *logic* is exercised, by the cold start. The same command runs DR-021’s item 5 envelope-provenance guard.
- Item 9 pins: PDK `sky130A` at `open_pdks_commit` `c6d73a35f524070e85faff4a6a9eef49553ebc2b` (equal to `sim/gm-id-characterization/pdk.json` and `PDK_VERSION` in `design-sources.yml`), tools `klayout-tools` and `ngspice` 42. Amended by DR-021 (issue #488): item 5 evidence may be cited from a different toolchain when each cited envelope's executed PDK and ngspice are declared in `pins.exceptions[]`; the pins themselves are unchanged.
- **Which `sim/lib/` modules enter the inventory** (amended by issue #302): a `sim/lib/` module enters item 9's inventory when it **owns ratified spec data** — a figure, table or identity drawn from `spec/` or a decision record. Behavioural plumbing imported by a bench does **not** enter: its correctness is covered by the item-9 cold start, not by a content hash, and a hash would tax every plumbing edit with an envelope + manifest-pin + signoff re-roll in the same commit. The first entry under this rule is `sim/lib/corners.py`, the single owner of the ratified five-corner list, three-temperature grid and corner→VDD pairing (DR-002 Sec (f)); the cold start already catches a corner-name or VDD edit, but a silent edit to the ratified temperature grid (`DEFAULT_TEMPS_C`) ships green (measured, issue #302: the cold start passes 186/186 with 125.0 → 110.0 while `tests/test_corners_single_owner.py`, which does assert the values, is not matched by the cold-start pattern) — the content hash closes exactly that hole. Item 9 also includes `sim/lib/point_identity.py`. It owns the ratified `(corner, temp_c, vdd_v)` identity used by the inventoried PVT sweep driver.
- **Bench READMEs are outside item 9's hash list** (issue #552, operator ruling of 2026-12-24, option `a`). `sim/gm-id-characterization/README.md`, `sim/opamp-characterization/README.md` and `sim/offset-capability/README.md` leave `testbenches`. The 16 bench files (drivers, templates and decks, `pdk.json` pins, and two `sim/lib/` owner modules) keep their hashes. The PDK-free cold start reads no README, so a prose edit previously triggered a new hash without exercising another check.

  klt accepts `attest: presence` on item 10 `hygiene` entries and rejects it on item 9 `testbenches` (checked on 0.8.0 and 0.10.9, issue #552). The three `hygiene` entries fail on a missing README and record presence without a content hash. Item 10 also replays `unittest tests`, which checks selected result links and a summary count in the offset README through `tests/test_offset_drift_continue.py`.

  The cold-start invocations ship in the bench READMEs. Their text can change or disappear with both attestations still passing. The append-only check covers committed evidence paths and leaves the bench READMEs outside its scope. The hashed driver docstrings state the primary commands for `sweep.py`, `pvt_sweep.py` and `psrr_noise_sweep.py`. The `offset_probe.py` docstring gives the usage form, and the seeded runs are in the offset README. See Alternatives considered for the deferred invocation checks.
- **Item 10 hygiene files.** Item 10 hashes the root `README.md`, `LICENSE` and three CI workflows (`design-sources.yml`, `signoff.yml` and `tests.yml`). It also checks that the three bench READMEs above exist. Loom resyncs can rewrite `.gitignore` and `CLAUDE.md` independently of project hygiene, so both files leave the inventory under the [#268 ruling](https://github.com/2AMLogic/sky130-opamp/issues/268#issuecomment-7355197928) and the [klt inventory guidance](https://github.com/2AMLogic/klayout-tools/pull/4843).

  The root README describes the block, links to the spec table and explains
  how to reproduce the checks. Keep changing results in the
  [core layout report](../../layout/opamp_core/README.md) and
  [signoff record](../../manifests/sky130-opamp.signoff.json), with links
  from the README. This lets DRC findings, post-layout evidence and tier
  verdicts change without rewriting the README. Item 10 still hashes every
  byte of the README, so edits to it require re-attestation in the same PR.
  See [klt 0.10.9 inventory guidance](https://github.com/2AMLogic/klayout-tools/blob/af4268097dde4c1abbd3bc862dd3fa95b6c5e952/docs/cli/signoff.md#L2820-L2830).
- **Re-attestation and owner approval.** Changes to the hygiene evidence come to the owner for approval. For #447 the owner accepted the agent-produced envelope and requested a fresh run on the merged base with the live re-hash test restored. [Operator ruling, 2026-12-28](https://github.com/2AMLogic/sky130-opamp/pull/447#issuecomment-8159338995)
- **Item 10 checks** (issues #345 and #268). The eight simulator-free commands in `manifests/inventory/item10.json` also run in `design/bin/check_ci.py`, which drives the `unit-tests` job. They include the unit tests under `tests/` and `layout/bin/`. Every inventoried command must be able to run while klt is producing the replacement item 10 envelope.

  The live test in `design/bin/test_committed_evidence.py` re-hashes the artifacts cited by the committed generic envelopes and requires a verified item 10 inventory. `check_ci.py` runs it outside both discovery directories. This lets klt generate a new envelope in one pass when the inventory changes. The standalone checker still runs in both `signoff.yml` and `check_ci.py`.

  The CI runner also checks artifact manifests, verifies layout evidence inputs, and runs the simulator-free netlist comparison controls. It runs the append-only check when a base ref is available. Full netlist regeneration requires xschem and the PDK and provides item 1 evidence.

## Alternatives considered

- **Hand-write the envelopes** — rejected: the checklist expects tool-produced evidence for items 1/9/10.
- **Pin CI to a git/dev build of klt** — rejected: unreproducible.
- **Full-sweep cold start** — rejected for the reason above; it cannot run in the signoff job.
- **Presence-only checks for `.gitignore` and `CLAUDE.md`.** klt 0.10.9 supports these checks, as the bench README entries demonstrate. Item 10's [checklist](../../manifests/design-evidence-tiers.md) calls for a README, its spec table, a license and a CI workflow. It has no requirement for either Loom-managed file. Dropping the two entries means deleting either file will no longer fail item 10.
- **Section checks for the root README.** The gf180 twin checks required sections and reproduction instructions. Its README can change between attestations. Here the #268 ruling covers only the two Loom-managed files. The README edit in [#307](https://github.com/2AMLogic/sky130-opamp/issues/307) required fresh item 10 evidence. Linking to the reports keeps future status edits outside the hashed file. Adopting section checks would be a separate inventory decision. [gf180 checker](https://github.com/2AMLogic/gf180-opamp/blob/d7ad6ec0/manifests/t1_attest.py#L369-L401)
- **`cold_start.documented_argv` for the three benches** (issue #552; in the pinned klt 0.10.9, since 0.10.0) — not adopted. It records a reproducing command in the attestation envelope beside the `argv` that actually runs, so it would pin a command string outside the READMEs. But klt never executes it, checks neither that it is runnable nor that it relates to `argv`, and does not compare it with the README: on its own it is a second copy that can go stale with the gates green. The #552 ruling covers removing the README hashes only; adding this disclosure can be decided separately.
- **A repo-side README invocation cross-check, as in the gf180-opamp twin** (issue #552) — not adopted here; this is a divergence between the twins. gf180-opamp's `manifests/t1_attest.py` fails its testbench attestation when a bench README documents no `python3 <experiment dir>/<driver>` invocation, and records the matched command as `documented_invocation` in `manifests/attest/testbench-inventory.json`. That checks the README text without hashing the whole README. The check is repo-side Python, so nothing in klt prevents porting it: it does not depend on gf180-opamp's hand-written envelopes, which are not used here. It is left out only because the #552 ruling covers removing the README hashes, and a new gate on README content is a separate decision. Until one is made, this repo has the residual gap named above and gf180-opamp's check has no counterpart here.

## Spec lines affected

None. Evidence packaging only.

## Open items

- Phase B, tracked by the follow-up issue filed with this PR.
- Negative control (Phase A, dev klt, scratch edit of `README.md`): `--check` against a fresh envelope reported `status: drifted` on that file's `content_hash`; to be repeated against the released klt in Phase B.
