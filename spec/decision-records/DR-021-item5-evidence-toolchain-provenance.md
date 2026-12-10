# DR-021: Item 5 evidence may be cited from a different toolchain than the item 9 pins, if declared per envelope

- **Status**: **proposed** — Builder agent, issue #488. Ratification is approval of the PR that carries this record. The `per_record` option was auto-selected under `--yolo` (comment on #488, confidence 88%); it is not an operator ruling and the operator may overturn it.
- **Date**: 2026-12-10
- **Decided by**: Loom Builder agent, issue #488
- **Related**: #488, DR-014, DR-018

## Context

`manifests/inventory/item9.json` pins the shipped benches to open_pdks `c6d73a35` and ngspice 42 (DR-014). All eight envelopes cited in `manifests/sky130-opamp.json` `evidence."5"` record open_pdks `f6eeac7d` and ngspice 47. Only the noise campaign was disclosed, as a `pins.exceptions[]` entry. `klt signoff --attest 9 --check` hashes content and does not compare pins to evidence, so the gap passed green.

## Decision

1. The item 9 pins stay as they are: they describe the shipped bench baseline.
2. Item 5 measurements may be cited from a different toolchain, provided each cited envelope's executed PDK revision and ngspice version are declared in an `item9.json` `pins.exceptions[]` entry.
3. One exception entry declares `f6eeac7d…` / `models_lib_sha256 17c208a6…` / ngspice 47 for the eight cited item 5 envelopes.
4. `tests/test_item5_toolchain_provenance_sweep.py` fails if a cited item 5 envelope's executed toolchain is neither the pin nor declared by an exception.
5. No equivalence of the two open_pdks revisions is claimed, as in DR-018.

## Alternatives considered

- **Re-run item 5 on the pins** — costs simulation time and the grades may change; not ruled.
- **Repin to `f6eeac7d` / ngspice 47** — changes the reproduction setup and cold starts of the other benches (`sim/*/pdk.json`, `design-sources.yml`).

## Spec lines affected

None. No ratified figure, pin value or grade changes.

## Consequences

The item 9 attestation states which toolchain produced each cited item 5 measurement. The attest envelope, the cited inventory hash and the signoff record are regenerated. A later item 5 envelope from a third toolchain fails the guard until declared.

## Open items

Whether the two model libraries give equivalent results for this block is not decided. Re-running item 5 on the pins, or repinning, stays available as a later decision.
