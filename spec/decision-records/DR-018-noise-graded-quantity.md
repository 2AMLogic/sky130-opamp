# DR-018 — Sampled input noise and the thermal-floor target

- **Status** — Proposed in PR #355. Ratification requires fresh EE and market reviews on the reviewed revision and operator approval to merge. The proposal keeps compliance with the DR-003 thermal-floor target open.
- **Date** — 2026-11-19, revised 2026-12-07 following EE review.
- **Scope** — Input-referred noise on the schematic unity-gain follower with a 2 pF load. The target is approximately 30 nV/√Hz, with a separately reported 100 Hz–1 MHz band. [DR-003](DR-003-target-spec-ratification.md) · [Issue #274](https://github.com/2AMLogic/sky130-opamp/issues/274)

## Decision proposed

Retain the minimum of the nine reported total input-noise densities from 100 kHz through 10 MHz as a diagnostic. Compare that scalar with 30 nV/√Hz inclusively on each paired PVT corner, as a descriptive tally only. The 30 nV/√Hz comparison **does not establish the in-band thermal floor**. At the selected frequency thermal and flicker powers add, so the total density there upper-bounds the thermal density: a total at or below 30 nV/√Hz implies a thermal component at or below 30 at that frequency, and a total above 30 is inconclusive about whether the thermal component exceeds 30. At SS / −40 °C the total exceeds 30 while the thermal component is below it. The selected frequency lies outside DR-003's band at 15/15 corners, so even a total at or below 30 says nothing about the 100 Hz–1 MHz thermal density. It also does not establish the 0.5 dB purity budget, which 10/15 corners miss. The tally reports where the sampled total density stands against the DR-003 number and carries no pass or fail meaning. Keep the thermal-floor row a declared gap in T1 item 5. Issue #274 proposed using the minimum as a proxy for the thermal floor. The source comparison below found that the proxy misses the stated accuracy at ten corners. A passing diagnostic therefore gives no thermal-floor signoff. A missing scalar is a measurement error.

The November fleet envelope records 4 corners within the diagnostic limit, 11 above and 0 errored. The four within it are TT, FF, SF and FS at −40 °C. SS at −40 °C also selects the 10 MHz endpoint and measures 30.49 nV/√Hz. The worst of the 15 paired points is SS at 1.62 V and 125 °C, 47.25 nV/√Hz. That binding cell is **paired-grid-only**: the GBW and slew rows record the binding process moving (SS to FS at 1.62 V) on the 45-point independent-supply grid, and no noise run covers that grid, so the worst case at 1.62 V is not established. Nominal TT at 1.80 V and 27 °C measures 35.75 nV/√Hz. The envelope preserves the original experiment's row tag and limit. New requests omit both, the runner reports the tally separately from campaign status, and the signoff manifest excludes the diagnostic envelope. [Fleet envelope](../../manifests/envelopes/20261119-030444-02cc663-b6d61e-noise.klt.json)

## What the window selects

The bench reports four spots per decade. The November calculation takes the minimum of the nine reported spots from 100 kHz through 10 MHz, including both endpoints. The 100 kHz lower edge lies **below every measured crossover** (285–681 kHz, estimated at twice the sampled minimum power density). All 15 minima lie **above** the 1 MHz band edge. Ten select 5.623 MHz and all five cold corners select 10 MHz. Restricting the same calculation to reported spots from 100 Hz through 1 MHz gives 35.69–53.21 nV/√Hz, with zero corners within 30 nV/√Hz. The separately integrated band noise spans 62.49–82.19 µV RMS. DR-003 specifies no integrated RMS limit. [Fleet spectra](../../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-noise.csv)

## Source-separated thermal density in the DR-003 band

The November worker reports ngspice 47 and SKY130A open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The source replay checks the top-level `sky130.lib.spice` against the worker's SHA-256 (`17c208a699228f5acb87bf59c09c22a4c4d3937b6766b4957737d34e8e075f64`) and checks the resulting spectrum against the fleet spots. Use this campaign revision for replay. The characterization inventory pins a different revision (`c6d73a35…`, with ngspice 42) for its own benches. **No equivalence of the two revisions' noise models is demonstrated.** The pinned revision is not installed on the host that ran the replay, and host tools are not changed to install it. These noise figures are therefore evidence for the campaign revision only, and they stay outside T1 item 9's pin until the campaign is re-run on the pin or the two model libraries are shown to agree for the devices in this follower. [Worker provenance](../../manifests/envelopes/20261119-030444-02cc663-b6d61e-noise.klt.json) · [Inventory pins](../../manifests/inventory/item9.json)

The grid pairs FF with 1.98 V, SS with 1.62 V and TT/SF/FS with 1.80 V at −40, 27 and 125 °C. Enabling the per-source noise summary in squared units gives the modeled output power spectral density of each BSIM4 channel, device resistance, resistor and flicker source. We summed the thermal terms and checked that thermal plus flicker accounts for total output power within one part per million. Multiplying the total input-referred density by the square root of the thermal power fraction refers the thermal component through the same signal gain.

At TT / 1.80 V / 27 °C, the thermal component alone is **32.6665–32.6860 nV/√Hz** across the 17 sampled frequencies from 100 Hz to 1 MHz, about 9% above the ≈30 nV/√Hz target. The table gives the minimum and maximum at each paired corner. The within-corner variation is at most 0.092%. All five cold corners fall below 30 at every spot. All ten room-temperature and hot corners exceed 30 at every spot. The CSV gives total and thermal densities, flicker power fraction and thermal density by device group for each of the 255 observations on the campaign model. [In-band source record](../../sim/opamp-characterization/records/20261207-noise-in-band.csv) · [Replay instructions](../../sim/opamp-characterization/README.md#november-noise-campaign-and-source-comparison)

| Process and paired supply | −40 °C (nV/√Hz) | 27 °C (nV/√Hz) | 125 °C (nV/√Hz) |
|---|---:|---:|---:|
| TT / 1.80 V | 26.40–26.41 | 32.67–32.69 | 42.10–42.13 |
| FF / 1.98 V | 25.56–25.57 | 31.63–31.65 | 40.63–40.67 |
| SS / 1.62 V | 27.52–27.53 | 33.91–33.93 | 43.86–43.89 |
| SF / 1.80 V | 25.72–25.73 | 32.02–32.04 | 41.79–41.82 |
| FS / 1.80 V | 26.90–26.91 | 33.20–33.22 | 42.49–42.53 |

## Thermal contribution at the selected spots

At **1 MHz**, the lowest sampled total-density point inside the reporting band at every corner, the same source sums assign **30.4–50.8%** of output noise power to flicker. At TT / 27 °C the 42.42 nV/√Hz total includes 32.69 nV/√Hz thermal and 40.6% flicker power. By 5.623 MHz the total has fallen to 35.75 nV/√Hz while the thermal component has *risen* to 33.25 nV/√Hz. Thus even the quietest in-band spot retains a substantial flicker contribution, and the out-of-band minimum samples a different thermal density. The reported TT crossover of 441.8 kHz uses twice the sampled minimum power as its reference. [Fleet spectra](../../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-noise.csv) · [Source replay and 1 MHz calculation](../../sim/opamp-characterization/README.md#november-noise-campaign-and-source-comparison)

**Thermal split by device at TT / 27 °C.** Grouping the same thermal sources by device gives the input-referred thermal density below. The signal gain is 0.9998–1.0029 over 100 kHz–10 MHz, so the split is not a gain artifact. [Split record](../../sim/opamp-characterization/records/20261205-noise-tt27-device-split.csv)

| Group | 100 kHz–1 MHz | 5.623 MHz | Share of thermal power at 1 MHz |
|---|---|---|---|
| Input pair (XM1, XM2) | 27.98 nV/√Hz | 27.97 | 73.3% |
| Mirror (XM3, XM4) | 16.86 | 16.85 | 26.6% |
| Tail and bias sinks (XMB1, XM5) | 0.36–1.12 | 5.80 | 0.12% |
| Second stage (XM6, XM7) | 0.19–0.44 | 2.26 | 0.02% |
| Total thermal | 32.67–32.69 | 33.25 | 100% |

**Which model term raises the pair noise?** At TT / 1.80 V / 27 °C and 100 kHz, XM1 and XM2 use bin 13 of `sky130_fd_pr__nfet_01v8__tt.pm3.spice` (L = 1.2 µm, W = 6.03 µm, BSIM4 v4.5). The card selects `tnoiMod=1`, `rnoia=0.94`, `rnoib=0.26`, `tnoia=1.5e7` and `tnoib=9.9e6`. In that mode RNOIA scales the partition coefficient multiplying `gm + gmbs` in the drain channel thermal noise source (`.id`). The TT card's SHA-256 is `459eca963a134574cf7c842ad6d3814e7e0752bfb5de8e581c2f483534b5ad06`. [ngspice 47 BSIM4v5 noise equations](https://github.com/imr/ngspice/blob/ngspice-47/src/spicelib/devices/bsim4v5/b4v5noi.c#L323-L332) · [RNOIA default](https://github.com/imr/ngspice/blob/ngspice-47/src/spicelib/devices/bsim4v5/b4v5set.c#L439-L440)

The control substitutes ngspice's default RNOIA on the two input devices only. Both instances read back the requested value and `tnoiMod=1`. Their operating-point transconductances are 83.415 and 83.536 µS and the signal gain is 0.999766 in both runs. Densities below are input-referred. [Control record](../../sim/opamp-characterization/records/20261207-noise-tt27-rnoia-control.csv)

| Pair RNOIA | XM1 + XM2 channel (nV/√Hz) | All pair thermal (nV/√Hz) | Whole follower thermal (nV/√Hz) |
|---|---:|---:|---:|
| 0.94 (campaign card) | 27.978 | 27.978 | 32.667 |
| 0.577 (sensitivity run) | 16.021 | 16.022 | 23.260 |

This single substitution accounts for the nominal pair excess over the 16.28 nV/√Hz sizing estimate. The pair's channel sources supply more than 99.99% of its thermal power with the campaign card. The inferred pair noise factor is 1.97 with that card and 0.65 in the control, compared with 2/3 in the sizing estimate. The mirror gives 16.86 nV/√Hz against its 14.57 estimate (effective factor 0.89). Only the unmodified card supplies the campaign evidence. The rise in whole-follower thermal density at 5.623 MHz comes mainly from the first-stage tail and bias sinks, with a smaller second-stage contribution. Silicon calibration remains open.

At the selected 5.623 or 10 MHz spots, the modeled **thermal component alone** spans **26.42–44.90 nV/√Hz**. It is at or below 30 at all five cold corners and above 30 at every room-temperature and hot corner. At TT / 27 °C it measures 33.25 nV/√Hz. The hot range is 41.65–44.90 nV/√Hz, highest at SS / 1.62 V / 125 °C. These are frequency-specific measurements of the whole follower outside DR-003's band. On this grid, at each of the 15 paired corners, the thermal component at the selected frequency exceeds its maximum over the 17 in-band spots; this is an observation on the sampled grid, not a general ordering. [Per-corner source breakdown](../../sim/opamp-characterization/records/20261125-noise-floor-source-check.csv)

For this proxy check we used a **0.5 dB amplitude-error budget** for each of two effects. Meeting the purity budget requires at least 89.1% thermal power. Meeting the flatness budget requires the total amplitude density at both adjacent published spots to lie within 0.5 dB (about 6%) of the minimum. This is a measurement-accuracy criterion independent of the 30 nV/√Hz target and its pass count. The upper neighbor of a 10 MHz minimum is 17.78 MHz. That spot is used only to test flatness.

- **Local frequency dependence** met the budget at 15/15 corners. The larger of the two neighbor deviations was 0.17–0.29 dB.
- **Source purity** met the budget at 5/15 corners, all at 125 °C. Flicker supplied 9.06–14.32% of the power at the selected spots. Total density exceeded thermal-only density by 0.41–0.67 dB. All five 10 MHz endpoint minima missed the purity budget (0.53–0.59 dB).
- At SS, −40 °C, the source separation puts the thermal component below 30 nV/√Hz while the total sampled minimum exceeds 30. The distinction changes how one would classify a corner even with an identical numerical limit.

For the nominal corner, using the total minimum as an estimate of the 1 MHz thermal component gives an error of **0.78 dB** (`20 log₁₀(35.7536 / 32.6860)`). Of that, 0.63 dB is flicker contamination at the minimum and 0.15 dB is the frequency dependence of the thermal component. The neighbor test measures local variation in the *total* density. The two checks provide no calibration of the BSIM4 model against silicon. The calculation in §2a covers only the input pair and mirror under a long-channel noise assumption. The replay sums noise from the whole follower after referring each source through the signal gain.

The per-corner CSV reports selected frequency, total and thermal input densities, flicker fraction and both errors. The replay checks each search spot and its upper neighbor against the fleet CSV to its printed precision. The results describe deterministic pre-layout model noise. [Source breakdown](../../sim/opamp-characterization/records/20261125-noise-floor-source-check.csv) · [Replay script](../../sim/opamp-characterization/bin/check_noise_floor.py)

## Fixed-frequency comparisons and remaining decision

At TT, 1.8 V and 27 °C the follower measures **541.18 nV/√Hz at 1 kHz, 199.77 at 10 kHz and 42.42 at 1 MHz**, with 70.11 µV RMS integrated over the band. For scale, TI specifies a typical 7 nV/√Hz at 10 kHz for the 20 MHz OPA320 at 25 °C with a 10 kΩ load. The simulated block is about 29 times higher at that same frequency. The devices and conditions differ, and a packaged-part typical gives no 15-corner guarantee. Neither the quietest high-frequency spot nor the available consumer requirements justify accepting the in-band performance. [TI OPA320 electrical characteristics](https://www.ti.com/lit/ds/symlink/opa320.pdf) · [Target spec and consumers](../target-spec.md)

Two sibling designs use full-band noise to answer different requirements.

- GF180 DR-3 §(e1) leaves its noise row open because a full-band figure includes flicker. Its follow-up identifies the consumer's band, noise gain and allocated RMS budget as inputs to a limit. The SKY130 consumers likewise supply no numerical noise allocation. [GF180 DR-3](https://github.com/2AMLogic/gf180-opamp/blob/3765fb8e40d32748e420a1f61649137fb2c57d9a/spec/decision-records/0003-target-spec-ratification.md) · [GF180 requirement basis](https://github.com/2AMLogic/gf180-opamp/blob/3765fb8e40d32748e420a1f61649137fb2c57d9a/spec/decision-records/0007-noise-offset-requirement-basis.md)
- SG13G2 DR-2 ratified **≤ 108.9 µV RMS over 100 Hz–1 MHz** across its 45-point PVT grid, and DR-3 explicitly accepted its flicker-dominated response. SKY130's worst integral is 82.19 µV RMS over the same band. It fits that sibling's numerical bound, but adopting an RMS limit here would bind a different quantity from DR-003's density target. It needs its own justification and ratification. [SG13G2 DR-2](https://github.com/2AMLogic/sg13g2-opamp/blob/233b3de16720753dbb0018b335291340a1e8bd53/spec/decision-records/0002-target-spec-ratification.md) · [SG13G2 DR-3](https://github.com/2AMLogic/sg13g2-opamp/blob/233b3de16720753dbb0018b335291340a1e8bd53/spec/decision-records/0003-input-pair-flicker-noise.md)

SG13G2 also extracts a thermal floor by fitting total power density `S(f) = A/f + B` with weights `1/S(f)²`. Applying that fit to SKY130's 17 published in-band spots at TT / 27 °C gives `√B = 43.64 nV/√Hz`, above even the 42.42 nV/√Hz total at 1 MHz. The source-separated thermal density there is 32.69 nV/√Hz. The fit absorbs part of the shallower SKY130 flicker slope into its constant term. An in-band fit would need validation against the source decomposition before it could grade this design. [SG13G2 fit](https://github.com/2AMLogic/sg13g2-opamp/blob/233b3de16720753dbb0018b335291340a1e8bd53/sim/input-noise/noise_post.py) · [SKY130 fleet spots](../../sim/opamp-characterization/records/20261119-030444-02cc663-b6d61e-noise.csv)

A future grading proposal needs to identify the physical quantity and frequency conditions a consumer requires, then justify the extraction accuracy. The observed 4/15 diagnostic and the measured in-band results remain available for that decision. Neither a per-spot maximum nor an integrated voltage limit has been adopted.
