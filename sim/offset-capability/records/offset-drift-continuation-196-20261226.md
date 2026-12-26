# B3 and B4 after PR #578 (#196, 2026-12-26): capacity stop, nothing submitted. B2, B3 and B4 stay NOT_MEASURED

Scope (issue #196, the active section after PR #578): resume ledger `drift196c` for B3 (125 °C / 1.62 V) and B4 (125 °C / 1.98 V), IDs
`20261085/0..99` each, under the committed decision records and the committed batch driver. No new ruling, decision record or driver
change was needed or made: the version acceptance of 2026-12-25
([`offset-drift-version-acceptance-196.json`](offset-drift-version-acceptance-196.json), `sha256:623c5747…2db223`; operator ruling
[rjwalters, 2026-12-25](https://github.com/2AMLogic/sky130-opamp/issues/196#issuecomment-8069642008), scope
[Champion review, 2026-12-26](https://github.com/2AMLogic/sky130-opamp/issues/196#issuecomment-8079676605)), the campaign decision
([`offset-drift-campaign-196.json`](offset-drift-campaign-196.json)) and the amendment (`sha256:3f177e47…8dfc`) are applied as committed by
`bin/offset_drift_continue.py`. The final machine-readable result records the ledger as of these four stretches:
[`20261226-044810-drift-drift196c-1b88e0.drift.json`](20261226-044810-drift-drift196c-1b88e0.drift.json)
(outcome `HEADROOM_UNAVAILABLE`, exit code 1, stopped at B3 for headroom).

**No condition was measured and no drift verdict is issued.** From 03:45Z to 04:48Z the driver ran four resumable stretches with a configured
900 s headroom threshold. The complete invocations took 911, 943, 918 and 937 s. The driver's aggregate vCPU check failed on all 92
read-only observations, so **no B3 or B4 request was written**. PE1 and B2 were not resubmitted. The ledger is unchanged: 3 of 8 requests
and 201 of 602 sample runs used (PE1 and the two refused B2 attempts of 2026-12-25); 5 requests and 401 sample runs remain. B2 stays `FAILED_BATCH` and
`NOT_MEASURED` (its two attempts are spent; any further B2 attempt needs a new ruling). B1 keeps its conditional `FAIL_SCREEN` (sigma 1.006 mV, CI
[0.883, 1.169] mV); the 0.275 mV allocation remains proposed; no trim architecture is adopted or rejected.

## What ran

| Stretch | Start (UTC) | End (UTC) | Invocation elapsed (s) | Headroom reads that failed the check | Result record |
|---|---|---|---|---|---|
| 1 | 2026-12-26T03:45:43Z | 04:00:54Z | 911 | 24 | [`20261226-040054-drift-drift196c-e72ee1.drift.json`](20261226-040054-drift-drift196c-e72ee1.drift.json) |
| 2 | 04:01:32Z | 04:17:15Z | 943 | 23 | [`20261226-041715-drift-drift196c-976ab1.drift.json`](20261226-041715-drift-drift196c-976ab1.drift.json) |
| 3 | 04:17:15Z | 04:32:33Z | 918 | 22 | [`20261226-043233-drift-drift196c-c84dc1.drift.json`](20261226-043233-drift-drift196c-c84dc1.drift.json) |
| 4 | 04:32:33Z | 04:48:10Z | 937 | 23 | [`20261226-044810-drift-drift196c-1b88e0.drift.json`](20261226-044810-drift-drift196c-1b88e0.drift.json) |

| Step | Condition (TT, mismatch seed 20261085) | Result |
|---|---|---|
| PE1_env_replay (probe, n=1) | −40 °C / 1.62 V, ID `20261085/0` | accepted under the record on 2026-12-25; **not resubmitted** (the 2026-12-23 attempt, job `klt-sim-d6b67a1bcddc`) |
| B2 | −40 °C / 1.98 V | `FAILED_BATCH` (two fleet refusals on 2026-12-25); **not resubmitted**: each stretch logs `STOP B2: B2: 2 attempts used` and moves on |
| B3 | 125 °C / 1.62 V | `PENDING`, resumable with zero attempts used. Every observation failed the driver's aggregate vCPU check |
| B4 | 125 °C / 1.98 V | not submitted: B3 was never submitted (`PENDING`; no attempt used) |

Each stretch was one `run --backend batch` invocation. It re-read the ledger, skipped PE1 (accepted) and B2 (attempt cap), and polled for B3.
After an unsuccessful read, the driver checks elapsed time against `ceilings.max_attempt_wait_s` (900 s). A successful read returns before that
elapsed-time check, so an observation that completes after 900 s can still pass. The table measures whole invocations. The logs give no separate
polling durations. All four invocations recorded `HEADROOM_UNAVAILABLE` after an unsuccessful read, and the Builder stopped after the fourth.

## What the driver applied, unchanged

- The **version acceptance record**: the recorded PE1 replay is accepted without a resubmission; the original REF, P0 and B1 records are still checked
  against runner klt 0.5.0 / ngspice 46; any B3 or B4 job would be accepted only at runner klt 0.10.0 / ngspice 47 with the pinned models library,
  bench and DUT (`e954d17d…`) hashes.
- The **headroom rule** (commit `c6d1ea13`): fewer than eight instances running AND vCPU room for one more 16-vCPU instance
  (`vcpus_in_use + vcpus_reserved + 16 <= vcpu_budget`) AND an `admitted` preview; a missing figure is no room; an unreadable check means no submission.
  The check is read-only and consumes nothing.
- The **client**: klt 0.7.0 through `uvx --from klayout-tools==0.7.0 klt`, `KLT_SIM_BACKEND=batch`, one request at a time, no local ngspice.
- The **ceilings**: 8 requests, 602 sample runs, at most 2 attempts per step, cumulative with PE1.

## The driver's headroom check

Across the 92 reads (two read-only commands each: `status --json` and `admission --image-profile sim --instances 1`, `--profile
batch-runner-submit`) between 03:45Z and 04:48Z:

| Quantity (one line per read in the driver logs) | Range over the 92 reads | Driver's criterion for one 16-vCPU instance |
|---|---|---|
| Instances running | 2–8 | fewer than 8 (met in 86 of 92 reads) |
| vCPU in use | 32–128 | |
| vCPU reserved (in flight and waiting launches) | 96–1600 | |
| vCPU in use + reserved, against a budget of 224 | **224–1648** | at most 208: **met in 0 of 92 reads** |
| `admission` preview | `admitted` on every read | `admitted` |

The preview answered `admitted` on every read, and the instance count was below eight in 86 of the 92 reads. The driver's aggregate vCPU check
blocked B3 on every read. Launch acceptance at any of those observations is unverified because the driver submitted no requests.

The Builder took separate read-only `status --json` snapshots of the reservations used in the driver's aggregate check.

| Observed at (UTC) | Running | In use | Reserved by | Waiting launches | `request` holds written on 2026-12-25 |
|---|---|---|---|---|---|
| 03:43:29Z | 7 | 112 | 96 (208 with in use: exactly room) | — | — |
| 04:08:33Z | 5 | 80 | 320, in 10 holds | 5 (160 vCPU) | 3 (96 vCPU; job states `unknown`, `done`, `failed`) |
| 04:24:36Z | 2 | 32 | 736, in 23 holds | 17 (544 vCPU) | 3 (96 vCPU) |
| 04:49:44Z | 2 | 32 | 320, in 10 holds | 5 (160 vCPU) | 3 (96 vCPU) |

Every hold in these snapshots is 32 vCPU. At 04:24Z, 17 waiting launches accounted for 544 of the 736 reserved vCPU reported by `status`.
Three `request` holds written on 2026-12-25 (jobs `unknown`, `done` and `failed`) made up 96 vCPU of the reported reservations in each snapshot
from 04:08Z onward. In the
[2026-12-25 B2 retry refusal](20261225-202310-offset-drift196c-B2-r2-1443c2.summary.json), launch excluded the 128 vCPU held by four other
waiting launches from its calculation. It reported −96 vCPU remaining, consistent with 224 minus 128 running and 192 in flight.

The Builder's read at 03:43:29Z passed the driver's rule (7 instances, 112 + 96 + 16 = 224 of 224, `admitted`). The driver's first read after
03:45:43Z found 8 instances and 128 + 128 vCPU, which failed the rule. The manual pre-check was read-only. Launch acceptance at 03:43:29Z is
unverified.

## Raw evidence (append-only)

- Result records, one per resumable stop, in the table above. All four are byte-identical to each other and to the five `HEADROOM_UNAVAILABLE`
  records of 2026-12-25 (`sha256:b33db1cb…3376b`): the report is a pure function of the ledger, and the ledger did not change.
- Driver output, committed so the counts above can be re-counted:
  [`20261226-034543-drift-drift196c-a00cf2.driver.log`](20261226-034543-drift-drift196c-a00cf2.driver.log) (`sha256:a00cf25e…666c`, stretch 1) and
  [`20261226-040132-drift-drift196c-47cc47.driver.log`](20261226-040132-drift-drift196c-47cc47.driver.log) (`sha256:47cc47bd…eda4`, the resume
  loop: stretches 2–4 with the loop's own `=== stretch` markers). Each carries one `STOP B2: B2: 2 attempts used` and one `wrote …drift.json` line
  per stretch, and no submission result line. The token of each name is the first six hex digits of the file's sha256.
- The four stretches produced no request, report or summary records for any new attempt.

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

B1's row is carried from the original run and is unchanged: conditional `FAIL_SCREEN` (sigma 1.006 mV, 95% CI 0.883–1.169 mV, against the 0.19 mV
screen). No B2–B4 condition has a coverage count, a failure list, a paired mean, a sample sigma, an interval or a maximum residual, because none was
measured, so there is no 0.19 mV screen verdict to report for them.

## Version change and its limit

Unchanged from the 2026-12-25 record. When B3 and B4 run, their jobs run on the later fleet image (runner klt 0.10.0, ngspice 47) and are
differenced against a reference measured on the earlier image (runner klt 0.5.0, ngspice 46). One exact single-sample replay (PE1, 0.0 µV at −40 °C /
1.62 V) does **not** show that device mismatch draws match across images, across the other 99 samples or across conditions. The amendment's own limit
applies on top: items (1)–(3) show seeds and environment are held constant, and the statistical gate (4) is loose, so any reported sigma is an
upper-leaning estimate of the true drift. The amendment's other pairing checks apply per condition when a job exists: per-ID echoed seeds equal to
REF, and residual sigma below 3.78 mV (half the reference sigma); if either fails or cannot be evaluated, that condition gets no drift verdict.

## Resuming

B3 and B4 can resume under the existing ruling when the driver's headroom check passes.
`KLT_CMD='uvx --from klayout-tools==0.7.0 klt' KLT_SIM_BACKEND=batch python3 sim/offset-capability/bin/offset_drift_continue.py run --backend batch`
skips PE1 and B2, reads headroom before each submission, and has 5 requests and 401 sample runs to use (at most 2 attempts each).
B2 needs a ruling that grants up to two more requests (200 sample runs).

## Reproduce

```
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py report --tables
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py run --backend batch --dry-run
grep -c 'no fleet headroom' sim/offset-capability/records/20261226-034543-drift-drift196c-a00cf2.driver.log \
    sim/offset-capability/records/20261226-040132-drift-drift196c-47cc47.driver.log
python3 -m unittest discover -s tests -p test_offset_drift_continue.py -k ResumedContinuation
```

`report` reads the current ledger. The historical tests recompute the December 26 tables from the pinned PE1 and B2 attempts, verify the four
stops against their driver logs, and compare their hashes with the five December 25 stops. The `grep -c` command counts 24 and 68 reads in the
two logs, all for `B3 attempt 1`.
