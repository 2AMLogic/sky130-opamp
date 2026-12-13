# AC bias-current (`ac-iq`) reconciliation and worst-case record (issue #521)

- **Date**: 2026-12-13 (issue #521, part of #3; append-only — no prior record, spec row, harness bound, or tool pin edited)
- **Baseline commit**: `93bbf33aa30b`
- **Campaign**: `20261113-150556-60489db-8101bf` (`dut.sha256: sha256:e954d17d085642d1d384694fc3c7799382b6d9ea777b650d60e6125fe918ce79`)
- **Scope**: `ac-iq` / `quiescent_power` only. The separate `tran-sr` slew-rate failure remains tracked in #497.

## Verdict summary

No accounting defect was found in extraction, polarity, rail inclusion, companion join, power conversion, or T1 item 5 signoff reading. Across all 15 corners, the replayed current and power agree with `20261113-150556-60489db-8101bf-ac.csv` to the recorded precision. The 13 current-limit failures reproduce the `unmet` grade for the campaign’s `quiescent_power` citation in `manifests/sky130-opamp.signoff.json`.

The 13/15 `ac-iq` failures arise where genuine circuit bias current (`65.1484–66.6284 µA`, `+0.23%` to `+2.51%` above the ideal `65.0 µA` 1:2:10 mirror sum due to `Vds` mismatch on the 10:1 `XM7` output mirror) meets the harness's zero-tolerance `SPEC_IQ_MAX_A = 65.0 µA` ceiling.

### Separate grades (harness ceiling vs. spec approximate power)

- **Current harness grade (`iq_a <= 65.0 µA`, `ac-iq-request.json` / `pvt_sweep.py`)**: **FAIL — 2/15 pass, 13/15 fail.**
  - Passing corners: `ss / −40 °C / 1.62 V` (`64.2433 µA`, margin `+0.7567 µA`) and `ss / 27 °C / 1.62 V` (`64.7358 µA`, margin `+0.2642 µA`).
  - Nominal failing corner: `tt / 27 °C / 1.80 V` (`65.7449 µA`, margin `−0.7449 µA`, `+1.15%`).
  - Worst-case failing corner (paired grid): `ff / 125 °C / 1.98 V` (`66.6284 µA`, margin `−1.6284 µA`, `+2.51%`).
  - 45-point cartesian cross-check (`20261011-194651-046fe81-86146b-ac.csv`): 6/45 `<= 65.0 µA`, 39/45 `> 65.0 µA`; worst `66.6840 µA` / `132.034 µW` at `sf / 125 °C / 1.98 V`.
- **Comparison to `spec/target-spec.md` §2 approximate power figures (ratified by DR-003 without a tolerance; DR-017 proposes `±3%` = `63.05–66.95 µA`, unratified)**:
  - Nominal `tt / 27 °C / 1.80 V`: `118.341 µW` vs. `≈ 117.0 µW` (`+1.341 µW`, `+1.15%`).
  - Binding `ff / 125 °C / 1.98 V`: `131.924 µW` vs. `≈ 128.7 µW` (`+3.224 µW`, `+2.51%`).
  - Supply-conversion divergence at `ss / 125 °C / 1.62 V`: `105.540 µW` sits below both ratified power figures (DR-003 ratifies no 1.62 V power figure), yet fails the `65.0 µA` current ceiling at `65.1484 µA` (`+0.23%`).

## Bench setup and accounting audit

Checked against `sim/opamp-characterization/netlist-snapshots/20261113-150556-60489db-8101bf/`:

- **Body parity**: `ac-iq-body.spice` is byte-identical to `ac-body.spice`. Both instantiate `opamp_core.spice` (`Cload out 0 2p`, `Vss vss 0 dc 0`, `Vdd vdd 0 dc 1.8`, `Iref vdd ibias dc 5u`, `Bcm cm 0 V = 0.5*v(vdd)`, `Vinp inp cm dc 0 ac 1`, `Rfb out inn 1e12`, `Cfb inn 0 1`).
- **Polarity**: SPICE `i(vdd)` is negative when `Vdd` supplies current (`-64.2433` to `-66.6284 µA`). Both `ac-iq-request.json` (`.meas dc iq_a param='-i_vdd_a'`) and `pvt_sweep.py:ac_row` (`iq_a = -i_vdd_a`) negate `i(vdd)` to positive supply current.
- **Rail inclusion**: `Vdd` supplies the 5 µA reference branch (`Iref` -> `XMB1`), first-stage load (`XM3`/`XM4`), and second-stage output (`XM6`). Including `Iref` matches DR-002 §(a)'s `65 µA` budget (`10 µA + 50 µA + 5 µA`; `65 µA × 1.80 V = 117.0 µW`, `65 µA × 1.98 V = 128.7 µW`). No DC current leaks through `Cload`, `Cfb`, `Rfb`, `Bcm`, or `Vinp` (see rail-conservation check below).
- **Power conversion**: `pq_w = -i_vdd_a * vdd_v` is reported ungraded in `ac-iq-request.json` and recomputed as `iq_a * vdd` in `ac_row`; all 15 points match between envelope and CSV within `.meas` 6-significant-figure print precision (max relative delta `4.38e-6` at `sf / 27 °C`).
- **Missing companion negative check**: `pvt_sweep.py:ac_row` raises `HarnessError` when `iq_info` is `None`, lacks `i_vdd_a`, or contains a non-finite value; `run_klt_analyses` records an error and emits no zero-current CSV row when an `ac-iq` companion unit is absent.
- **Convergence diagnostics**: 12 of 15 `ac-iq` units log warning-only `nonconvergence` (`Warning: Dynamic gmin stepping failed`), which ngspice recovers via true gmin stepping (`engine_exit_code = 0`), producing identical DC operating-point currents in `dc` and `op`.

## 15-point offline replay (`ac-iq` envelope vs. `ac.csv`)

Joined on `(process, temperature_c, vdd_v)` with `Cload = 2 pF` and `Iref = 5 µA`:

| Corner | `vdd_v` (V) | `i_vdd_a` (µA) | `iq_a` env/CSV (µA) | `pq_w` CSV (µW) | Margin vs `65.0 µA` (µA) | Harness grade | Spec `≈` power ref |
|---|---:|---:|---:|---:|---:|---|---|
| `ss / −40 °C` | 1.62 | −64.2433 | 64.2433 | 104.074 | +0.7567 | pass | n/a (no 1.62 V ref) |
| `ss / 27 °C` | 1.62 | −64.7358 | 64.7358 | 104.872 | +0.2642 | pass | n/a (no 1.62 V ref) |
| `ss / 125 °C` | 1.62 | −65.1484 | 65.1484 | 105.540 | −0.1484 | fail | n/a (< both spec µW) |
| `fs / −40 °C` | 1.80 | −65.2266 | 65.2266 | 117.408 | −0.2266 | fail | +0.35% vs ≈117.0 µW |
| `fs / 27 °C` | 1.80 | −65.4613 | 65.4613 | 117.830 | −0.4613 | fail | +0.71% vs ≈117.0 µW |
| `tt / −40 °C` | 1.80 | −65.5395 | 65.5395 | 117.971 | −0.5395 | fail | +0.83% vs ≈117.0 µW |
| `fs / 125 °C` | 1.80 | −65.6996 | 65.6996 | 118.259 | −0.6996 | fail | +1.08% vs ≈117.0 µW |
| `tt / 27 °C` | 1.80 | −65.7449 | 65.7449 | 118.341 | −0.7449 | fail | +1.15% vs ≈117.0 µW |
| `sf / −40 °C` | 1.80 | −65.8438 | 65.8438 | 118.519 | −0.8438 | fail | +1.30% vs ≈117.0 µW |
| `tt / 125 °C` | 1.80 | −65.9654 | 65.9654 | 118.738 | −0.9654 | fail | +1.49% vs ≈117.0 µW |
| `sf / 27 °C` | 1.80 | −66.0214 | 66.0214 | 118.839 | −1.0214 | fail | +1.57% vs ≈117.0 µW |
| `sf / 125 °C` | 1.80 | −66.2239 | 66.2239 | 119.203 | −1.2239 | fail | +1.88% vs ≈117.0 µW |
| `ff / −40 °C` | 1.98 | −66.4198 | 66.4198 | 131.511 | −1.4198 | fail | +2.18% vs ≈128.7 µW |
| `ff / 27 °C` | 1.98 | −66.5069 | 66.5069 | 131.684 | −1.5069 | fail | +2.32% vs ≈128.7 µW |
| `ff / 125 °C` | 1.98 | −66.6284 | 66.6284 | 131.924 | −1.6284 | fail | +2.51% vs ≈128.7 µW |

## Reproducible branch-current decomposition (circuit follow-up)

Single-corner DC operating-point probes on the committed `20261113-150556-60489db-8101bf` snapshot (`ac-iq-body.spice` + `opamp_core.spice`) using the campaign engine and model library (`ngspice-47`, `sky130A` `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `sky130.lib.spice` `sha256:17c208a699228f5acb87bf59c09c22a4c4d3937b6766b4957737d34e8e075f64`):

| Corner (PVT) | `i(vdd)` (µA) | `i(vss)` (µA) | `I(XMB1)` ref (µA) | `I(XM5)` tail (µA) | `I(XM7)` out (µA) | `V(ibias)` (V) | `V(tail)` (V) | `V(out)` (V) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ss / −40 °C / 1.62 V` (pass) | −64.2433 | +64.2433 | 5.0000 | 8.5935 | 50.6498 | 0.6909 | 0.0872 | 0.8097 |
| `tt / 27 °C / 1.80 V` (fail) | −65.7449 | +65.7449 | 5.0000 | 9.4400 | 51.3049 | 0.6281 | 0.2102 | 0.8998 |
| `ff / 125 °C / 1.98 V` (worst) | −66.6284 | +66.6285 | 4.9999 | 9.7802 | 51.8470 | 0.5502 | 0.3495 | 0.9900 |

- Rail current is conserved (`-i(vdd) == +i(vss)` to `<= 0.05 nA`).
- The excess above `65.0 µA` comes from `Vds` mismatch across the 10:1 NMOS output-sink mirror `XM7`: at `ff / 125 °C / 1.98 V`, `V(out) = 0.9900 V` exceeds `V(ibias) = 0.5502 V` by `+0.4398 V`, raising `I(XM7)` to `51.8470 µA` (`+1.8470 µA` above 50 µA) while `I(XM5) = 9.7802 µA` (`−0.2198 µA` below 10 µA) only partially offsets it. At `ss / −40 °C / 1.62 V`, low `V(tail) = 0.0872 V` compresses `I(XM5)` to `8.5935 µA` (`−1.4065 µA`), pulling total `Iq` below `65.0 µA`.
- Any circuit follow-up targeting a strict `<= 65.0 µA` ceiling without ratifying DR-017's proposed tolerance must reduce `XM7` mirror excess (e.g., cascoding or lowering nominal `Iref`/mirror ratio) while verifying GBW, phase margin, slew rate, and swing across the full PVT grid.

### Reproducer commands

1. **Offline replay + missing-companion regression**:
   ```bash
   python3 -m unittest discover -s tests -p test_pvt_sweep.py -k AcIqReconciliationTests -v
   ```
2. **Pinned T1 item 5 signoff reader comparison** (`.github/workflows/signoff.yml`):
   ```bash
   uvx --from "klayout-tools==0.8.0" klt signoff \
     --manifest manifests/sky130-opamp.json \
     --tiers-doc manifests/design-evidence-tiers.md \
     --format json
   ```
   On `93bbf33aa30b`, the reader exited with code `3` and produced output byte-identical to `manifests/sky130-opamp.signoff.json`. Item 5 grades `manifests/envelopes/20261113-150556-60489db-8101bf-ac-iq.klt.json` as `unmet` for `quiescent_power` with reason `check_failed`. The envelope’s `metrics.sim__corner__failed_count` is 13. The item-level `detail.critical_metric_blockers` also reports 13 in this manifest order because AC-Iq is the first failing citation.
3. **Worst-case `ff / 125 °C / 1.98 V` single-corner SPICE probe**:
   Include `sim/opamp-characterization/netlist-snapshots/20261113-150556-60489db-8101bf/ac-iq-body.spice` (with sibling `opamp_core.spice`) after `.lib "<sky130A>/libs.tech/ngspice/sky130.lib.spice" ff` and `.temp 125`, run `alter Vdd = 1.98`, `dc Vinp 0 1m 1m`, and measure `i(vdd)` / `i(vss)` at `0` (reproduces `i(vdd) = -6.66284e-05 A`, `Pq = 1.31924e-04 W`).
