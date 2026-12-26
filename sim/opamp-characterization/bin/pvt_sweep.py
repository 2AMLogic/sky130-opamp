#!/usr/bin/env python3
"""opamp_core PVT-corner characterization sweep (issue #17).

The single documented cold-start invocation named in ../README.md:

    python3 sim/opamp-characterization/bin/pvt_sweep.py

Submits every analysis as a `klt sim` request (issue #278: the hand-rolled
local `ngspice -b` executor was removed; `klt sim` is the only executor) and
maps the per-corner measurement values in klt's JSON response into a new
timestamped, append-only record under ../records/ plus a request/body snapshot
per analysis under ../netlist-snapshots/<record_id>/. The klt request, response
and per-corner raw artifacts are staged into the git-ignored STAGE_REL tree and
handed to the fleet artifact store (issue #240); git keeps only the manifest.

Reuses (does not re-resolve or duplicate) the MOS process-corner model-file
resolution already committed at
../../gm-id-characterization/pdk.json and
../../gm-id-characterization/corners/model-files.json, per this issue's
acceptance criteria. Adds its own ../pdk.json only for the R+C ("typical")
corner choice this experiment introduces (Rz/Cc are not swept by the sibling
bare-MOS-device experiment).

The PDK-resolution and harness *code* that applies the same principle
(`HarnessError`, `load_json`, `volare_path`, the `Pdk` base,
`render`, `git_sha`, and the `--check-env` report pair
`report_tool_status`/`report_pdk`) is likewise not duplicated here -- it lives
once in `sim/lib/spice_harness.py` and is imported below (issues #23 and #40).
Only this experiment's own additions stay in this file: the `OpampPdk`
subclass that resolves the R+C corner includes, the klt-request builders and
per-analysis row logic, and `check_env()`'s own netlist and R+C-include report
lines around the shared report.

The three opt-in waveform diagnostics (`tran_step`, `swing_fixcm`,
`tran_sr_icmr`; issues #86, #181, #185) are private sibling modules beside this
file -- `_pvt_tran_step.py`, `_pvt_swing_fixcm.py`, `_pvt_tran_sr_icmr.py` --
holding their constants, `.meas` cards and reduction rules (issue #432). This
file keeps the runner side: the `klt sim` requests, the waveform loader, the
per-unit row folds and every submission. It imports the siblings and
re-exports their public names, so `pvt.step_metrics`, `pvt.fixcm_extract` and
friends keep resolving for `tests/` and for the `spec_from_file_location`
loaders.

Stdlib only -- no third-party Python dependencies, so the only tools this
script itself requires are python3 and `klt` (plus, to resolve the PDK,
either `volare` on PATH or PDK_ROOT/PDK set by hand -- see --check-env).

    --check-env        report tool/PDK availability and exit (no simulation)
    --corners C,C       subset of {tt,ff,ss,sf,fs}      (default: all five)
    --temps T,T          temperatures in degC             (default: -40,27,125)
    --analyses A,A       subset of {ac,tran_sr,dc_swing,icmr,cmrr,tran_step,swing_fixcm,tran_sr_icmr}
                         (default: ac,tran_sr,dc_swing -- icmr/cmrr/tran_step/swing_fixcm
                         are opt-in klt analyses)
    --backend NAME       effective `klt sim` backend for every analysis,
                         resolved once per run as explicit --backend >
                         nonempty $KLT_SIM_BACKEND > batch (empty/unset env
                         falls back to batch; the CLI always wins, in both
                         directions -- issue #163's resolution order).
                         `batch` submits the requests to the shared Spot
                         fleet; `local` runs them on this host via `klt sim`
    --klt-cmd CMD        the klt invocation (default: `klt`, or
                         $KLT_CMD). The batch fleet refuses a client whose
                         `klt --version` differs from the fleet image's
                         (`batch_runner_version_mismatch`); pin a matching one
                         without touching the host tool, e.g.
                         --klt-cmd 'uvx --from klayout-tools==0.5.0 klt'
    --fleet             deprecated no-op: every analysis runs as a `klt sim`
                         request by default (issue #278); accepted so saved
                         invocations and callers keep working
    --netlist PATH      characterize this flat DUT netlist (ports vdd vss inn inp
                        out ibias) instead of design/netlist/opamp_core.spice; the
                        record snapshots it, the canonical design is not touched
    --export-envelopes DIR
                        write each `klt sim` response envelope into DIR (committed,
                        append-only) instead of the git-ignored stage, for the
                        campaign whose envelopes are cited as T1 item 5 evidence
                        (issue #246)
Every `klt sim` request grades the ratified spec rows it can express: the
measurements carry `limits` (the unchanged DR-003 bound) and a `spec_row` tag,
so the envelope itself records per-corner pass/fail and the binding corner, and
`klt signoff --manifest` derives item 5's row coverage from it. See the "T1 item 5
spec-row grading" block below for the per-row provenance of each bound and for
the rows no `klt sim` request of this harness can grade (declared gaps). The
`dc_swing` request grades the output-swing row natively through three
`measurements[].slope_band` entries (issue #358), a form that needs klt >= 0.10.0
on both sides of a submit: the pinned release and the fleet image.

Every analysis runs as ONE `klt sim` request (corner/supply/temperature
axes) over circuit-BODY templates (`klt` supplies the `.lib`/`.temp`/
`alter vdd` cards and the `.control` block; the analysis card and the
`.meas` cards live in the request), submitted with
`klt sim <request> --backend batch|local`; the per-corner measurement values
in klt's JSON response are mapped into the CSV/record scheme. `ac`, `tran_sr`
and `dc_swing` (issue #77) join the klt-only analyses with issue #278: same
stimulus, same measurement definitions, same row/CSV schema as before -- only
the executor changed. Requires `klt` on PATH. `swing_fixcm` (issue #181) is a
klt analysis whose output sweep at a FIXED input common mode is returned as
a waveform and reduced by `fixcm_extract`; run it together with
`--analyses dc_swing,swing_fixcm,icmr` so the record's
`swing_fixcm_comparison` sets it against the unchanged unity-buffer metric and
the ICMR window of the same DUT snapshot.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import shlex
import shutil
import sys
import tempfile
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent.parent

sys.path.insert(0, str(REPO_ROOT / "sim" / "lib"))
import artifact_store  # noqa: E402
import dut_identity  # noqa: E402
from corners import (  # noqa: E402  -- the ratified PVT table; sim/lib/corners.py owns it
    DEFAULT_CORNERS,
    DEFAULT_TEMPS_C,
    VDD_BY_CORNER,
)
from point_identity import IDENTITY_EXC, NDIGITS, norm_corner, norm_num, point_key  # noqa: E402
from spice_harness import (  # noqa: E402  -- import follows the sys.path bootstrap above
    BATCH_CAPACITY_WAIT_S,
    KLT_CMD,
    HarnessError,
    Pdk,
    allocate_record_id,
    git_sha,
    klt_version,
    load_json,
    make_new_dir,
    render,
    report_pdk,
    report_tool_status,
    run_klt_sim,
    write_new,
)

# The three opt-in waveform diagnostics are private siblings of this file (the
# design/bin/_common.py pattern). Everything a test or another loader reaches
# through this module is re-exported below, unchanged in name; the siblings
# never import this file, so the graph is acyclic and a `spec_from_file_location`
# load of this runner never pulls in a second copy of it under another name.
# The few runner-side values a sibling needs are handed in by the thin wrappers
# further down (AC-reference join key, sweep grid, standard stimulus fractions).
BIN_DIR = Path(__file__).resolve().parent
if str(BIN_DIR) not in sys.path:
    sys.path.insert(0, str(BIN_DIR))
from _pvt_tran_step import (  # noqa: E402, F401  -- re-exported for callers
    STEP_BAND_FRAC,
    STEP_EDGE_MID_S,
    STEP_HALF_V,
    STEP_PM_TOL_PP,
    STEP_T_DELAY_S,
    STEP_T_EDGE_S,
    STEP_T_PRE_S,
    STEP_T_STOP_S,
    STEP_TOL_V,
    STEP_V,
    analyze_waveform,
    pm_overshoot_summary,
    pm_overshoot_table as _pm_overshoot_table,
    pm_to_overshoot_pct,
    step_metrics,
    tran_step_measurements,
    tran_step_row,
)
from _pvt_swing_fixcm import (  # noqa: E402, F401  -- re-exported for callers
    FIXCM_ATTRIB_TOL_V,
    FIXCM_CM_TOL_V,
    FIXCM_GAIN_FLOORS_DB,
    FIXCM_G,
    FIXCM_KS,
    FIXCM_PRIMARY,
    FIXCM_PROXY_NODES,
    FIXCM_REQUIRED,
    FIXCM_VCM_FRAC,
    FIXCM_VID_CLAMP_V,
    FIXCM_VID_CONSISTENCY_V,
    FIXCM_VID_VALID_V,
    fixcm_body_subs,
    fixcm_extract,
    fixcm_proxy_columns,
    fixcm_settings as _fixcm_settings,
    swing_fixcm_comparison,
    swing_fixcm_measurements,
)
from _pvt_tran_sr_icmr import (  # noqa: E402, F401  -- re-exported for callers
    ICMR_SR_CLASSES,
    ICMR_SR_CL_F,
    ICMR_SR_END_MARGIN_S,
    ICMR_SR_GAIN_RATIO,
    ICMR_SR_GUARD_V,
    ICMR_SR_IBIAS_A,
    ICMR_SR_LINEAR_MAX_FRAC,
    ICMR_SR_MIN_SPAN_V,
    ICMR_SR_PAIR_VDS_LOSS_V,
    ICMR_SR_PLATEAU_FRAC,
    ICMR_SR_PROXY_NODES,
    ICMR_SR_RATE_WINDOW_S,
    ICMR_SR_REACH_TOL,
    ICMR_SR_REQUIRED,
    ICMR_SR_SAME_BAND,
    ICMR_SR_SETTLE_TOL,
    ICMR_SR_SLEW_MIN_FRAC,
    ICMR_SR_TAIL_VDS_LOSS_V,
    ICMR_SR_T_DELAY_S,
    ICMR_SR_T_EDGE_S,
    ICMR_SR_T_PW_S,
    ICMR_SR_T_STOP_S,
    icmr_sr_edge,
    icmr_sr_extract,
    icmr_sr_row_fields,
    icmr_sr_unusable_row,
    icmr_sr_verdict,
    plan_icmr_steps as _plan_icmr_steps,
    select_icmr_step as _select_icmr_step,
    tran_sr_icmr_settings as _tran_sr_icmr_settings,
    tran_sr_icmr_summary,
)

GMID_DIR = EXP_DIR.parent / "gm-id-characterization"
GMID_PDK_PIN_FILE = GMID_DIR / "pdk.json"
GMID_MODEL_FILES = GMID_DIR / "corners" / "model-files.json"
OWN_PDK_FILE = EXP_DIR / "pdk.json"
TESTBENCH_DIR = EXP_DIR / "testbench"
RECORDS_DIR = EXP_DIR / "records"
ARTIFACT_BENCH = "opamp-characterization"
STAGE_REL = "sim/.work/.stage"
SNAPSHOT_DIR = EXP_DIR / "netlist-snapshots"
DESIGN_NETLIST = REPO_ROOT / "design" / "netlist" / "opamp_core.spice"

DEFAULT_ANALYSES = ("ac", "tran_sr", "dc_swing")  # the historical default set; icmr/cmrr/tran_step/swing_fixcm/tran_sr_icmr are opt-in
DEFAULT_KLT_BACKEND = "batch"

CL_F = "2p"  # DR-001's CL = 2 pF
IBIAS_A = "5u"  # DR-002 (a): 5 uA external reference into `ibias`

# DEFAULT_CORNERS, DEFAULT_TEMPS_C and VDD_BY_CORNER are imported above from
# sim/lib/corners.py, which owns the ratified table and carries its DR-002
# Sec (f) / spec/target-spec.md Sec 1 citation. They are re-exported here, so
# `pvt.VDD_BY_CORNER` and friends keep resolving for importers of this module.

# Supply modes (issue #110). "paired" (default, historical methodology) ties one
# VDD to each process via VDD_BY_CORNER. "cartesian" treats the supply as an
# independent axis: every process x temperature x supply tuple is evaluated
# (spec Sec 1: 1.8 V +/-10 %). Paired behaviour, names and requests are unchanged.
SUPPLY_MODES = ("paired", "cartesian")
DEFAULT_SUPPLY_MODE = "paired"
CARTESIAN_SUPPLIES_V = (1.62, 1.80, 1.98)

# --------------------------------------------------------------------------
# T1 item 5 spec-row grading (issue #246).
#
# Every bound below is the RATIFIED target, read off `spec/target-spec.md` Sec 2
# and `DR-003`'s per-row ratification, and is NEVER loosened or tightened here
# (CLAUDE.md: "agents do not relax the ratified spec to make results pass").
# Attaching them as klt `limits` is what makes the `klt sim` envelope record
# per-corner pass/fail and the binding corner (`measurements[].worst_case`), and
# `spec_row` is what lets `klt signoff --manifest` derive item 5's row coverage
# from the envelope instead of trusting the manifest's word (klt >= 0.8.0,
# docs/cli/signoff.md "Derived coverage").
#
# Per-row provenance of the bound:
#   open_loop_dc_gain  DR-003 "RATIFY >= 60 dB (stretch >= 65 dB) unchanged"
#                      (the stretch bound is not graded: it is not the target).
#   gbw_cl2pf          DR-003 "RATIFY ~ 16 MHz unchanged, as a target the current
#                      design does *not* meet" -- i.e. a hard lower bound, graded
#                      at CL = 2 pF (DR-001).
#   phase_margin       DR-003 "RATIFY >= 60 deg unchanged".
#   slew_rate          DR-003 "RATIFY ~ 20 V/us unchanged, with the hand
#                      estimate's implicit rise/fall symmetry made an explicit
#                      part of the ratified row: both the 20%-80% rise and the
#                      80%-20% fall transit ... must meet it" -- so BOTH edges
#                      are graded against the same lower bound. DR-003 itself
#                      grades a 19.69 V/us rise as "marginally under", which is
#                      why the bound is the literal 20.0 and not a tolerance band.
#   quiescent_power    DR-003 "RATIFY ~ 128.7 uW at the 1.98 V binding corner /
#                      ~ 117.0 uW at nominal 1.8 V unchanged ... this record does
#                      not convert [the measured deltas] into a ratification
#                      tolerance". Those two power figures are the SAME current:
#                      128.7 uW / 1.98 V = 117.0 uW / 1.80 V = 65.0 uA, and the
#                      row's own text says `I_Q = 65 uA` "is exactly what the
#                      row's '~' estimate encodes". A klt `limits` bound is one
#                      number across every corner of a request, and the supply
#                      axis moves with the process corner, so the row is graded
#                      in its supply-independent form (Iq) -- the only bound that
#                      reproduces BOTH ratified power figures exactly. `pq_w` is
#                      reported alongside, ungraded, so the record still carries
#                      the power number.
#                      CAVEAT -- this bound is the ONE place in this block where
#                      a SPEC_* constant is not simply a ratified number copied
#                      across: 65.0 uA as a zero-tolerance `max` is a READING of
#                      an "~" row, and the spec does not state it. DR-003 ratified
#                      "~" figures and declined to set a tolerance (quoted above),
#                      while spec/target-spec.md's row calls the measured result
#                      "confirmed on both PVT grids" at +2.5% vs. the DR-002
#                      estimate and its status column reads "measured". So the
#                      spec's own disposition of these numbers is "confirmed" and
#                      this grading's is "fail" -- a conservative reading chosen
#                      here, not a relaxation and not a spec statement. Under it
#                      13 of the 15 points fail, nominal TT/27 C included
#                      (65.745 uA, 118.34 uW vs the ~ 117.0 uW figure); only
#                      SS/-40 C (64.243 uA) and SS/27 C (64.736 uA) pass; and
#                      SS/125 C/1.62 V fails at 65.148 uA while drawing 105.54 uW,
#                      BELOW both ratified power figures -- the row ratifies no
#                      figure at 1.62 V and a current bound supplies one. A `fail`
#                      on this row therefore means "fails under the stated
#                      reading", not a design verdict. The reconciliation is a
#                      spec/ decision record, tracked in issue #277; changing
#                      SPEC_IQ_MAX_A is that ruling's job, not a tuning knob.
#   input_common_mode_range
#                      DR-003 "RATIFY AS TARGET: ~ 0.888-1.024 V ... The value
#                      binds as the input range the design commits to covering",
#                      so the measured 40 dB window must CONTAIN it: low edge
#                      <= 0.888 V and high edge >= 1.024 V.
#   output_swing      DR-003 "RATIFY ~ 1.39 Vpp (~ 86% of the 1.62 V
#                     worst-case-low rail; i.e. ~ 0.072-1.464 V) unchanged, as a
#                     target the current design does *not* meet at the worst
#                     corner", graded as the unity-buffer closed-loop
#                     compliance swing the committed bench measures --
#                     target-spec.md Sec 2 "Output swing": "~ 0.072 - 1.464 V
#                     (~ 1.39 Vpp, ~ 86% of the 1.62 V worst-case-low rail) [P]"
#                     -- like the ratified ICMR window, a range the design
#                     commits to COVERING, so it grades as containment plus
#                     span: low edge <= 0.072 V, high edge >= 1.464 V, and
#                     vpp >= 1.392 V (the row's own endpoints' difference; the
#                     row prints it rounded as "~ 1.39 Vpp"). The rule is the
#                     row's own (the largest contiguous run around mid-supply
#                     where the local tracking slope stays in [0.8, 1.2]),
#                     expressed natively as three `measurements[].slope_band`
#                     entries (issue #358, swing_slope_band_measurements) since
#                     klt 0.10.0. The expected outcome is a graded FAIL at the
#                     binding corner -- the row itself already records
#                     0.948 Vpp @ SS/-40 C/1.62 V vs the ~1.39 Vpp estimate
#                     ("measured, partially closed") -- a finding, never a
#                     reason to touch the bounds.
#
# Rows this harness's `klt sim` requests cannot grade are declared gaps in
# `manifests/sky130-opamp.json` (`spec_rows."5"`), never silently dropped --
# see manifests/README.md item 5 and ITEM5_UNGRADED_ROWS below.
SPEC_GAIN_MIN_DB = 60.0
SPEC_GBW_MIN_HZ = 16e6
SPEC_PM_MIN_DEG = 60.0
SPEC_SR_MIN_V_PER_US = 20.0
SPEC_IQ_MAX_A = 65e-6
SPEC_SWING_LOW_MAX_V = 0.072
SPEC_SWING_HIGH_MIN_V = 1.464
SPEC_SWING_VPP_MIN_V = 1.392
#                     cmrr              NOT ratified: DR-008 PROPOSES ">= 50 dB, DC - 1 kHz",
#                     graded at the spot frequencies 1 Hz and 1 kHz at both DC
#                     common-mode bias points (mid-supply and the 0.956 V ICMR
#                     window centre). It is attached so the committed envelope
#                     records per-corner pass/fail against the proposed floor,
#                     NOT to grade item 5: `cmrr` stays in ITEM5_UNGRADED_ROWS
#                     (and `"ratified": false` in the manifest) until DR-008's
#                     separate ratification act (#361). Never changed here.
SPEC_CMRR_MIN_DB = 50.0
# Radians -> degrees as an ngspice `.meas ... param=` literal (no `pi` in a
# param expression); 180/pi to 16 significant digits.
RAD_TO_DEG = "57.29577951308232"
# Spec-row ids used in `measurements[].spec_row` and in the block manifest's
# `spec_rows."5"`. One id per `spec/target-spec.md` Sec 2 row.
ITEM5_GRADED_ROWS = ("open_loop_dc_gain", "gbw_cl2pf", "phase_margin", "slew_rate",
                     "input_common_mode_range", "quiescent_power", "output_swing")
# Sec 2 rows this harness cannot grade against a ratified bound, and the short reason,
# echoed into every record's `spec_row_grading` so a campaign states its own
# coverage. These are item 5's declared gaps; the AUTHORITATIVE text -- with the
# issue each gap is tracked by -- is the manifest's `spec_rows."5"`, which
# `klt signoff` quotes into the committed record's `detail.declared_gaps`.
# Keep the two consistent in the same PR.
ITEM5_UNGRADED_ROWS = {
    "input_referred_noise": "DR-003 thermal-floor compliance remains open; DR-018 documents the "
                            "sampled-minimum diagnostic and source comparison (#274)",
    "psrr": "[TBD] in spec/target-spec.md, not ratified: no bound to grade",
    "input_referred_offset": "statistical row (T1 item 6, a Monte Carlo campaign, not a corner envelope); "
                             "target proposed by DR-009, not ratified",
    "cmrr": "target proposed by DR-008, not ratified: the cmrr bench grades the proposed 50 dB floor at "
            "1 Hz and 1 kHz, and the row stays a declared gap until DR-008 is ratified",
    "area": "not a PVT-simulated row (post-layout quantity, [TBD])",
}
# Relative tolerance of the klt-card-vs-Python-column cross-check in the record.
# ngspice prints a `.meas` result to 6 significant figures and both paths consume
# those same rounded numbers; the slew cards additionally divide a difference of
# two such times (t80 - t20 is ~2e-8 s out of ~2e-7 s values), which costs about
# another decade. 1e-3 relative is therefore the print-precision floor, not a
# physics tolerance -- a real disagreement is orders of magnitude larger.
KLT_VS_PYTHON_REL_TOL = 1e-3
# The native slope_band rule and swing_row() reduce one sweep by two
# conventions (see swing_slope_band_measurements), so their edges may sit a
# sweep step or two apart. The record carries the per-corner difference in
# steps against this bound: a convention tolerance, deliberately NOT
# KLT_VS_PYTHON_REL_TOL, which is the print-precision floor of the `param=`
# cards and would call every corner a disagreement.
SWING_CONVENTION_TOL_STEPS = 2.0
# Native measurement -> the swing_row() CSV column carrying the same edge.
SWING_NATIVE_COLUMNS = {"swing_lo_v": "vout_min_v", "swing_hi_v": "vout_max_v", "swing_vpp_v": "vpp_v"}


def _report_key(process, temperature_c, vdd, *, by_supply: bool) -> tuple:
    """Key a requested or reported point, retaining None for a missing Cartesian VDD."""
    key = (norm_corner(process), norm_num(temperature_c))
    if by_supply:
        key += (None if vdd is None else norm_num(vdd),)
    return key


def supply_values(corners: list[str], mode: str = DEFAULT_SUPPLY_MODE,
                  supplies: Iterable[float] | None = None) -> list[float]:
    """Distinct supply voltages (sorted) a campaign touches."""
    if mode == "paired":
        return sorted({VDD_BY_CORNER[c] for c in corners})
    if mode == "cartesian":
        vals = sorted({norm_num(v) for v in (CARTESIAN_SUPPLIES_V if supplies is None else supplies)})
        if not vals:
            raise ValueError("cartesian supply mode needs at least one supply")
        return vals
    raise ValueError(f"unknown supply mode {mode!r} (choices: {SUPPLY_MODES})")


def supply_points(corners: list[str], temps: list[float], mode: str = DEFAULT_SUPPLY_MODE,
                  supplies: Iterable[float] | None = None) -> list[tuple[str, float, float]]:
    """Explicit expected (process, temperature_c, vdd) tuples of one analysis, in
    corner-major, temperature, then supply order."""
    out = []
    for c in corners:
        vdds = [VDD_BY_CORNER[c]] if mode == "paired" else supply_values(corners, mode, supplies)
        for t in temps:
            out.extend((c, float(t), float(v)) for v in vdds)
    if len({_report_key(*point, by_supply=True) for point in out}) != len(out):
        raise ValueError("duplicate (process, temperature, supply) tuple requested")
    return out


# --------------------------------------------------------------------------
# PDK resolution -- the MOS-corner resolution itself lives in
# sim/lib/spice_harness.py and is driven by ../gm-id-characterization's own
# pdk.json/model-files.json; only the R+C corner include files this experiment
# introduces (from its own pdk.json) are resolved here.
# --------------------------------------------------------------------------


class OpampPdk(Pdk):
    """`Pdk` plus the R+C ("typical") corner includes this experiment adds."""

    def __init__(self, pin: dict, own_pin: dict):
        super().__init__(pin)
        self.own_pin = own_pin

    def rc_includes(self) -> list[Path]:
        return [self.dir / rel for rel in self.own_pin["rc_corner"]["include_files"]]

    def validate(self, corners: Iterable[str]) -> None:
        super().validate(corners)
        for inc in self.rc_includes():
            if not inc.is_file():
                raise HarnessError(f"missing R+C corner include: {inc}")


def resolve_pdk() -> OpampPdk:
    pin = load_json(GMID_PDK_PIN_FILE)
    own_pin = load_json(OWN_PDK_FILE)
    pdk = OpampPdk(pin, own_pin)
    pdk.validate(DEFAULT_CORNERS)
    return pdk


def check_env(backend: str | None = None) -> int:
    status = report_tool_status()
    if not DESIGN_NETLIST.is_file():
        print(f"netlist : MISSING {DESIGN_NETLIST}")
        return 1
    print(f"netlist : OK   {DESIGN_NETLIST}")
    pdk_status, pdk = report_pdk(resolve_pdk, DEFAULT_CORNERS, "MOS corner")
    if pdk is not None:
        for inc in pdk.rc_includes():
            print(f"  R+C corner include: {inc}")
    # klt is required by every analysis: each runs as one `klt sim` request
    # (issue #278 removed the local ngspice executor).
    klt = klt_available()
    if klt:
        print(f"klt     : OK   {' '.join(KLT_CMD)} ({klt_version()})")
        print(f"  klt sim backend: {resolve_backend(backend)} (precedence: --backend > "
              f"nonempty KLT_SIM_BACKEND={os.environ.get('KLT_SIM_BACKEND', '<unset>')!r} > "
              f"{DEFAULT_KLT_BACKEND})")
    else:
        print("klt     : MISSING (not on PATH) -- required: every analysis runs as a `klt sim` request")
        status |= 1
    return status | pdk_status


# The ratified swing rule's unity-slope band (spec/target-spec.md Sec 2 "Output
# swing"; ../testbench/opamp_dc_swing.klt.spice.tmpl's header states the rationale).
# One owner for both consumers of the rule: swing_row()'s Python reduction and
# the native slope_band emission (swing_slope_band_measurements) -- the two can
# never drift into grading different bands.
SWING_SLOPE_MIN = 0.8
SWING_SLOPE_MAX = 1.2


def swing_row(corner: str, temp: float, vdd: float, vin: list[float], vout: list[float]) -> dict:
    """Output-swing metrics from a unity-gain-buffer DC transfer sweep -- the
    single definition of the slope-window rule, applied to the `dc_swing`
    `klt sim` waveform (issue #278 removed the local-ngspice path it once
    shared this rule with).

    Finds the largest contiguous run around mid-supply where the local slope
    d(vout)/d(vin) stays within [SWING_SLOPE_MIN, SWING_SLOPE_MAX] of unity -- see
    ../testbench/opamp_dc_swing.klt.spice.tmpl's header for the rationale."""
    n = len(vin)
    slopes = [(vout[i + 1] - vout[i]) / (vin[i + 1] - vin[i]) if vin[i + 1] != vin[i] else 0.0
              for i in range(n - 1)]
    center = min(range(n), key=lambda i: abs(vin[i] - 0.5 * vdd))
    lo = center
    while lo > 0 and SWING_SLOPE_MIN <= slopes[min(lo - 1, len(slopes) - 1)] <= SWING_SLOPE_MAX:
        lo -= 1
    hi = center
    while hi < n - 1 and SWING_SLOPE_MIN <= slopes[min(hi, len(slopes) - 1)] <= SWING_SLOPE_MAX:
        hi += 1
    vout_min, vout_max = vout[lo], vout[hi]
    return {
        "corner": corner, "temp_c": temp, "vdd_v": vdd,
        "vout_min_v": vout_min, "vout_max_v": vout_max,
        "vpp_v": vout_max - vout_min,
        "vpp_pct_of_vdd": 100.0 * (vout_max - vout_min) / vdd,
        "sweep_vout_min_v": min(vout), "sweep_vout_max_v": max(vout),
    }


