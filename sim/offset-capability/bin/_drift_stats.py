"""Special-function numerical math and paired residual statistics for ``offset_drift.py``.

Self-contained, pure-stdlib numerical layer split out of ``offset_drift.py``
(issue #444) and re-exported from it, so every symbol the driver and
``tests/test_offset_drift.py`` reference continues to resolve unchanged.

Includes regularized incomplete beta/gamma special functions (``_betacf``,
``betainc``, ``gammainc``), Student-t / chi-square distribution helpers
(``t_cdf``, ``t_quantile``, ``chi2_quantile`` via shared ``_bisect_cdf``),
``DriftError``, and paired-residual screen statistics (``paired_stats``).
"""
from __future__ import annotations

import math
from collections.abc import Callable


class DriftError(RuntimeError):
    pass


def _betacf(a: float, b: float, x: float) -> float:
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 500):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def gammainc(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x)."""
    if x <= 0.0:
        return 0.0
    if x < a + 1.0:
        term = total = 1.0 / a
        n = a
        for _ in range(2000):
            n += 1.0
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-16:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 2000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return 1.0 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def t_cdf(t: float, dof: float) -> float:
    tail = 0.5 * betainc(dof / 2.0, 0.5, dof / (dof + t * t))
    return 1.0 - tail if t > 0 else tail


def _bisect_cdf(
    cdf: Callable[[float], float],
    p: float,
    hi_init: float,
    hi_max: float,
    iters: int,
    name: str,
) -> float:
    """Invert a monotone CDF on [0, inf) by exponential bracketing and bisection."""
    lo, hi = 0.0, hi_init
    while cdf(hi) < p:
        hi *= 2.0
        if hi > hi_max:
            raise DriftError(f"{name} quantile did not bracket")
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if cdf(mid) < p else (lo, mid)
    return 0.5 * (lo + hi)


def t_quantile(p: float, dof: float) -> float:
    """Quantile of Student t (p in (0.5, 1)) by bisection on the exact cdf."""
    return _bisect_cdf(lambda x: t_cdf(x, dof), p, 1.0, 1e6, 200, "t")


def chi2_quantile(p: float, dof: float) -> float:
    """Quantile of chi-square by bisection on the exact cdf."""
    return _bisect_cdf(lambda x: gammainc(dof / 2.0, x / 2.0), p, max(1.0, dof), 1e9, 300, "chi2")


def paired_stats(ref: dict, cond: dict, ids: list[str], *, confidence: float = 0.95,
                 min_pairs: int = 80, screen_mv: float = 0.19) -> dict:
    """Paired residual statistics, joined by sample ID.

    `ref` / `cond` map ID -> {"ok": bool, "vos_v": float, "seed": rndseed,
    "reason": str}. Only IDs that are ok in BOTH and carry equal seeds form a
    valid pair; every other requested ID is counted and listed, never zero.
    Units: residual and statistics in mV.
    """
    resid, dropped, seed_mismatch = {}, {}, []
    for i in ids:
        r, c = ref.get(i), cond.get(i)
        if r is None or not r.get("ok"):
            dropped[i] = "reference failed: " + str((r or {}).get("reason") or "not returned")
        elif c is None or not c.get("ok"):
            dropped[i] = "condition failed: " + str((c or {}).get("reason") or "not returned")
        elif r.get("seed") != c.get("seed"):
            dropped[i] = "rndseed differs from reference"
            seed_mismatch.append(i)
        else:
            resid[i] = (c["vos_v"] - r["vos_v"]) * 1e3
    vals = [resid[i] for i in ids if i in resid]
    n = len(vals)
    out = {"n_requested": len(ids), "n_returned": sum(1 for i in ids if i in cond),
           "n_valid_pairs": n, "n_dropped": len(dropped),
           "n_failed_condition": sum(1 for i, w in dropped.items() if w.startswith("condition")),
           "n_failed_reference": sum(1 for i, w in dropped.items() if w.startswith("reference")),
           "dropped": dropped, "seed_mismatch_ids": seed_mismatch,
           "mean_mv": None, "sigma_mv": None, "max_abs_mv": None,
           "mean_ci_mv": None, "sigma_ci_mv": None, "confidence": confidence,
           "sigma_screen_mv": screen_mv, "min_valid_pairs": min_pairs, "verdict": "INCONCLUSIVE",
           "verdict_reason": None}
    if n:
        mean = math.fsum(vals) / n
        out.update(mean_mv=mean, max_abs_mv=max(abs(v) for v in vals))
    if n >= 2:
        sd = math.sqrt(math.fsum((v - mean) ** 2 for v in vals) / (n - 1))
        dof = n - 1
        tq = t_quantile(0.5 + confidence / 2.0, dof)
        half = tq * sd / math.sqrt(n)
        a = (1.0 - confidence) / 2.0
        lo = sd * math.sqrt(dof / chi2_quantile(1.0 - a, dof))
        hi = sd * math.sqrt(dof / chi2_quantile(a, dof))
        out.update(sigma_mv=sd, mean_ci_mv=[mean - half, mean + half], sigma_ci_mv=[lo, hi])
        if n < min_pairs:
            out["verdict_reason"] = f"only {n} valid pairs (< {min_pairs})"
        elif hi < screen_mv:
            out.update(verdict="PASS_SCREEN", verdict_reason=f"sigma upper bound {hi:.4f} < {screen_mv} mV")
        elif lo > screen_mv:
            out.update(verdict="FAIL_SCREEN", verdict_reason=f"sigma lower bound {lo:.4f} > {screen_mv} mV")
        else:
            out["verdict_reason"] = (f"sigma interval [{lo:.4f}, {hi:.4f}] mV contains the "
                                     f"{screen_mv} mV screen")
    else:
        out["verdict_reason"] = f"only {n} valid pairs"
    return out
