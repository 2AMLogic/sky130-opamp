# offset-capability — seeded-mismatch capability probe (issue #52)

**This directory holds the #52 capability probe and, since #85, the offset Monte
Carlo campaign (`records/campaign-20261009-offset-mc300.md`; measured data only,
no limit, no ratification).** The probe text below is the original #52 scope:
**this is a capability probe, not the offset Monte Carlo campaign.** A handful
of samples (n=4 per request) establish whether the pinned PDK's mismatch models
and `klt sim`'s seeded `monte_carlo` path work end to end. They **do not
satisfy T1 item 6**, give no offset distribution, no yield/pass claim and no
offset limit. `spec/target-spec.md` §2's offset row stays OPEN/TBD and its
`3σ, mismatch MC N≥300 + corners` basis stays *proposed*, not ratified. T1
item 6's signoff status and the characterization envelope's MC-evidence status
are unchanged.

Full evidence index: [`records/capability-20261009.md`](records/capability-20261009.md)
(append-only; new findings go in a new dated file).

## Offset over temperature and supply (issue #614)

[`records/campaign-20261229-offset-pvt.md`](records/campaign-20261229-offset-pvt.md):
current netlist, input common mode 0.96 V, TT/SS/FF over temperature and supply,
N = 300 per point. Driver `bin/offset_pvt.py`; recompute the table with
`python3 sim/offset-capability/bin/offset_pvt.py report --label pvt614b`.

## Outcome (cold-start summary)

| Capability | Classification |
|---|---|
| Pinned PDK has usable local-mismatch models for the nfet/pfet (and Rz/Cc) used by `opamp_core.spice` | **supported** |
| Mismatch enable mechanism selectable through `klt sim` | **supported** (`corners.process: "tt_mm"`) |
| Independent per-instance randomness | **supported** (device-pair diagnostic, n=8 pair samples) |
| Global process variation distinct from local mismatch | **supported, by construction** (corners `tt/ss/ff/sf/fs` are deterministic; the only AGAUSS draws in the 01v8 MOS/Rz/Cc models are `MC_MM_SWITCH`-gated local terms; no `MC_PR_SWITCH` use found in those models) |
| `klt sim` `monte_carlo` request accepted, client 0.7.0 | **supported** |
| Same request on the batch fleet (runner reports klt 0.5.0) | **supported** (honored; runner/client `mismatch` warning only) |
| Seed -> sample mapping returned | **supported** (`corners[].monte_carlo`) |
| Replay of a seed reproduces results | **supported** (bit-identical at recorded precision, both benches) |
| Different seed changes results | **supported** |
| Mismatch-off control returns the systematic baseline | **supported** |
| Op-amp Vos extraction (DC crossing, failure-safe) | **supported** (tt/27C/1.8 V only) |
| Distribution statistics, N=300 per corner, TT/SS/FF (+SF/FS) | **measured in #85**, see [`records/campaign-20261009-offset-mc300.md`](records/campaign-20261009-offset-mc300.md): sigma 8.4-8.7 mV, 0 failed of 300 at every corner; no yield/pass claim |
| Fleet capacity for a 300-sample campaign | **supported with retry** (3 x 100 chunks per corner completed; one `batch_no_capacity` refusal, retried) |

## Reproduce

```
python3 sim/offset-capability/bin/offset_probe.py run --bench pair   --label seedA --mismatch on  --seed 20261009 --n 4
python3 sim/offset-capability/bin/offset_probe.py run --bench pair   --label seedB --mismatch on  --seed 20261010 --n 4
python3 sim/offset-capability/bin/offset_probe.py run --bench pair   --label seedA-replay --mismatch on --seed 20261009 --n 4
python3 sim/offset-capability/bin/offset_probe.py run --bench pair   --label control-off --mismatch off --seed 20261009 --n 4
# same four with --bench offset
```

