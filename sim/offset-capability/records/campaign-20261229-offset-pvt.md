# Offset over temperature and supply, 2026-12-29 (append-only; issue #614)

Measured data only. **Not a limit, not a ratified basis, not a pass/fail claim.**
The offset target in `spec/target-spec.md` §2 and the status of DR-009 are unchanged.

## Result

**Worst |mean| + 3σ = 29.78 mV, at `ss_mm`, 125 °C, VDD = 1.80 V** (mean +0.298 mV,
σ 9.826 mV). This covers the 27 sampled grid points only, at input common mode 0.96 V,
schematic level: no layout or package effects, no points between or beyond the grid.
Every condition returned 300 of 300 samples ok. None failed or left the sweep bracket.

| corner | T (C) | VDD (V) | requested / ok / failed | mean (mV) | sigma (mV) | abs(mean)+3 sigma (mV) | min / max (mV) |
|---|---|---|---|---|---|---|---|
| tt | -40 | 1.62 | 300 / 300 / 0 | +0.122 | 8.223 | 24.792 | -25.996 / +26.135 |
| tt | -40 | 1.80 | 300 / 300 / 0 | +0.399 | 9.482 | 28.844 | -23.489 / +28.562 |
| tt | -40 | 1.98 | 300 / 300 / 0 | -0.070 | 8.615 | 25.914 | -22.380 / +25.595 |
| tt | 27 | 1.62 | 300 / 300 / 0 | +0.017 | 8.048 | 24.162 | -27.199 / +24.085 |
| tt | 27 | 1.80 | 300 / 300 / 0 | +0.361 | 9.269 | 28.169 | -22.206 / +27.646 |
| tt | 27 | 1.98 | 300 / 300 / 0 | -0.102 | 8.505 | 25.616 | -21.216 / +26.453 |
| tt | 125 | 1.62 | 300 / 300 / 0 | -0.091 | 8.183 | 24.641 | -28.932 / +22.941 |
| tt | 125 | 1.80 | 300 / 300 / 0 | +0.292 | 9.390 | 28.462 | -22.008 / +27.572 |
| tt | 125 | 1.98 | 300 / 300 / 0 | -0.171 | 8.687 | 26.231 | -21.369 / +27.940 |
| ss | -40 | 1.62 | 300 / 300 / 0 | +0.117 | 8.176 | 24.644 | -26.233 / +25.797 |
| ss | -40 | 1.80 | 300 / 300 / 0 | +0.383 | 9.430 | 28.673 | -23.387 / +28.072 |
| ss | -40 | 1.98 | 300 / 300 / 0 | -0.047 | 8.560 | 25.727 | -22.038 / +25.704 |
| ss | 27 | 1.62 | 300 / 300 / 0 | +0.027 | 8.144 | 24.458 | -27.803 / +24.330 |
| ss | 27 | 1.80 | 300 / 300 / 0 | +0.356 | 9.385 | 28.511 | -22.501 / +27.711 |
| ss | 27 | 1.98 | 300 / 300 / 0 | -0.070 | 8.590 | 25.840 | -21.448 / +27.099 |
| ss | 125 | 1.62 | 300 / 300 / 0 | -0.027 | 8.555 | 25.692 | -30.411 / +24.435 |
| ss | 125 | 1.80 | 300 / 300 / 0 | +0.298 | 9.826 | 29.775 | -22.811 / +28.679 |
| ss | 125 | 1.98 | 300 / 300 / 0 | -0.115 | 9.032 | 27.210 | -22.861 / +29.989 |
| ff | -40 | 1.62 | 300 / 300 / 0 | +0.150 | 8.119 | 24.507 | -25.320 / +26.014 |
| ff | -40 | 1.80 | 300 / 300 / 0 | +0.418 | 9.356 | 28.486 | -23.104 / +28.555 |
| ff | -40 | 1.98 | 300 / 300 / 0 | -0.092 | 8.513 | 25.631 | -22.307 / +25.047 |
| ff | 27 | 1.62 | 300 / 300 / 0 | +0.030 | 7.869 | 23.638 | -26.363 / +23.631 |
| ff | 27 | 1.80 | 300 / 300 / 0 | +0.365 | 9.055 | 27.531 | -21.967 / +27.322 |
| ff | 27 | 1.98 | 300 / 300 / 0 | -0.137 | 8.329 | 25.123 | -20.944 / +25.650 |
| ff | 125 | 1.62 | 300 / 300 / 0 | -0.122 | 7.857 | 23.693 | -27.613 / +22.116 |
| ff | 125 | 1.80 | 300 / 300 / 0 | +0.272 | 8.998 | 27.266 | -21.526 / +26.587 |
| ff | 125 | 1.98 | 300 / 300 / 0 | -0.235 | 8.376 | 25.362 | -20.592 / +26.326 |

Saved report: `20261229-075725-campaign-pvt614b-a1030c.pvt.json`.
Recompute it from the committed klt reports with

```
python3 sim/offset-capability/bin/offset_pvt.py report --label pvt614b
```

(`tests/test_offset_pvt.py` checks the saved report and the table above against that).

## Setup

- DUT: snapshot `dut-pvt614b/opamp_core.spice`, `sha256:e954d17d085642d1d384694fc3c7799382b6d9ea777b650d60e6125fe918ce79`
  (the DR-013 netlist). The hash is checked in every used report's netlist closure.
- Bench `dut-pvt614b/offset_pvt.spice`, rendered from `bench/offset_dc.cir`: open loop,
  ideal 5 uA Iref, 2 pF load.
