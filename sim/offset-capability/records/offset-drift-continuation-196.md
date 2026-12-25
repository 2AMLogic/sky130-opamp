# PE1-first continuation of the paired offset-drift screen (#196): CAPABILITY GAP, no drift verdict

Decision record (committed before any submission, commit 26116972):
[`offset-drift-campaign-196.json`](offset-drift-campaign-196.json), the operator ruling of 2026-12-06
(option `a`) transcribed with the amendment's sha256, the ceilings used and the G0 capacity result.
Amendment (unchanged, `sha256:3f177e47…8dfc`): [`offset-drift-plan-196-amendment.json`](offset-drift-plan-196-amendment.json).
Driver: `bin/offset_drift_continue.py` (ledger label `drift196c`). Machine-readable result, recomputable from the
raw records with `offset_drift_continue.py report`:
[`20261223-135839-drift-drift196c-933b68.drift.json`](20261223-135839-drift-drift196c-933b68.drift.json)
(outcome `CAPABILITY_GAP_NO_VERDICT`, exit code 1, stop reason `provenance_pinned`).

**One request was submitted and the campaign stopped at its first gate.** The PE1 replay probe reproduced the
accepted B1 sample exactly, but the fleet image that ran it is no longer the image that produced the accepted
reference and B1 jobs. The amendment makes that a stop, not a re-baseline, so **B2, B3 and B4 were not submitted**
and remain `NOT_MEASURED`. No drift verdict is issued for any condition. B1 keeps its conditional `FAIL_SCREEN`
(sigma 1.006 mV, CI [0.883, 1.169] mV, against the 0.19 mV screen); the 0.275 mV allocation remains proposed;
no trim architecture is adopted or rejected.

## What ran

| Step | Condition (TT, mismatch seed 20261085) | Result |
|---|---|---|
| G0 headroom re-check | read-only, 2026-12-23T13:57:00Z | 6 instances running (below 8); 96 vCPU in use + 96 reserved of 224; `admission --image-profile sim --instances 1` = `admitted` at 13:57:04Z |
| PE1_env_replay (probe, n=1) | −40 °C / 1.62 V, ID `20261085/0` | response accepted (job `klt-sim-d6b67a1bcddc`, `m6i.4xlarge`, 26 s); **pairing evidence (3) failed** |
| B2 | −40 °C / 1.98 V | **not submitted** (stop rule: provenance differs) |
| B3 | 125 °C / 1.62 V | **not submitted** |
| B4 | 125 °C / 1.98 V | **not submitted** |

Raw attempt, append-only: [`…PE1_env_replay-06351a.request.json`](20261223-135704-offset-drift196c-PE1_env_replay-06351a.request.json)
(`sha256:749b4760…1c1b2`), [`…klt.json`](20261223-135704-offset-drift196c-PE1_env_replay-06351a.klt.json)
(`sha256:35d371e4…e3c2f`), [`…summary.json`](20261223-135704-offset-drift196c-PE1_env_replay-06351a.summary.json)
(`sha256:aec58ccc…3c01`). Client `klt 0.7.0` through `uvx --from klayout-tools==0.7.0` (the pinned client),
`KLT_SIM_BACKEND=batch`. No local ngspice was run.

## PE1 checks (amendment pairing evidence, item by item)

| Check | Required | Observed | Result |
|---|---|---|---|
| Echoed seeds equal the accepted B1 sample | `seed`, `process_seed`, `mismatch_seed` equal | 1498631954 / 1282563354 / 1100039409 on both | pass |
| Replay difference | abs(dVos) ≤ 40 µV | **0.0 µV** (Vos −4.213 mV on both; `vos_inp`, `out_lo`, `out_hi` equal to every printed digit) | pass |
| Models library | `17c208a6…5f64` | `17c208a6…5f64` | pass |
| Bench netlist | `0bafe511…c41d` | `0bafe511…c41d` | pass |
| DUT snapshot | `e954d17d…ce79` | `e954d17d…ce79` (the original `dut-drift196/` snapshot; nothing recaptured) | pass |
| Runner klt version | 0.5.0 | **0.10.0** | **fail** |
| ngspice version | 46 | **47** | **fail** |
| Fleet image (AMI) | `ami-0e40e3245f1923ac8` (accepted B0/B1 jobs) | `ami-001472b34c8e75632` | changed |

