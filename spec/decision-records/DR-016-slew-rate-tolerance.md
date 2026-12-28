# DR-016: Proposed grading band for the slew-rate "≈ 20 V/µs" row

- **Status**: **proposed**. Drafted by the Builder agent for issue #289. It
  is not ratified, and **merging the PR that introduces this record does NOT
  ratify it or the band** (same convention as
  [`DR-008`](DR-008-cmrr-target.md)). Ratification act: a separate,
  operator-approved PR whose only purpose is flipping this Status line to
  `ratified` (the operator settles the number there), or an operator ruling
  that lands as the same Status-line flip. Until then the slew row is graded
  as it is today (`min: 20.0` in the committed envelope) and nothing in
  `spec/target-spec.md` or `ROADMAP.md` changes.
- **Date**: 2026-11-19
- **Decided by**: Loom Builder agent, issue #289 (proposal only)
- **Related**: [`DR-003`](DR-003-target-spec-ratification.md) (ratified the
  row), [`DR-007`](DR-007-device-resize-gbw-slew-swing.md) (stated the rise
  edge "met"), [`DR-012`](DR-012-output-topology-comparison.md) (fall-edge
  topology), issue #277 (quiescent-power "≈" row, same operator ruling, its
  own record), issues #246 and #280 (envelope and roadmap that surfaced the
  conflict), issue #497 (in-ICMR regrade; see the 2026-12-07 note below)

## Context

Two ratified records disagree about the same number. DR-003 ratified slew as
"≈ 20 V/µs" and made it explicit that "both the 20%–80% rise and the
80%–20% fall transit … must meet it", with no tolerance stated. DR-007
(ratified, "changes no ratified spec target") then records "rise edge now
**met** (worst 19.88 V/µs @ SS/−40 °C, 99.4 %)". The item-5 envelope
`manifests/envelopes/20261113-150556-60489db-8101bf-tran-sr.klt.json` grades
the same rise number against `limits: {min: 20.0}` and reports `fail`
(margin −0.1227 V/µs); `spec/target-spec.md:180` repeats DR-007's "rise met
everywhere". Nothing ratified states the precision an "≈" row is graded at.

Operator ruling (2026-11-18, `/fleet:decide` round 20261118-r16, q152, issue
#289): each "≈" row gets its own stated tolerance in its own record; the
band is stated as two explicit sides (3 % default magnitude, a side may be
zero); sides are chosen from what the row protects, not from which band the
committed data clears; this record settles the DR-003 / DR-007 precedence by
superseding; the fall edge is a design miss under any band.

Measured values (committed envelope above, worst case, SS / 1.62 V /
−40 °C; shared by the 15-point paired grid):

| Edge | Worst | % of 20 V/µs |
|---|---|---|
| rise | 19.88 V/µs (19.8773) | 99.4 % |
| fall | 11.04 V/µs (11.038) | 55 % |

(The 45-point independent-supply grid, record
`20261011-194651-046fe81-86146b`, has rise 19.79 V/µs and fall 9.13 V/µs
at FS / −40 °C / 1.62 V; rise grid-wide maximum is 20.97 V/µs.)

## Decision

**Proposed band: `+0 % / −3 %` on the ≈ 20 V/µs slew row — a floor of
19.4 V/µs, no ceiling.** Both edges are graded against it at every corner.

Why these sides (what the row protects, independent of the data):

- **Lower side, −3 %.** Slew rate is a minimum: it bounds how fast the
  output can move on a large step. A shortfall lengthens the slew-limited
  part of a large-step settle in proportion (a step of ΔV takes ΔV/SR), so a
  3 % shortfall costs about 3 % on that slew-limited interval. The "≈ 20"
  figure is a self-consistent sizing example (`SR = I_SS/Cc`, §2a), not a
  figure derived from a consumer's step requirement, and no consumer in the
  Consumers section states a slew need — so there is no consumer cost that
  justifies a departure from the 3 % default magnitude in either direction.
- **Upper side, +0 %.** Excess slew does not hurt a consumer of an op-amp
  (it only shortens the slew-limited interval), and an upper bound on a
  minimum would make a *better* amplifier fail. The upper side is therefore
  zero by construction, not a tolerance on overshoot: the row has no
  ceiling.

Grading under the proposed band (floor 19.4 V/µs): **rise passes** (19.88,
+0.48 V/µs margin; 19.79 on the 45-point grid, also passes); **fall fails**
(11.04, 9.13 on the 45-point grid; 8.36 V/µs short of the floor on the
paired grid).

**Precedence (supersession).** On ratification this record supersedes
DR-003's slew clause *only as to the unstated precision*: the grading
follows **DR-007's verdict** — the rise edge is *met* — because under the
`+0 % / −3 %` band DR-003's "both edges must meet it" and DR-007's "rise
met" agree (both edges are still required to meet the row; the rise edge
does, the fall edge does not). DR-003's symmetry requirement and its
ratified-non-compliant fall verdict stand unchanged. Neither record is
edited in place.