- Offset definition: **Vos = V(inp) - V(inn) at the first rising crossing of v(out) = 0.9 V**,
  with V(inn) = 0.96 V. The output is held at 0.9 V **at every supply** (it is not VDD/2 at
  1.62 V or 1.98 V). V(inp) - V(inn) is swept from -60 to +60 mV in 20 uV steps.
- Grid: `tt_mm`, `ss_mm`, `ff_mm` x {-40, 27, 125} °C x {1.62, 1.80, 1.98} V.
  **`sf` and `fs` are omitted.**
- One `klt sim` request per (corner, temperature) covering all three supplies,
  `monte_carlo {n: 300, seed: 20261229, vary: "mismatch"}`, `batch.capacity_wait_s = 600`,
  AWS Batch Spot fleet. No local ngspice.
- Versions: runner klt 0.10.0, client klt 0.10.15.dev961+ged0128f4ade4, ngspice-47.
  Every used run reports `runner_compatibility: match`.
- Requested conditions are confirmed per sample, not only from the request: the bench
  reads back v(vdd), v(inn) and `temper`, and a sample whose values differ from the
  request by more than 1e-6 is counted as failed. The process corner and the
  `monte_carlo` echo (n, seed, vary) are checked the same way.

## Control

`control` resubmits TT / 27 °C with n = 4 and the same seed as a separate job. All 12
samples (4 per supply) reproduce the n = 300 run exactly (max difference 0 V).

## Reading the numbers

- The seed of a sample depends on its position in the request grid. The nine
  (corner, temperature) requests share seeds, so they are paired; the three supplies
  use **different** draws. The grid therefore holds three independent sets of 300
  draws, not 27.
- For that reason the differences between supplies (for example σ at 1.80 V being about
  1 mV above σ at 1.62 V) **cannot be read as a supply effect**: they mix supply with the
  draw set. Comparisons between corners or temperatures at one supply are paired.
- The sampling standard error of σ at n = 300 is about σ/sqrt(598), so 3σ carries about
  1.2 mV of statistical uncertainty. 29.78 mV is the largest measured value, not a
  confidence bound.
- The #85 record (26.59 mV) used another DUT (DR-007 widths), common mode 0.9 V and other
  draws. The difference from it is not attributed to any one of these.

## Superseded run `pvt614` (kept, not used)

An earlier attempt added `options.ngspice_init = ["set ngbehavior=hsa"]` to shorten model
loading. Its control (the same request without that line) **failed**: with identical
reported seeds, per-sample Vos differs by up to 25.75 mV. The cause was not investigated.
Per-sample runtime showed no speed-up, so the line was removed and the whole grid rerun as
`pvt614b` without it, which is the configuration of the earlier campaigns. No `pvt614`
number is used above. `report --label pvt614` reproduces the failed control.
Three `pvt614` FF requests
(`20261229-061534-offset-pvt-mc-pvt614-ff-*`) were cancelled on the fleet
(`klt-sim-2b92d90afa4a`, `klt-sim-6216f7a71cb5`, `klt-sim-92ca311a26b5`) once the
control failure was found; only their request files exist.

## Request ledger (`pvt614b`)

A refused submission returned no samples and was retried with an identical request.
The report uses the first attempt per condition that returned samples.

| record | samples returned | fleet job | outcome |
|---|---|---|---|
| `20261229-061903-offset-pvt-mc-pvt614b-ss-t-40-a69220` | 0 | - | batch_concurrency_cap |
| `20261229-061903-offset-pvt-mc-pvt614b-ss-t27-69d6f7` | 0 | - | batch_no_capacity |
| `20261229-061903-offset-pvt-mc-pvt614b-tt-t-40-b171e2` | 900 | `klt-sim-b0f5fbb3119b` | ok |
| `20261229-061903-offset-pvt-mc-pvt614b-tt-t125-f333f9` | 0 | - | batch_concurrency_cap |
| `20261229-061903-offset-pvt-mc-pvt614b-tt-t27-55008d` | 0 | - | batch_no_capacity |
| `20261229-063209-offset-pvt-mc-pvt614b-ss-t27-4d34c1` | 900 | `klt-sim-a480165c8da2` | ok |
| `20261229-063216-offset-pvt-mc-pvt614b-tt-t125-0955ca` | 900 | `klt-sim-ecad5e1b0cb3` | ok |
| `20261229-063440-offset-pvt-mc-pvt614b-tt-t27-154df6` | 0 | - | batch_no_capacity |
| `20261229-063513-offset-pvt-mc-pvt614b-ss-t-40-2b8c69` | 900 | `klt-sim-ceed1856b7ba` | ok |
| `20261229-064910-offset-pvt-mc-pvt614b-tt-t27-22cbcb` | 900 | `klt-sim-74e6545e799e` | ok |
| `20261229-070307-offset-pvt-mc-pvt614b-ss-t125-e8dc5a` | 900 | `klt-sim-41ea92eb6a81` | ok |
| `20261229-070841-offset-pvt-mc-pvt614b-ff-t-40-22e761` | 900 | `klt-sim-c54a9821c006` | ok |
| `20261229-070841-offset-pvt-mc-pvt614b-ff-t27-48d9db` | 900 | `klt-sim-810a3949d1d8` | ok |
| `20261229-071548-offset-pvt-mc-pvt614b-ff-t125-5263a8` | 900 | `klt-sim-ab205afbfdb2` | ok |
| `20261229-061858-offset-pvt-control-pvt614b-tt-t27-0d3d1f` | 0 | - | batch_concurrency_cap |
| `20261229-063715-offset-pvt-control-pvt614b-tt-t27-7886b8` | 0 | - | batch_no_capacity |
| `20261229-065303-offset-pvt-control-pvt614b-tt-t27-882896` | 12 | `klt-sim-2dca01802005` | ok |