# --------------------------------------------------------------------------
# klt-sim analyses: every analysis of this harness is a `klt sim` request.
#
# Each is one `klt sim` request that declares the whole corner x supply x
# temperature grid, submitted on the resolved backend (batch by default). The
# templates are circuit bodies (see ../testbench/opamp_{icmr,cmrr}.spice.tmpl
# and the .klt.spice.tmpl twins); the analysis card,
# `.lib`/`.temp`/`alter vdd` cards and the measurements live in the request.
# --------------------------------------------------------------------------

KLT_ANALYSES = ("icmr", "cmrr", "tran_step", "swing_fixcm", "tran_sr_icmr")
SKY130_LIB = "libs.tech/ngspice/sky130.lib.spice"  # sections tt/ff/ss/sf/fs

# ICMR bench constants -- fixed before any batch result existed; the README's
# "ICMR bench" section and ../testbench/opamp_icmr.spice.tmpl's header state the
# same criterion: ICMR = contiguous Vcm range around VDD/2, output held at
# mid-rail, over which the local DC CMRR 1/|d vid/d Vcm| stays >= 40 dB.
ICMR_VSTEP_V = 0.005  # swept-Vcm resolution (edges are interpolated between points)
ICMR_DV_V = 0.01  # Vcm offset between the two amplifier copies (finite-difference step)
ICMR_VSWEEP_START_V = 0.0  # NOT below ground: the fleet's ngspice-46 stalled in source stepping from -0.02 V (README)
ICMR_VSWEEP_OVERSHOOT_V = 0.02  # sweep to VDD + this, same reason on the high side
ICMR_CMRR_FLOORS_DB = {"40db": 40.0, "30db": 30.0, "50db": 50.0}  # primary first; the rest = sensitivity band
ICMR_RLOOP = "100k"  # Rin = Rf of the output-held-at-mid-rail inverting loop
ICMR_RAIL_EPS_V = 0.03  # an edge within this of 0 V / VDD is a rail edge, not an input-stage limit
# Ratified ICMR target window (spec/target-spec.md Sec 2 ICMR row; NOT edited
# or relaxed here) and the sibling-consumer sense point (Sec 5 consumers table).
TARGET_ICMR_V = (0.888, 1.024)
CONSUMER_SENSE_V = 0.73

# CMRR bench: spot frequencies at which Adm and Acm are read (.meas ... at=)
CMRR_SPOTS = (("1hz", "1"), ("10hz", "10"), ("100hz", "100"), ("1khz", "1k"),
              ("10khz", "10k"), ("100khz", "100k"), ("1mhz", "1meg"))
# The two spots DR-008's proposed band (DC - 1 kHz) is graded at; the rest are
# reported ungraded.
CMRR_GRADED_SPOTS = ("1hz", "1khz")
# DC common-mode bias points the CMRR bench is run at: mid-supply (the same
# point opamp_ac uses, so Adm is directly comparable) and the centre of the
# ratified ICMR target window (which sits above mid-rail).
CMRR_CM_POINTS = {
    "mid": ("0.5*v(vdd)", None),
    "window": (f"{0.5 * (TARGET_ICMR_V[0] + TARGET_ICMR_V[1]):g}", 0.5 * (TARGET_ICMR_V[0] + TARGET_ICMR_V[1])),
}
CROSSCHECK_TOL_GAIN_DB = 0.05  # Adm_dc vs committed ac gain_dc_db at the same point
CROSSCHECK_TOL_GBW_FRAC = 0.01  # gbw
CROSSCHECK_TOL_IQ_FRAC = 0.01  # ICMR mid-point supply current vs committed ac iq_a


