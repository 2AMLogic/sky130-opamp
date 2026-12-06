# Class-AB screen measurements

Falling slew in V/µs. Standard and ICMR-contained steps are separate stimuli. A dash marks a missing measurement.

| Corner / °C / V | DR-013 std | DR-013 ICMR (class) | DR-012 std | DR-012 ICMR | Candidate std (local) | Candidate ICMR |
|---|---:|---|---:|---|---:|---|
| FF/-40C/1.98V | 15.27 | 15.35 (slew_limited) | 19.05 | — | — | — |
| FF/27C/1.98V | 15.18 | 15.17 (slew_limited) | 20.35 | — | — | — |
| FF/125C/1.98V | 14.97 | 14.92 (slew_limited) | 21.41 | — | — | — |
| FS/-40C/1.8V | 13.83 | 14.56 (slew_limited) | 15.36 | — | — | — |
| FS/27C/1.8V | 14.17 | 14.35 (slew_limited) | 17.66 | — | — | — |
| FS/125C/1.8V | 14.10 | 14.01 (slew_limited) | 19.33 | — | — | — |
| SF/-40C/1.8V | 14.96 | 15.14 (slew_limited) | 18.20 | — | — | — |
| SF/27C/1.8V | 15.02 | 15.04 (slew_limited) | 19.26 | — | — | — |
| SF/125C/1.8V | 15.04 | 15.00 (slew_limited) | 20.32 | — | — | — |
| SS/-40C/1.62V | 11.03 | 13.95 (slew_limited) | 12.03 | — | 7.16 | — |
| SS/27C/1.62V | 13.22 | 13.92 (slew_limited) | 15.09 | — | — | — |
| SS/125C/1.62V | 13.74 | 13.80 (slew_limited) | 16.79 | — | — | — |
| TT/-40C/1.8V | 14.52 | 14.88 (slew_limited) | 17.15 | — | — | — |
| TT/27C/1.8V | 14.64 | 14.72 (slew_limited) | 18.63 | — | 15.73 | — |
| TT/125C/1.8V | 14.59 | 14.53 (slew_limited) | 19.87 | — | — | — |

| Metric | DR-013 paired worst | DR-012 paired worst |
|---|---|---|
| Open-loop DC gain | 61.64 dB @ FS/125C/1.8V | 62.53 dB @ FS/125C/1.8V |
| GBW | 17.92 MHz @ SS/125C/1.62V | 17.77 MHz @ SS/125C/1.62V |
| Phase margin | 63.94 deg @ SF/27C/1.8V | 61.41 deg @ FF/125C/1.98V |
| Rise slew rate | 19.88 V/us @ SS/-40C/1.62V | 19.87 V/us @ SS/-40C/1.62V |
| Fall slew rate | 11.03 V/us @ SS/-40C/1.62V | 12.03 V/us @ SS/-40C/1.62V |
| Output swing (Vpp) | 0.95 V @ SS/-40C/1.62V | 0.93 V @ SS/-40C/1.62V |
| Quiescent power | 131.92 uW @ FF/125C/1.98V | 154.89 uW @ FF/125C/1.98V |

| Local probe | ng rest → fall (V) | d2 rest → fall (V) | M7 rest → fall (µA) | Rise / fall SR (V/µs) |
|---|---|---|---|---|
| SS/-40C/1.62V | 0.6907 → 0.7088 | 0.4592 → 0.4881 | 52.12 → 72.40 | 16.30 / 7.16 |
| TT/27C/1.8V | 0.6278 → 0.6519 | 0.8069 → 0.8440 | 52.64 → 77.79 | 16.67 / 15.73 |

At TT/27 °C the candidate measures 65.81 dB, 22.47 MHz, 68.16°.

Drawn MOS gate area is 153.150 µm² in the baseline and 153.150 µm² in the candidate (+0.000 µm²).
