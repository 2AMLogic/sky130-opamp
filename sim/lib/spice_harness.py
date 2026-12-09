"""Shared PDK-resolution and ngspice-harness helpers for this repo's sim runners.

One copy of the logic that every `sim/*/bin/*.py` sweep runner needs before it
can drive ngspice: resolving the installed PDK against a committed `pdk.json`
pin, rendering a `.spice.tmpl` deck, reporting a tool version, stamping a
record with the repo's git SHA, and the shared `--check-env` tool/PDK
availability report. Extracted from
`sim/gm-id-characterization/bin/sweep.py` and
`sim/opamp-characterization/bin/pvt_sweep.py`, which carried near-identical
copies of all of it (issues #23 and #40). It also holds the one `klt sim`
client (`KLT_CMD`, `klt_sim` / `run_klt_sim`, `klt_version`) that the
klt-driven runners share (issue #65).

Stdlib only -- the runners that import this promise "python3 + ngspice and
nothing else", and this module must not weaken that.

Import it from a runner by putting `sim/lib` on `sys.path` first, since the
runners are executed as scripts (`python3 sim/<exp>/bin/<runner>.py`) rather
than as a package:

    EXP_DIR = Path(__file__).resolve().parent.parent
    REPO_ROOT = EXP_DIR.parent.parent
    sys.path.insert(0, str(REPO_ROOT / "sim" / "lib"))
    from spice_harness import HarnessError, Pdk, first_line, git_sha, load_json, render

Experiment-specific resolution stays in the runner: `Pdk` here covers only the
MOS process-corner include files that every experiment needs. An experiment
that resolves additional include files (e.g. the op-amp bench's R+C corner)
subclasses `Pdk` and extends `validate()`. Likewise, each runner's
`check_env()` keeps only its own extra report lines (e.g. the op-amp bench's
netlist and R+C-include checks) around the shared report below.
"""

from __future__ import annotations

import json
import os
import shlex
import secrets
import shutil
import subprocess
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple


class HarnessError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# PDK resolution (same shape as sky130-ldo's sim/bin/corner-run.py resolve_pdk,
# adapted to a per-experiment pdk.json that points at the per-corner ngspice
# include files rather than the combined library -- see
# ../gm-id-characterization/corners/README.md for why).
# --------------------------------------------------------------------------


def load_json(path: Path) -> dict:
    if not path.exists():
        raise HarnessError(f"missing file: {path}")
    return json.loads(path.read_text())


def volare_path() -> Path | None:
    exe = shutil.which("volare")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "path"], capture_output=True, text=True, timeout=60, check=True
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return None
    return Path(out) if out else None


class Pdk:
    """An installed PDK resolved against a committed `pdk.json` pin.

    Resolution order for the PDK root: `$PDK_ROOT`, then `volare path`, then the
    pin's own `default_pdk_root`. The variant (e.g. `sky130A`) comes from `$PDK`
    if set, else the pin's `variant`.
    """

    def __init__(self, pin: dict):
        self.pin = pin
        root_env = os.environ.get("PDK_ROOT", "").strip()
        self.root = Path(root_env).expanduser() if root_env else (
            volare_path() or Path(pin["default_pdk_root"]).expanduser()
        )
        self.variant = os.environ.get("PDK", "").strip() or pin["variant"]
        self.dir = self.root / self.variant
        self.corner_dir = self.dir / pin["ngspice_corner_dir"]
        self.installed_commit = self._installed_commit()

    def _installed_commit(self) -> str:
        parts = self.dir.resolve().parts
        if "versions" in parts:
            idx = parts.index("versions")
            if idx + 1 < len(parts):
                return parts[idx + 1]
        return "unknown"

    @property
    def matches_pin(self) -> bool:
        return self.installed_commit == self.pin["open_pdks_commit"]

    def corner_include(self, corner: str) -> Path:
        return self.corner_dir / f"{corner}.spice"

    def validate(self, corners: Iterable[str]) -> None:
        if not self.dir.is_dir():
            raise HarnessError(
                f"no PDK at {self.dir}\n"
                f"  install the pinned version with: {self.pin['install_command']}\n"
                f"  (or set PDK_ROOT / PDK to an existing install)"
            )
        for corner in corners:
            inc = self.corner_include(corner)
            if not inc.is_file():
                raise HarnessError(f"missing corner include: {inc}")