def icmr_measurements(vdd: float) -> list[dict]:
    """`.meas dc` cards for one VDD group (mid-supply and the sweep's `to`/`from`
    limits are literal numbers in a .meas card, hence one request per VDD; and see
    run_klt_analyses for why each corner is its own request)."""
    mid = 0.5 * vdd
    ms = [
        {"name": "vout_mid_v", "unit": "V", "spice": f".meas dc vout_mid_v find v(out_1) at={mid:g}"},
        {"name": "vid_mid_v", "unit": "V", "spice": f".meas dc vid_mid_v find v(vid1) at={mid:g}"},
        {"name": "iq_mid_a", "unit": "A", "spice": f".meas dc iq_mid_a find i(vsense) at={mid:g}"},
        {"name": "k_mid", "spice": f".meas dc k_mid find v(k) at={mid:g}"},
    ]
    for label, db in ICMR_CMRR_FLOORS_DB.items():
        level = 10 ** (-db / 20.0)
        # The ratified ICMR row binds as the window the design commits to COVERING, so
        # the primary (40 dB) edges carry the containment bound: low edge <= 0.888 V and
        # high edge >= 1.024 V (issue #246). The 30/50 dB sensitivity band stays ungraded.
        graded = label == "40db"
        lo_extra = {"limits": {"max": TARGET_ICMR_V[0]}, "spec_row": "input_common_mode_range"} if graded else {}
        hi_extra = {"limits": {"min": TARGET_ICMR_V[1]}, "spec_row": "input_common_mode_range"} if graded else {}
        ms.append({"name": f"lo_{label}", "unit": "V",
                   "spice": f".meas dc lo_{label} when v(k)={level:g} cross=last to={mid:g}", **lo_extra})
        ms.append({"name": f"hi_{label}", "unit": "V",
                   "spice": f".meas dc hi_{label} when v(k)={level:g} cross=1 from={mid:g}", **hi_extra})
    return ms


def cmrr_measurements() -> list[dict]:
    """`.meas ac` cards of the CMRR request: Adm and Acm at every spot frequency
    and the GBW, plus -- after the component cards they read, as ngspice
    requires -- CMRR = Adm - Acm at DR-008's two graded spots as `param=` cards
    carrying the PROPOSED floor (`SPEC_CMRR_MIN_DB`) and a `spec_row` tag. Only
    those two cards are graded; the component gains and the other spots carry
    no limit (issue #361)."""
    ms = []
    for label, f in CMRR_SPOTS:
        ms.append({"name": f"adm_{label}_db", "unit": "dB", "spice": f".meas ac adm_{label}_db find vdb(out_d) at={f}"})
        ms.append({"name": f"acm_{label}_db", "unit": "dB", "spice": f".meas ac acm_{label}_db find vdb(out_c) at={f}"})
    for label in CMRR_GRADED_SPOTS:
        name = f"cmrr_{label}_db"
        ms.append({"name": name, "unit": "dB",
                   "spice": f".meas ac {name} param='adm_{label}_db-acm_{label}_db'",
                   "limits": {"min": SPEC_CMRR_MIN_DB}, "spec_row": "cmrr"})
    ms.append({"name": "gbw_hz", "unit": "Hz", "spice": ".meas ac gbw_hz when vdb(out_d)=0 cross=1"})
    return ms


# --------------------------------------------------------------------------
# The three historical analyses (issue #77): ac, tran_sr, dc_swing. Since
# issue #278 they run on the same `klt sim` path as every other analysis --
# the hand-rolled local ngspice executor was removed. The bodies are
# ../testbench/opamp_{ac,tran_sr,dc_swing}.klt.spice.tmpl.
# --------------------------------------------------------------------------

FLEET_ANALYSES = ("ac", "tran_sr", "dc_swing")
AC_ARGS = "dec 20 1 1g"  # PTS_PER_DEC=20, FSTART=1, FSTOP=1g of the ac request
AC_RFB, AC_CFB = "1e12", "1"
SR_TIMING = {"T_DELAY": "200n", "T_EDGE": "1n", "T_PW": "1u", "T_PER": "2u"}  # tran_sr request
SR_TRAN_ARGS = "2n 2.2u"  # T_STEP T_STOP of the tran_sr request
SR_FRAC_LOW, SR_FRAC_HIGH = 0.3, 0.7  # V_LOW/V_HIGH = VDD/2 -/+ 0.2*VDD
SWING_POINTS = 360  # dc_swing request: VSTEP = VDD/360
SWING_END = 1.000001  # sweep end (x VDD): a hair past 1.0 so float step accumulation keeps the k=360 point
# Solver settings written into every fleet record (DR-006: ngspice defaults,
# no reltol/abstol/vntol override anywhere; the bodies' only .option is scale).
SOLVER_SETTINGS = {"policy": "DR-006", "option_scale": "1u", "reltol": "default", "abstol": "default",
                   "vntol": "default", "overrides": "none"}


def body_template(analysis: str) -> Path:
    """Circuit-body template of a klt analysis. The bodies of ac/tran_sr/dc_swing
    are the `.klt.spice.tmpl` twins; the other analyses use their own templates."""
    analysis = "ac" if analysis == "ac_iq" else analysis
    suffix = ".klt.spice.tmpl" if analysis in FLEET_ANALYSES else ".spice.tmpl"
    return TESTBENCH_DIR / f"opamp_{analysis}{suffix}"


def ac_measurements() -> list[dict]:
    """`.meas ac` cards of the fleet AC request: the unchanged DC-servo open-loop sweep
    (gain at FSTART=1 Hz, unity-gain frequency, phase there), plus the phase margin in
    degrees as an ngspice `param=` card so the ratified gain / GBW / PM rows carry
    klt-graded `limits` and a `spec_row` tag (issue #246). The raw values and their
    definitions are unchanged -- only the grading metadata is new."""
    return [
        {"name": "gain_dc_db", "unit": "dB", "spice": ".meas ac gain_dc_db find vdb(out) at=1",
         "limits": {"min": SPEC_GAIN_MIN_DB}, "spec_row": "open_loop_dc_gain"},
        {"name": "gbw_hz", "unit": "Hz", "spice": ".meas ac gbw_hz when vdb(out)=0 cross=1",
         "limits": {"min": SPEC_GBW_MIN_HZ}, "spec_row": "gbw_cl2pf"},
        {"name": "phase_at_gbw_rad", "unit": "rad",
         "spice": ".meas ac phase_at_gbw_rad find vp(out) when vdb(out)=0 cross=1"},
        # PM = 180 deg + phase(GBW); the same arithmetic ac_row() does in Python, moved
        # into the deck so klt grades it. The ngspice `param=` form reads the results of
        # the `.meas` cards above (declared before it, as ngspice requires).
        {"name": "phase_margin_deg", "unit": "deg",
         "spice": f".meas ac phase_margin_deg param='180+phase_at_gbw_rad*{RAD_TO_DEG}'",
         "limits": {"min": SPEC_PM_MIN_DEG}, "spec_row": "phase_margin"},
    ]


def ac_iq_measurements() -> list[dict]:
    """Quiescent supply current of the AC bench at its operating point. A `.meas` has no
    `op` type, so Iq comes from a companion zero-offset `dc` request of the SAME body
    (the sweep point at Vinp = 0 is exactly the AC bias point). Pq = Iq * VDD.

    `iq_a` carries the quiescent-power row's ratified bound (SPEC_IQ_MAX_A -- see the
    ITEM5 block above for why the row is graded in its supply-independent current form);
    `pq_w` is reported ungraded so the record still carries the power figure."""
    return [
        {"name": "i_vdd_a", "unit": "A", "spice": ".meas dc i_vdd_a find i(vdd) at=0"},
        {"name": "vdd_v", "unit": "V", "spice": ".meas dc vdd_v find v(vdd) at=0"},
        {"name": "iq_a", "unit": "A", "spice": ".meas dc iq_a param='-i_vdd_a'",
         "limits": {"max": SPEC_IQ_MAX_A}, "spec_row": "quiescent_power"},
        {"name": "pq_w", "unit": "W", "spice": ".meas dc pq_w param='-i_vdd_a*vdd_v'"},
    ]


def tran_sr_measurements() -> list[dict]:
    """Crossing times of the 20 %/80 % levels (behavioural nodes l20/l80 in the body,
    which follow each corner's VDD), plus both slew rates as `param=` cards so the
    ratified slew row carries klt-graded `limits` (issue #246).

    SR = 0.6*span/(t80-t20) with span = V_HIGH - V_LOW = 0.4*VDD, so the numerator
    0.6*span = 0.24*VDD is EXACTLY v(l80) - v(l20) (the body sets l20/l80 to
    VDD*(0.3+0.4*0.2) and VDD*(0.3+0.4*0.8)). Reading the two level nodes instead of
    writing a VDD literal keeps one request valid for the whole supply axis -- a
    `param=` expression cannot reference a vector, and `limits` is one number per
    measurement across every corner of the request. tran_sr_row()'s Python arithmetic
    is unchanged and is cross-checked against these cards in the record."""
    cards = [("t20_rise", "l20", "rise"), ("t80_rise", "l80", "rise"),
             ("t80_fall", "l80", "fall"), ("t20_fall", "l20", "fall")]
    ms = [{"name": n, "unit": "s", "spice": f".meas tran {n} when v(out)=v({lvl}) {edge}=1"}
          for n, lvl, edge in cards]
    ms += [{"name": "v20_level_v", "unit": "V", "spice": ".meas tran v20_level_v find v(l20) at=0"},
           {"name": "v80_level_v", "unit": "V", "spice": ".meas tran v80_level_v find v(l80) at=0"}]
    for name, num in (("sr_rise_v_per_us", "t80_rise-t20_rise"), ("sr_fall_v_per_us", "t20_fall-t80_fall")):
        ms.append({"name": name, "unit": "V/us",
                   "spice": f".meas tran {name} param='(v80_level_v-v20_level_v)/({num})/1e6'",
                   "limits": {"min": SPEC_SR_MIN_V_PER_US}, "spec_row": "slew_rate"})
    return ms


def swing_measurements() -> list[dict]:
    """One sanity `.meas` (mid-sweep output) plus, natively, the ratified
    output-swing row (issue #358): the contiguous-run reduction rides the
    request as three `measurements[].slope_band` entries. The sweep itself is
    still the waveform artifact swing_row() reduces into the CSV, so the two
    readings of one rule are recorded side by side (swing_convention_check)."""
    return [{"name": "vout_mid_v", "unit": "V", "spice": ".meas dc vout_mid_v find v(out) at=0.5"},
            *swing_slope_band_measurements()]


def swing_slope_band_measurements() -> list[dict]:
    """Native twin of swing_row()'s rule (issue #358; klayout-tools#5518): three
    `slope_band` entries -- low end, high end, difference -- reducing the dc
    sweep to the largest contiguous run around each corner's own VDD/2 over
    which d(vout)/d(vinp) stays in [SWING_SLOPE_MIN, SWING_SLOPE_MAX], each
    tagged `spec_row: output_swing` and graded against the ratified row's own
    numbers (SPEC_SWING_*_V: window containment plus span).

    A slope_band anchor is ONE number per request, while the paired and
    cartesian supply axes span multiple VDDs (1.62/1.8/1.98 V). The dc_swing
    body exposes `Bmid inp_mid 0 V = v(inp) - 0.5*v(vdd)`, so `v(inp_mid) == 0`
    at EVERY corner's own active VDD/2 (0.81 V at 1.62 V, 0.90 V at 1.80 V,
    0.99 V at 1.98 V) with identical slope d(v(out))/d(v(inp_mid)) ==
    d(v(out))/d(v(inp)) in V/V and unchanged reported output voltages (`y =
    v(out)`). One request therefore spans the whole supply axis without ever
    pinning an off-nominal corner to TT's 0.9 V midpoint.

    The klt-side numerics still differ from swing_row()'s by construction:
    slope_band grades central-difference slopes AT sample points (edges are the
    outermost in-band points, no interpolation), swing_row() forward-difference
    slopes on the segments between points -- on record
    20261113-150556-60489db-8101bf the two agree to <= 2 sweep steps per edge
    (VDD/360 = 4.5-5.5 mV; worst vpp difference 9.98 mV, binding corner
    ss/-40C/1.62V). `slope_band` first ships in klt 0.10.0: klt 0.8.0 and 0.9.2
    refuse the request at validation, and the runner reduces the sweep where
    ngspice ran, so a submit needs that release on both sides (the pinned
    client and the fleet image)."""
    band = {"y": "v(out)", "x": "v(inp_mid)", "anchor": 0.0,
            "min_slope": SWING_SLOPE_MIN, "max_slope": SWING_SLOPE_MAX}
    return [
        {"name": "swing_lo_v", "unit": "V", "slope_band": {**band, "report": "y_lo"},
         "limits": {"max": SPEC_SWING_LOW_MAX_V}, "spec_row": "output_swing"},
        {"name": "swing_hi_v", "unit": "V", "slope_band": {**band, "report": "y_hi"},
         "limits": {"min": SPEC_SWING_HIGH_MIN_V}, "spec_row": "output_swing"},
        {"name": "swing_vpp_v", "unit": "V", "slope_band": {**band, "report": "y_span"},
         "limits": {"min": SPEC_SWING_VPP_MIN_V}, "spec_row": "output_swing"},
    ]


KLT_MAX_PARALLEL_SUBMITS = 2  # the fleet is shared and capped; do not grab 5 instances at once
CAPACITY_RETRIES = 30
CAPACITY_WAIT_S = 60
# Every spelling of a fleet-capacity refusal: the shared instance cap, klt's
# `batch_no_capacity` code and the Spot vCPU budget it reports when the budget
# wait runs out (issue #497: a saturated fleet failed 2 of 6 submits at once
# because only the first spelling was recognised as retryable).
CAPACITY_REFUSALS = ("BATCH_MAX_CONCURRENT_INSTANCES", "batch_no_capacity", "BATCH_MAX_VCPU")


def _is_capacity_refusal(exc: BaseException) -> bool:
    """True for a fleet-capacity refusal. The message keeps only the first 500
    characters of klt's stderr (spice_harness.KltSimError), so the full stderr
    is searched too when the exception carries it."""
    text = f"{exc} {getattr(exc, 'stderr', '') or ''}"
    return any(marker in text for marker in CAPACITY_REFUSALS)


@dataclass(frozen=True)
class CampaignConfig:
    """One campaign's options: built by main() from the CLI and validated before
    any work runs, then passed down explicitly (never module state, so a failed
    or non-default main() cannot leak into the next call; issue #428).

    dut_path: the DUT netlist every request includes. Defaults to the live design
        netlist (unit tests, --check-env); main() replaces it with the immutable
        per-campaign snapshot before any analysis is scheduled (issue #104).
    export_envelope_dir: absolute directory a campaign writes its `klt sim`
        response envelopes to instead of the git-ignored stage (--export-envelopes;
        None = stage). An exported envelope is committed evidence (it is what the
        block manifest cites), so it is deliberately NOT also handed to the
        artifact store: committing bytes the store already holds is what
        sim/lib/check_artifact_manifests.py refuses.
    runner_version_check: klt batch.runner_version_check, from --batch-runner-check.
    timeout_s: per-corner ngspice timeout in the klt request, from --timeout-s.
    """
    dut_path: Path = DESIGN_NETLIST
    export_envelope_dir: Path | None = None
    runner_version_check: str = "warn"
    timeout_s: int = 1200


