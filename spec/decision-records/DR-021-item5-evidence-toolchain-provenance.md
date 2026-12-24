# DR-021: Item 5 evidence may be cited from a different toolchain than the item 9 pins, if declared per envelope

- **Status**: **proposed** — Builder agent, issue #488. Ratification is approval of the PR that carries this record. The `per_record` option was auto-selected under `--yolo` (comment on #488, confidence 88%); it is not an operator ruling and the operator may overturn it.
- **Date**: 2026-12-10
- **Decided by**: Loom Builder agent, issue #488
- **Related**: #488, DR-014, DR-018

## Context

`manifests/inventory/item9.json` pins the shipped benches to open_pdks `c6d73a35` and ngspice 42 (DR-014). All nine envelopes cited in `manifests/sky130-opamp.json` `evidence."5"` record open_pdks `f6eeac7d` and ngspice 47. Only the noise campaign was disclosed, as a `pins.exceptions[]` entry. `klt signoff --attest 9 --check` hashes content and does not compare pins to evidence, so the gap passed green.

## Decision

1. The item 9 pins stay as they are: they describe the shipped bench baseline.
2. Item 5 measurements may be cited from a different toolchain, provided each cited envelope's executed PDK stamp and ngspice version are declared in an `item9.json` `pins.exceptions[]` entry. The citation is **conditional**: it stands only until item 5 is re-run on the pins, or a block-specific comparison covering both the PDK and the simulator establishes the grades on the pinned toolchain. Until then the six rows those envelopes back (gain, GBW, phase margin, slew rate, quiescent power, ICMR) carry a `toolchain_caveat` in `manifests/sky130-opamp.json` `spec_rows."5"`, the same kind of disclosure the `input_referred_noise` gap makes. The seventh backed row, output swing, is named with them in the `item5_pinned_reproduction` gap. Whether those rows should instead be recorded as declared gaps is left to ratification (EE key, F1).
3. One exception entry declares `sky130A`, open_pdks `f6eeac7d…`, worker-reported `stamp_sha256 4ca10280…` (`stamp_scope: executed`) and ngspice 47 for the nine cited item 5 envelopes. The digest is SHA-256 of the text `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. Its coverage ends at the revision text. The `models_lib_sha256` identifies the submitting host's library, as recorded by its client scope and the same hash for the pinned `c6d73a35` in [the offset capability record](../../sim/offset-capability/records/capability-20261009.md). With `models_staged: false`, the executed model-file contents remain unverified. The existing DR-018 noise exception retains its original disclosure.
4. `tests/test_item5_toolchain_provenance_sweep.py` checks each cited envelope's worker PDK variant, revision stamp, digest and executed scope, plus its simulator identity and version, against the pins or that envelope's exception. A replacement citation from a pin-matching run requires an envelope with that execution metadata. A local rerun without a worker execution stamp needs a producer that captures equivalent executed provenance and a corresponding guard change before it can be cited. Adding an exception alone cannot supply the missing execution evidence.
5. Output swing is graded from a December dc-swing envelope on the same `f6eeac7d` / ngspice 47 toolchain (issue #358). It is cited in `evidence."5"`, so the exception and the reproduction gap cover it.
6. The item 9 bench pins describe the shipped reproduction setup. The archived fleet campaigns below document ngspice 46 and 47. Replacing the cited envelopes with pinned evidence requires a runner configured for `c6d73a35` / ngspice 42 that captures the executed toolchain in the resulting envelopes. Repinning would affect other benches and requires its own decision.

## Campaign comparison

The [October 30 campaign](../../sim/opamp-characterization/records/20261030-231341-26b1547-72e42c.json) reports worker stamps for `c6d73a35` with ngspice 46, and the [November 13 campaign](../../sim/opamp-characterization/records/20261113-150556-60489db-8101bf.json) reports `f6eeac7d` with ngspice 47. Both record DUT hash `e954d17d…`. Joining the AC, ICMR and slew CSVs by corner, temperature and supply gives 15 matching points per analysis. Gain, quiescent current and power, and the 40 dB ICMR edges agree at recorded precision. The maximum relative differences are 0.01330% for GBW, 0.07710% for phase margin and 0.08518% for fall slew. This agreement is specific to the two toolchains and measured points. Model-file identity and reproduction on ngspice 42 remain unverified.

The November record's top-level `pdk.matches_pin: true` and `pdk.installed_commit: c6d73a35…` describe the submitting host. For the cited simulations, use `environment.remote.worker_environment.pdk` in the envelopes. It reports the revision used by the campaign worker and is the guard's source of execution evidence.

## Alternatives considered

- **Re-run item 5 on the pins** — requires a runner with the pinned toolchain and execution provenance capture. The EE key identified a pinned rerun or a declared gap as paths for ratification. The grades may change when rerun.
- **Repin to `f6eeac7d` / ngspice 47** — changes the reproduction setup and cold starts of the other benches (`sim/*/pdk.json`, `design-sources.yml`).

## Spec lines affected

None. No ratified figure, pin value or grade changes.

## Sibling precedent

The twin gf180-opamp pins open_pdks `f6eeac7d` and checks the revision at run time (`ci_pdk_rev_check.sh`, `harness.py PINNED_PDK_REV`). sg13g2-opamp DR-0015 retains off-basis evidence and grades those rows UNVERIFIED. This record declares the November worker toolchain and leaves the grade decision to ratification. A run-time pin check or a repin would affect other benches (`sim/*/pdk.json`, `design-sources.yml`).

## Consequences

The item 9 attestation states which toolchain produced each cited item 5 measurement. The attest envelope, the cited inventory hash and the signoff record are regenerated. A later item 5 envelope from a third toolchain fails the guard until declared.

## Open items

Whether the two toolchains (PDK and simulator) give equivalent results for this block is not decided. Re-running item 5 on the pins, or repinning, stays available as a later decision.
