# B3 and B4 (#196, 2026-12-29): capacity stop, nothing submitted. B2, B3 and B4 stay NOT_MEASURED

Scope: resume ledger `drift196c` for B3 (125 °C / 1.62 V) and B4 (125 °C / 1.98 V), IDs `20261085/0..99` each, after
[2AMLogic/2am#10366](https://github.com/2AMLogic/2am/issues/10366) was reported resolved and the shared limit rose to 1,024 vCPU.
The committed driver, campaign decision, amendment and version acceptance were applied unchanged, from `loom-crew-9`
with the klt 0.7.0 client on the batch backend.

**No condition was measured and no drift verdict is issued.** One `run --backend batch` invocation (07:50:18Z to 08:06:34Z) reached the
900 s bounded wait at B3 after 7 headroom reads, each ending in `admission exit 75`. No request was written and no job ID exists, so there is
nothing for a later pass to collect. The ledger is unchanged: 3 of 8 requests and 201 of 602 sample runs used; B3 and B4 have zero
attempts. B2 stays `FAILED_BATCH`; a further attempt needs a new ruling. B1 keeps its conditional `FAIL_SCREEN` (sigma 1.006 mV,
95% CI 0.883–1.169 mV); the 0.275 mV allocation remains proposed.

## What the fleet reported

The driver's log keeps only the last 300 characters of a refusing `admission` answer, so it does not show the instance or vCPU figures.
Separate read-only reads during and before the wait:

| `status` observed at (UTC) | Running | vCPU in use | vCPU reserved | vCPU budget | `admission` |
|---|---|---|---|---|---|
| 07:50 (pre-check) | 24 | 400 (from `admission`) | 1312 in flight (from `admission`) | 1024 | `capacity_refused`: instance cap 64 (65 counted) and vCPU budget |
| 07:53:15 | 24 | 384 | unreadable (`null`) | 1024 | `capacity_refused` by `instance_cap` |
| 07:57:41 | 23 | 368 | unreadable (`null`) | 1024 | `capacity_refused` by `instance_cap` |
| 08:03:10 | 19 | 304 | unreadable (`null`) | 1024 | not read |

The 07:50 row and the 08:03 row were read by hand and have no raw file. The two middle rows are in
[`20261229-075315-drift-drift196c-20faea.headroom.jsonl`](20261229-075315-drift-drift196c-20faea.headroom.jsonl). On the 08:03 read,
`status` warned that it could not read all launch reservations within 60 s, which is why `vcpus_reserved` was `null`. The driver counts a
missing vCPU figure as no room.

## A constraint the higher vCPU limit does not remove

The amendment's G0 rule (`g0.required_below` in the campaign decision) requires **fewer than eight running instances**, independently of any
vCPU or instance budget. The reads above show 19 to 24 running, so B3 would have been held by this rule even with vCPU and instance-cap room.
The rule was set when the budget was 224 vCPU (14 instances of 16 vCPU); the fleet now admits up to 64 instances. Retrying helps only in a
window with seven or fewer instances running. Changing the threshold needs an operator ruling; this continuation did not change it.

## Raw evidence (append-only)

- Result record: [`20261229-080634-drift-drift196c-dec869.drift.json`](20261229-080634-drift-drift196c-dec869.drift.json) (outcome
  `HEADROOM_UNAVAILABLE`, exit 1, stopped at B3). It is byte-identical to the December 26 stop records (`sha256:b33db1cb…3376b`): the report
  is a pure function of the ledger, which did not change.
- Driver output: [`20261229-075018-drift-drift196c-78cbc1.driver.log`](20261229-075018-drift-drift196c-78cbc1.driver.log).

Coverage, failures by ID, paired mean, sigma, intervals, maximum residual and the 0.19 mV screen verdict do not exist for B2–B4.
When B3 and B4 run, the cross-image limitation of the [December 26 record](offset-drift-continuation-196-20261226.md) still applies:
their jobs are differenced against a reference from the earlier image, and one exact replay does not show that device mismatch draws
match across images, IDs or environmental conditions.

## Reproduce

```
KLT_CMD='uvx --from klayout-tools==0.7.0 klt' python3 sim/offset-capability/bin/offset_drift_continue.py report --tables
python3 -m unittest discover -s tests -p 'test_offset_drift*.py'
```

## Second pass, 09:18Z to 09:33Z (from `loom-crew-10`): same stop

One further `run --backend batch` invocation, with the same committed driver, decision records and klt 0.7.0 client, reached the 900 s
bounded wait at B3 after 17 headroom reads, each ending in `admission exit 75`. No request was written and no job ID exists. The ledger is
unchanged (3 of 8 requests, 201 of 602 sample runs). The dry run and the 105 `test_offset_drift*.py` tests passed before the invocation.

A separate read-only `status` at 09:35:59Z, read by hand with no raw file, showed 23 instances running (the rule requires fewer than
eight), 368 vCPU in use and 1728 vCPU reserved against a 1024 vCPU budget. The operator ruling on the eight-instance threshold that the
section above calls for has been requested on issue #196.

- Result record: [`20261229-093359-drift-drift196c-492145.drift.json`](20261229-093359-drift-drift196c-492145.drift.json) (outcome
  `HEADROOM_UNAVAILABLE`, stopped at B3; byte-identical to the 08:06Z record)
- Driver output: [`20261229-091835-drift-drift196c-fa87d3.driver.log`](20261229-091835-drift-drift196c-fa87d3.driver.log)