# --------------------------------------------------------------------------
# Tooling / rendering / provenance
# --------------------------------------------------------------------------


def first_line(cmd: list[str]) -> str:
    """First non-empty output line of `cmd` -- the tool-version string a record stamps."""
    exe = shutil.which(cmd[0])
    if not exe:
        return "not found"
    try:
        proc = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as exc:  # pragma: no cover
        return f"error: {exc}"
    for line in (proc.stdout + "\n" + proc.stderr).splitlines():
        line = line.strip().lstrip("*").strip()
        if line:
            return line
    return "unknown"


def render(template_path: Path, subs: dict) -> str:
    """Substitute `{KEY}` placeholders in a deck template; fail on any left over."""
    text = template_path.read_text()
    for key, val in subs.items():
        text = text.replace("{" + key + "}", str(val))
    if "{" in text and "}" in text:
        remaining = {seg.split("}", 1)[0] for seg in text.split("{")[1:] if "}" in seg}
        if remaining:
            raise HarnessError(f"unsubstituted placeholders in {template_path.name}: {remaining}")
    return text


UNPUSHED_MARK = "-unpushed"
DIRTY_MARK = "-dirty"
_GIT_TIMEOUT_S = 30


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess | None:
    """`git -C repo_root args...`, or None when git could not answer at all."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, text=True, timeout=_GIT_TIMEOUT_S,
        )
    except (subprocess.SubprocessError, OSError):
        return None


def git_sha(repo_root: Path) -> str:
    """The revision label a record stamps: the short HEAD revision, marked.

    `<rev>` alone means HEAD was an ancestor of at least one remote-tracking
    ref and the tracked tree matched it when stamped (issue #510: committed
    records embed revisions that resolve to no commit, because they were
    stamped from a local HEAD that was never pushed or was rewritten later).
    Otherwise the label carries a visible marker, in this order:
    `UNPUSHED_MARK` when HEAD is reachable from no `refs/remotes/*`, and
    `DIRTY_MARK` when `git status` reports a change to a tracked file, staged or
    not, so the committed tree is not what ran. Untracked files are not dirty:
    a campaign's own new outputs are untracked when its record is written. A
    probe git fails to answer counts as its marker, never as clean. `"unknown"`
    when HEAD itself does not resolve. Either marker means the revision may
    resolve to no commit later; the surviving anchor is the record's `dut`
    block (`dut.sha256` plus the committed `netlist-snapshots/` copy).
    """
    head = _git(repo_root, "rev-parse", "--short", "HEAD")
    if head is None or head.returncode != 0:
        return "unknown"
    label = head.stdout.strip()
    unpushed = _git(repo_root, "rev-list", "--max-count=1", "HEAD", "--not", "--remotes")
    if unpushed is None or unpushed.returncode != 0 or unpushed.stdout.strip():
        label += UNPUSHED_MARK
    dirty = _git(repo_root, "status", "--porcelain", "--untracked-files=no")
    if dirty is None or dirty.returncode != 0 or dirty.stdout.strip():
        label += DIRTY_MARK
    return label


# --------------------------------------------------------------------------
# Record-namespace allocation (issue #75). A record ID is
# `<UTC YYYYmmdd-HHMMSS>-<revision or label>-<token>`: the historical
# timestamp/revision prefix is preserved (so IDs still sort chronologically and
# readers that compare on the prefix keep working) and a random token makes two
# same-second, same-revision runs distinct. The namespace is *reserved*
# atomically (os.mkdir of a marker) before any artifact is written, and every
# artifact writer uses exclusive creation, so nothing is ever truncated.
# --------------------------------------------------------------------------

RESERVATIONS_DIRNAME = ".reservations"


class RecordCollisionError(HarnessError):
    """A record namespace is already reserved or occupied; it is never reused."""


def _namespace_occupied(record_id: str, dirs: Iterable[Path]) -> Path | None:
    """First existing entry in `dirs` that belongs to `record_id` (exact or `<id>-*`/`<id>.*`)."""
    for d in dirs:
        if not d.is_dir():
            continue
        for entry in d.iterdir():
            n = entry.name
            if n == record_id or (n.startswith(record_id) and n[len(record_id)] in "-."):
                return entry
    return None


def allocate_record_id(
    records_dir: Path,
    label: str,
    *,
    extra_dirs: Iterable[Path] = (),
    now: datetime | None = None,
    token: str | None = None,
    max_attempts: int = 32,
) -> str:
    """Reserve and return a fresh, exclusively-owned record ID.

    `label` is the git revision (or `<bench>-<label>` for probes). The ID is
    reserved by atomically creating `records_dir/.reservations/<id>`; an ID
    whose name is already taken in `records_dir` or `extra_dirs` (e.g. a
    committed historical record) is skipped. With a random token a collision
    simply retries; with an explicit `token` (tests) it raises
    RecordCollisionError instead of reusing the namespace.
    """
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    resv = records_dir / RESERVATIONS_DIRNAME
    resv.mkdir(parents=True, exist_ok=True)
    dirs = [records_dir, *extra_dirs]
    for _ in range(1 if token is not None else max_attempts):
        rid = f"{stamp}-{label}-{token if token is not None else secrets.token_hex(3)}"
        if _namespace_occupied(rid, dirs) is not None:
            continue
        try:
            os.mkdir(resv / rid)
        except FileExistsError:
            continue
        return rid
    raise RecordCollisionError(
        f"could not reserve a unique record namespace for {stamp}-{label} under {records_dir}"
    )


def write_new(path: Path, text: str) -> Path:
    """Write `text` to a path that must not exist (exclusive create; never truncates)."""
    try:
        with open(path, "x") as f:
            f.write(text)
    except FileExistsError:
        raise RecordCollisionError(f"refusing to overwrite append-only artifact {path}") from None
    return path


def make_new_dir(path: Path) -> Path:
    """Create a directory that must not already exist."""
    try:
        path.mkdir(parents=True)
    except FileExistsError:
        raise RecordCollisionError(f"refusing to reuse existing record directory {path}") from None
    return path


# --------------------------------------------------------------------------
# --check-env reporting (the tool/PDK availability report every runner's
# check_env() prints; extracted from the two runners' near-identical copies,
# issue #40)
# --------------------------------------------------------------------------


def report_tool_status() -> int:
    """Print the ngspice/volare availability lines; return 1 if ngspice is missing.

    A missing `volare` is reported but not fatal -- the PDK can still resolve
    via PDK_ROOT/PDK or the pin's own default root, so only a missing
    `ngspice` (the simulator itself) sets the failure bit.
    """
    status = 0
    for tool, flag in (("ngspice", "-v"), ("volare", "--version")):
        exe = shutil.which(tool)
        if exe:
            print(f"{tool:<8}: OK   {first_line([tool, flag])}")
        else:
            print(f"{tool:<8}: MISSING (not on PATH)")
            if tool == "ngspice":
                status = 1
    return status


def report_pdk(
    pdk_resolver: Callable[[], Pdk], corners: Iterable[str], corner_label: str = "corner"
) -> tuple[int, Pdk | None]:
    """Print the PDK resolve/report and per-corner include lines; return (status, pdk).

    `pdk_resolver` is a zero-argument callable returning a resolved, validated
    `Pdk` (each runner's own `resolve_pdk()`). On resolution failure the
    MISSING lines are printed here and `(1, None)` is returned. On success
    `(0, pdk)` is returned so a runner with extra report lines of its own
    (e.g. the op-amp bench's R+C corner includes) can print them from the
    resolved `pdk`. `corner_label` names the include lines ("corner" for the
    bare-MOS-device bench, "MOS corner" for the op-amp bench, which also
    reports R+C corner includes of its own).
    """
    try:
        pdk = pdk_resolver()
    except HarnessError as exc:
        print(f"PDK     : MISSING\n{exc}")
        return 1, None
    note = "matches pdk.json pin" if pdk.matches_pin else "MISMATCH vs pdk.json pin"
    print(f"PDK     : OK   {pdk.dir} (open_pdks {pdk.installed_commit}, {note})")
    for corner in corners:
        print(f"  {corner_label} include: {pdk.corner_include(corner)}")
    return 0, pdk


# --------------------------------------------------------------------------
# `klt sim` client (one copy of the wrapper the klt-driven sweeps share;
# extracted from offset_probe.py, psrr_noise_sweep.py, pvt_sweep.py and
# validate_psrr_noise.py, issue #65)
# --------------------------------------------------------------------------

# Per-submit wall-clock budget klt itself spends waiting out a Spot capacity or
# fleet-concurrency refusal (`batch.capacity_wait_s`): the fleet is vCPU-budgeted,
# so a burst of submits is refused with `batch_no_capacity`, and the worker host
# rule requires the wait on every batch `klt sim` (2am#6872). The value is fixed
# by the host rule, not tunable; every request builder that emits a `batch` block
# must carry it (tests/test_spice_harness.py enumerates the builders, issue
# #293); every builder imports this one (PR #322 retired pvt_sweep's local
# copy).
BATCH_CAPACITY_WAIT_S = 600


# `klt` may be overridden (e.g. KLT_CMD='uvx --from klayout-tools==0.5.0 klt') to
# match the batch fleet runner's klt version without touching the host install.
# A runner that takes its own override flag (pvt_sweep.py --klt-cmd) mutates
# this list in place (`KLT_CMD[:] = ...`) so every helper here sees it.
KLT_CMD: list[str] = shlex.split(os.environ.get("KLT_CMD", "klt"))


class KltSimError(HarnessError):
    """`klt sim` produced no usable report: stdout was not JSON, or its root was
    not a JSON object. Carries the invocation (cmd, returncode, stderr)."""

    def __init__(self, message: str, cmd: list[str], returncode: int, stderr: str):
        super().__init__(message)
        self.cmd = cmd
        self.returncode = returncode
        self.stderr = stderr


class KltSim(NamedTuple):
    cmd: list[str]
    returncode: int
    payload: dict
    stderr: str


def klt_sim(request: Path, outdir: Path, backend: str | None = None) -> KltSim:
    """Run `klt sim <request> -o <outdir> [--backend B] --format json`.

    `outdir` is made absolute (klt resolves `-o` against each corner's own cwd)
    and created; klt's stderr is saved to `<outdir>/<request stem>.stderr.txt`.
    Returns the invocation, exit code, parsed JSON report and stderr -- gate on
    the report's `status`, not the exit code. Raises `KltSimError` if stdout is
    not JSON or the decoded root is not an object (dict); the contents of a dict
    report (including `{}`) are not validated here.
    """
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    cmd = [*KLT_CMD, "sim", str(request), "-o", str(outdir)]
    if backend:
        cmd += ["--backend", backend]
    cmd += ["--format", "json"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (outdir / f"{Path(request).stem}.stderr.txt").write_text(proc.stderr)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise KltSimError(
            f"klt sim exit {proc.returncode}: no JSON report on stdout ({proc.stderr.strip()[:500]})",
            cmd, proc.returncode, proc.stderr,
        ) from exc
    if not isinstance(payload, dict):
        raise KltSimError(
            f"klt sim exit {proc.returncode}: JSON report root is {type(payload).__name__}, "
            f"expected object ({proc.stderr.strip()[:500]})",
            cmd, proc.returncode, proc.stderr,
        )
    return KltSim(cmd, proc.returncode, payload, proc.stderr)


def run_klt_sim(request: Path, outdir: Path, backend: str | None = None) -> dict:
    """`klt_sim(...)`'s parsed JSON report only."""
    return klt_sim(request, outdir, backend).payload


def klt_version() -> str:
    """`klt --version` (through KLT_CMD) as a record stamps it."""
    return first_line([*KLT_CMD, "--version"])