def spec_row_grading(reports: list[tuple[str, dict]], results: dict, *,
                     supply_mode: str = DEFAULT_SUPPLY_MODE,
                     supplies: Iterable[float] | None = None) -> dict:
    """Per-spec-row rollup of what the campaign's `klt sim` envelopes graded.

    Reads the envelopes' own `measurements[]` rollup (so it reports what klt
    decided, never a re-derivation): the bound, the worst value and ITS corner,
    and -- per row -- which measurement/envelope/corner BINDS (smallest margin).
    Also cross-checks each klt `param=` card against the Python column the row
    builders computed from the same response: the two must agree, or one of them
    is wrong. Agreement is asserted RELATIVELY (KLT_VS_PYTHON_REL_TOL), because
    both paths consume the same 6-significant-figure `.meas` outputs and the
    slew cards divide a difference of two such times -- an absolute bound would
    be reporting print precision, not disagreement.

    The cross-check joins on the campaign's point identity. Paired mode (the
    default) keys (corner, temperature): each corner has one VDD, and a report
    unit may omit it. Cartesian mode keys (corner, temperature, supply) too --
    the report unit's `supply_v.vdd` against the row's `vdd_v` -- because one
    (corner, temperature) is then measured at several supplies and a
    supply-blind join grades every supply's row against whichever unit came
    last. The worst point is named with its voltage only when the supply axis
    (`supplies`, the campaign's `matrix.supplies_v`) holds more than one, so
    paired and single-supply records keep their `corner/tempC` label. Two values
    for one checked measurement at one normalized point raise rather than be
    resolved by report order (the `_corner_values` rule); a null card is no value.

    The dc-swing request's native swing is not among `checks`: it reduces the
    same sweep by another convention than swing_row()'s CSV column, so the two
    cannot agree at the print-precision floor. `swing_convention` records that
    pair per corner in sweep steps instead (swing_convention_check), and is
    absent when no response carries the native values."""
    rows: dict[str, dict] = {}
    for tag, report in reports:
        for m in report.get("measurements") or []:
            row = m.get("spec_row")
            if not row:
                continue
            e = rows.setdefault(row, {"status": "pass", "graded_measurement_points": 0, "measurements": []})
            e["measurements"].append({
                "envelope": tag, "name": m.get("name"), "unit": m.get("unit"),
                "limits": m.get("limits"), "status": m.get("status"),
                "worst_case": m.get("worst_case"),
            })
            e["graded_measurement_points"] += int(report.get("corner_count") or 0)
            if m.get("status") != "pass":
                e["status"] = "fail"
    for e in rows.values():
        binding = min(e["measurements"],
                      key=lambda m: (m["worst_case"] or {}).get("margin")
                      if (m["worst_case"] or {}).get("margin") is not None else math.inf)
        e["binding"] = {"envelope": binding["envelope"], "measurement": binding["name"],
                        "corner_id": (binding["worst_case"] or {}).get("corner_id"),
                        "value": (binding["worst_case"] or {}).get("value"),
                        "margin": (binding["worst_case"] or {}).get("margin"),
                        "unit": binding["unit"]}
    # klt `param=` card vs the row builder's Python arithmetic, same response.
    # CMRR joins on the DC common-mode bias too: one request per bias measures
    # the same (process, temperature, supply) points, so the bias (the request
    # tag's `cmrr-<cm_point>` suffix, the row's `cm_point`) is part of its key.
    checks = [("phase_margin_deg", "ac", "phase_margin_deg"), ("pq_w", "ac", "pq_w"),
              ("sr_rise_v_per_us", "tran_sr", "sr_rise_v_per_us"),
              ("sr_fall_v_per_us", "tran_sr", "sr_fall_v_per_us"),
              ("cmrr_1hz_db", "cmrr", "cmrr_1hz_db"), ("cmrr_1khz_db", "cmrr", "cmrr_1khz_db")]
    by_supply = supply_mode == "cartesian"
    name_supply = by_supply and len(supply_values([], supply_mode, supplies)) > 1
    agree: list[dict] = []
    for meas_name, analysis, col in checks:
        by_bias = analysis == "cmrr"
        by_point: dict[tuple, float] = {}
        for tag, report in reports:
            bias = tag.partition("-")[2] or tag
            for i, c in enumerate(report.get("corners") or [], 1):
                for m in c.get("measurements") or []:
                    if m.get("name") == meas_name and m.get("value") is not None:
                        try:
                            supply = c.get("supply_v")
                            pk = _report_key(c["process"], c["temperature_c"],
                                             None if supply is None else supply.get("vdd"), by_supply=by_supply)
                        except (*IDENTITY_EXC, AttributeError) as exc:
                            raise HarnessError(
                                f"klt_vs_python[{meas_name}]: malformed report unit identity: {exc}") from exc
                        if by_bias:
                            pk += (bias,)
                        if pk in by_point:
                            # Two cards for this measurement at one operating point may
                            # conflict; report order is no basis for picking one.
                            raise HarnessError(
                                f"klt_vs_python[{meas_name}]: duplicate value at normalized point {pk} ({tag} unit {i})")
                        by_point[pk] = float(m["value"])
        if not by_point:
            continue
        worst, worst_at, n = 0.0, None, 0
        for r in results.get(analysis) or []:
            try:
                rk = _report_key(r["corner"], r["temp_c"], r["vdd_v"] if by_supply else None, by_supply=by_supply)
            except IDENTITY_EXC as exc:
                raise HarnessError(f"klt_vs_python[{meas_name}]: malformed {analysis} row identity: {exc}") from exc
            if by_bias:
                rk += (r.get("cm_point"),)
            v = by_point.get(rk)
            if v is None or r.get(col) is None:
                continue
            n += 1
            ref = max(abs(v), abs(float(r[col])))
            d = abs(v - float(r[col])) / ref if ref else 0.0
            if d > worst:
                worst, worst_at = d, f"{r['corner']}/{r['temp_c']:g}C"
                if name_supply:
                    voltage = f"{rk[2]:.{NDIGITS}f}".rstrip("0").rstrip(".")
                    worst_at += f"/{voltage}V"
                if by_bias:
                    worst_at += f"/{r.get('cm_point')}"
        agree.append({"measurement": meas_name, "python_column": f"{analysis}.{col}", "points": n,
                      "max_rel_delta": worst, "at": worst_at, "rel_tol": KLT_VS_PYTHON_REL_TOL,
                      # Zero matched points proves nothing: never "agrees".
                      "agrees": n > 0 and worst <= KLT_VS_PYTHON_REL_TOL})
    swing = swing_convention_check(reports, results.get("dc_swing"), by_supply=by_supply)
    return {"rows": rows, "klt_vs_python": agree,
            "klt_vs_python_agrees": all(c["agrees"] for c in agree) if agree else None,
            "ungraded_rows": dict(ITEM5_UNGRADED_ROWS),
            "all_graded_rows_present": set(ITEM5_GRADED_ROWS).issubset(rows),
            **({"swing_convention": swing} if swing is not None else {})}


def _swing_point(entry: dict, name_supply: bool) -> str:
    label = f"{entry['corner']}/{entry['temp_c']:g}C"
    if name_supply:
        voltage = f"{entry['vdd_v']:.{NDIGITS}f}".rstrip("0").rstrip(".")
        label += f"/{voltage}V"
    return label


def swing_convention_check(reports: list[tuple[str, dict]], rows: list[dict] | None, *,
                           by_supply: bool = False) -> dict | None:
    """Native `slope_band` swing against swing_row()'s reduction, per corner.

    The runner's `swing_lo_v` / `swing_hi_v` / `swing_vpp_v` and the CSV row's
    `vout_min_v` / `vout_max_v` / `vpp_v` are two readings of one rule on one
    sweep (see swing_slope_band_measurements), so each difference is recorded
    in sweep steps (VDD / SWING_POINTS) with its corner. `agrees` holds only
    when every edge is within SWING_CONVENTION_TOL_STEPS and every span within
    twice that (a span is two edges). Returns None when no report unit carries
    the three native values, as a `.meas`-only dc-swing response does; zero
    joined points proves nothing, so `agrees` is then None, never True."""
    native: dict[tuple, dict[str, float]] = {}
    for tag, report in reports:
        for i, c in enumerate(report.get("corners") or [], 1):
            vals = {m.get("name"): m.get("value") for m in c.get("measurements") or []}
            if not all(vals.get(k) is not None for k in SWING_NATIVE_COLUMNS):
                continue
            try:
                supply = c.get("supply_v")
                pk = _report_key(c["process"], c["temperature_c"],
                                 None if supply is None else supply.get("vdd"), by_supply=by_supply)
            except (*IDENTITY_EXC, AttributeError) as exc:
                raise HarnessError(f"swing_convention[{tag} unit {i}]: malformed report unit identity: {exc}") from exc
            if pk in native:
                # Two units for one point may carry conflicting native values; report
                # order is no basis for picking one.
                raise HarnessError(f"swing_convention: duplicate native swing values at normalized point {pk} ({tag} unit {i})")
            native[pk] = {k: float(vals[k]) for k in SWING_NATIVE_COLUMNS}
    if not native:
        return None
    table = []
    for r in rows or []:
        try:
            rk = _report_key(r["corner"], r["temp_c"], r["vdd_v"] if by_supply else None, by_supply=by_supply)
        except IDENTITY_EXC as exc:
            raise HarnessError(f"swing_convention: malformed dc_swing row identity: {exc}") from exc
        got = native.get(rk)
        if got is None:
            continue
        step = float(r["vdd_v"]) / SWING_POINTS
        table.append({"corner": r["corner"], "temp_c": float(r["temp_c"]), "vdd_v": float(r["vdd_v"]),
                      **{name: round((got[name] - float(r[col])) / step, 3)
                         for name, col in SWING_NATIVE_COLUMNS.items()}})
    out = {"tolerance_steps": SWING_CONVENTION_TOL_STEPS, "points": len(table), "table": table,
           "max_edge_delta_steps": None, "at": None, "max_span_delta_steps": None, "span_at": None,
           "agrees": None}
    if table:
        worst_edge = max(table, key=lambda e: max(abs(e["swing_lo_v"]), abs(e["swing_hi_v"])))
        worst_span = max(table, key=lambda e: abs(e["swing_vpp_v"]))
        max_edge = max(abs(worst_edge["swing_lo_v"]), abs(worst_edge["swing_hi_v"]))
        max_span = abs(worst_span["swing_vpp_v"])
        at = _swing_point(worst_edge, by_supply)
        out.update(max_edge_delta_steps=max_edge, at=at,
                   max_span_delta_steps=max_span, span_at=_swing_point(worst_span, by_supply),
                   agrees=max_edge <= SWING_CONVENTION_TOL_STEPS
                   and max_span <= 2 * SWING_CONVENTION_TOL_STEPS)
    return out


def write_klt_response(log_dir: Path, tag: str, report: dict, export_dir: Path | None = None) -> str:
    """Persist one `klt sim` response envelope; return its repo-relative path.

    Default (issue #240): into the git-ignored stage, from where artifact_store
    hands it to the fleet artifact store and git keeps only the manifest.
    With `export_dir` (issue #246, --export-envelopes): into that committed
    directory instead, because the block manifest cites the envelope itself as
    item 5 evidence -- and never into both, so no committed byte is also a
    stored object (the rule sim/lib/check_artifact_manifests.py enforces)."""
    text = json.dumps(report, indent=2) + "\n"
    out_dir = export_dir
    if out_dir is None:
        (log_dir / f"klt-{tag}-response.json").write_text(text)
        return f"{STAGE_REL}/{log_dir.name}/klt-{tag}-response.json"
    record_id = log_dir.name[len(ARTIFACT_BENCH) + 1:] if log_dir.name.startswith(f"{ARTIFACT_BENCH}-") \
        else log_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record_id}-{tag}.klt.json"
    write_new(path, text)  # append-only: never overwrite committed evidence
    return path.relative_to(REPO_ROOT).as_posix()


def klt_available() -> str | None:
    return shutil.which(KLT_CMD[0])


def vdd_pairing(corners: list[str], mode: str = DEFAULT_SUPPLY_MODE,
                supplies: Iterable[float] | None = None) -> tuple[list[float], list[dict]]:
    """Supply axis + `exclude` of one request. paired: the distinct VDDs, with
    every (corner, vdd) combination that is not VDD_BY_CORNER's excluded.
    cartesian: the independent supplies, nothing excluded."""
    vdds = supply_values(corners, mode, supplies)
    if mode == "cartesian":
        return vdds, []
    exclude = [{"process": c, "supply_v": {"vdd": v}}
               for c in corners for v in vdds if v != VDD_BY_CORNER[c]]
    return vdds, exclude


def build_klt_request(analysis: str, cm_point: str | None, vdd_group: float | None, pdk: OpampPdk,
                      corners: list[str], temps: list[float], req_dir: Path, backend: str,
                      supply_mode: str = DEFAULT_SUPPLY_MODE,
                      supplies: Iterable[float] | None = None, *,
                      config: CampaignConfig = CampaignConfig(),
                      step: dict | None = None) -> tuple[Path, str]:
    """Render the circuit body + write the `klt sim` request JSON into req_dir.

    cmrr: one request for the whole grid (VDD pairing via supply axis + exclude).
    icmr: one request per corner (`.meas ... at=VDD/2` needs a literal mid-supply,
    and the 9-unit tt/sf/fs 1.8 V request stalled on the fleet; see run_klt_analyses).
    tran_sr_icmr: one single-unit request; `step` is the point's plan from
    select_icmr_step (the levels the request uses).
    """
    # klt stages a body's .include closure at submit time (sim_staging), resolving
    # a relative target against the request's directory. Copy the campaign's DUT
    # snapshot next to the body and include it by bare name, so the saved
    # request/body replay against the snapshot sitting beside them.
    req_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.dut_path, req_dir / dut_identity.SNAPSHOT_NAME)
    body_subs = {
        "OPAMP_NETLIST": dut_identity.SNAPSHOT_NAME, "VDD_NOM": vdd_group or VDD_BY_CORNER["tt"],
        "IBIAS_A": IBIAS_A, "CL_F": CL_F,
    }
    if analysis == "icmr":
        assert vdd_group is not None
        body_subs.update({"RLOOP": ICMR_RLOOP, "DV": ICMR_DV_V, "NS_MID": f"{0.5 * vdd_group:g}"})
        stop = vdd_group + ICMR_VSWEEP_OVERSHOOT_V
        analysis_card = {"kind": "dc", "args": f"Vinp {ICMR_VSWEEP_START_V:g} {stop:g} {ICMR_VSTEP_V:g}"}
        measurements = icmr_measurements(vdd_group)
        vdds, exclude = [vdd_group], []
        tag = f"icmr-{corners[0]}" if len(corners) == 1 else f"icmr-vdd{vdd_group:g}"
        if supply_mode == "cartesian":
            tag = f"icmr-{corners[0]}-{vdd_group:g}V"  # one request per (process, supply)
    elif analysis == "tran_step":
        body_subs.update({"STEP_HALF_V": f"{STEP_HALF_V:g}", "TOL_V": f"{STEP_TOL_V:g}",
                          "T_DELAY": f"{STEP_T_DELAY_S:g}", "T_EDGE": f"{STEP_T_EDGE_S:g}",
                          "T_PW": "20u", "T_PER": "40u"})
        analysis_card = {"kind": "tran", "args": f"1n {STEP_T_STOP_S:g}"}
        measurements = tran_step_measurements()
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
        tag = "tran-step"
    elif analysis in ("ac", "ac_iq"):
        body_subs.update({"RFB": AC_RFB, "CFB": AC_CFB})
        if analysis == "ac":
            analysis_card, measurements, tag = {"kind": "ac", "args": AC_ARGS}, ac_measurements(), "ac"
        else:
            analysis_card, measurements, tag = {"kind": "dc", "args": "Vinp 0 1m 1m"}, ac_iq_measurements(), "ac-iq"
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
    elif analysis == "tran_sr":
        body_subs.update(SR_TIMING)
        analysis_card = {"kind": "tran", "args": SR_TRAN_ARGS}
        measurements = tran_sr_measurements()
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
        tag = "tran-sr"
    elif analysis == "dc_swing":
        analysis_card = {"kind": "dc", "args": f"Vsw 0 {SWING_END:.8g} {1.0 / SWING_POINTS:.12g}"}
        measurements = swing_measurements()
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
        tag = "dc-swing"
    elif analysis == "tran_sr_icmr":
        assert step is not None, "tran_sr_icmr needs the point's planned step (select_icmr_step)"
        if not step["usable"]:
            raise HarnessError(f"tran_sr_icmr[{corners[0]}/{temps[0]:g}C/{vdd_group:g}V]: no useful step ({step['reason']})")
        body_subs.update({"V_LOW": f"{step['v_low_v']:.6f}", "V_HIGH": f"{step['v_high_v']:.6f}", **SR_TIMING})
        analysis_card = {"kind": "tran", "args": SR_TRAN_ARGS}
        measurements = [{"name": "vout_pre_v", "unit": "V", "spice": ".meas tran vout_pre_v find v(out) at=190n"}]
        vdds, exclude = [vdd_group], []
        tag = f"tran-sr-icmr-{corners[0]}-{temps[0]:g}C-{vdd_group:g}V"
    elif analysis == "swing_fixcm":
        body_subs.update(fixcm_body_subs())
        # same set-point grid as dc_swing's input grid: v(set) = VDD * k/360
        analysis_card = {"kind": "dc", "args": f"Vsw 0 {SWING_END:.8g} {1.0 / SWING_POINTS:.12g}"}
        measurements = swing_fixcm_measurements()
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
        tag = "swing-fixcm"
    else:
        body_subs.update({"VCM_EXPR": CMRR_CM_POINTS[cm_point][0], "RFB": "1e12", "CFB": "1"})
        analysis_card = {"kind": "ac", "args": "dec 20 1 1g"}
        measurements = cmrr_measurements()
        vdds, exclude = vdd_pairing(corners, supply_mode, supplies)
        tag = f"cmrr-{cm_point}"
    body = render(body_template(analysis), body_subs)
    body_path = req_dir / f"{tag}-body.spice"
    body_path.write_text(body)
    request = {
        "netlist": body_path.name,
        "engine": "ngspice",
        "backend": backend,
        "models": {"pdk": pdk.variant, "lib": SKY130_LIB},
        "corners": {"process": corners, "supply_v": {"vdd": vdds}, "temperature_c": temps},
        **({"exclude": exclude} if exclude else {}),
        "analysis": analysis_card,
        "measurements": measurements,
        "options": {"timeout_s": config.timeout_s, "keep_artifacts": True,
                    **({"waveforms": True} if analysis in ("dc_swing", "swing_fixcm", "tran_sr_icmr") else {})},
    }
    if backend == "batch":
        # The fleet image's klt has been both older and newer than the submitting
        # client (0.5.0 when this was written; 0.9.0 as of issue #246), so the
        # "enforce" gate refuses a skewed job (batch_runner_version_mismatch,
        # exit 87). "warn" runs it anyway and records the skew in
        # environment.remote; the requests built here use only
        # `measurements[].spice` cards (no `expr`, no `analysis_steps`) except
        # the dc_swing request's `slope_band` entries, which need klt >= 0.10.0
        # on the runner as well as the client, and the record carries
        # runner_compatibility + a same-grid cross-check against the committed
        # ac record so a silently-ignored option would show up.
        # Pin the client to the runner's version (--klt-cmd) and pass
        # --batch-runner-check enforce for a `match` campaign.
        #
        # capacity_wait_s: the fleet is vCPU-budgeted, so a burst of submits gets
        # a capacity/concurrency refusal. Waiting it out inside the submit is the
        # host-rule contract (2am#6872); CAPACITY_RETRIES below is the outer net
        # for a refusal that outlives this budget.
        request["batch"] = {"runner_version_check": config.runner_version_check,
                            "capacity_wait_s": BATCH_CAPACITY_WAIT_S}
    req_path = req_dir / f"{tag}-request.json"
    req_path.write_text(json.dumps(request, indent=2) + "\n")
    return req_path, tag


