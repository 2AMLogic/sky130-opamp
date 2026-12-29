# DR-020 — AC-coupled push-pull drive for the output sink

- **Status**: proposed
- **Date**: 2026-12-04 (pre-fleet probes); fleet evidence 2026-12-23
- **Decided by**: Builder, [issue 360](https://github.com/2AMLogic/sky130-opamp/issues/360)

## Decision

Keep the DR-013 output stage. The AC-coupled M7 candidate is not carried
forward. On the batch fleet its standard falling slew reaches 20 V/µs at none
of the 15 paired points: 7.16 V/µs at SS / −40 °C / 1.62 V to 17.19 V/µs at
FF / 125 °C / 1.98 V. Its rising slew also falls below the floor at every
point, 16.25 to 17.02 V/µs against 19.88 to 20.89 V/µs for DR-013, a loss of
3.6 to 4.0 V/µs. At the power-binding corner, 55 of 100 mismatch samples
exceed the canonical worst case. At FF / 125 °C / 1.98 V the median is 132.89 µW, the p95
139.68 µW and the maximum 144.63 µW, against the canonical worst case of
131.92 µW and the ratified row figure of 128.7 µW. Nominal grid power remains
undetermined pending the candidate's AC/Iq measurements. Three carry-forward
conditions already fail. The data are incomplete, standard fall slew misses
at all 15 points, and rising slew newly fails at 14 points where DR-013 passes.
The [tables](../../sim/opamp-characterization/variants/class-ab/tables.out.md)
give every point, binding corner and gap; the records are named in
[records.json](../../sim/opamp-characterization/variants/class-ab/records.json).

## Fleet evidence (2026-12-23)

**Slew.** Standard 0.3–0.7·VDD unity-buffer steps, 2 pF load, runner klt
0.10.0 and ngspice 47. Falling slew improves against the archived DR-013
record at 11 of 15 points (all of FF, SF and TT, and FS at 27 and 125 °C) and
degrades at 4: all three SS points (7.16 against 11.03, 11.34 against 13.22,
13.67 against 13.74 V/µs) and FS / −40 °C (13.04 against 13.83). The binding
corner is therefore unchanged in identity and worse in value. The candidate is
below DR-012's sink at all 15 points (12.03 to 21.41 V/µs). Rising slew drops
by 3.6 to 4.0 V/µs at every point; DR-013 misses the strict 20.0 V/µs floor at
one point, the candidate at 15. The fleet reproduces the pre-fleet local
probes at TT / 27 °C and SS / −40 °C to within 0.0012 V/µs.

**Swing and ICMR.** At SS / −40 °C / 1.62 V, the candidate's buffer swings
from 0.2545 to 1.2029 V. Its 0.9485 V span misses the ratified 1.392 V span
(0.072–1.464 V). DR-013 also measures 0.95 Vpp at this corner. These values
come from the historical Python reduction of the swing waveform. The December
23 candidate envelope carries no native swing grade. The three measured ICMR
windows, all at FF, cover the target window.

**Power and mismatch.** Both 100-sample populations completed with 100
successful, 0 failed, 0 missing and 0 railed samples.

| Population | Sink current median / p95 / max | Supply power median / p95 / max | Samples above 131.92 µW |
|---|---|---|---|
| TT / 27 °C / 1.80 V, seed 360027 | 51.37 / 55.43 / 57.42 µA | 118.47 / 127.09 / 131.06 µW | 0 of 100 |
| FF / 125 °C / 1.98 V, seed 360125 | 52.12 / 55.16 / 57.37 µA | 132.89 / 139.68 / 144.63 µW | 55 of 100 |

At the binding corner the median is +0.97 µW against the canonical worst case
and +4.19 µW against the row figure; the p95 is +7.76 and +10.98 µW, the
maximum +12.71 and +15.93 µW. At rest the sink gate returns to the
5 µA reference diode. A 10:1 replica ratio sets the standing sink current
without feedback, and the servo forces M6 to supply whatever M7 draws.
Sink-current mismatch therefore passes straight into supply current. No tolerance is assigned here.

**Replicates.** The DR-013 control re-measured on today's fleet agrees with
its archived standard record within 0.0094 V/µs (fall) and 0.0010 V/µs (rise)
at all 15 points, and its quiescent-current companion repeats the archived
worst case of 66.63 µA at FF / 125 °C / 1.98 V. The DR-012 sink re-measured on
today's fleet agrees with its archived standard record within 0.0096 V/µs at
all 15 points. klt's own grading agrees with the report's worst cases for
every measurement that has rows.

## What the fleet refused

The shared fleet was saturated during the campaign: its 224 vCPU budget was
held by launches that were admitted but had not yet produced an instance
(2am#9936), and its launch host intermittently failed to resolve credentials.
Each refused request is listed with its code and job in `records.json`, and
its klt stderr is a stored artifact of the campaign's manifest.

| DUT | Measured | Refused before any unit ran |
|---|---|---|
| Candidate | standard slew and swing at all 15 points; ICMR at FF | AC sweep and quiescent current at all 15; ICMR at FS, SF, SS, TT; ICMR-aware slew at all 15 |
| DR-013 control | standard slew, swing and quiescent current at all 15 points; ICMR at FF, SF, SS | AC sweep at all 15; ICMR at TT, FS; ICMR-aware slew at all 15 |
| DR-012 sink | standard slew at all 15 points; ICMR at FS | ICMR at FF, SF, SS, TT; ICMR-aware slew at 14 of 15 |

Thirty-one of the 45 submitted requests were refused before any unit ran, 21 with
`batch_no_capacity` (capacity wait of 600 s exhausted) and 10 with
`batch_launch_credentials`. The campaign harness at `18555ca5` did not retry either: klt 0.10
reports them as a JSON error, which `pvt_sweep.py` records as a request error.
Each refused AC request was resubmitted once and refused again, so that retry
is exhausted. The refused ICMR requests were not retried, because each would
need a new ICMR-plus-ICMR-aware campaign on a fleet that was refusing
launches. Against the plan's ceiling of 73 requests and 425 logical units,
45 requests were submitted (14 accepted, 31 refused) for 455 requested
unit-attempts: 395 on first attempts and 60 on the two AC resubmissions and
their `ac-iq` companions. A further 30 dependent transients were skipped
before a request existed. The unit budget was exceeded.

**Still open.** The candidate's gain, GBW, phase margin and grid quiescent
power have no fleet measurement; the pre-fleet local TT / 27 °C probe (65.81
dB, 22.47 MHz, 68.16°) is the only AC evidence. Its ICMR-aware fall
classification is open at all 15 points, and DR-012's at 14. None of these can
change the standard-slew result, which is complete. The rising edge is the
one new row failure the fleet did measure.

## Mechanism and compensation

The coupling capacitor raises an already conducting sink gate. Between the
high plateau and the falling mid-crossing, M7 source current rises from 52.64
to 77.79 µA at TT and from 52.12 to 72.40 µA at cold SS. DR-012's follower
failed to turn on. This stage does turn on, but the available drive is smaller
than the bare-device sizing estimate. At SS, d2 moves 29 mV and the M7 gate
moves 18 mV, against predicted movements of 71 and 58 mV. Feedback and the
extra capacitance on d2 are plausible contributors. Current at a single
crossing cannot apportion the full 80–20% transit time among the input stage,
Miller current and output drive.
[Pre-submission plan](../../sim/opamp-characterization/variants/class-ab/PLAN.md)
and [measured probe record](../../sim/opamp-characterization/records/20261204-092005-b60f35f7-1afd02-class-ab-probes.json).

With Rz reduced to about 1.77 kΩ and Cc retained at about 0.50 pF, the local TT
AC probe meets the 60 dB gain, 16 MHz GBW and 60° phase-margin figures. The
fleet AC sweep was refused, so that probe remains a single local point. MOS
drawn gate area is 153.150 µm² for both DUTs. The added MIM plate is 989.10
µm² and the bias resistor body is 493.50 µm² by drawn W × L, excluding
contacts, spacing and routing.
[Candidate netlist](../../sim/opamp-characterization/variants/class-ab/output-stage.spice).

## Reproduction

Run `python3 sim/opamp-characterization/variants/class-ab/report.py` at the
repository root to regenerate the tables, verify every DUT snapshot and
recompute the grading. `python3 sim/opamp-characterization/variants/class-ab/mismatch.py report`
prints the two populations. `compare.py` refuses the candidate and control
records because their AC table is absent, so the per-point comparison is the
report's.

The campaigns ran these commands on a batch submit host with a reachable
artifact broker; each matrix captures its own DUT snapshot:

```sh
pvt=sim/opamp-characterization/bin/pvt_sweep.py
simdir=sim/opamp-characterization
matrix=ac,tran_sr,dc_swing,icmr,tran_sr_icmr
python3 "$pvt" --fleet --backend batch --analyses "$matrix" --netlist "$simdir/variants/class-ab/output-stage.spice"
python3 "$pvt" --fleet --backend batch --analyses "$matrix" --netlist design/netlist/opamp_core.spice
python3 "$pvt" --fleet --backend batch --analyses icmr,tran_sr,tran_sr_icmr \
  --netlist "$simdir/netlist-snapshots/20261010-234542-1d6c918-7dfe83/opamp_core.spice"
python3 "$simdir/variants/class-ab/mismatch.py" submit --population tt
python3 "$simdir/variants/class-ab/mismatch.py" submit --population ff
```

## Outstanding fleet work

The [2026-12-29 budget amendment](../../sim/opamp-characterization/variants/class-ab/PLAN.md#2026-12-29-amendment--finish-the-refused-fleet-measurements)
covers AC for **both** the candidate and DR-013, Iq for the candidate, 10
missing ICMR sweeps and 44 missing ICMR-aware transients. The control's
15-point Iq envelope and the sink's FS / 27 °C diagnostic already exist.
The first pass allows 57 requests and 119 units across the three DUTs.

On 2026-12-29, the artifact-store preflight exited 1 in the builder
session because `KLT_ARTIFACT_BROKER` was unset. The batch provisioner
variable was also unset. Zero requests were submitted and zero units were
run. With the repository's klt 0.10.9 client, a batch dry run validated
all 27 frozen requests (89 units). The other 30 steps need the measured
ICMR windows from those requests. The table records the dry-run counts
separately from the fleet measurements above.

| DUT | Frozen requests validated | Planned units in those requests | Steps awaiting ICMR |
|---|---:|---:|---:|
| Candidate | 9 | 45 | 12 |
| DR-013 control | 12 | 30 | 6 |
| DR-012 sink | 6 | 14 | 12 |

To reproduce the request list and dry run from the repository root, use
the primary records in the study manifest. The later retry records are
already accounted for in the amendment.

```bash
set -euo pipefail
simdir=sim/opamp-characterization
study="$simdir/variants/class-ab/records.json"
for dut in candidate canonical sink; do
  rid=$(jq -er --arg dut "$dut" '.[$dut].records[0].id' "$study")
  tags=$(jq -er --arg rid "$rid" '.retries.refused[] | select(.record == $rid) | .request' "$study")
  while IFS= read -r tag; do
    req="$simdir/netlist-snapshots/$rid/$tag-request.json"
    klt sim "$req" --backend batch --dry-run --format json |
      jq -e --arg req "$req" 'select(.dry_run and .status == "valid") | {request: $req, unit_count}'
  done <<< "$tags"
done
```

The live preflight also needs the DR-013 Iq companion. On a configured
batch-submit worker, fetch its verified bytes before the first launch.

```bash
set -e
python3 -c 'from sim.lib.artifact_store import preflight; preflight()'
inputs=$(mktemp -d)
klt artifact get 7e7c969ba2004ada09d7c1fea408d547feb9d1322146a5a677902e375abf56bf \
  --repo 2AMLogic/sky130-opamp -o "$inputs/control-ac-iq-response.json"
```

For each fresh ICMR window, use that DUT's frozen netlist and the diagnostic step rule in the
amendment. Store the raw responses and rejections, then add their record IDs
to the [study manifest](../../sim/opamp-characterization/variants/class-ab/records.json)
and regenerate the tables.
