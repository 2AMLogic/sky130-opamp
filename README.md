# sky130-opamp

A two-stage Miller-compensated operational amplifier on SkyWater sky130 on
[SkyWater sky130](https://github.com/google/skywater-pdk), a 130 nm open CMOS PDK — designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the
open-source xschem + ngspice flow.

**Status: schematic, PVT evidence and an assembled full-core layout
committed.** The [gm/ID study](sim/gm-id-characterization/README.md) informs
the [op-amp schematic](design/README.md), whose resized design has
[PVT characterization records](sim/opamp-characterization/README.md).
The [layout flow](layout/README.md) has four sub-blocks (the input pair and
PMOS mirror, the bias/tail mirror, the output stage, and the routed Rz/Cc
compensation network), assembled into the full core
[`opamp_core`](layout/opamp_core/README.md) (161.5 µm × 60.56 µm,
9780.44 µm²). The PDK's Magic `drc(full)`, netgen, klt extraction and LVS
pass on it. The PDK's KLayout decks report no `capm` violations, and their
`licon.7` and `m3.3ab` findings await adjudication.

In the [signoff record](manifests/sky130-opamp.signoff.json), T1 item 3 (DRC)
remains unmet because klt DRC reports `clean_partial` with zero violations
but 10 `capm` rules unchecked. Item 7 (post-layout verification) remains
unmet because the cited post-layout simulations used the GDS from before
the reroute.
Performance gaps remain, including falling slew rate; the
[target specification](spec/target-spec.md) is partially ratified.
The 3.3 V I/O flavor is not served
([DR-005](spec/decision-records/DR-005-io-flavor-not-served.md)).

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

## Target specification (partially ratified)

Twin row structure at 1.8 V primary. Swing and gain rows will show the
low-headroom trade explicitly; PVT corners on every recorded result.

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