def _corner_values(report: dict, by_supply: bool = False) -> dict[tuple, dict]:
    """Report units keyed (process, temperature) -- or, with by_supply,
    (process, temperature, vdd) so independent supplies cannot overwrite each other."""
    out = {}
    for i, c in enumerate(report.get("corners", []), 1):
        try:
            supply = c.get("supply_v")
            vdd = None if supply is None else supply.get("vdd")
            key = _report_key(c["process"], c["temperature_c"], vdd, by_supply=by_supply)
        except (*IDENTITY_EXC, AttributeError) as exc:
            raise HarnessError(f"malformed klt report unit {i} identity: {exc}") from exc
        if key in out:
            # Two units normalizing to one operating point may carry conflicting
            # measurements; report order is no basis for picking one.
            raise HarnessError(f"duplicate klt report unit {i} for normalized point {key}")
        vals = {m["name"]: m["value"] for m in c.get("measurements", [])}
        out[key] = {
            "values": vals, "status": c.get("status"), "runtime_s": c.get("runtime_s"),
            "diagnostics": c.get("diagnostics", []), "vdd": vdd,
            "artifacts": c.get("artifacts") or {},
        }
    return out


def icmr_row(corner: str, temp: float, info: dict, vdd: float | None = None) -> dict:
    v = info["values"]
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    need = [f"{p}_{label}" for label in ICMR_CMRR_FLOORS_DB for p in ("lo", "hi")] + [
        "vid_mid_v", "vout_mid_v", "iq_mid_a", "k_mid"]
    missing = [k for k in need if v.get(k) is None]
    if missing:
        raise HarnessError(f"icmr[{corner}/{temp:g}C]: missing measurements {missing} ({info['status']})")
    row = {"corner": corner, "temp_c": temp, "vdd_v": vdd}
    for label in ICMR_CMRR_FLOORS_DB:
        lo, hi = v[f"lo_{label}"], v[f"hi_{label}"]
        sfx = "" if label == "40db" else f"_{label}"
        row[f"icmr_low_v{sfx}"] = round(max(lo, 0.0), 4)
        row[f"icmr_high_v{sfx}"] = round(min(hi, vdd), 4)
        row[f"icmr_width_v{sfx}"] = round(max(0.0, min(hi, vdd) - max(lo, 0.0)), 4)
        if label == "40db":
            tol = 1e-6
            low_rail, high_rail = lo <= ICMR_RAIL_EPS_V, hi >= vdd - ICMR_RAIL_EPS_V
            row["low_limiter"] = "rail_0v" if low_rail else "input_stage"
            row["high_limiter"] = "rail_vdd" if high_rail else "input_stage"
            ok = row["icmr_low_v"] <= TARGET_ICMR_V[0] + tol and row["icmr_high_v"] >= TARGET_ICMR_V[1] - tol
            row["covers_target_window"] = int(ok)
            row["covers_0v73"] = int(row["icmr_low_v"] <= CONSUMER_SENSE_V + tol
                                     and row["icmr_high_v"] >= CONSUMER_SENSE_V - tol)
    row.update({
        "vid_mid_v": v["vid_mid_v"], "cmrr_mid_db": -20.0 * math.log10(max(v["k_mid"], 1e-30)),
        "vout_mid_v": v["vout_mid_v"],
        "iq_mid_a": abs(v["iq_mid_a"]), "elapsed_s": round(info["runtime_s"] or 0.0, 2),
    })
    return row


def cmrr_row(corner: str, temp: float, info: dict, cm_point: str, vdd: float | None = None) -> dict:
    v = info["values"]
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    need = [f"{p}_{label}_db" for label, _f in CMRR_SPOTS for p in ("adm", "acm")] + ["gbw_hz"]
    missing = [k for k in need if v.get(k) is None]
    if missing:
        raise HarnessError(f"cmrr[{corner}/{temp:g}C/{cm_point}]: missing measurements {missing} ({info['status']})")
    fixed = CMRR_CM_POINTS[cm_point][1]
    row = {"corner": corner, "temp_c": temp, "vdd_v": vdd, "cm_point": cm_point,
           "vcm_v": round(0.5 * vdd if fixed is None else fixed, 4)}
    for label, _f in CMRR_SPOTS:
        row[f"adm_{label}_db"] = v[f"adm_{label}_db"]
        row[f"acm_{label}_db"] = v[f"acm_{label}_db"]
        row[f"cmrr_{label}_db"] = v[f"adm_{label}_db"] - v[f"acm_{label}_db"]
    row["gbw_hz"] = v["gbw_hz"]
    row["elapsed_s"] = round(info["runtime_s"] or 0.0, 2)
    return row


def _need(v: dict, label: str, names: Iterable[str], status) -> dict[str, float]:
    """Every named measurement as a finite float, or HarnessError -- a partial or
    missing remote output is a FAILED unit, never a passing zero."""
    missing = [k for k in names if v.get(k) is None]
    if missing:
        raise HarnessError(f"{label}: missing measurements {missing} ({status})")
    bad = [k for k in names if not math.isfinite(v[k])]
    if bad:
        raise HarnessError(f"{label}: non-finite measurements {bad} ({status})")
    return {k: float(v[k]) for k in names}


def ac_row(corner: str, temp: float, info: dict, vdd: float | None = None,
           iq_info: dict | None = None) -> dict:
    """AC row from a fleet response; same columns/definitions the local
    `run_ac` executor had before issue #278 removed it. `info` is the
    `ac` request's unit, `iq_info` the companion `ac_iq` request's unit at the same point
    (a missing companion is a failure, not a zero)."""
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    label = f"ac[{corner}/{temp:g}C]"
    m = _need(info["values"], label, ["gain_dc_db", "gbw_hz", "phase_at_gbw_rad"], info["status"])
    if iq_info is None:
        raise HarnessError(f"{label}: missing Iq companion unit (ac-iq request)")
    iq_a = -_need(iq_info["values"], f"{label} iq", ["i_vdd_a"], iq_info["status"])["i_vdd_a"]
    phase_at_gbw_deg = math.degrees(m["phase_at_gbw_rad"])
    return {
        "corner": corner, "temp_c": temp, "vdd_v": vdd, "vcm_v": 0.5 * vdd,
        "iq_a": iq_a, "pq_w": iq_a * vdd,
        "gain_dc_db": m["gain_dc_db"], "gbw_hz": m["gbw_hz"],
        "phase_at_gbw_deg": phase_at_gbw_deg, "phase_margin_deg": 180.0 + phase_at_gbw_deg,
        "elapsed_s": round((info["runtime_s"] or 0.0) + (iq_info["runtime_s"] or 0.0), 2),
    }


def tran_sr_row(corner: str, temp: float, info: dict, vdd: float | None = None) -> dict:
    """Slew row from a fleet response; same columns/definitions the local
    `run_tran_sr` executor had before issue #278 removed it
    (SR = 0.6 * span / 20-80 % transit time)."""
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    label = f"tran_sr[{corner}/{temp:g}C]"
    m = _need(info["values"], label, ["t20_rise", "t80_rise", "t80_fall", "t20_fall"], info["status"])
    t_rise, t_fall = m["t80_rise"] - m["t20_rise"], m["t20_fall"] - m["t80_fall"]
    if t_rise <= 0 or t_fall <= 0:
        raise HarnessError(f"{label}: inconsistent crossings (rise {t_rise:g}s, fall {t_fall:g}s)")
    v_lo, v_hi = SR_FRAC_LOW * vdd, SR_FRAC_HIGH * vdd
    span = v_hi - v_lo
    return {
        "corner": corner, "temp_c": temp, "vdd_v": vdd, "v_low_v": v_lo, "v_high_v": v_hi,
        "sr_rise_v_per_us": 0.6 * span / t_rise / 1e6, "sr_fall_v_per_us": 0.6 * span / t_fall / 1e6,
        "elapsed_s": round(info["runtime_s"] or 0.0, 2),
    }


def dc_swing_row(corner: str, temp: float, info: dict, vdd: float | None = None) -> dict:
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    label = f"dc_swing[{corner}/{temp:g}C]"
    wave = load_wave(info, label, ("v(inp)", "v(out)"))
    vin, vout = wave["v(inp)"], wave["v(out)"]
    if abs(max(vin) - vdd) > 1e-3 * vdd:  # the sweep must really cover 0..VDD of this corner
        raise HarnessError(f"{label}: sweep ends at {max(vin):g} V, expected {vdd:g} V")
    row = swing_row(corner, temp, vdd, vin, vout)
    row["elapsed_s"] = round(info["runtime_s"] or 0.0, 2)
    return row


def klt_fieldnames_cmrr() -> list[str]:
    cols = ["corner", "temp_c", "vdd_v", "cm_point", "vcm_v"]
    for label, _f in CMRR_SPOTS:
        cols += [f"adm_{label}_db", f"acm_{label}_db", f"cmrr_{label}_db"]
    return cols + ["gbw_hz", "elapsed_s"]


REPO_REL_RECORDS = "sim/opamp-characterization/records"


def _num(v) -> float | None:
    return None if v in (None, "") else float(v)


def _ref_key(r: dict) -> tuple:
    """Join key of an AC reference point: process, temperature, supply.

    sim/lib/point_identity.py owns the normalisation; the supply stays None for
    legacy AC rows that pre-date per-corner supplies (it joins the key only when
    the row carries one)."""
    v = r.get("vdd_v")
    return (norm_corner(r["corner"]), norm_num(r["temp_c"]), None if v in (None, "") else norm_num(v))


def _unavailable_reference(reasons: list[str], skipped: list[dict] | None = None) -> dict:
    return {"available": False, "rows": [], "csv": None, "identity": None,
            "unavailable_reasons": reasons, "skipped_candidates": skipped or []}


def current_campaign_reference(ac_rows: list[dict], dut_meta: dict, record_id: str) -> dict:
    """This campaign's own AC rows: same DUT snapshot by construction (#104)."""
    return {"available": True, "rows": ac_rows, "csv": None,
            "identity": {"source": "current_campaign", "record_id": record_id,
                         "dut_sha256": dut_meta["sha256"],
                         "reference": "this record's ac analysis"},
            "unavailable_reasons": [], "skipped_candidates": []}


def select_ac_reference(before_id: str, dut_sha256: str, repo_root: Path | None = None,
                        records_dir: Path | None = None) -> dict:
    """Newest earlier committed AC record whose DUT identity is *verified* and
    equal to ``dut_sha256``. Filename order only ranks the candidates; it never
    qualifies one. Legacy records (no ``dut`` block), corrupt/missing snapshots
    and different-DUT records are skipped with a recorded reason; if none
    qualifies the reference is explicitly unavailable (never guessed)."""
    repo_root = REPO_ROOT if repo_root is None else repo_root
    rdir = RECORDS_DIR if records_dir is None else records_dir
    cands = sorted((p for p in rdir.glob("*-ac.csv") if p.name.split("-ac.csv")[0] < before_id), reverse=True)
    skipped: list[dict] = []
    for csv_path in cands:
        rid = csv_path.name.split("-ac.csv")[0]
        try:
            rec = json.loads((rdir / f"{rid}.json").read_text())
            if not isinstance(rec, dict):
                raise ValueError("not an object")
        except (OSError, ValueError):
            skipped.append({"csv": csv_path.name, "reason": "record JSON missing or unreadable; DUT identity unverifiable"})
            continue
        state, problems = dut_identity.verify_record_dut(rec, repo_root)
        if state == dut_identity.UNVERIFIED:
            skipped.append({"csv": csv_path.name, "reason": "legacy record without dut identity (unverified)"})
            continue
        if problems:
            skipped.append({"csv": csv_path.name, "reason": "DUT identity failed verification: " + "; ".join(problems)})
            continue
        sha = rec["dut"]["sha256"]
        if sha != dut_sha256:
            skipped.append({"csv": csv_path.name, "reason": f"different DUT ({sha} != {dut_sha256})"})
            continue
        return {"available": True, "rows": list(csv.DictReader(csv_path.open())),
                "csv": csv_path.name,
                "identity": {"source": "historical", "record_id": rid, "dut_sha256": sha,
                             "reference": f"{REPO_REL_RECORDS}/{csv_path.name}"},
                "unavailable_reasons": [], "skipped_candidates": skipped}
    reason = (f"no earlier AC record with verified DUT identity {dut_sha256}"
              if cands else "no earlier AC record exists")
    return _unavailable_reference([reason], skipped)


def choose_ac_reference(record_id: str, dut_meta: dict, current_ac_rows: list[dict] | None,
                        repo_root: Path | None = None, records_dir: Path | None = None) -> dict:
    """Same-campaign AC first, then a verified-identical historical record."""
    if current_ac_rows:
        return current_campaign_reference(current_ac_rows, dut_meta, record_id)
    return select_ac_reference(record_id, dut_meta["sha256"], repo_root, records_dir)


def index_reference(rows: list[dict]) -> tuple[dict[tuple, dict], set[tuple]]:
    """Reference rows by (process, temperature, supply); keys seen more than
    once are returned as duplicates and never silently resolved."""
    idx: dict[tuple, dict] = {}
    dups: set[tuple] = set()
    for r in rows:
        k = _ref_key(r)
        if k in idx:
            dups.add(k)
        idx[k] = r
    return idx, dups


def _match_ref(r: dict, idx: dict, dups: set, vcm: float | None, label: str) -> tuple[dict | None, str | None]:
    """(reference row, None) or (None, diagnostic) for a measured point."""
    k = _ref_key(r)
    name = f"{label} {k[0]}/{k[1]:g}C/" + ("?" if k[2] is None else f"{k[2]:g}V")
    if k in dups:
        return None, f"{name}: duplicate reference points"
    a = idx.get(k)
    if a is None:
        return None, f"{name}: no reference point"
    a_vcm = a.get("vcm_v")
    if vcm is not None and a_vcm not in (None, "") and abs(float(a_vcm) - vcm) > 1e-3:
        return None, f"{name}: common-mode mismatch (measured {vcm:g} V, reference {float(a_vcm):g} V)"
    return a, None


