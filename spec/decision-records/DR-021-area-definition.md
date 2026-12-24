# DR-021: Area reporting convention for the Area row

- **Status**: **proposed**. The Area row stays OPEN under DR-003. Merging the PR that introduces this record does not ratify it.
- **Date**: 2026-12-07
- **Decided by**: Proposal for operator review, from the EE-key review of PR #304 (finding F2).

## Context

The integrator manifest previously used the compose report’s bounding box.
The input pin stubs end at y = 25.50 µm, the compose report’s upper edge.
A 0.30 µm-wide top-cell route on GDS layer 69/20 has a horizontal segment
centered at y = 28.00 µm, setting the routed GDS upper edge at 28.15 µm
(2.65 µm beyond the compose report’s box). The measured bounding-box area
is 9780.44 µm².
The sibling `sg13g2-opamp` proposes the same convention in its
`0007-area-definition` record, with a committed measurement and a hash-keyed
check.

## Decision

Propose that the reported area of `opamp_core` is the **width × height of
the bounding box of drawn geometry** across all layers of the top cell and
its instances, including routes and pin stubs. Text origins are excluded.
Run `python3 layout/opamp_core/check_area.py` to measure this extent from
the committed GDS.

The measurement is committed as [`layout/opamp_core/area.json`](../../layout/opamp_core/area.json)
with the GDS SHA-256, the bounding box, and two secondary figures that the
spec quotes for context: the sum of per-layer merged areas (2668.48 µm²) and the
projected union of all layers (1205.30 µm²). `design/bin/integrator_check.py
validate` fails when the published top cell, the GDS hash, the record's bounding-box area, or
`manifests/integrator.json` `area_um2` disagree, so a re-routed layout cannot
keep a stale footprint. The signoff job also runs the [KLayout geometry
check](../../layout/opamp_core/check_area.py) on the same record. It compares
bounding-box coordinates at GDS database-unit precision and checks the final
areas to 0.01 µm².

## Alternatives considered

- **Per-layer merged sum (2668.48 µm²)** — counts overlapping layers repeatedly, so it is not a footprint.
- **Projected union (1205.30 µm²)** — closest to covered silicon, but excludes the white space a consumer must reserve, and `klt stats` cannot reproduce it.
- **The compose report's `bbox_um`** — understates the routed extent (25.5 µm top edge versus 28.15 µm in the GDS).

## Spec lines affected

The §2 Area row records the measured extent. DR-003 leaves its target open.

## Consequences

Each re-route changes the GDS hash and fails the check until `area.json` and
`area_um2` are re-measured. The geometry check recomputes the per-layer sum
and the projected union to the record’s precision of 0.01 µm². The convention
penalises pin stubs, which is deliberate for a footprint that consumers must reserve.

**Caveat carried from the precedent.** The twin `sg13g2-opamp` `0007-area-definition` states its bounding box is "not necessarily a legal placement boundary, a pad-ring footprint, a keepout budget, or an area target. Integrators must still add spacing, guard rings, routing channels and ring/keepout allowances." The same applies here: the bbox is a reporting convention, not a keepout budget.

## Open items

The area target and ratification of the pin-stub convention remain open.