The script only builds a `klt sim` request and invokes `klt sim` (backend from
`$KLT_SIM_BACKEND`, `batch` on dispatch hosts); it never runs ngspice itself.
Records are written under `records/` and are never overwritten. `--dry-run`
writes only the request. Unit tests (no simulator):
`python3 -m unittest discover -s tests` (`tests/test_offset_probe.py`).

## Benches

- `bench/pair_diag.cir` — two identical nfet_01v8 and two identical pfet_01v8
  (L=0.5, W=1, `.option scale=1u`) at identical bias; measures drain-current
  difference within each pair (`dn` = nfet pair, `dp` = pfet pair).
- `bench/offset_dc.cir` — the committed op-amp (`design/netlist/opamp_core.spice`)
  open loop, VDD 1.8 V, ideal 5 uA Iref, 2 pF load (PSRR-bench conventions),
  TT/27 C. Vinn = 0.9 V, Vinp = 0.9 V + vd.

Offset definition: **Vos = V(inp) - V(inn) at the first rising crossing of
v(out) = VREF = VDD/2 = 0.9 V**, common mode (V(inn)) = 0.9 V, bracket
vd in [-30 mV, +30 mV], step 20 uV, crossing linearly interpolated by
ngspice `.meas ... when`. A sample is a **failed measurement** (never 0) if
the corner status is not `pass`, any measurement is missing/non-finite, or
v(out) at the bracket ends does not straddle VREF (rail saturation / no
crossing). The extractor does not subtract the systematic baseline.

## Predeclared tolerances (set before evaluating the control)

- Extraction resolution: one sweep step, 20 uV; klt reports `.meas` values to
  ~6 significant digits, so Vos is resolved to ~1 uV at these magnitudes.
- Replay/control repeatability (Vos): <= 2 steps = **40 uV**.
- Pair control: |id1 - id2| with mismatch off <= **1 nA**.
- Randomized pair diagnostic must exceed **10 nA** (nfet pair `dn`) for at least
  one sample per seed and must differ between the two seeds.
- The systematic baseline is not required to be zero.

## Results (tt, 27 C, 1.8 V; n=4 per request; base seeds 20261009 = A, 20261010 = B)

Pair diagnostic, `dn` = Id(XN1)-Id(XN2) at Vgs=0.8 V:

| request | dn (A), samples mc0..mc3 |
|---|---|
| A, tt_mm | +6.57e-7, +1.081e-6, +8.30e-7, -7.52e-7 |
| B, tt_mm | -3.75e-7, +1.35e-7, -5.6e-8, +1.0e-8 |
| A replay | identical to A to every printed digit |
| A seeds, tt (mismatch off) | 0, 0, 0, 0 (exactly; tolerance 1 nA) |

The pfet pair difference `dp` is also nonzero in all 8 randomized samples
(|dp| 6e-10 .. 1.8e-8 A) and exactly 0 with mismatch off.

Op-amp Vos (V), same sample/seed mapping:

| request | mc0 | mc1 | mc2 | mc3 |
|---|---|---|---|---|
| A, tt_mm | +2.954e-3 | +4.097e-3 | -6.532e-3 | +2.524e-3 |
| B, tt_mm | +10.687e-3 | +6.854e-3 | +1.110e-3 | -10.570e-3 |
| A replay | identical to A (max |diff| 0 at printed precision; tol 40 uV) | | | |
| tt, mismatch off (seed A) | +0.151e-3 (all four) | | | |

Systematic baseline Vos(tt, no mismatch) = +151 uV (also +150.6 uV from the
single-unit local run, `ngspice-42` vs fleet `ngspice-46`; difference 0.4 uV,
within tolerance). All of the above pass the predeclared tolerances. Seed A and
seed B yield different values, and the sample spread is millivolt-scale; with
n=4 this is a function check, **not** a sigma estimate (sample sd 4.9 mV and
9.3 mV for A and B shows exactly how unconverged it would be).

## Observed friction