def crosscheck(reference: dict, cmrr_mid_rows: list[dict], icmr_rows: list[dict]) -> dict:
    """Sanity check against an open-loop AC reference (see select_ac_reference)
    at matching (process, temperature, supply, mid common-mode) points.

    Adm_dc (new CMRR deck instance D) vs gain_dc_db, GBW vs gbw_hz, and the ICMR
    mid-point supply current vs iq_a. Not a substitute for the CMRR/ICMR
    figures themselves -- it shows the new decks reproduce the established AC
    bench's operating point and gain before their numbers are trusted.

    Unmatched points are counted and diagnosed, never counted as agreement;
    ``ok`` is None (not False, not True) when nothing could be compared, and
    ``all_points_matched`` says whether coverage was complete.
    """
    base = {"reference_identity": reference.get("identity"),
            "reference_available": bool(reference.get("available")),
            "tolerance_gain_db": CROSSCHECK_TOL_GAIN_DB, "tolerance_gbw_frac": CROSSCHECK_TOL_GBW_FRAC,
            "tolerance_iq_frac": CROSSCHECK_TOL_IQ_FRAC}
    if reference.get("identity") and reference["identity"].get("reference"):
        base["reference_csv"] = reference["identity"]["reference"]
    if not reference.get("available"):
        return {**base, "unavailable_reasons": list(reference.get("unavailable_reasons") or ["no reference"]),
                "skipped_candidates": reference.get("skipped_candidates", []),
                "cmrr_points_compared": 0, "cmrr_points_unmatched": len(cmrr_mid_rows),
                "icmr_points_compared": 0, "icmr_points_unmatched": len(icmr_rows),
                "diagnostics": [], "all_points_matched": False, "ok": None}
    idx, dups = index_reference(reference["rows"])
    diags: list[str] = []
    d_gain, d_gbw, d_iq, n, n_iq = 0.0, 0.0, 0.0, 0, 0
    for r in cmrr_mid_rows:
        a, why = _match_ref(r, idx, dups, _num(r.get("vcm_v")), "cmrr")
        if a is None:
            diags.append(why)
            continue
        n += 1
        d_gain = max(d_gain, abs(r["adm_1hz_db"] - float(a["gain_dc_db"])))
        d_gbw = max(d_gbw, abs(r["gbw_hz"] / float(a["gbw_hz"]) - 1.0))
    for r in icmr_rows:
        vcm = None if r.get("vdd_v") in (None, "") else 0.5 * float(r["vdd_v"])
        a, why = _match_ref(r, idx, dups, vcm, "icmr")
        if a is None:
            diags.append(why)
            continue
        n_iq += 1
        d_iq = max(d_iq, abs(r["iq_mid_a"] / float(a["iq_a"]) - 1.0))
    un_c, un_i = len(cmrr_mid_rows) - n, len(icmr_rows) - n_iq
    out = {
        **base, "cmrr_points_compared": n, "cmrr_points_unmatched": un_c,
        "max_abs_adm_dc_minus_gain_dc_db": round(d_gain, 4), "max_rel_gbw_error": round(d_gbw, 5),
        "icmr_points_compared": n_iq, "icmr_points_unmatched": un_i, "max_rel_iq_error": round(d_iq, 5),
        "diagnostics": diags, "all_points_matched": not (un_c or un_i),
    }
    if not (n or n_iq):
        out["unavailable_reasons"] = ["reference has no matching points"]
        out["ok"] = None
    else:
        out["ok"] = bool(n and d_gain <= CROSSCHECK_TOL_GAIN_DB and d_gbw <= CROSSCHECK_TOL_GBW_FRAC
                         and (not n_iq or d_iq <= CROSSCHECK_TOL_IQ_FRAC))
    return out


# --------------------------------------------------------------------------
# tran_step (issue #86): closed-loop small-step overshoot / 1% settling bench,
# an independent time-domain cross-check of the AC bench's phase margin. A klt
# analysis like icmr/cmrr (one request for the whole grid, batch fleet).
#
# The bench's constants, `.meas` cards and reduction -- `step_metrics`,
# `analyze_waveform`, `pm_to_overshoot_pct`, `pm_overshoot_summary`, the row
# fold `tran_step_row` and the `STEP_*` values the request renders -- live in
# _pvt_tran_step.py and are re-exported at the top of this file. What stays
# here is its one runner-side join: the table that sets each step row against
# the AC phase margin of the same (process, temperature, supply) reference
# point, keyed by this file's `_ref_key`.
# --------------------------------------------------------------------------


def pm_overshoot_table(ac_rows: list[dict], step_rows: list[dict], tol_pp: float = STEP_PM_TOL_PP) -> list[dict]:
    """AC phase margin vs measured step overshoot, one row per step point (the
    diagnostic's table: _pvt_tran_step.pm_overshoot_table; report only, nothing
    here edits or gates a spec target). The AC-reference join key is the
    runner's `_ref_key`, so step rows join the same normalised (process,
    temperature, optional supply) identity as `index_reference` and
    `crosscheck`."""
    return _pm_overshoot_table(ac_rows, step_rows, tol_pp, ref_key=_ref_key)


# --------------------------------------------------------------------------
# swing_fixcm (issue #181): fixed-input-common-mode output-swing diagnostic.
# Opt-in klt analysis (like icmr/cmrr/tran_step). The body
# ../testbench/opamp_swing_fixcm.spice.tmpl holds the input common mode at
# FIXCM_VCM_FRAC*VDD and servos the output across 0..VDD; the sweep comes back
# as the klt waveform artifact and `fixcm_extract` applies the rules. It
# answers one question the unity-buffer dc_swing bench cannot: is that
# bench's edge set by the output stage, or by the input common mode moving
# with the output? `swing_fixcm_comparison` puts the two (and icmr) side by
# side. dc_swing itself, its rule and its CSV are unchanged.
#
# The rules -- the `FIXCM_*` constants, `fixcm_extract`, the headroom-proxy and
# attribution helpers, `fixcm_body_subs`, `swing_fixcm_comparison` -- live in
# _pvt_swing_fixcm.py and are re-exported at the top of this file. What stays
# here reads waveform artifacts or records this runner's own bench values: the
# waveform loader (shared by dc_swing, swing_fixcm and tran_sr_icmr, so ONE live
# SWING_POINTS governs both the requested sweep and the loader's minimum point
# count), the two row folds below, and the settings record.
# --------------------------------------------------------------------------


def load_wave(info: dict, label: str, required: Iterable[str], optional: Iterable[str] = ()) -> dict[str, list[float]]:
    """Named columns of a unit's waveform artifact. A missing artifact, a missing
    required column, a non-finite value or a short sweep raises HarnessError;
    an absent optional column is simply left out."""
    wf = (info.get("artifacts") or {}).get("waveform")
    if not wf or not Path(wf).is_file():
        raise HarnessError(f"{label}: missing waveform artifact ({wf!r})")
    try:
        doc = json.loads(Path(wf).read_text())
        names = [str(v["name"]).lower() for v in doc["variables"]]
        points = doc["points"]
        out = {}
        for k in (*required, *optional):
            if k not in names:
                if k in required:
                    raise HarnessError(f"{label}: waveform lacks {k}")
                continue
            i = names.index(k)
            out[k] = [float(pt[i]) for pt in points]
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HarnessError(f"{label}: unreadable waveform artifact {wf}: {exc}") from exc
    n = len(points)
    if n < SWING_POINTS // 2:
        raise HarnessError(f"{label}: incomplete sweep ({n} of ~{SWING_POINTS + 1} points)")
    bad = [k for k, col in out.items() if not all(math.isfinite(x) for x in col)]
    if bad:
        raise HarnessError(f"{label}: non-finite waveform values in {bad}")
    return out


def fixcm_settings() -> dict:
    """Every constant the fixed-CM diagnostic's result depends on (recorded):
    the diagnostic's own (_pvt_swing_fixcm) plus this runner's live sweep grid,
    load and solver values."""
    return _fixcm_settings(swing_points=SWING_POINTS, swing_end=SWING_END, cl_f=CL_F,
                           solver_settings=SOLVER_SETTINGS)


def swing_fixcm_row(corner: str, temp: float, info: dict, vdd: float | None = None) -> dict:
    vdd = VDD_BY_CORNER[corner] if vdd is None else float(vdd)
    label = f"swing_fixcm[{corner}/{temp:g}C]"
    wave = load_wave(info, label, FIXCM_REQUIRED, FIXCM_PROXY_NODES)
    row = {"corner": corner, "temp_c": temp, "vdd_v": vdd}
    row.update(fixcm_extract(vdd, wave, label))
    row["elapsed_s"] = round(info.get("runtime_s") or 0.0, 2)
    return row


# Unity-buffer (dc_swing) headroom proxies at that bench's own edges, read from
# the same waveform artifact the unchanged swing_row() rule ran on. Collected by
# run_klt_analyses for same-campaign dc_swing units (its `buffer_headroom`
# return value, keyed by point_key); feeds the comparison only
# (the dc_swing CSV is unchanged).


def buffer_edge_headroom(info: dict, row: dict, label: str = "dc_swing") -> dict:
    """Input-stage headroom proxies of the unity-buffer sweep at its reported
    edges (the sample whose v(out) equals the row's vout_min_v / vout_max_v,
    nearest mid-supply). Values are None when a node is absent."""
    wave = load_wave(info, label, ("v(inp)", "v(out)"), FIXCM_PROXY_NODES)
    vout, vdd = wave["v(out)"], float(row["vdd_v"])
    cols = fixcm_proxy_columns(vdd, wave)
    center = min(range(len(vout)), key=lambda i: abs(wave["v(inp)"][i] - 0.5 * vdd))
    out = {}
    for where, val in (("low", float(row["vout_min_v"])), ("high", float(row["vout_max_v"])), ("mid", None)):
        i = center if val is None else min(range(len(vout)), key=lambda k: (abs(vout[k] - val), abs(k - center)))
        out[where] = {"vout_v": vout[i], "vcm_v": wave["v(inp)"][i]}
        for name, col in cols.items():
            out[where][f"{name}_{'a' if name == 'iq' else 'v'}"] = None if col is None else col[i]
    return out


# --------------------------------------------------------------------------
# ICMR-aware unity-buffer slew diagnostic (issue #185). Opt-in klt analysis
# `tran_sr_icmr`; the standard `tran_sr` stimulus, definition and CSV are
# unchanged. It needs the SAME campaign's `icmr` rows (same DUT snapshot, same
# supply points): per point it steps the buffer between two levels chosen inside
# that point's measured ICMR window (`select_icmr_step`) and applies explicit
# validity rules (`icmr_sr_extract`) so a missing crossing, an unsettled
# response or a linear (non-slewing) step can never become a slew claim.
# README "ICMR-aware slew diagnostic" documents the rules.
#
# The rules -- the `ICMR_SR_*` constants, `select_icmr_step`, `icmr_sr_edge`,
# `icmr_sr_extract` and the row/verdict/summary helpers -- live in
# _pvt_tran_sr_icmr.py and are re-exported at the top of this file. What stays
# here is the runner side: the wrappers that hand the sibling this runner's
# standard `tran_sr` stimulus fractions and solver settings, the row fold that
# loads the waveform, the ICMR-coverage check, and the submission
# (`run_tran_sr_icmr`, alongside every other `klt sim` submit).
# --------------------------------------------------------------------------


def select_icmr_step(vdd: float, icmr_low: float, icmr_high: float, guard: float = ICMR_SR_GUARD_V,
                     min_span: float = ICMR_SR_MIN_SPAN_V) -> dict:
    """Step levels inside one point's measured ICMR window: the standard stimulus
    (this runner's SR_FRAC_LOW..SR_FRAC_HIGH x VDD) intersected with
    [icmr_low + guard, icmr_high - guard] (the diagnostic's rule:
    _pvt_tran_sr_icmr.select_icmr_step)."""
    return _select_icmr_step(vdd, icmr_low, icmr_high, guard, min_span,
                             std_fracs=(SR_FRAC_LOW, SR_FRAC_HIGH))


def plan_icmr_steps(icmr_rows: list[dict]) -> dict[tuple, dict]:
    """Index steps by point identity and retain the campaign temperature for simulation."""
    return _plan_icmr_steps(icmr_rows, std_fracs=(SR_FRAC_LOW, SR_FRAC_HIGH))


def tran_sr_icmr_settings() -> dict:
    """The diagnostic's recorded settings, with this runner's live solver settings."""
    return _tran_sr_icmr_settings(solver_settings=SOLVER_SETTINGS)


def tran_sr_icmr_row(corner: str, temp: float, info: dict, vdd: float, step: dict,
                     std_rise: float | None = None, std_fall: float | None = None) -> dict:
    """Row from a fleet unit; `step` is the plan the request used (its levels)."""
    label = f"tran_sr_icmr[{corner}/{temp:g}C/{vdd:g}V]"
    wave = load_wave(info, label, ICMR_SR_REQUIRED, ICMR_SR_PROXY_NODES)
    row = {"corner": corner, "temp_c": temp, "vdd_v": vdd}
    row.update(icmr_sr_extract(vdd, step, wave, std_fall, std_rise))
    row["elapsed_s"] = round(info.get("runtime_s") or 0.0, 2)
    return row


def _icmr_rows_for_slew(rows, expected, errors):
    """Check ICMR coverage and pass rows with usable identities to the step planner."""
    present = set()
    valid = []
    for i, row in enumerate(rows, 1):
        try:
            key = point_key(row)
        except IDENTITY_EXC as exc:
            errors.append(f"tran_sr_icmr: malformed icmr row {i}: {exc}")
            continue
        present.add(key)
        valid.append(dict(row, corner=key[0]))
    missing = [f"{c}/{t:g}C/{v:g}V" for c, t, v in expected
               if _report_key(c, t, v, by_supply=True) not in present]
    if missing:
        errors.append(f"tran_sr_icmr: no icmr row (failed or absent) for {', '.join(missing)} -- skipped")
    return valid


# A failed `klt sim` whose job never ran because the fleet refused it capacity:
# the shared vCPU budget (BATCH_MAX_VCPU), the concurrency cap
# (BATCH_MAX_CONCURRENT_INSTANCES) or klt's own `batch_no_capacity` code for
# either. All three are retried; any other failure is reported at once.
CAPACITY_REFUSAL_MARKERS = ("BATCH_MAX_CONCURRENT_INSTANCES", "BATCH_MAX_VCPU", "batch_no_capacity")


def is_capacity_refusal(exc: HarnessError) -> bool:
    """Whether a failed submit was refused for fleet capacity. Read from the
    whole saved stderr of a KltSimError, not only its message: the message
    carries a 500-character excerpt, and klt's `code` follows the provision
    script's long explanation of the refusal."""
    text = f"{exc} {getattr(exc, 'stderr', '') or ''}"
    return any(marker in text for marker in CAPACITY_REFUSAL_MARKERS)


# The fleet script's own diagnostic for the worker-host credential blip it
# already retries its READS on (2am#9953): every `aws` process resolves the
# profile's instance-metadata credential chain anew, and now and then finds
# none before any API call is made. A submit that died of it before the fleet
# launched the job spent nothing, so it is resubmitted. klt writes
# `batch-receipt.json` into the submit's directory once a launch is accepted;
# a failure with a receipt present is never retried, because resubmitting
# would launch the same job twice.
CREDENTIAL_BLIP_MARKER = "No credentials found in credential_source"


def is_prelaunch_credential_blip(exc: HarnessError, outdir: Path) -> bool:
    """Whether a failed submit was the credential blip and launched nothing."""
    text = f"{exc} {getattr(exc, 'stderr', '') or ''}"
    return CREDENTIAL_BLIP_MARKER in text and not any(outdir.glob("batch-receipt*.json"))