## Why it stopped here

The amendment's pairing evidence requires "(3) runner_klt_version, ngspice engine_version, models_lib_sha256 and
bench netlist hash equal those of the REF/B1 accepted jobs", and its stop rules say: "Runner version, ngspice
version, models_lib_sha256, bench hash or DUT hash differs from the pinned values: stop and report; do not
re-baseline or pool." Its runner pin says the same: "If the fleet image has since been updated … the continuation
is a stop, not a re-baselining." The Champion review of 2026-12-23 repeated it: "A changed fleet image is a stop,
not a re-baseline."

The driver therefore submitted nothing further. Residuals for B2–B4 would have been old-image REF values minus
new-image condition values, which the amendment forbids pooling.

## Accounting (against the approved ceilings)

| Quantity | Used | Ceiling |
|---|---|---|
| Requests | **1** | 8 |
| Sample runs (every attempt counts its full n) | **1** | 602 |
| Attempts, PE1 / B2 / B3 / B4 | 1 / 0 / 0 / 0 | 2 each |
| Capacity refusals / orphan requests | 0 / 0 | — |
| Fleet instance time | 26 s (PE1 job elapsed) | about 84 instance-minutes at ceiling |

The unused allowance is not carried forward by this record: spending it needs the ruling described below.

## What this establishes and what it does not

- **Established:** the pinned client (klt 0.7.0) still drives the fleet, the original DUT snapshot and bench still
  run unchanged, and for sample `20261085/0` at −40 °C / 1.62 V the current image reproduces the accepted B1
  value exactly (0.0 µV at the report's precision, about 1 µV). The read-only headroom check worked from the
  dispatch host (the G0 inventory needed `--profile batch-runner-submit`; the script's default profile is not
  configured on workers).
- **Not established:** that the current image reproduces the old one for the other 99 samples, at the other
  conditions, or in its device-level mismatch draws. One exact replay is necessary evidence, not sufficient: the
  approved rule asks for provenance equality, and a single sample cannot show that ngspice 47 and runner 0.10.0
  draw the same realizations as ngspice 46 and runner 0.5.0 across a batch.
- **No drift conclusion** is drawn for −40 °C / 1.98 V, 125 °C / 1.62 V or 125 °C / 1.98 V. They are unmeasured,
  not zero, not passing and not failing.
- The original run's B1 `FAIL_SCREEN` stays conditional on pairing and is untouched, as are the original plan,
  ledger and records.

## Resuming needs a ruling

Three things could let B2–B4 run; none is inside the approved amendment, so the Builder did not choose one:

1. **Re-pin to the current image.** A new amendment records runner 0.10.0 and ngspice 47 as the required
   provenance, and a new reference batch (REF, 100 samples) is measured on that image before B2–B4, so every
   residual is a same-image difference. That costs at least one more 100-sample batch than the approved budget,
   plus a same-image B1 if B1 is to be compared with B2–B4.
2. **Restore the pinned image** for this campaign (runner 0.5.0, ngspice 46), then rerun PE1 and B2–B4 inside the
   existing ceilings. No new spend is authorized beyond what is left (7 requests, 601 sample runs), but whether
   an old image can be selected per job is a fleet question this record does not answer.
3. **Accept the exact single-sample replay as sufficient** and run B2–B4 against the old-image REF inside the
   remaining ceilings. This contradicts the amendment's item (3) as approved and would pool two images, so it
   needs the operator to say so explicitly and the report to carry that limitation.

A later plan should also weigh a stronger pairing probe than one sample (for example replaying several REF IDs on
the new image against the accepted REF). The fleet has now stopped this continuation twice, first on capacity
(October) and now on its image; the circuit itself has not yet been measured at these three conditions.

## Reproduce

```
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py report
python3 sim/offset-capability/bin/offset_drift_continue.py run --backend batch --dry-run   # preflight and requests only
```

`report` recomputes this document's numbers from the committed records and exits 1 (`CAPABILITY_GAP_NO_VERDICT`).
`run` without `--dry-run` resumes from the ledger and, finding the failed PE1 gate, stops again without
submitting; B2–B4 cannot run under this amendment.