- The first two attempts of one request hit
  `BATCH_MAX_CONCURRENT_INSTANCES=8` ("8 instance(s) already running + 1
  requested exceeds ...") because other sweeps shared the fleet. Retried
  sequentially; failed attempts are kept as records. This is a shared-capacity
  condition, not a verified runner defect, so no upstream issue was filed.
- Fleet runner reports klt 0.5.0 against client 0.7.0+g4cbdfa769875
  (`runner_compatibility: mismatch`); `monte_carlo` was nevertheless executed
  with correct seeds. Request options unknown to 0.5.0 may be silently ignored
  in general (cf. `measurements[].expr`, klayout-tools#2877), so every campaign
  request should keep using `.meas` cards and verify the echo.
- A single-point DC sweep (`start == stop`) and a `.meas ... at=<sweep end>`
  both fail ("out of interval") in ngspice; the probe uses a 3-point sweep and
  measures at stop minus one step. The failure was reported as a measurement
  error by klt (not zero), which exercised the failure path for real
  (`*-pair-localdbg*`, `*-offset-localdbg.*`).

## Outline of the later full campaign (not part of this issue)

Run `bench/offset_dc.cir` through `klt sim` on the batch backend with
`monte_carlo {n, seed, vary: "mismatch"}` over at least TT, SS and FF (ideally
all five corners, plus VDD/temperature per the characterization grid),
recording base seed, N and per-sample seeds, reporting mean and sigma per
corner and the failed-sample count (failures excluded from stats only with
the count shown). **N >= 300 is the currently proposed statistical basis,
pending ratification** in `spec/` with a decision record; the offset limit
itself is likewise unratified. Prerequisites to resolve first: a batch runner
at a klt matching the client, fleet capacity for 3+ sequential requests of 300
samples, and a decision on whether Rz/Cc mismatch (also enabled by `tt_mm`)
belongs in the offset budget.

## Campaign results (#85)

The campaign outlined above was run: `offset_probe.py campaign` (resume with
`--only corner:chunk`, re-aggregate with `summarize`), N=300 per corner
(3 x 100, base seed 20261085) for TT, SS, FF and additionally SF, FS. Result,
seeds, failed counts, interrupted-request ledger and the resolution of the
version-mismatch and Rz/Cc prerequisites are in
[`records/campaign-20261009-offset-mc300.md`](records/campaign-20261009-offset-mc300.md)
and its `*-campaign-offset-mc300-final-*.campaign.json`. These are measured
values only: N>=300 and any offset limit remain unratified, and
`spec/target-spec.md` is unchanged.

## Matched-group sizing feasibility (#144)

Whether enlarging the mirror and input pair can reach the DR-009 *proposed*
σ ≤ 0.275 mV: [`records/campaign-20261010-sizing-feasibility.md`](records/campaign-20261010-sizing-feasibility.md),
disposition in the proposed [`DR-011`](../../spec/decision-records/DR-011-offset-closure-sizing-feasibility.md).
Finding: no (σ 4.25 / 3.22 / 2.34 mV for three bounded candidates, phase
margin fails the ratified row from the first step; ≈ 280–580× matched area
needed). Exploratory N = 100 at tt only; canonical design unchanged.

The historical campaign label [`sizing144-m2p1`](records/dut-sizing144-m2p1/campaign.plan.json)
already has a committed DUT snapshot. Use a fresh label for each new reproduction
so the campaign can capture its own snapshot.

```
python3 sim/offset-capability/bin/sizing_feasibility.py bounds     # simulator-free area bounds
python3 sim/offset-capability/bin/sizing_feasibility.py gmid       # gm/ID-first, committed sweep
python3 sim/offset-capability/bin/sizing_feasibility.py gen --check # candidates == regeneration, on grid
python3 sim/offset-capability/bin/sizing_feasibility.py op         # ONE local single-corner OP deck
python3 sim/offset-capability/bin/offset_probe.py campaign \
    --label "sizing144-m2p1-repro-$(date -u +%Y%m%dT%H%M%SZ)" --base-seed 20261085 \
    --corners tt --n-total 100 --chunk 100 --netlist sim/offset-capability/candidates/opamp_core.m2p1.spice
python3 sim/opamp-characterization/bin/pvt_sweep.py --fleet --backend batch --analyses ac,tran_sr,dc_swing \
    --netlist sim/offset-capability/candidates/opamp_core.m2p1.spice
python3 sim/offset-capability/bin/sizing_feasibility.py summarize --pvt '{"m2p1": "<pvt record id>", ...}'
```

`candidates/` holds generated, non-canonical netlists (not design inputs).

## Offset-correction technique study (#147)

Desk study comparing trim, chopping, auto-zero and consumer-side correction
against the DR-009 *proposed* sigma <= 0.275 mV:
[`records/offset-technique-study-147.md`](records/offset-technique-study-147.md),
with the predeclared plan
[`records/offset-technique-plan-147.json`](records/offset-technique-plan-147.json)
(committed before the study; budget zero simulations). **Evidence level:
calculated from committed measurements plus labelled assumptions; no new
simulation, no measured residual sigma, no closure or compliance claim.**
Finding: no technique is shown to close the gap or shown impossible; chopping
as the topology stands leaves >= 7.74 mV (mirror unmodulated) and has an
input-switch headroom problem at 1.8 V; digital trim (0.20 mV partial) and
nulling-path auto-zero (0.06 to 0.21 mV) fit only if the unquantified terms
stay small. Canonical design, spec and the proposed status of DR-009 and
DR-011 are unchanged; any adoption needs its own decision record.

## Paired offset drift after ideal single-point correction (#196)

Screen of whether one constant input-offset correction survives temperature and
supply: [`records/offset-drift-study-196.md`](records/offset-drift-study-196.md), with the
predeclared plan [`records/offset-drift-plan-196.json`](records/offset-drift-plan-196.json)
(committed before execution; 5 logical batches, 3 attempts each, explicit replay probe).
**Partial result: 1 of 4 conditions measured (-40 C / 1.62 V: residual sigma 1.006 mV,
CI [0.883, 1.169], fails the 0.19 mV screen); 3 conditions NOT MEASURED because the fleet
refused all attempts.** Exploratory N = 100, TT only; not an offset-compliance claim, and
the proposed 0.275 mV allocation is unchanged. A pass would not cover DAC mismatch,
trim-induced operating-point change, calibration error or noise.

```
python3 sim/offset-capability/bin/offset_drift.py run    --label NAME --backend batch   # fleet only
python3 sim/offset-capability/bin/offset_drift.py resume --label NAME --backend batch   # same DUT snapshot and plan
python3 sim/offset-capability/bin/offset_drift.py report --label drift196               # recompute from raw records
```

Residual = Vos(condition) - Vos(reference) per sample ID; pairing evidence (equal echoed
seeds, replay probe, identical runner provenance, statistical sanity gate) gates any verdict.
Machine-readable result: [`records/20261011-233532-drift-drift196-1e74b9.drift.json`](records/20261011-233532-drift-drift196-1e74b9.drift.json)
(outcome `VERDICTS_PARTIAL`, exit 2). It supersedes the outcome flag of the earlier
[`records/20261011-232842-drift-drift196-ae367c.drift.json`](records/20261011-232842-drift-drift196-ae367c.drift.json)
(`VERDICTS_ISSUED`, which overstated a 1-of-4 run); same raw records, identical statistics.
The B1 FAIL_SCREEN holds only if pairing is exact; imperfect pairing would inflate the
measured residual. Issue #196 stays open for the three unmeasured conditions.

### Costed continuation plan for the three unmeasured conditions (#196, proposed)

[`records/offset-drift-amendment-196.md`](records/offset-drift-amendment-196.md) and
[`records/offset-drift-plan-196-amendment.json`](records/offset-drift-plan-196-amendment.json)
(2026-11-02): **planning only, not approved, nothing executed.** Pins the DUT/model/runner/bench identities and the
`20261085/0..99` sample IDs for B2, B3, B4 (300 samples), proposes finite ceilings (≤ 8 requests, ≤ 2 attempts per
batch), a pairing-evidence design with its limits, runtime/cost estimates from the accepted B0/B1 jobs and the open
capacity prerequisite. B1's conditional FAIL_SCREEN and B2–B4 NOT_MEASURED are unchanged; the 0.275 mV allocation stays
proposed. Issue #196 stays open. Approved by the operator on 2026-12-06; outcome in the next section.

### PE1-first continuation of the drift screen (#196, 2026-12-23): capability gap, no verdict

The operator approved the amendment on 2026-12-06 (option `a`: PE1 pairing probe first, 3 batches, 300 samples,
at most 8 requests, 2 attempts per batch, 602 sample runs) and G0 was observed on 2026-12-23. The decision is
transcribed for the driver in [`records/offset-drift-campaign-196.json`](records/offset-drift-campaign-196.json)
(amendment sha256, ceilings, G0). Driver: `bin/offset_drift_continue.py`, its own append-only ledger (label
`drift196c`); the original plan, ledger and records are read, never written. Result:
[`records/offset-drift-continuation-196.md`](records/offset-drift-continuation-196.md), machine-readable
[`records/20261223-135839-drift-drift196c-933b68.drift.json`](records/20261223-135839-drift-drift196c-933b68.drift.json)
(outcome `CAPABILITY_GAP_NO_VERDICT`, exit 1).

**One request ran and the campaign stopped at its first gate.** PE1 replayed accepted B1 sample `20261085/0`
at −40 °C / 1.62 V with equal seeds and a 0.0 µV difference, but on a changed fleet image: runner klt 0.10.0 and
ngspice 47 against the pinned 0.5.0 and 46 (models library, bench and DUT hashes unchanged). The amendment makes a
differing runner or engine version a stop, not a re-baseline, so **B2, B3 and B4 were not submitted** and stay
`NOT_MEASURED`; 1 of 8 requests and 1 of 602 sample runs were used. No drift verdict is issued. B1 keeps its
conditional FAIL_SCREEN (1.006 mV, CI [0.883, 1.169] mV); the 0.275 mV allocation stays proposed. One exact
single-sample replay does not show that the new image draws the same realizations as the old one across a batch.
Continuing needs a ruling (re-pin with a new same-image reference, restore the pinned image, or explicitly accept
the replay); the options are listed in the result record.

```
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py report
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py run --backend batch --dry-run
```

Before every submission the driver reads the fleet's headroom (`$KLT_BATCH_PROVISION_SCRIPT status --json` and
`admission --image-profile sim --instances 1`, both `--profile batch-runner-submit`, read-only) and submits
nothing without an admitting answer; a refused or interrupted submission consumes one attempt.

### B2–B4 under the accepted version change (#196, 2026-12-25)

On 2026-12-25 the operator accepted the exact PE1 replay on klt 0.10.0 and ngspice 47 and let the campaign continue within
8 requests and 602 sample runs. The ruling is transcribed in
[`records/offset-drift-version-acceptance-196.json`](records/offset-drift-version-acceptance-196.json), committed before any
submission and checked by the driver. Under it `bin/offset_drift_continue.py` accepts the recorded PE1 without resubmitting, still
checks the original REF/P0/B1 records against runner 0.5.0 / ngspice 46, and accepts B2–B4 jobs only at runner 0.10.0 / ngspice 47
with the pinned models library, bench and DUT hashes (any other or missing value stops the campaign and withholds that
condition's verdict); without the record the amendment's pins apply and the recorded PE1 still stops it. Result:
[`records/offset-drift-continuation-196-20261225.md`](records/offset-drift-continuation-196-20261225.md), machine-readable
[`records/20261225-214523-drift-drift196c-7076d2.drift.json`](records/20261225-214523-drift-drift196c-7076d2.drift.json)
(outcome `HEADROOM_UNAVAILABLE`, exit 1).

**No condition was measured.** B2's two requests (20:22–20:23Z) passed the headroom check of the time (7 instances running,
`admission` = `admitted`) and were both refused before launch by the fleet's shared vCPU budget (112 vCPU in use with 480 and
256 reserved against 224); by the campaign's accounting each refusal consumed one of B2's two attempts, so B2 is `FAILED_BATCH`
and stays `NOT_MEASURED`. The headroom rule now also requires vCPU room for one more 16-vCPU instance (in use plus reserved
against the budget); from 20:27Z to 21:45Z five resumable 900 s waits never found room (64–144 vCPU in use, 128–1344 reserved),
so **B3 and B4 were not submitted** and stay `NOT_MEASURED`. Used: 3 of 8 requests and 201 of 602 sample runs; 5 requests and 401
sample runs remain for B3 and B4. Measuring B2 needs a ruling that grants it up to two more requests. B1 keeps its conditional
FAIL_SCREEN (1.006 mV, CI [0.883, 1.169] mV); the 0.275 mV allocation stays proposed; no drift verdict is issued.