def _timed_klt_submit(req_path: Path, tag: str, log_dir: Path,
                      backend: str) -> tuple[dict | None, float, HarnessError | None]:
    """One `klt sim` submit, timed, with the fleet retry -- shared by
    run_klt_analyses and run_tran_sr_icmr. Two failures are retried after a
    wait (still the fleet, never a local fallback): a submit refused for
    capacity (is_capacity_refusal -- the fleet is shared and capped by its vCPU
    budget and its instance concurrency), and a submit the worker's credential
    blip killed before anything launched (is_prelaunch_credential_blip). Any
    other failure is reported at once. Every wait is announced on stderr --
    tag, cause, retry count, wait duration -- so a delayed request is
    diagnosable from stderr alone.
    Returns (report, wall_seconds, exc); exc is None exactly when the fleet
    accepted the request."""
    print(f"klt sim {tag} ({backend}) ...", file=sys.stderr)
    outdir = log_dir / f"klt-{tag}"
    t0 = time.monotonic()
    exc = None
    for attempt in range(CAPACITY_RETRIES + 1):
        try:
            return run_klt_sim(req_path, outdir, backend), time.monotonic() - t0, None
        except HarnessError as e:
            exc = e
            cause = ("fleet at capacity" if is_capacity_refusal(e)
                     else "credential blip before launch" if is_prelaunch_credential_blip(e, outdir)
                     else None)
            if cause is None or attempt == CAPACITY_RETRIES:
                break
            print(f"klt sim {tag}: {cause}, retry {attempt + 1}/{CAPACITY_RETRIES} in {CAPACITY_WAIT_S}s",
                  file=sys.stderr)
            time.sleep(CAPACITY_WAIT_S)
    return None, time.monotonic() - t0, exc


def _record_klt_job(log_dir: Path, tag: str, report: dict, wall: float, backend: str, snapshot_run_dir: Path,
                    req_path: Path, klt_jobs: list[dict], *, config: CampaignConfig) -> dict:
    """Persist one accepted `klt sim` response envelope and append its job entry
    to `klt_jobs`; returns the response's environment block for the caller's
    provenance check. The one writer shared by run_klt_analyses and
    run_tran_sr_icmr (issue #530): both passes of a campaign record the same
    nine fields against the same response path. The entry precedes the caller's
    grading, so a response it then rejects keeps its envelope and its entry."""
    response_rel = write_klt_response(log_dir, tag, report, config.export_envelope_dir)
    env = report.get("environment", {})
    klt_jobs.append({
        "tag": tag, "backend": backend, "status": report.get("status"),
        "corner_count": report.get("corner_count"), "wall_s": round(wall, 1), "remote": env.get("remote"),
        "diagnostic_counts": report.get("diagnostic_counts"),
        "request": f"sim/opamp-characterization/netlist-snapshots/{snapshot_run_dir.name}/{req_path.name}",
        "response": response_rel,
    })
    return env


def run_tran_sr_icmr(pdk, corners, backend, req_dir, log_dir, snapshot_run_dir, results, errors, klt_jobs,
                     klt_reports, supply_mode, supplies, icmr_rows, std_rows,
                     config: CampaignConfig = CampaignConfig()) -> None:
    """Second phase (needs the campaign's icmr rows): one single-unit `klt sim`
    request per usable point; unusable points become explicit no_useful_step
    rows. Batch failures are reported, never retried locally."""
    steps = plan_icmr_steps(icmr_rows)
    std = {point_key(r): r for r in std_rows or []}
    out = results["tran_sr_icmr"]
    todo = []
    for key, step in steps.items():
        corner, _, vdd = key
        temp = step["temp_c"]
        s = std.get(key)
        sr, sf = (None, None) if s is None else (float(s["sr_rise_v_per_us"]), float(s["sr_fall_v_per_us"]))
        if step["usable"]:
            todo.append((corner, temp, vdd, step, sr, sf))
        else:
            out.append({"corner": corner, "temp_c": temp, "vdd_v": vdd,
                        **icmr_sr_unusable_row(step, sr, sf), "elapsed_s": 0.0})
    def submit(item):
        corner, temp, vdd, step = item[:4]
        req_path, tag = build_klt_request("tran_sr_icmr", None, vdd, pdk, [corner], [temp], req_dir, backend,
                                          supply_mode, supplies, config=config, step=step)
        shutil.copy(req_path, snapshot_run_dir / req_path.name)
        shutil.copy(req_path.with_name(f"{tag}-body.spice"), snapshot_run_dir / f"{tag}-body.spice")
        report, wall, exc = _timed_klt_submit(req_path, tag, log_dir, backend)
        return tag, req_path, report, wall, exc

    with ThreadPoolExecutor(max_workers=max(1, min(len(todo), KLT_MAX_PARALLEL_SUBMITS))) as pool:
        outcomes = list(pool.map(submit, todo))
    for (corner, temp, vdd, step, sr, sf), (tag, req_path, report, wall, exc) in zip(todo, outcomes):
        label = f"{tag}"
        if exc is not None:
            errors.append(f"{label}: {exc}")
            print(f"{label}: FAIL {exc}", file=sys.stderr)
            continue
        env = _record_klt_job(log_dir, tag, report, wall, backend, snapshot_run_dir, req_path, klt_jobs,
                              config=config)
        if "error" in report:
            errors.append(f"{label}: klt error: {report['error'].get('message')}")
            continue
        if backend == "batch" and not env.get("remote"):
            errors.append(f"{label}: batch response carries no environment.remote provenance -- refusing")
            continue
        try:
            by_point = _corner_values(report, by_supply=True)
            klt_reports.append((tag, report))
            info = by_point.get(_report_key(corner, temp, vdd, by_supply=True))
            if info is None:
                raise HarnessError("not in the klt response")
            bad = [d for d in info["diagnostics"] if d.get("severity") == "error"]
            if bad:
                raise HarnessError("; ".join(f"{d.get('code')}: {d.get('message')}"[:160] for d in bad[:2]))
            if info.get("status") not in ("pass", "fail"):
                raise HarnessError(f"unit status {info.get('status')!r} (timeout / error / incomplete)")
            out.append(tran_sr_icmr_row(corner, temp, info, vdd, step, sr, sf))
        except HarnessError as exc:
            errors.append(f"{label}: {exc}")
            print(f"{label:<28} FAIL {exc}", file=sys.stderr)
    order = {c: i for i, c in enumerate(corners)}
    out.sort(key=lambda r: (order[r["corner"]], r["temp_c"], r["vdd_v"]))


FIELDNAMES = {
    "ac": ["corner", "temp_c", "vdd_v", "vcm_v", "iq_a", "pq_w", "gain_dc_db",
           "gbw_hz", "phase_at_gbw_deg", "phase_margin_deg", "elapsed_s"],
    "tran_sr": ["corner", "temp_c", "vdd_v", "v_low_v", "v_high_v",
                "sr_rise_v_per_us", "sr_fall_v_per_us", "elapsed_s"],
    "dc_swing": ["corner", "temp_c", "vdd_v", "vout_min_v", "vout_max_v", "vpp_v",
                 "vpp_pct_of_vdd", "sweep_vout_min_v", "sweep_vout_max_v", "elapsed_s"],
    "icmr": ["corner", "temp_c", "vdd_v", "icmr_low_v", "icmr_high_v", "icmr_width_v",
             "low_limiter", "high_limiter", "covers_target_window", "covers_0v73",
             "icmr_low_v_30db", "icmr_high_v_30db", "icmr_width_v_30db",
             "icmr_low_v_50db", "icmr_high_v_50db", "icmr_width_v_50db",
             "vid_mid_v", "cmrr_mid_db", "vout_mid_v", "iq_mid_a", "elapsed_s"],
    "cmrr": klt_fieldnames_cmrr(),
    "tran_step": ["corner", "temp_c", "vdd_v", "step_v", "overshoot_pct", "settle_1pct_ns", "v_ofs_uv", "elapsed_s"],
    "tran_sr_icmr": ["corner", "temp_c", "vdd_v", "icmr_low_v", "icmr_high_v", "guard_v", "std_low_v", "std_high_v",
                     "std_below_icmr_v", "std_above_icmr_v", "step_low_v", "step_high_v", "step_usable",
                     "same_as_standard", "std_sr_rise_v_per_us", "std_sr_fall_v_per_us"]
                    + [f"{d}_{c}" for d in ("rise", "fall") for c in (
                        "class", "reason", "sr_avg_v_per_us", "sr_peak_v_per_us", "sr_claim_v_per_us",
                        "plateau_frac", "t2080_ns", "v_start_v", "v_end_v", "i_load_peak_ua",
                        "i_supply_excess_peak_ua", "i_supply_excess_pre_ua", "tail_min_v", "pair_vds_min_v",
                        "m3_vsg_peak_v", "input_headroom_loss")]
                    + ["fall_sr_ratio_to_std", "verdict", "elapsed_s"],
    "swing_fixcm": (["corner", "temp_c", "vdd_v", "vcm_v", "out_low_v", "out_high_v", "out_width_v",
                     "low_stop", "high_stop"]
                    + [f"out_{c}_v_{f}" for f in FIXCM_GAIN_FLOORS_DB if f != FIXCM_PRIMARY
                       for c in ("low", "high", "width")]
                    + ["gain_mid_db", "vid_mid_v", "vid_low_v", "vid_high_v"]
                    + [f"{p}_{w}_{'a' if p == 'iq' else 'v'}" for p in ("m6_vsg", "m2_vds", "tail", "m3_vsg", "iq")
                       for w in ("mid", "low", "high")]
                    + ["n_points", "n_invalid_points", "elapsed_s"]),
}


def run_klt_analyses(klt_analyses, pdk, corners, temps, backend, req_dir, log_dir, snapshot_run_dir,
                     results, errors, klt_jobs, klt_reports, supply_mode: str = DEFAULT_SUPPLY_MODE,
                     supplies: Iterable[float] | None = None,
                     config: CampaignConfig = CampaignConfig()) -> dict[tuple, dict]:
    """Submit one `klt sim` request per (analysis[, CM point]) and fold the
    responses into `results`/`errors`. A failed submit is reported as errors;
    there is deliberately NO fallback to a local ngspice loop. Returns this
    campaign's buffer_headroom (see buffer_edge_headroom)."""
    buffer_headroom: dict[tuple, dict] = {}
    plan = []
    for a in klt_analyses:
        if a == "icmr":
            # One icmr request per corner (3 units each: the temperatures), not per VDD group.
            # Observed on the fleet (ngspice-46): the 9-unit tt/sf/fs 1.8 V group request had 7 of
            # 9 units sit in gmin/source stepping until the per-corner timeout (twice, with
            # different sets of units each time), while the 3-unit 1.62 V / 1.98 V group
            # requests and a 1-unit tt/27 C request of the same deck converged in 40-150 s.
            if supply_mode == "cartesian":
                plan.extend(("icmr", None, v, [c]) for c in corners for v in supply_values(corners, supply_mode, supplies))
            else:
                plan.extend(("icmr", None, VDD_BY_CORNER[c], [c]) for c in corners)
        elif a == "ac":
            plan.extend([("ac_iq", None, None, corners), ("ac", None, None, corners)])  # companion first
        elif a == "tran_sr_icmr":
            continue  # second phase (run_tran_sr_icmr): needs this campaign's icmr rows
        elif a in ("tran_step", "swing_fixcm", *FLEET_ANALYSES):
            plan.append((a, None, None, corners))
        else:
            plan.extend(("cmrr", cp, None, corners) for cp in CMRR_CM_POINTS)
    # Build every request first, then submit them concurrently (the jobs are
    # independent; this process only waits on S3 polls -- the compute is the
    # fleet's, and the fleet enforces its own concurrency/budget caps).
    prepared = []
    for analysis, cm_point, vdd_group, group_corners in plan:
        req_path, tag = build_klt_request(analysis, cm_point, vdd_group, pdk, group_corners, temps, req_dir, backend,
                                           supply_mode, supplies, config=config)
        shutil.copy(req_path, snapshot_run_dir / req_path.name)
        shutil.copy(req_path.with_name(f"{tag}-body.spice"), snapshot_run_dir / f"{tag}-body.spice")
        prepared.append((analysis, cm_point, group_corners, req_path, tag, vdd_group))

    def submit(item):
        _analysis, _cm, _gc, req_path, tag, _vg = item
        return _timed_klt_submit(req_path, tag, log_dir, backend)

    with ThreadPoolExecutor(max_workers=max(1, min(len(prepared), KLT_MAX_PARALLEL_SUBMITS))) as pool:
        outcomes = list(pool.map(submit, prepared))

    iq_units: dict[tuple, dict] = {}  # ac-iq companion units by (process, temperature, vdd)
    for (analysis, cm_point, group_corners, req_path, tag, vdd_group), (report, wall, exc) in zip(prepared, outcomes):
        if exc is not None:
            errors.append(f"{tag}: {exc}")
            print(f"{tag}: FAIL {exc}", file=sys.stderr)
            continue
        env = _record_klt_job(log_dir, tag, report, wall, backend, snapshot_run_dir, req_path, klt_jobs,
                              config=config)
        if "error" in report:
            errors.append(f"{tag}: klt error: {report['error'].get('message')}")
            continue
        if (analysis in FLEET_ANALYSES or analysis in ("ac_iq", "swing_fixcm")) and backend == "batch" \
                and not env.get("remote"):
            # A batch response with no remote provenance did not run on the fleet:
            # refuse it rather than accept numbers of unknown origin (no silent local fallback).
            errors.append(f"{tag}: batch response carries no environment.remote provenance -- refusing")
            continue
        cart = supply_mode == "cartesian"
        try:
            by_point = _corner_values(report, by_supply=cart)
        except HarnessError as exc:
            errors.append(f"{tag}: {exc}")
            continue
        if analysis == "dc_swing" and report.get("corners") and not any(
                SWING_NATIVE_COLUMNS.keys() <= v["values"].keys() for v in by_point.values()):
            # Every dc_swing request carries the slope_band entries that grade
            # output_swing (swing_measurements), so a response without them
            # graded nothing: fail closed, as _need does for a missing `.meas`
            # value, rather than record a campaign that silently skipped the row.
            errors.append(f"{tag}: response carries no native slope_band swing, so output_swing was not graded")
            continue
        klt_reports.append((tag, report))
        group_vdds = ([vdd_group] if vdd_group is not None else supply_values(corners, supply_mode, supplies))
        for corner, temp, vdd in ((c, t, v) for c in group_corners for t in temps
                                  for v in (group_vdds if cart else [VDD_BY_CORNER[c]])):
            label = f"{tag}-{corner}-{temp:g}C" + (f"-{vdd:g}V" if cart else "")
            info = by_point.get(_report_key(corner, temp, vdd, by_supply=cart))
            if info is None:
                errors.append(f"{label}: not in the klt response")
                continue
            bad = [d for d in info["diagnostics"] if d.get("severity") == "error"]
            try:
                if bad:
                    head = "; ".join(f"{d.get('code')}: {d.get('message')}"[:160] for d in bad[:2])
                    raise HarnessError(f"{head} (+{len(bad) - 2} more)" if len(bad) > 2 else head)
                if info.get("status") not in ("pass", "fail"):
                    raise HarnessError(f"unit status {info.get('status')!r} (timeout / error / incomplete)")
                if analysis == "tran_step":
                    row = tran_step_row(corner, temp, info, vdd)
                elif analysis == "ac_iq":
                    iq_units[(corner, float(temp), round(vdd, 6))] = info  # joined into the ac row below
                    continue
                elif analysis == "ac":
                    row = ac_row(corner, temp, info, vdd, iq_units.get((corner, float(temp), round(vdd, 6))))
                elif analysis in FLEET_ANALYSES:
                    row = {"tran_sr": tran_sr_row, "dc_swing": dc_swing_row}[analysis](corner, temp, info, vdd)
                    if analysis == "dc_swing" and "swing_fixcm" in klt_analyses:
                        try:  # comparison-only proxies; never fails or alters the dc_swing row
                            buffer_headroom[point_key(row)] = buffer_edge_headroom(info, row, label)
                        except HarnessError as exc:
                            print(f"{label}: buffer headroom proxies unavailable: {exc}", file=sys.stderr)
                elif analysis == "swing_fixcm":
                    row = swing_fixcm_row(corner, temp, info, vdd)
                elif analysis == "icmr":
                    row = icmr_row(corner, temp, info, vdd)
                else:
                    row = cmrr_row(corner, temp, info, cm_point, vdd)
            except HarnessError as exc:
                errors.append(f"{label}: {exc}")
                print(f"{label:<28} FAIL {exc}", file=sys.stderr)
                continue
            results[analysis].append(row)

    order = {c: i for i, c in enumerate(corners)}
    for a in klt_analyses:
        results[a].sort(key=lambda r: (r.get("cm_point", ""), order[r["corner"]], r["temp_c"], r["vdd_v"]))
    return buffer_headroom


