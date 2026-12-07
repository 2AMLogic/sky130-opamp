# Class-AB output-stage screen (issue 360)

## Candidate and standing current

Test one AC-coupled push-pull second stage on the DR-013 core. M6's gate
remains at d2. Move M7's gate from ibias to ng, return ng to ibias through
a high-poly resistor and couple d2 to ng through a MIM capacitor. A rising
d2 both cuts back the PMOS and increases NMOS sink current. When d2 falls
the NMOS backs off and M6 sources current. The resistor restores the
class-A operating point after each edge. This is a transient class-AB
stage with finite recovery time. A sustained DC load gets the original
sink bias.

The conducting output branch itself supplies the boost. DR-012's replica
subtraction consumed two standing branches. Its source follower needed to
cross an extra threshold with only about 0.1 V motion at d2. Here the MIM
transfers charge to a gate already biased for 50 µA. The budget at rest
is M6/M7 50 µA, M5 10 µA and MB1 5 µA. Both passives carry zero ideal DC
current. Include the entire reference branch when measuring supply power,
and measure the M7 branch with a series zero-volt source. The nominal
65 µA implies 117.0 µW at 1.80 V and 128.7 µW at 1.98 V. Leakage, finite
output resistance and mismatch must be measured.

## Drawn sizes and gate-drive prediction

Use the DR-007 operating densities from the [bare-device sweep](../../../gm-id-characterization/records/20260909-062847-35a9d46-full-sweep.csv).
At TT/27 °C M6 uses 14/V and M7 uses 18/V. Each carries ten 5 µA
units. Keep their DR-013 W/L per unit at 4.635/0.300 and 7.820/1.200 µm,
respectively. MOS gate area change is zero. Couple with one 31.45 µm
square MIM (about 2 pF), and restore through a 350.0 µm long 1.41 µm
wide high-poly resistor (about 81 kΩ using DR-007's resistance model).
These added passives have a real footprint. All drawn dimensions use the
0.005 µm grid.

For each corner below, linearly interpolate the sweep's |Vgs|, current
and Cgg at |Vds| = 0.9 V, scaling by total W / 2 µm. Model a drop in M6
current from 50 to 14 µA (the latter is DR-012's falling-edge sizing
point, assumed here for both corners). Use alpha = 2 pF / (2 pF + Cgg7).
For an edge short compared with Rb(2 pF + Cgg7), the rise at ng is
alpha times the rise at d2. This neglects feedback, the M7 drain's
capacitive feedthrough, loading of d2 and body/diffusion parasitics.

| Corner / VDD | ng at rest | Cgg7 | assumed d2 rise | predicted ng on fall | predicted sink |
|---|---:|---:|---:|---:|---:|
| TT / 27 °C / 1.80 V | 0.635 V | 0.461 pF | 83 mV | 0.702 V | 143 µA |
| SS / −40 °C / 1.62 V | 0.700 V | 0.464 pF | 71 mV | 0.758 V | 139 µA |

Check the gate and current at each point in the standard unity-buffer
transient before fleet submission. Capture both at a settled high output
and at the falling mid-crossing. The estimated recovery constant is 0.20 µs
versus the standard bench's 1 µs pulse width. Other pulse widths and
sustained drive are outside this screen.

## Compensation

At nominal crossover (well above the ~0.8 MHz gate-return pole), estimate
gm2 = gm6 + alpha·gm7 = (14 + 0.813·18)·50 µA = 1.43 mS.
Preserve DR-007's nominal excess Rz above 1/gm2 (~1.07 kΩ). Draw
Rz at L = 6.580 µm, about 1.77 kΩ, and keep the 15.62 µm square Cc
(about 0.50 pF) to retain the gm1/Cc design bandwidth. Loading of d2
can still move the non-dominant poles. Check the actual AC crossover
and phase at TT/27 °C before the fleet matrix grades all 15 points.

## Measurement and stop rules

Run from the repository root with the pinned PDK, DR-006 default
tolerances and the 2 pF load. The local checks above are single-point
design diagnostics. Qualification uses batch provenance.

| DUT | Analyses | First requests, maximum | Logical units |
|---|---|---:|---:|
| Candidate | ac (including Iq), tran_sr, dc_swing, icmr, tran_sr_icmr | 24 | 90 |
| DR-013 canonical | same, one campaign on its own snapshot | 24 | 90 |
| Original DR-012 sink snapshot 7fe48494 | icmr, tran_sr, tran_sr_icmr | 21 | 45 |
| Candidate mismatch | one 100-sample population each at TT/27 °C/1.80 V and FF/125 °C/1.98 V | 2 | 200 |

Maximum 71 distinct requests and 425 logical units. The PVT harness
may wait for fleet capacity and retry a rejected launch internally.
Allow one additional request per mismatch population only for a transient
infrastructure refusal with zero measurements (73 logical requests
including those retries). Stop on a missing broker, missing batch
configuration or exhausted retry. Keep any partial evidence. Do not
resubmit measured failures or replace fleet results with a local matrix.

Use pvt_sweep.py --fleet --backend batch for all three campaigns with
default paired supplies. Use the exact opamp_core.spice from record
20261010-234542-1d6c918-7dfe83 for the third. Its standard AC, swing
and slew columns come from that original record. Join on process,
temperature and supply. Check all 15 expected tuples per analysis, and
retain each diagnostic's fall classification and any failed or missing
value. Grade slew from the standard step.

Follow the bias-margin Monte Carlo design at the AC servo's DC operating
point with tt_mm / ff_mm, vary=mismatch and distinct seeds 360027 and
360125. Record branch current, supply power and output voltage. Report
successful, failed/missing, and railed (within 0.10 V of either rail)
counts per population with median, nearest-rank p95 and maximum of the
successful unrailed measurements. Report missing evidence explicitly.

Carry forward only with complete data, standard fall slew reaching
20 V/µs across the grid, zero nominal power cost against 131.92 µW,
and no new row failure or railed mismatch sample. Compare power separately
to the ≈128.7 µW row figure. Report each spread and excess without
assigning a tolerance. A measured miss gets its corner and mechanism.
Incomplete fleet evidence leaves the grid decision open.
