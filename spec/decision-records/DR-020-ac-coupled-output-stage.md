# DR-020 — AC-coupled push-pull drive for the output sink

- **Status**: proposed
- **Date**: 2026-12-04
- **Decided by**: Builder, [issue 360](https://github.com/2AMLogic/sky130-opamp/issues/360)

## Decision

Keep the DR-013 output stage. The AC-coupled M7 candidate misses the ≈20 V/µs
slew target in both directions in both design probes. At TT/27 °C its fall
improves from the archived 14.64 to 15.73 V/µs. At SS/−40 °C it worsens
from 11.03 to 7.16 V/µs. These candidate values are single-point ngspice 47
measurements on the pinned PDK. Fleet binding corners and power remain open.
The [tables](../../sim/opamp-characterization/variants/class-ab/tables.out.md)
give the full paired-supply identities, archived controls and pre-fleet probes.

## Mechanism and compensation

The coupling capacitor raises an already conducting sink gate. Between
the high plateau and the falling mid-crossing, M7 source current rises
from 52.64 to 77.79 µA at TT and from 52.12 to 72.40 µA at cold SS.
DR-012's follower failed to turn on. This stage does turn on, but the
available drive is smaller than the bare-device sizing estimate. At SS,
d2 moves 29 mV and the M7 gate moves 18 mV, against predicted movements
of 71 and 58 mV. Feedback and the extra capacitance on d2 are plausible
contributors. Current at a single crossing cannot apportion the full
80–20% transit time among the input stage, Miller current and output drive.
[Pre-submission plan](../../sim/opamp-characterization/variants/class-ab/PLAN.md)
and [measured probe record](../../sim/opamp-characterization/records/20261204-092005-b60f35f7-1afd02-class-ab-probes.json).

With Rz reduced to about 1.77 kΩ and Cc retained at about 0.50 pF, the TT
AC probe meets the 60 dB gain, 16 MHz GBW and 60° phase-margin figures
(65.81 dB, 22.47 MHz, 68.16°). The AC solver recovered after a dynamic
gmin-stepping warning. MOS drawn gate area is 153.150 µm² for both DUTs.
The added MIM plate is 989.10 µm² and the bias resistor body is
493.50 µm² by drawn W × L, excluding contacts, spacing and routing.
[Candidate netlist](../../sim/opamp-characterization/variants/class-ab/output-stage.spice).

## Power, comparison and missing measurements

The nominal supply-current budget is 65 µA. At FF/125 °C/1.98 V that budget
predicts 128.7 µW. The archived canonical measures 131.92 µW (+3.22 µW
against the row figure) and DR-012's sink measures 154.89 µW (+22.97 µW
against canonical). M7 source current on a pulse is insufficient to grade
quiescent supply power. The candidate's excess against both figures is
unmeasured. No power-neutrality claim or grading band follows from the
zero-added-branch budget.

The candidate matrix stopped in artifact-store preflight before any
submission. The submit host could not reach the fleet broker. Both mismatch
requests are prepared. TT/27 °C and FF/125 °C each have 0 collected of 100
planned samples. Simulator failures, rails, median, p95 and maximum are
unmeasured in each population. The candidate's DC swing, ICMR, grid AC,
grid slew and power binding corners remain unmeasured. Input-noise evidence
for this candidate is also absent. The ≈20 V/µs rise misses are 16.67 V/µs
at TT and 16.30 V/µs at cold SS. T1 item 5 stays open.

The table uses archived DR-013 standard record `20261011-140526-04489d4-7e5893`,
its ICMR diagnostic `20261011-201913-046fe81-7c5771`, and DR-012's
standard record `20261010-234542-1d6c918-7dfe83`. Its cold-SS canonical
value rounds to 11.03 V/µs. The more recent envelope cited in issue 360
rounds to 11.04. A dash means no measurement in that column. Only
the DR-013 control currently has a classified ICMR-aware fall at all 15
points. The next fleet run must use DR-012's original sink snapshot for
that diagnostic.

## Reproduction and outstanding fleet work

Run `python3 sim/opamp-characterization/variants/class-ab/report.py` at
the repository root to regenerate the tables, verify the DUT snapshots
and compare historical binding corners. Run the three local requests
(`drive-tt`, `drive-ss`, `comp-tt`) with
`klt sim <request.json> --backend local --pdk-root <pinned-root>`.
The [request directory](../../sim/opamp-characterization/netlist-snapshots/20261204-092005-b60f35f7-1afd02) contains the measured DUT, bodies
and request parameters, including both seeded batch mismatch requests.

Use the following commands on a batch submit host with a reachable artifact
broker. Each matrix captures its own DUT. Preserve the batch job identities
and raw-artifact manifests. For mismatch, retain the complete responses for
reduction by sample index under the population rules in the plan.

```sh
pvt=sim/opamp-characterization/bin/pvt_sweep.py
simdir=sim/opamp-characterization
matrix=ac,tran_sr,dc_swing,icmr,tran_sr_icmr
python3 "$pvt" --fleet --backend batch --analyses "$matrix" --netlist "$simdir/variants/class-ab/output-stage.spice"
python3 "$pvt" --fleet --backend batch --analyses "$matrix" --netlist design/netlist/opamp_core.spice
python3 "$pvt" --fleet --backend batch --analyses icmr,tran_sr,tran_sr_icmr \
  --netlist "$simdir/netlist-snapshots/20261010-234542-1d6c918-7dfe83/opamp_core.spice"
```

The full three-way fleet comparison and mismatch spread remain on issue 360.
