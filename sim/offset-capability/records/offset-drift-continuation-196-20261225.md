# B2–B4 under the accepted version change (#196, 2026-12-25): no condition measured. B2 NOT_MEASURED after two fleet refusals; B3 and B4 not submitted (no fleet vCPU room)

Decision record (committed before any submission, commit `6b1540ef`):
[`offset-drift-version-acceptance-196.json`](offset-drift-version-acceptance-196.json) (`sha256:623c5747…2db223`). It quotes
and links the operator's ruling of 2026-12-25 and names the accepted change: runner klt 0.5.0 → 0.10.0 and ngspice 46 → 47, with
the amendment's sha256 `3f177e47…8dfc`. The amendment, the campaign decision of 2026-12-06, the 2026-12-23 records and the
original plan are not edited. Driver: `bin/offset_drift_continue.py` (ledger label `drift196c`). Machine-readable result,
recomputable from the raw records with `offset_drift_continue.py report`:
[`20261225-214523-drift-drift196c-7076d2.drift.json`](20261225-214523-drift-drift196c-7076d2.drift.json)
(outcome `HEADROOM_UNAVAILABLE`, exit code 1, stopped at B3 for headroom).

Ruling (rjwalters, 2026-12-25T15:15:26Z, [comment 8069642008](https://github.com/2AMLogic/sky130-opamp/issues/196#issuecomment-8069642008)):

> Operator ruling, 2026-12-25: Accept the exact replay on klt 0.10.0 and ngspice 47, and state the version change in the
> record. Continue within the approved limit of 8 requests and 602 sample runs.

**No condition was measured and no drift verdict is issued.** The recorded PE1 replay is accepted under the ruling without a
resubmission. B2's two requests (20:22–20:23Z) passed the headroom check of the time and were both refused by the fleet before
launch, on its shared vCPU budget; under the campaign's accounting each refusal consumed one of B2's two attempts, so B2 is
`FAILED_BATCH` and stays `NOT_MEASURED`. The Builder stopped the campaign as soon as that was seen (before any B3 request
existed), corrected the headroom rule to require vCPU room as well, and resumed: from 20:27Z to 21:45Z the driver waited for B3 in
five resumable 900 s stretches and never found room, so **B3 and B4 were not submitted** and stay `NOT_MEASURED`. Used: 3 of 8
requests and 201 of 602 sample runs (PE1 and the two refused B2 attempts); 5 requests and 401 sample runs remain. B1 keeps its
conditional `FAIL_SCREEN` (sigma 1.006 mV, CI [0.883, 1.169] mV); the 0.275 mV allocation remains proposed; no trim architecture
is adopted or rejected.

## What the driver does under the record

- It accepts **the recorded PE1 replay** (`20261223-135704-offset-drift196c-PE1_env_replay-06351a`, job `klt-sim-d6b67a1bcddc`,
  0.0 µV replay difference) without resubmitting PE1. The record pins that attempt's record id, job id and file hashes; a ledger
  without it is refused, so PE1 is never run again.
- The original REF, P0 and B1 records are still checked against the amendment's runner 0.5.0 / ngspice 46. That is not re-baselined.
- Every B2, B3 and B4 job is accepted only if its report echoes exactly runner klt 0.10.0, ngspice 47, and the pinned models library,
  bench and DUT (`e954d17d…`) hashes. Any other value, or a missing one, stops the campaign: that condition gets no drift verdict and
  nothing further is submitted. The DUT hash is read from the report's `netlist_closure`; the original driver's provenance is
  unchanged, so `offset_drift.py report --label drift196` still recomputes the original record.
- The record itself is checked before anything is submitted: the same amendment sha256, the same ceilings as the campaign decision
  and the amendment, the change named from the amendment's pins to the versions the quoted ruling names, and the recorded PE1
  echoing exactly the required provenance.
- Without the record nothing changes: the amendment's pins apply and the recorded PE1 still stops the campaign
  (`test_no_record_leaves_the_amendment_pins_and_still_stops_at_the_recorded_pe1`).
- The client stays klt 0.7.0 (`uvx --from klayout-tools==0.7.0`), `KLT_SIM_BACKEND=batch`, one request at a time; no local grid.
- Ceilings are unchanged and cumulative with PE1: 8 requests, 602 sample runs, at most 2 attempts per step. Capacity refusals and
  orphan requests count.
- Pairing evidence is judged per condition, as the amendment words it ("fails for a condition: no drift verdict for it"): a job
  that echoes something else withholds its own condition's verdict and stops the campaign; a condition already measured at the
  required provenance keeps its verdict.

## What ran

| Step | Condition (TT, mismatch seed 20261085) | Result |
|---|---|---|
| PE1_env_replay (probe, n=1) | −40 °C / 1.62 V, ID `20261085/0` | accepted under the record on 2026-12-25; **not resubmitted** (the 2026-12-23 attempt, job `klt-sim-d6b67a1bcddc`) |
| B2 | −40 °C / 1.98 V | **two attempts, both refused by the fleet before launch** (vCPU budget); `FAILED_BATCH`, `NOT_MEASURED` |
| B3 | 125 °C / 1.62 V | not submitted: no fleet vCPU room between 20:27Z and 21:45Z (`PENDING`, resumable; no attempt used) |
| B4 | 125 °C / 1.98 V | not submitted: B3 was never submitted (`PENDING`; no attempt used) |

## B2: two fleet refusals on an "admitted" preview

Both B2 requests were the accepted B1 request with only the corner changed (identical bytes both times,
`sha256:b949af05…12983`). Each was preceded by a read-only headroom check that reported room, and each launch was then refused
by the fleet's shared vCPU budget:

| Attempt | Record | Headroom read before the submission | The fleet's answer (launch exit 75) |
|---|---|---|---|
| 1 | `20261225-202229-offset-drift196c-B2-448cb6` | 2026-12-25T20:22:26Z: 7 instances running; 112 vCPU in use + 480 reserved of a 224 budget; `admission` = `admitted` (20:22:29Z) | "96 vCPU already running + 288 vCPU in flight … + 1 instance(s) of up to 32 vCPU exceeds BATCH_MAX_VCPU=224, and only 0 type(s) fit the -160 vCPU left (floor 2)" |
| 2 | `20261225-202310-offset-drift196c-B2-r2-1443c2` | 2026-12-25T20:23:06Z: 7 instances running; 112 vCPU in use + 256 reserved of a 224 budget; `admission` = `admitted` (20:23:10Z) | "128 vCPU already running + 192 vCPU in flight … + 128 vCPU held by 4 other waiting launch(es) … exceeds BATCH_MAX_VCPU=224, and only 0 type(s) fit the -96 vCPU left (floor 2)" |

Raw attempts, append-only: [`…B2-448cb6.request.json`](20261225-202229-offset-drift196c-B2-448cb6.request.json) (`sha256:b949af05…12983`),
[`…klt.json`](20261225-202229-offset-drift196c-B2-448cb6.klt.json) (`sha256:38e0b9de…0bed`, `null`: no report),
[`…summary.json`](20261225-202229-offset-drift196c-B2-448cb6.summary.json) (`sha256:f65ed0ac…40535`),
[`…request.stderr.txt`](20261225-202229-offset-drift196c-B2-448cb6-artifacts/20261225-202229-offset-drift196c-B2-448cb6.request.stderr.txt);
[`…B2-r2-1443c2.request.json`](20261225-202310-offset-drift196c-B2-r2-1443c2.request.json) (`sha256:b949af05…12983`),
[`…klt.json`](20261225-202310-offset-drift196c-B2-r2-1443c2.klt.json) (`sha256:38e0b9de…0bed`),
[`…summary.json`](20261225-202310-offset-drift196c-B2-r2-1443c2.summary.json) (`sha256:66940bf3…cef00`),
[`…request.stderr.txt`](20261225-202310-offset-drift196c-B2-r2-1443c2-artifacts/20261225-202310-offset-drift196c-B2-r2-1443c2.request.stderr.txt).
Both summaries carry `git_sha` `6b1540ef…`, the commit that holds the decision record, and name it in `drift.version_acceptance`.
Client `klt 0.7.0` through `uvx --from klayout-tools==0.7.0`, `KLT_SIM_BACKEND=batch`. No local ngspice was run.

**Why the check let them through.** The driver's headroom rule was "fewer than eight instances running and an `admitted`
preview". It read `vcpus_in_use`, `vcpus_reserved` and `vcpu_budget` into every observation but did not use them, and the fleet's
`admission` preview answered `admitted` both times although the launch refuses on the vCPU budget. The G0 observation of
2026-12-23 had reasoned with those figures ("96 in use and 96 reserved, against a budget of 224 … room for one more 16-vCPU
instance"); the rule did not encode that arithmetic. A preliminary read-only status at 20:09Z already showed 640 vCPU reserved
against the 224 budget; the Builder did not connect that to the launch rule before starting the run.

**What changed** (commit `c6d1ea13`). `headroom_ok` now also requires vCPU room for one more 16-vCPU instance
(`vcpus_in_use + vcpus_reserved + 16 <= vcpu_budget`), and a missing figure is no room. `no_room_reason` logs the figures.
Simulator-free tests cover the two observations above (now "no room"), a missing figure, an exactly-full budget, and a run that
waits on an oversubscribed budget without consuming an attempt.

**Consequence for B2.** Under the campaign's accounting a request refused before launch consumes an attempt, so B2's two attempts
are used: `FAILED_BATCH`, and B2 stays `NOT_MEASURED`. The Builder stopped the driver as soon as this was seen (while it was
polling for B3, before any B3 request existed), fixed the rule, and resumed; B2 was not resubmitted and is not re-drawn. Measuring
B2 needs a ruling that grants it up to two more requests (200 sample runs); the unused allowance is 5 requests and 401 sample runs.

## B3 and B4: no fleet vCPU room

After the fix the driver was resumed five times (`run --backend batch`, each invocation waiting at most the approved 900 s per
submission and then stopping, resumable, with nothing submitted). Each stop wrote its own report record:
[`20261225-204254-drift-drift196c-0f9ded.drift.json`](20261225-204254-drift-drift196c-0f9ded.drift.json) (20:42:54Z),
[`20261225-205835-drift-drift196c-a704d3.drift.json`](20261225-205835-drift-drift196c-a704d3.drift.json) (20:58:35Z),
[`20261225-211427-drift-drift196c-ed4a2c.drift.json`](20261225-211427-drift-drift196c-ed4a2c.drift.json) (21:14:27Z),
[`20261225-212941-drift-drift196c-8627e1.drift.json`](20261225-212941-drift-drift196c-8627e1.drift.json) (21:29:41Z) and the
final record above (21:45:23Z). All five recomputes show PE1 accepted, B2 `FAILED_BATCH`, B3 and B4 `PENDING`, 3 requests and 201
sample runs.

Across the 117 headroom reads with readable figures in that window the fleet reported 64–144 vCPU in use and 128–1344 vCPU
reserved against a budget of 224; in use plus reserved was never below 224, so there was never room for one more 16-vCPU
instance. The instance count stayed at 5–8 and `admission` kept answering `admitted`, which is what the old rule looked at.
The read-only check consumed nothing and no attempt was used for B3 or B4.

## Results

| Step | Condition (TT) | Status | Job | Valid pairs | Failed, condition / reference | Paired mean (mV) | 95% CI | Sample sigma (mV) | 95% CI | Max abs residual (mV) | Screen |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B1 (original run) | -40 °C / 1.62 V | measured | `klt-sim-9128edec529b` | 100 of 100 | — | -0.0688 | — | 1.0061 | [0.8834, 1.1688] | 2.4720 | FAIL_SCREEN (conditional on pairing) |
| B2 | -40 °C / 1.98 V | FAILED_BATCH | — | — | — | — | — | — | — | — | NOT_MEASURED |
| B3 | 125 °C / 1.62 V | PENDING | — | — | — | — | — | — | — | — | NOT_MEASURED |
| B4 | 125 °C / 1.98 V | PENDING | — | — | — | — | — | — | — | — | NOT_MEASURED |

| Quantity | Used | Ceiling |
|---|---|---|
| Requests | **3** | 8 |
| Sample runs (every attempt counts its full n) | **201** | 602 |
| Attempts, PE1 / B2 / B3 / B4 | 1 / 2 / 0 / 0 | 2 each |
| Capacity refusals / orphan requests | 2 / 0 | — |

| Step | Sample ID | Why it is not a valid pair |
|---|---|---|
| — | — | none: every returned sample paired |

B1's row is carried from the original run and is unchanged: conditional `FAIL_SCREEN` (sigma 1.006 mV, 95% CI 0.883–1.169 mV,
against the 0.19 mV screen); its mean interval is in the original study record. No B2–B4 condition has a coverage count, a
failure list, a paired mean, a sample sigma, an interval or a maximum residual, because none was measured, so there is no 0.19 mV
screen verdict to report for them.

## Version change and its limit

B2–B4 jobs run on the later fleet image (runner klt 0.10.0, ngspice 47) and are differenced against the reference measured on
the earlier image (runner klt 0.5.0, ngspice 46). One exact single-sample replay (PE1, 0.0 µV at −40 °C / 1.62 V) does **not**
show that device mismatch draws match across images, across the other 99 samples or across conditions. The amendment's own
limit applies on top: items (1)–(3) show seeds and environment are held constant, and the statistical gate (4) is loose, so any
reported sigma is an upper-leaning estimate of the true drift.

## What this establishes and what it does not

- **Established:** the ruling is checked from a committed record before any submission; the recorded PE1 is accepted under it
  without a resubmission; the reference records are still checked against 0.5.0 / 46; the corrected headroom rule holds a
  submission back on an oversubscribed vCPU budget (five resumable stops, nothing submitted).
- **Not established:** any drift value at −40 °C / 1.98 V, 125 °C / 1.62 V or 125 °C / 1.98 V (nothing was measured), or that
  the later image draws the same device mismatch realizations as the earlier one.
- No trim or compliance claim is made. B1's conditional `FAIL_SCREEN` is unchanged; the 0.275 mV allocation remains proposed.

## Resuming

B3 and B4 resume without a new ruling once the fleet has vCPU room: `offset_drift_continue.py run --backend batch`
with `KLT_CMD='uvx --from klayout-tools==0.7.0 klt'` picks up from the ledger, skips PE1 and B2, checks headroom immediately
before each submission, and has 5 requests and 401 sample runs to use (at most 2 attempts each). B2 cannot be resumed: its two
attempts are spent under the campaign's accounting, and measuring it needs an operator ruling that grants up to two more requests
(200 sample runs). A fleet-side gap is worth a separate look: `admission --image-profile sim --instances 1` answered `admitted`
throughout while `launch` refuses on the shared vCPU budget.

## Reproduce

```
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py report --tables
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py run --backend batch --dry-run
git log --format='%h %s' --diff-filter=A -- sim/offset-capability/records/offset-drift-version-acceptance-196.json
```

`report` recomputes the tables above from the committed records; the data tables in this document are `render_tables` of the
committed report, and a test pins that. `run` without `--dry-run` resumes from the ledger and submits nothing without fleet room.
The `git log` line names the commit that added the decision record: it is the `git_sha` of both B2 summaries, so the record was
committed before either submission.