**The fall edge is a design miss under any band.** `slew_rate` and item 5
stay **failed**; this record changes the account (rise met, fall missed), not
the verdict. No fall-edge work is decided here (see DR-012).

## Alternatives considered

- **`+0 % / −0 %` (strict 20.0 V/µs).** Rise would fail by 0.12 V/µs
  (0.6 %) for a row whose own "≈" says it is not a hard 20.000; rejected
  because the ratified row already says "≈", and a zero band makes the
  symbol meaningless.
- **`±3 %` (floor 19.4, ceiling 20.6).** Rejected: a ceiling on a minimum
  fails better amplifiers, and rise already measures up to 20.97 V/µs at
  some grid points, so it would fail on excess slew.
- **`+0 % / −1 %` (floor 19.8) or tighter.** Rejected as a departure from
  the 3 % default with no stated consumer reason; picking 1 % would be
  choosing the band from the data (the 45-point rise 19.79 V/µs lies just
  under it), which the ruling forbids.
- **A single shared band for every "≈" row.** Ruled out by the operator;
  quiescent power (#277) is a maximum-type row and gets its own record.

## Spec lines affected

- `spec/target-spec.md` §2 slew-rate row: **no change needed** under the
  proposed band (rise is met, as the row already says; fall is already
  stated as partially closed). On ratification the row's target cell gains
  the band (`≈ 20 V/µs, graded +0 % / −3 %`) and a pointer to this record —
  a to-do on ratification, not applied while *proposed*.
- `ROADMAP.md` item 5: **no correction needed** under the proposed band (it
  already names the fall edge as the design miss). If the operator ratifies
  a band that leaves rise *not met* (e.g. `+0 % / −0 %`), both the
  target-spec row's "rise met everywhere" and ROADMAP item 5 must be
  corrected in the ratification PR.
- DR-003 and DR-007: header "Superseded by" pointer only, added at
  ratification per existing convention; not edited here.

## Consequences

- The committed envelope's `limits.min` is 20.0; it is **not** changed and
  no sim is re-run here (`sim/` is append-only). On ratification a future
  re-grade would set `min: 19.4` for both edges; the rise edge then grades
  `pass`, the fall edge still `fail`, and `slew_rate` remains a failed row.
- Item 5 stays `check_failed`; the closing path is the fall-edge work
  (#22, DR-012), unchanged.
- Bad consequence: a band lower than the DR-003 text weakens the rise
  criterion by 0.6 V/µs; the operator should confirm that trade against
  the strict alternative.
- Collision note: DR-015 is proposed in PR #287; #277's record is a sibling.
  Renumber at merge if a collision is found.

## Note 2026-12-07: in-ICMR regrade landed (issue #497)

Status is unchanged: **proposed**. This note binds no tolerance band and
lowers no target. It records which numbers the regrade moves — requested by
the EE-key review of PR #304 (finding F1) precisely so that no band is bound
to the standard-step fall figures before the in-ICMR evidence existed — and
leaves every figure in Context and Decision above as written: the standard
0.3·VDD → 0.7·VDD step stays the reference grading step.

Evidence: `icmr,tran_sr,tran_sr_icmr` in one campaign per grid on the
canonical DUT (`sha256:e954d17d…`, the DR-013 sizing; fleet ngspice-47, runner
klt 0.10.0) — paired 15-point record `20261207-213132-68b38da5-461b09`
(45 / 45 units) and 45-point independent-supply record
`20261207-215917-68b38da5-1d00c3` (135 / 135 units), with zero execution
failures and remote provenance for every job. Both campaigns ran on fleet
workers with open_pdks `f6eeac7d` and ngspice 47. The records'
`pdk.matches_pin: true` refers to the local PDK install. Equivalence to the
T1 item 9 pin (`c6d73a35`, ngspice 42) remains unverified.
[`DR-021` (item 5 evidence
toolchain)](DR-021-item5-evidence-toolchain-provenance.md) records how
off-pin evidence is declared and compares an ngspice 46 campaign on
`c6d73a35` with an ngspice 47 campaign on `f6eeac7d`. It does not cover these
two records or ngspice 42, and it claims no equivalence.
The `68b38da5` revision embedded in both record ids and in both records'
`git.sha` resolves to no commit object (`git cat-file -t 68b38da5` fails); the
DUT snapshot hash `sha256:e954d17d…`, which matches
`design/netlist/opamp_core.spice`, is the surviving tie to the tree. It ties
the DUT only: neither record stores a driver or extractor hash, so the code
bytes behind the CSVs cannot be identified (see "Code identity" in the bench
README's regrade section). Both ids
are marked under
[Commit anchor of a record id](../../sim/opamp-characterization/README.md#commit-anchor-of-a-record-id-issue-510)
(#510).
Every point has a valid in-ICMR number (15 / 15 and
45 / 45; every edge `slew_limited`; no `no_useful_step`). The standard step's
low endpoint lies below the measured ICMR low edge at every paired point
(25–231 mV) and at 44 of 45 independent-supply points (up to 255 mV); the
exception, SF / 125 °C / 1.98 V, already has the standard stimulus inside its
window (`standard_inside_icmr`).

Both steps use a unity follower with 2 pF load. The table reports the
worst 20–80 % average output slope. The standard step spans 0.65–0.79 V
on both grids. The in-ICMR step spans 0.35–0.72 V on the paired grid and
0.32–0.75 V on the independent-supply grid.

| Edge | Grid | Standard worst (reference) | In-ICMR worst | Binding corner, standard → in-ICMR |
|---|---|---|---|---|
| rise | paired | 19.88 V/µs (99.4 %) | 18.40 V/µs @ SS / −40 °C (92.0 %) | unchanged |
| rise | independent supply | 19.79 V/µs (98.9 %) | 17.72 V/µs @ FS / 125 °C / 1.62 V (88.6 %) | FS / −40 °C → FS / 125 °C / 1.62 V |
| fall | paired | 11.04 V/µs (55 %) | 13.80 V/µs @ SS / 125 °C (69.0 %) | SS / −40 °C → SS / 125 °C |
| fall | independent supply | 9.13 V/µs (46 %) | 13.22 V/µs @ FS / 125 °C / 1.62 V (66.1 %) | FS / −40 °C → FS / 125 °C / 1.62 V |

What the regrade moves:

- **Fall worst case moves to a different corner and still misses the target.**
  On the in-ICMR step the fall worst case is 25 % (paired) / 45 % (independent
  supply) above the standard-step worst case, and the binding corner moves from
  −40 °C to 125 °C on both grids. That compares different corners: at the new
  binding points themselves the in-ICMR fall equals the standard fall within
  1 % (SS / 125 °C: 13.80 vs 13.74 V/µs, ×1.0043; FS / 125 °C / 1.62 V:
  13.22 vs 13.31 V/µs, ×0.9935), so the in-ICMR step does not make the fall
  edge faster at the corner that binds it; the 25 % / 45 % is the worst case
  relocating off the −40 °C / 1.62 V points. The diagnostic attributes fall headroom loss to the
  three 1.62 V / −40 °C points (`input_range_contributes`: SS ×1.26, FS ×1.51,
  TT ×1.14). Points classified `no_input_range_effect` have a ratio of
  0.99–1.08. The fall edge still misses 20 V/µs on either step.
  The `slew_rate` check and item 5 remain failed.
- **Rise depends on the measured slope and the step.** The standard-step
  averages clear the proposed 19.4 V/µs floor at every point. The in-ICMR
  20–80 % averages fall below that floor at 4 of 15 and 16 of 45 points.
  The smaller step puts more settling into the transit window, so these
  figures are stimulus-dependent, not device limits. The mechanism of the
  binding-corner move is settling time: at FS / 1.62 V the 125 °C point has
  the larger in-ICMR step (0.39 V against 0.34 V at −40 °C) and still the
  lower rise average (17.72 against 18.22 V/µs). Solving
  t(20–80) = 0.6·ΔV/SR + τ for each point from its standard-step and in-ICMR
  rise transits gives SR 24.99 V/µs with τ 3.9 ns at 125 °C and SR
  21.92 V/µs with τ 1.9 ns at −40 °C (two transits and two unknowns: an exact
  solve under that model, not a test of it). Across each grid the slopes also
  correlate with step span (Pearson r 0.94 rise average and 0.96 rise peak on
  both grids; 0.81–0.87 for the fall slopes). The in-ICMR rise binding
  corners (the last column above) are therefore not device claims;
  FS / 125 °C / 1.62 V measures 20.00 V/µs on the standard step, faster than
  FS / −40 °C / 1.62 V. The `slew_limited` classification and
  `rise_input_headroom_loss` = 0 do not corroborate the rise averages: the
  first rests on the 6 ns window below, and the second is a low-side tail /
  pair-VDS proxy over an in-range step that cannot fire. For comparison, the in-ICMR
  peak slope (`rise_sr_peak_v_per_us`) bottoms out at 19.00 and 18.72 V/µs,
  with 3 of 15 and 8 of 45 points below the proposed floor.
  The peak slope and plateau fraction come from a centered 6 ns finite
  difference (`ICMR_SR_RATE_WINDOW_S`), 27.5–56.4 % of the rise 20–80 %
  transit on the cartesian grid (28.6–52.3 % paired; 44.9 % at the
  rise-average worst point). The peak is smoothed, and the plateau fraction
  alone only separates slew-limited from linear edges; it does not by itself
  establish settling behaviour. The 20–80 % average is taken directly from
  the crossings.

[SG13G2's ratified slew row](https://github.com/2AMLogic/sg13g2-opamp/blob/1578fd6874ee4fdf55a41278633bdda1117de260/spec/target-spec.md#L123)
uses a fixed input common mode of VDD/2 with ±0.3 V per input in antiphase and
grades the slower edge. [GF180's ratified ≥10 V/µs row](https://github.com/2AMLogic/gf180-opamp/blob/90ae04895c2179811841e4d170a44835ac2b0788/spec/target-spec.md#L101)
also grades the slower edge, using a [1 Vpp follower step centered on VCM and
a 20–80 % average](https://github.com/2AMLogic/gf180-opamp/blob/90ae04895c2179811841e4d170a44835ac2b0788/sim/slew-swing-power/records/20261010-161852-0127eb7.md#L29).
SG13G2's own ICMR row records that the fixed VDD/2 slew stimulus lies below
the measured lower input-range edge at 15 of 45 corners, yet SG13G2 ratified
its slew bound under that stimulus. Sky130's standard step starts below its
own measured range at 59 of 60 grid entries (below). The two counts are not
like-for-like because the lower edge is defined differently: Sky130's ICMR
edge is where the bench CMRR falls to 40 dB, while SG13G2's is a device
saturation criterion (`v(tail) = Vdsat(M5)` at the lower bound, pair
`Vds ≥ Vgs − Vth` at the upper). No Sky130 slew bound is ratified: the standard step
stays the reference and is graded as is, and the in-ICMR step is a separate
diagnostic. The in-range measurements therefore inform the pending choice of
stimulus by showing what the edges do when the input stays in range. They do
not replace the standard-step grade, and they can be recorded while this
record remains proposed.
Sky130 uses the GF180-style follower and transit metric, with a
supply-scaled reference step. Its low endpoint falls below the measured
input range at 59 of 60 grid entries. The pointwise in-ICMR step accounts
for this headroom constraint. Ratifying DR-016 requires an explicit choice
of stimulus and slope metric along with the tolerance. Both ratified
siblings use a fixed amplitude about VCM; Sky130's per-point variable span is
the divergence. A fixed 0.30 V step centred in each point's ICMR window fits
all 60 entries (narrowest window 0.4228 V less the 0.10 V guard) and is one
candidate for that choice; no such run is part of this PR.

A stricter method than either sibling's is also open to ratification: require
both ends of the step to lie inside the input range, and give each edge its own
floor. Sky130 diverges from it on both counts. Its graded standard step leaves
the measured range at 59 of 60 grid entries, and the §2 row holds rise and fall
to one shared target. This record does not adopt that method.

`spec/target-spec.md` §2 slew-rate row now reports both steps side by side
(in-ICMR worst cases, point counts and record ids; every standard figure kept
as the reference), and `sim/opamp-characterization/README.md` documents the
two records under "In-ICMR regrade on both grids". "Spec lines affected"
above still holds for the band itself: the row gains no band until
ratification.

## Open items

- The operator's ratification of the number (this record only proposes
  `+0 % / −3 %`).
- Quiescent-power tolerance (#277) and any other "≈" row: separate records.
- Re-grading the committed envelopes under the ratified band, and the
  target-spec / ROADMAP edits above: follow-on work after ratification.
- Fall-edge design closure: not decided here.
