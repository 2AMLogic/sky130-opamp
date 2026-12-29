#!/usr/bin/env python3
"""Shared ``klt``-invocation plumbing for ``layout/bin/`` scripts.

Ported verbatim (contract unchanged, docstrings trimmed to this repo) from
2AMLogic/sky130-trng ``layout/bin/_klt_common.py`` at commit
``5d443907c99bf4eb193092f0cf89f2a6e2a5c80e``.
Local divergence: ``run_klt`` accepts the ``klt`` command as a string or a
sequence of argv words (e.g. ``["uvx", "--from", ..., "klt"]``), and the
toolchain pin gate (``PDK_PIN`` + ``check_toolchain``, #371) lives here
instead of being duplicated per script.

Contract: shell out to ``klt ... --format json``; a missing/unparsable JSON
response is fatal, an ``error`` object in an otherwise well-formed response
is fatal, and committed JSON is written with one fixed spelling.
"""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

PDK_PIN = Path(__file__).resolve().parents[1] / "pdk.json"


class BuildError(RuntimeError):
    """A step of the chain failed."""


def run_klt(
    args: list[str],
    *,
    env: dict[str, str],
    cwd: Path | None = None,
    klt: str | Sequence[str] = "klt",
) -> dict:
    """Run ``klt`` with ``--format json`` from *cwd* and parse its response.

    Callers invoke from the artifact's own output directory with *relative*
    paths, so committed responses record repo-relative provenance and no
    absolute home path leaks into the evidence.

    A non-zero exit is not automatically fatal: ``klt gen-compose`` exits 3
    for a partial success (some net unrouted) and ``klt lvs`` exits 3 for a
    clean-run mismatch; callers report those from the response body. A
    response that is not JSON at all is fatal, as is one carrying ``error``.
    """
    klt_argv = [klt] if isinstance(klt, str) else list(klt)
    klt_name = shlex.join(klt_argv)
    proc = subprocess.run(
        [*klt_argv, *args, "--format", "json"],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        check=False,
    )
    try:
        response = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise BuildError(
            f"{klt_name} {' '.join(args)} produced no JSON response "
            f"(exit {proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        ) from exc
    if "error" in response:
        raise BuildError(
            f"{klt_name} {' '.join(args)} failed: {response['error'].get('message')}"
        )
    return response


def check_toolchain(
    env: dict[str, str],
    *,
    variant: str | None = None,
    allow_unpinned: bool = False,
    klt: str | Sequence[str] = "klt",
    cwd: Path | None = None,
    pin_path: Path = PDK_PIN,
    cell: str | None = None,
) -> tuple[dict, dict]:
    """Assert the running ``klt``/PDK match ``layout/pdk.json``.

    Returns ``(tools, pdk)``: ``tools`` is the ``{"klt": ..., "pdk": ...}``
    shape committed into evidence indexes; ``pdk`` is the full ``klt pdk
    find`` response for callers that need its ``assets`` (e.g. the Magic
    tech path).  *cell* selects the pin's ``cells.<cell>`` override, if any:
    a directory whose committed evidence was not rebuilt when the shared klt
    pin moved stays checkable on the build that produced it (#569).  *variant* defaults to the pin's own ``variant``.  On a
    mismatch, raise ``BuildError`` -- or, with *allow_unpinned*, warn on
    stderr and carry on.
    """
    pin = json.loads(pin_path.read_text())
    pin = {**pin, **pin.get("cells", {}).get(cell, {})}
    version = run_klt(["version"], env=env, cwd=cwd, klt=klt)
    pdk = run_klt(
        ["pdk", "find", "--pdk", variant or pin["variant"]],
        env=env,
        cwd=cwd,
        klt=klt,
    )
    problems = []
    if version.get("git_commit") != pin["klt_commit"]:
        problems.append(
            f"klt git_commit {version.get('git_commit')} != pinned {pin['klt_commit']}"
        )
    if pin["open_pdks_commit"] not in str(pdk.get("version") or ""):
        problems.append(
            f"PDK version {pdk.get('version')!r} != pinned {pin['open_pdks_commit']}"
        )
    if problems:
        message = "toolchain does not match layout/pdk.json: " + "; ".join(problems)
        if not allow_unpinned:
            raise BuildError(message + " (see layout/README.md, 'Toolchain')")
        print(f"warning: {message}", file=sys.stderr)
    return {"klt": version.get("version"), "pdk": pdk.get("version")}, pdk


def sha256(path: Path) -> str:
    """Return the lowercase SHA-256 hex digest of the file's raw bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, payload: dict) -> None:
    """Write *payload* as committed-artifact JSON (2-space, ordered, newline)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n")