### B3 and B4 after PR #578 (#196, 2026-12-26): capacity stop, nothing submitted

The active scope after PR #578 was to resume ledger `drift196c` for B3 and B4 only, under the committed decision records and the committed driver: no
new ruling, decision record or driver change. Result:
[`records/offset-drift-continuation-196-20261226.md`](records/offset-drift-continuation-196-20261226.md), machine-readable
[`records/20261226-044810-drift-drift196c-1b88e0.drift.json`](records/20261226-044810-drift-drift196c-1b88e0.drift.json)
(outcome `HEADROOM_UNAVAILABLE`, exit 1).

**No condition was measured.** From 03:45Z to 04:48Z the driver ran four resumable invocations lasting 911, 943, 918 and 937 s. The configured
900 s threshold is checked after an unsuccessful observation. The logs give no separate polling durations. All 92 observations failed the
driver's aggregate vCPU check. The fleet reported 2–8 instances running, 32–128 vCPU in use and 96–1600 vCPU reserved against a 224-vCPU budget.
The driver needed at most 208 vCPU in use plus reserved to allow one more instance. The count was below eight in 86 of the 92 reads,
and `admission` answered `admitted` every time. The driver's aggregate included waiting reservations reported by `status`. The December 25
B2 retry refusal excluded other waiting launches from its calculation. Launch acceptance at any of the December 26 observations is unverified.

