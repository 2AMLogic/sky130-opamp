# sky130-opamp

A two-stage Miller-compensated operational amplifier built with 1.8 V core
devices in [SkyWater sky130](https://github.com/google/skywater-pdk), a
130 nm open CMOS PDK. AI agents design and verify the block using
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the
open-source xschem + ngspice flow.

The [gm/ID study](sim/gm-id-characterization/README.md) informs the
[op-amp schematic](design/README.md). The [PVT characterization guide](sim/opamp-characterization/README.md)
covers the simulation setup and records. The [layout flow](layout/README.md)
assembles the input pair and PMOS mirror, bias/tail mirror, output stage
and Rz/Cc compensation network into the full core.

For dimensions, DRC coverage and deck findings, see the
[core layout report](layout/opamp_core/README.md). The
[signoff record](manifests/sky130-opamp.signoff.json) gives each T1 verdict
and its evidence, including the layout used for post-layout verification.
The [signoff guide](manifests/README.md) explains the results and how to
[regenerate the record](manifests/README.md#regenerate-cold-start).

**Built agent-native.** Every specification, decision record, testbench, and
line of documentation here is produced by AI agents working from a ratified
spec and an append-only evidence trail — not human-authored work that agents
merely assisted with. Verification is the product: every claim traces to a
recorded result under PVT corners. Where the agents hit friction with the
open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction is
filed as a public issue against the tool itself, so the fix benefits everyone
using this PDK, not just this repo.

## Why this block, on this PDK

The sky130 leg of the three-foundry op-amp twin (see sg13g2-opamp for the
program rationale). sky130's 1.8 V core devices make this the low-voltage
member of the trio — headroom discipline (cascoding choices, swing rows)
will diverge from the 3.3 V twins, and documenting *why* the same topology
sizes differently at 1.8 V is exactly the comparative evidence the twin
program exists to produce.

sky130's open ecosystem is the deepest of the three; where prior open
op-amp work exists publicly, cite it and position against it honestly
rather than ignoring it. The survey and comparison table are in
[`spec/prior-art.md`](spec/prior-art.md).

## Target specification

The [target specification](spec/target-spec.md) lists the operating
conditions and [performance targets](spec/target-spec.md#2-performance-targets)
with each row's ratification status. The 3.3 V I/O flavor is outside the
design scope ([DR-005](spec/decision-records/DR-005-io-flavor-not-served.md)).

**Integrator view (machine-parseable, fixed path):**
[`manifests/integrator.json`](manifests/integrator.json) — top cell, port
list, netlist/GDS paths, area, maturity rung. Consumer requirement rows
live in `## Consumers` in [`spec/target-spec.md`](spec/target-spec.md).
The manifest is a snapshot of the current checkout: `python
design/bin/integrator_check.py validate` (run in CI) checks its derived
fields (maturity from the signoff record, top cell and ordered ports from the
netlist, artifact paths) and `refresh` rewrites only those. `consumers`,
`spec_status` and the `evaluated_at` stamp are authored and not compared; the
manifest never embeds its own commit SHA. `gds` points at the assembled
full-core layout, `layout/opamp_core/opamp_core.gds`. Non-null artifact
paths are resolved against the repo root and must stay inside it; `gds` must
be a regular file, and `layout/opamp_stage1` (partial) is rejected however
it is spelled (`..` segments, symlinks).

## Tests

Simulator-free checks (stdlib only; no ngspice, xschem or PDK needed, run in
seconds). One runner executes the whole default gate, sequentially, stopping
at the first failure:

```
python design/bin/check_ci.py     # also: npm test / npm run check:ci
```

The runner prints each gate’s name and command before it runs. For the ordered
list, see `default_checks()` in [design/bin/check_ci.py](design/bin/check_ci.py).
The append-only evidence check runs last when enabled.

`sizing_check.py` replays the DR-002 interpolation to verify the historical
sweep summary. The DUT identity checks (`dut_identity.py`) and the netlist
checks cover the current design.

The local runner invokes the append-only check with `--local`: besides the
committed `origin/main...HEAD` comparison it compares the index and the working
tree against `HEAD` separately (so a staged edit stays visible even if an
unstaged change restores the file), applying the same guarded-path and allowlist
rules. Untracked new evidence is an addition and passes. PR CI keeps the
committed-only invocation. If `origin/main` does not resolve the append-only
check is skipped with an explicit message (so uncommitted edits are then not
checked either; run `git fetch origin main`). The runner is the single source
of the gate commands: `.github/workflows/tests.yml` calls this same script
(on `pull_request` with `--pr-base origin/<base_ref>`, the committed-only
form); it never runs xschem. The separate xschem + pinned-PDK gate
(`netlist_check.py` regeneration and the `EndToEnd` netlist tests) runs only in
`.github/workflows/design-sources.yml`.

## License

Apache-2.0.
