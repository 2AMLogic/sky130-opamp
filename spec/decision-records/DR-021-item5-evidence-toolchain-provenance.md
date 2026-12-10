# DR-021: Item 5 evidence may be cited from a different toolchain than the item 9 pins, if declared per envelope

- **Status**: **proposed** — Builder agent, issue #488. Ratification is approval of the PR that carries this record. The `per_record` option was auto-selected under `--yolo` (comment on #488, confidence 88%); it is not an operator ruling and the operator may overturn it.
- **Date**: 2026-12-10
- **Decided by**: Loom Builder agent, issue #488
- **Related**: #488, DR-014, DR-018

## Context

`manifests/inventory/item9.json` pins the shipped benches to open_pdks `c6d73a35` and ngspice 42 (DR-014). All eight envelopes cited in `manifests/sky130-opamp.json` `evidence."5"` record open_pdks `f6eeac7d` and ngspice 47. Only the noise campaign was disclosed, as a `pins.exceptions[]` entry. `klt signoff --attest 9 --check` hashes content and does not compare pins to evidence, so the gap passed green.

## Decision

1. The item 9 pins stay as they are: they describe the shipped bench baseline.
2. Item 5 measurements may be cited from a different toolchain, provided each cited envelope's executed PDK stamp and ngspice version are declared in an `item9.json` `pins.exceptions[]` entry. The citation is **conditional**: it stands only until item 5 is re-run on the pins or the two model libraries are shown to agree for this block. Until then the six rows those envelopes back (gain, GBW, phase margin, slew rate, quiescent power, ICMR) carry a `toolchain_caveat` in `manifests/sky130-opamp.json` `spec_rows."5"`, the same disclosure the `input_referred_noise` gap makes. Whether those rows should instead be recorded as declared gaps is left to ratification (EE key, F1).
3. One exception entry declares open_pdks `f6eeac7d…`, worker-executed `stamp_sha256 4ca10280…` (`stamp_scope: executed`) and ngspice 47 for the eight cited item 5 envelopes. The client-scope `models_lib_sha256` is not declared: those envelopes record it with `models_staged: false` and `pdk_stamp_comparison: not_comparable`, and `capability-20261009.md` records the same hash for the pinned `c6d73a35`, so it cannot identify the executed library. The existing noise exception (DR-018) is re-declared on the same basis: its identifier changes from the client-scope `models_lib_sha256 17c208a6…` to the same executed `stamp_sha256 4ca10280…` (`stamp_scope: executed`), which the noise envelope carries. Its revision, ngspice version, evidence and disclosure are unchanged; no equivalence is claimed and DR-018 is not amended.
4. `tests/test_item5_toolchain_provenance_sweep.py` fails if a cited item 5 envelope's executed toolchain is neither the pin nor declared by an exception. It reads only `environment.remote.worker_environment.pdk` with `stamp_scope == "executed"`; an envelope with no executed stamp, or only a client-scope one, fails. A local re-run on the pinned `c6d73a35` / ngspice 42 that records no executed stamp therefore also needs an `exceptions[]` entry (or an executed stamp) before the guard accepts it.
5. No equivalence of the two open_pdks revisions is claimed, as in DR-018.
6. The shipped bench baseline named in item 9 is a pin that the cited item 5 evidence was not measured on (the eight envelopes are ngspice 47 on `f6eeac7d`). It is kept because repinning changes the other benches' cold starts and re-running is not ruled; it is the reproduction setup, not a provenance claim for item 5.

## Alternatives considered

- **Re-run item 5 on the pins** — costs simulation time and the grades may change; not ruled. The EE key (F1, F5) prefers this or a declared gap; this record does not rule it out, and decision item 2 makes the citation expire when it is done. It is the way to close the open item below.
- **Repin to `f6eeac7d` / ngspice 47** — changes the reproduction setup and cold starts of the other benches (`sim/*/pdk.json`, `design-sources.yml`).

## Spec lines affected

None. No ratified figure, pin value or grade changes.

## Sibling precedent

The twin gf180-opamp pins open_pdks `f6eeac7d` (the revision the fleet executes) and enforces it at run time (`ci_pdk_rev_check.sh`, `harness.py PINNED_PDK_REV`), so its records match the pin. sg13g2-opamp DR-0015 retains off-basis evidence but grades those rows UNVERIFIED. This record diverges from both: sky130 pins `c6d73a35` (DR-014) while the fleet executes `f6eeac7d`, and the gap is disclosed after the fact rather than prevented. The reason is scope: this issue closes a provenance disclosure, and a run-time pin check or repin changes the other benches (`sim/*/pdk.json`, `design-sources.yml`). Aligning to the twins, by repin or run-time check, stays an open item.

## Consequences

The item 9 attestation states which toolchain produced each cited item 5 measurement. The attest envelope, the cited inventory hash and the signoff record are regenerated. A later item 5 envelope from a third toolchain fails the guard until declared.

## Open items

Whether the two model libraries give equivalent results for this block is not decided. Re-running item 5 on the pins, or repinning, stays available as a later decision.