PE1 and B2 were not resubmitted and no B3 or B4 request was written. At the end of these stretches the ledger still showed 3 of 8 requests and
201 of 602 sample runs (5 requests and 401 sample runs available). The four stop records are byte-identical to those of December 25, and B2, B3
and B4 stay `NOT_MEASURED` in the December 26 result. B1 keeps its conditional FAIL_SCREEN (1.006 mV, CI [0.883, 1.169] mV) and the 0.275 mV
allocation stays proposed. B3 and B4 can resume under the existing ruling when the driver's headroom check passes. B2 needs a ruling.

### B3 and B4 retry (#196, 2026-12-29): capacity stop, nothing submitted

One bounded 900 s wait at B3 ended with the fleet refusing admission on every read; 19–24 instances were running against the campaign's
"fewer than eight" rule. No request was written, so the ledger stays at 3 of 8 requests and 201 of 602 sample runs, and B2, B3 and B4
stay `NOT_MEASURED`. Result: [`records/offset-drift-continuation-196-20261229.md`](records/offset-drift-continuation-196-20261229.md),
machine-readable [`records/20261229-080634-drift-drift196c-dec869.drift.json`](records/20261229-080634-drift-drift196c-dec869.drift.json).
A second bounded wait the same day (09:18Z to 09:33Z) ended the same way, with nothing submitted:
[`records/20261229-093359-drift-drift196c-492145.drift.json`](records/20261229-093359-drift-drift196c-492145.drift.json).