def resolve_backend(cli_value: str | None) -> str:
    """Effective `klt sim` backend (issue #163), resolved once per invocation:
    an explicit ``--backend`` value wins, then a nonempty ``$KLT_SIM_BACKEND``,
    then the batch default. An empty or unset environment value falls back to
    the default; the CLI always wins, in both directions."""
    if cli_value:
        return cli_value
    env = os.environ.get("KLT_SIM_BACKEND")
    return env if env else DEFAULT_KLT_BACKEND


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check-env", action="store_true")
    p.add_argument("--corners", default=",".join(DEFAULT_CORNERS))
    p.add_argument("--temps", default=",".join(str(t) for t in DEFAULT_TEMPS_C))
    p.add_argument("--analyses", default=",".join(DEFAULT_ANALYSES))
    p.add_argument("--backend", default=None,
                   help="effective `klt sim` backend for every analysis, resolved as --backend > nonempty "
                        "$KLT_SIM_BACKEND > batch (issue #163's resolution order); `batch` submits the "
                        "requests to the shared Spot fleet, `local` runs them on this host via `klt sim`")
    p.add_argument("--batch-runner-check", choices=("warn", "enforce"), default="warn",
                   help="klt batch.runner_version_check (default: warn -- the fleet image's klt is older than "
                        "any client that can submit to it; the skew is recorded in the record's klt_jobs)")
    p.add_argument("--klt-cmd", default=None,
                   help="klt invocation (default: $KLT_CMD or `klt`); pin the fleet's version "
                        "with e.g. 'uvx --from klayout-tools==0.5.0 klt'")
    p.add_argument("--timeout-s", type=int, default=1200,
                   help="per-corner ngspice timeout (s) written into the klt requests (default 1200; "
                        "healthy points finish in 30-160 s, so a short value makes a stalled point fail fast)")
    p.add_argument("--supply-mode", choices=SUPPLY_MODES, default=DEFAULT_SUPPLY_MODE,
                   help="paired (default): one VDD per process (VDD_BY_CORNER); cartesian: every process x "
                        "temperature x supply tuple (issue #110)")
    p.add_argument("--supplies", default=",".join(f"{v:g}" for v in CARTESIAN_SUPPLIES_V),
                   help="supply voltages for --supply-mode cartesian (default: 1.62,1.8,1.98; subsets allowed)")
    p.add_argument("--fleet", action="store_true",
                   help="deprecated no-op: every analysis already runs as a `klt sim` request on --backend "
                        "by default (issue #278 removed the local ngspice executor); accepted so saved "
                        "invocations and callers (pex_measure.py, stage1.sh) keep working")
    p.add_argument("--netlist", default=None,
                   help="DUT netlist to characterize (default: design/netlist/opamp_core.spice). A flat netlist "
                        "with ports vdd vss inn inp out ibias; snapshotted into the record, the canonical design "
                        "is never edited")
    p.add_argument("--export-envelopes", default=None, metavar="DIR",
                   help="write each `klt sim` response envelope to DIR (repo-relative, append-only) "
                        "instead of into the git-ignored stage, for a campaign whose envelopes are "
                        "cited as T1 item 5 evidence in manifests/sky130-opamp.json (issue #246). "
                        "An exported envelope is never also handed to the artifact store")
    args = p.parse_args(argv)
    args.backend = resolve_backend(args.backend)
    return args


def main(argv=None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    export_dir = (REPO_ROOT / args.export_envelopes).resolve() if args.export_envelopes else None
    if export_dir is not None and not export_dir.is_relative_to(REPO_ROOT):
        raise HarnessError(f"--export-envelopes must stay inside the checkout: {args.export_envelopes}")
    config = CampaignConfig(dut_path=Path(args.netlist).resolve() if args.netlist else DESIGN_NETLIST,
                            export_envelope_dir=export_dir,
                            runner_version_check=args.batch_runner_check, timeout_s=args.timeout_s)
    if args.klt_cmd:
        KLT_CMD[:] = shlex.split(args.klt_cmd)

    if args.check_env:
        return check_env(args.backend)

    corners = [c.strip() for c in args.corners.split(",") if c.strip()]
    temps = [float(t) for t in args.temps.split(",") if t.strip()]
    analyses = [a.strip() for a in args.analyses.split(",") if a.strip()]
    supply_mode = args.supply_mode
    supplies = [float(v) for v in args.supplies.split(",") if v.strip()]
    try:
        expected = supply_points(corners, temps, supply_mode, supplies)
    except (ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for a in analyses:
        if a not in FLEET_ANALYSES and a not in KLT_ANALYSES:
            print(f"ERROR: unknown analysis '{a}' (choices: {sorted([*FLEET_ANALYSES, *KLT_ANALYSES])})", file=sys.stderr)
            return 1
    if "tran_sr_icmr" in analyses and "icmr" not in analyses:
        print("ERROR: tran_sr_icmr needs the same campaign's icmr rows (add icmr to --analyses; issue #185)",
              file=sys.stderr)
        return 1
    # Every analysis is a `klt sim` request now (issue #278 removed the local
    # ngspice executor); --fleet is an accepted no-op for saved invocations.
    # Deduplicate while keeping order: repeated names would submit one request
    # twice over the same grid.
    klt_analyses = list(dict.fromkeys(analyses))
    if not klt_available():
        print("ERROR: klt not found on PATH (required: every analysis runs as a `klt sim` request; see --check-env)",
              file=sys.stderr)
        return 1

    dut_src = config.dut_path
    if not dut_src.is_file():
        print(f"ERROR: missing netlist under test: {dut_src}", file=sys.stderr)
        return 1

    pdk = resolve_pdk()
    if not pdk.matches_pin:
        print(
            f"WARNING: installed PDK ({pdk.installed_commit}) does not match "
            f"pdk.json pin ({pdk.pin['open_pdks_commit']}) -- proceeding anyway, "
            f"but the resulting record will not be directly comparable to prior ones.",
            file=sys.stderr,
        )

    model_files = load_json(GMID_MODEL_FILES)
    for corner in corners:
        if corner not in model_files["corners"]:
            print(f"ERROR: corner '{corner}' not in {GMID_MODEL_FILES}", file=sys.stderr)
            return 1

    # Issue #240: raw per-run outputs go to the artifact store, so fail closed
    # before reserving a record or simulating if they cannot be stored.
    try:
        klt_store_cmd = artifact_store.preflight()
    except artifact_store.ArtifactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    # Atomically reserve a unique record namespace (issue #75) before any write.
    record_id = allocate_record_id(RECORDS_DIR, git_sha(REPO_ROOT), extra_dirs=[SNAPSHOT_DIR])
    log_dir = artifact_store.stage_dir(ARTIFACT_BENCH, record_id)
    snapshot_run_dir = SNAPSHOT_DIR / record_id
    make_new_dir(snapshot_run_dir)
    # Capture the DUT bytes ONCE, before any analysis is scheduled; every klt
    # request below uses this copy, so editing the working tree
    # mid-campaign cannot change later points (issue #104).
    dut_meta = dut_identity.capture_dut(dut_src, snapshot_run_dir, REPO_ROOT)
    config = replace(config, dut_path=REPO_ROOT / dut_meta["snapshot_path"])
    print(f"DUT snapshot: {dut_meta['snapshot_path']} ({dut_meta['sha256']})", file=sys.stderr)

    results: dict[str, list[dict]] = {a: [] for a in analyses}
    errors: list[str] = []
    n_runs = 0
    t_start = time.monotonic()

    klt_jobs: list[dict] = []
    klt_reports: list[tuple[str, dict]] = []
    buffer_headroom: dict[tuple, dict] = {}
    klt_crosscheck = None
    pm_crosscheck = None
    fixcm_comparison = None
    sr_icmr_summary = None
    if klt_analyses:
        n_klt_errors0 = len(errors)
        with tempfile.TemporaryDirectory(prefix="opamp-klt-") as req_tmp:
            buffer_headroom = run_klt_analyses(
                klt_analyses, pdk, corners, temps, args.backend, Path(req_tmp),
                log_dir, snapshot_run_dir, results, errors, klt_jobs, klt_reports, supply_mode, supplies,
                config=config,
            )
        if "tran_sr_icmr" in klt_analyses:
            icmr_rows = _icmr_rows_for_slew(results["icmr"], expected, errors)
            with tempfile.TemporaryDirectory(prefix="opamp-klt-sr-") as req_tmp:
                run_tran_sr_icmr(pdk, corners, args.backend, Path(req_tmp), log_dir, snapshot_run_dir,
                                 results, errors, klt_jobs, klt_reports, supply_mode, supplies, icmr_rows,
                                 results.get("tran_sr"), config=config)
            sr_icmr_summary = tran_sr_icmr_summary(results["tran_sr_icmr"])
            if "tran_sr" not in analyses:
                sr_icmr_summary["unavailable_reasons"] = [
                    "tran_sr not run in this campaign (add it to --analyses): no same-DUT standard reference"]
            print(f"tran_sr_icmr: {json.dumps(sr_icmr_summary)}", file=sys.stderr)
        # attempted units (failed units count; they are in `errors`)
        n_runs += sum(len(expected) * (len(CMRR_CM_POINTS) if a == "cmrr" else 1) for a in klt_analyses)
        ac_ref = choose_ac_reference(record_id, dut_meta, results.get("ac"))
        if "tran_step" in klt_analyses and results["tran_step"]:
            pm_table = pm_overshoot_table(ac_ref["rows"], results["tran_step"]) if ac_ref["available"] else []
            pm_crosscheck = {
                "reference_identity": ac_ref["identity"], "reference_available": ac_ref["available"],
                "ac_reference": (ac_ref["identity"] or {}).get("reference"),
                "unavailable_reasons": ac_ref["unavailable_reasons"],
                "skipped_candidates": ac_ref["skipped_candidates"],
                "summary": pm_overshoot_summary(pm_table) if pm_table else None, "table": pm_table,
            }
            print(f"AC-PM vs overshoot ({pm_crosscheck['ac_reference'] or 'reference unavailable'}): "
                  f"{json.dumps(pm_crosscheck['summary'] or ac_ref['unavailable_reasons'])}", file=sys.stderr)
        if "swing_fixcm" in klt_analyses:
            # Same-campaign evidence only: same DUT snapshot, same fleet, same grid (issue #181).
            fixcm_comparison = swing_fixcm_comparison(results["swing_fixcm"], results.get("dc_swing"),
                                                      results.get("icmr"), buffer_headroom)
            if "dc_swing" not in results:
                fixcm_comparison["unavailable_reasons"] = [
                    "dc_swing not run in this campaign (add it to --analyses: the unity-buffer reference must "
                    "share this record's DUT snapshot)"]
            print(f"swing_fixcm vs unity buffer: {json.dumps(fixcm_comparison['summary'])}", file=sys.stderr)
        if not len(errors) > n_klt_errors0 and "icmr" in klt_analyses and "cmrr" in klt_analyses:
            mid_rows = [r for r in results["cmrr"] if r["cm_point"] == "mid"]
            klt_crosscheck = crosscheck(ac_ref, mid_rows, results["icmr"])
            print(f"cross-check vs {klt_crosscheck.get('reference_csv', 'unavailable reference')}: "
                  f"{json.dumps({k: v for k, v in klt_crosscheck.items() if k != 'skipped_candidates'})}", file=sys.stderr)

    elapsed_total = time.monotonic() - t_start
    print(f"Completed {n_runs} runs ({len(errors)} failed) in {elapsed_total:.1f}s", file=sys.stderr)

    # Store the raw outputs BEFORE writing any record: a failed put leaves
    # nothing under manifests/ or records/ and the stage is kept (issue #240).
    try:
        manifest_path, _summary_path = artifact_store.store(ARTIFACT_BENCH, record_id, log_dir, klt_store_cmd)
    except artifact_store.ArtifactError as exc:
        print(f"ERROR: raw outputs not stored; no record written: {exc}", file=sys.stderr)
        return 1

    written = []
    for analysis, rows in results.items():
        if not rows:
            continue
        csv_path = RECORDS_DIR / f"{record_id}-{analysis.replace('_', '-')}.csv"
        with csv_path.open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES[analysis], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        written.append(csv_path)

    record = {
        "record_id": record_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "git": {"sha": git_sha(REPO_ROOT)},
        "dut": dut_meta,
        "experiment": {
            "slug": "opamp-characterization",
            "title": "opamp_core PVT-corner open-loop AC / slew-rate / output-swing bench",
            "claim": (
                "Op-amp-level (not bare-device) closed-loop/open-loop AC and transient "
                "measurements of design/netlist/opamp_core.spice against DR-002's "
                "schematic-level sizing estimates, over the confirmed 5-corner MOS grid "
                "at -40/27/125 C."
            ),
        },
        "matrix": {
            "corners": corners, "temps_c": temps, "analyses": analyses,
            "vdd_by_corner": VDD_BY_CORNER, "cl_f": CL_F, "ibias_a": IBIAS_A,
            "supply_mode": supply_mode,
            "supplies_v": supply_values(corners, supply_mode, supplies),
            "expected_tuples": [{"corner": c, "temp_c": t, "vdd_v": v} for c, t, v in expected],
            "n_expected_tuples_per_analysis": len(expected),
            "n_runs": n_runs, "n_failed": len(errors),
            "execution": {"klt_analyses": klt_analyses, "local_ngspice_analyses": [],
                          "fleet_flag": bool(args.fleet), "backend": args.backend if klt_analyses else None,
                          "solver_settings": SOLVER_SETTINGS},
            **({"klt_backend": args.backend, "icmr_cmrr_floors_db": ICMR_CMRR_FLOORS_DB, "icmr_dv_v": ICMR_DV_V,
                "icmr_vstep_v": ICMR_VSTEP_V, "target_icmr_v": list(TARGET_ICMR_V),
                "consumer_sense_v": CONSUMER_SENSE_V,
                "cmrr_cm_points": {k: v[0] for k, v in CMRR_CM_POINTS.items()}}
               if klt_analyses else {}),
            **({"swing_fixcm": fixcm_settings()} if "swing_fixcm" in analyses else {}),
            **({"tran_sr_icmr": tran_sr_icmr_settings()} if "tran_sr_icmr" in analyses else {}),
        },
        "pdk": {
            "variant": pdk.variant, "root": str(pdk.root),
            "installed_commit": pdk.installed_commit,
            "pinned_commit": pdk.pin["open_pdks_commit"],
            "matches_pin": pdk.matches_pin,
            "rc_corner": pdk.own_pin["rc_corner"]["choice"],
        },
        "tools": {
            # no simulator is invoked on this host, not even for a version
            # string: every analysis ran as a `klt sim` request
            "ngspice": "not invoked (klt/fleet execution)",
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
            **({"klt": klt_version(), "klt_cmd": " ".join(KLT_CMD)} if klt_analyses else {}),
        },
        **({"klt_jobs": klt_jobs, "klt_crosscheck": klt_crosscheck} if klt_analyses else {}),
        **({"spec_row_grading": spec_row_grading(klt_reports, results,
                                                  supply_mode=supply_mode, supplies=supplies)}
           if klt_reports else {}),
        **({"tran_step_pm_crosscheck": pm_crosscheck} if pm_crosscheck else {}),
        **({"swing_fixcm_comparison": fixcm_comparison} if fixcm_comparison is not None else {}),
        **({"tran_sr_icmr_summary": sr_icmr_summary} if sr_icmr_summary is not None else {}),
        "links": {
            f"{a}_csv": f"sim/opamp-characterization/records/{record_id}-{a.replace('_', '-')}.csv"
            for a in results if results[a]
        },
        "artifacts": {"manifest": manifest_path.relative_to(REPO_ROOT).as_posix()},
        "errors": errors,
        "elapsed_s": round(elapsed_total, 1),
    }
    json_path = RECORDS_DIR / f"{record_id}.json"
    write_new(json_path, json.dumps(record, indent=2) + "\n")

    print(f"Wrote record {record_id}:")
    for p in written:
        print(f"  {p.relative_to(REPO_ROOT)}")
    print(f"  {json_path.relative_to(REPO_ROOT)}")
    print(f"  {manifest_path.relative_to(REPO_ROOT)} (klt requests / responses and per-corner artifacts, stored)")
    print(f"  {snapshot_run_dir.relative_to(REPO_ROOT)}/ (rendered deck snapshots)")

    if errors:
        print(f"\n{len(errors)} run(s) FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
