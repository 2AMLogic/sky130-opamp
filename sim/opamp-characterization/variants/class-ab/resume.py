"""Submit the refused DR-020 measurements under PLAN.md's 2026-12-29 amendment.

    python3 resume.py submit [--stop-after EPOCH_S]

Replays the frozen requests of the three primary campaigns byte for byte, and builds the ICMR-aware
transients that depend on a fresh ICMR window as that window arrives. Each request is submitted once,
with one retry for a capacity or launch-credential refusal that launched nothing; an exhausted retry
stops all further submissions. Every attempt is logged in `sim/.work/.stage/class-ab-resume.json`,
so an interrupted run resumes without resubmitting anything.
"""

from __future__ import annotations

import argparse
import heapq
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "bin"))
import pvt_sweep as pvt  # noqa: E402  (bootstraps sim/lib on sys.path)

ARCHIVE = pvt.SNAPSHOT_DIR
STATE = pvt.REPO_ROOT / pvt.STAGE_REL / "class-ab-resume.json"
MAX_SUBMISSIONS, MAX_UNIT_ATTEMPTS = 114, 238
RETRY_CODES = ("batch_no_capacity", "batch_launch_credentials")
# lower runs first: the candidate's decision data ahead of the control's and the sink's
PRIORITY = {("candidate", "ac"): 0, ("canonical", "ac"): 1, ("candidate", "icmr"): 2, ("canonical", "icmr"): 3,
            ("candidate", "slew"): 4, ("canonical", "slew"): 5, ("sink", "icmr"): 6, ("sink", "slew"): 7}
FROZEN_SINK_SLEW = ("tran-sr-icmr-fs--40C-1.8V", "tran-sr-icmr-fs-125C-1.8V")


def kind_of(tag):
    return "ac" if tag.startswith("ac") else "slew" if tag.startswith("tran-sr") else "icmr"


def study():
    return json.loads((HERE / "records.json").read_text())


class Campaign:
    def __init__(self):
        STATE.parent.mkdir(parents=True, exist_ok=True)
        self.manifest = study()
        self.lock = threading.Condition()
        self.queue, self.active, self.stopped = [], 0, None
        if STATE.is_file():
            self.state = json.loads(STATE.read_text())
        else:
            self.state = {"duts": {}, "requests": {}}
            for dut in ("candidate", "canonical", "sink"):
                self.new_dut(dut)
            self.save()
        self.pdk = pvt.resolve_pdk()

    def new_dut(self, dut):
        """Reserve the new record id and freeze the DUT and the refused requests into its snapshot."""
        origin = self.manifest[dut]["records"][0]["id"]
        rid = pvt.allocate_record_id(pvt.RECORDS_DIR, pvt.git_sha(pvt.REPO_ROOT), extra_dirs=[ARCHIVE])
        snap = ARCHIVE / rid
        pvt.make_new_dir(snap)
        frozen = ARCHIVE / origin / "opamp_core.spice"
        source = {"candidate": HERE / "output-stage.spice", "canonical": pvt.DESIGN_NETLIST, "sink": frozen}[dut]
        if source.read_bytes() != frozen.read_bytes():
            source = frozen
        meta = pvt.dut_identity.capture_dut(source, snap, pvt.REPO_ROOT)
        assert meta["sha256"] == self.manifest[dut]["sha256"], dut
        self.state["duts"][dut] = {"record_id": rid, "origin": origin, "dut": meta}
        tags = [e["request"] for e in self.manifest["retries"]["refused"] if e["record"] == origin]
        for tag in tags:
            for suffix in ("request.json", "body.spice"):
                shutil.copyfile(ARCHIVE / origin / f"{tag}-{suffix}", snap / f"{tag}-{suffix}")
            self.add(dut, tag)

    def add(self, dut, tag):
        req = json.loads((ARCHIVE / self.state["duts"][dut]["record_id"] / f"{tag}-request.json").read_text())
        points = req["corners"]
        units = (len(points["process"]) * len(points["supply_v"]["vdd"]) * len(points["temperature_c"])
                 - len(req.get("exclude") or []) * len(points["temperature_c"]))
        self.state["requests"].setdefault(f"{dut}/{tag}", {"dut": dut, "tag": tag, "units": units,
                                                           "attempts": [], "status": "pending"})

    def save(self):
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2) + "\n")
        tmp.replace(STATE)

    def push(self, key):
        r = self.state["requests"][key]
        heapq.heappush(self.queue, (PRIORITY[r["dut"], kind_of(r["tag"])], key))
        self.lock.notify_all()

    def totals(self):
        attempts = [(r["units"], a) for r in self.state["requests"].values() for a in r["attempts"]]
        return len(attempts), sum(u for u, _ in attempts)

    def paths(self, key, attempt):
        r = self.state["requests"][key]
        rid = self.state["duts"][r["dut"]]["record_id"]
        log_dir = pvt.artifact_store.stage_dir(pvt.ARTIFACT_BENCH, rid)
        outdir = log_dir / (f"klt-{r['tag']}" + ("" if attempt == 0 else "-retry"))
        return ARCHIVE / rid / f"{r['tag']}-request.json", log_dir, outdir

    def attempt(self, key):
        """One `klt sim` invocation. Returns "done", "retry" or "stop"."""
        with self.lock:
            r = self.state["requests"][key]
            n = len(r["attempts"])
            count, units = self.totals()
            if count >= MAX_SUBMISSIONS or units + r["units"] > MAX_UNIT_ATTEMPTS:
                self.stopped = "amendment ceiling reached"
                return "stop"
            req_path, log_dir, outdir = self.paths(key, n)
            entry = {"outdir": outdir.name, "started": time.time()}
            r["attempts"].append(entry)
            r["status"] = "in_flight"
            self.save()
        print(f"{time.strftime('%T')} submit {key} attempt {n + 1} ({r['units']} units)", flush=True)
        report, text = None, ""
        try:
            report = pvt.run_klt_sim(req_path, outdir, "batch")
        except pvt.HarnessError as exc:
            text = f"{exc} {getattr(exc, 'stderr', '') or ''}"
        launched = any(outdir.glob("batch-receipt*.json"))
        error = (report or {}).get("error")
        if error:
            text = json.dumps(error)
        with self.lock:
            entry["wall_s"] = round(time.time() - entry["started"], 1)
            entry["launched"] = launched
            if report is not None:
                (outdir / "attempt-response.json").write_text(json.dumps(report, indent=2) + "\n")
            if report is not None and not error:
                r["status"], outcome = "answered", "done"
            else:
                code = (error or {}).get("code")
                if not code:
                    code = next((c for c in RETRY_CODES if c in text), None)
                    if pvt.CREDENTIAL_BLIP_MARKER in text:
                        code = "batch_launch_credentials"
                entry["code"], entry["error"] = code, " ".join(text.split())[:600]
                if code in RETRY_CODES and not launched and n == 0:
                    r["status"], outcome = "pending", "retry"
                else:
                    r["status"], outcome = "failed", "stop"
                    self.stopped = f"{key}: {code or 'ambiguous or unclassified failure'} on attempt {n + 1}"
            self.save()
        print(f"{time.strftime('%T')} {key}: {r['status']} {entry.get('code') or (report or {}).get('status')} "
              f"after {entry['wall_s']}s", flush=True)
        return outcome

    def follow_icmr(self, key):
        """Build the ICMR-aware transient of every usable point of one answered ICMR request."""
        r = self.state["requests"][key]
        dut, info = r["dut"], self.state["duts"][r["dut"]]
        report = json.loads((self.paths(key, len(r["attempts"]) - 1)[2] / "attempt-response.json").read_text())
        if not (report.get("environment") or {}).get("remote"):
            return
        corner = r["tag"].removeprefix("icmr-")
        vdd = pvt.VDD_BY_CORNER[corner]
        by_point = pvt._corner_values(report)
        rows = []
        for temp in pvt.DEFAULT_TEMPS_C:
            unit = by_point.get(pvt._report_key(corner, float(temp), vdd, by_supply=False))
            if unit is None or unit.get("status") not in ("pass", "fail") or any(
                    d.get("severity") == "error" for d in unit["diagnostics"]):
                continue
            try:
                rows.append(pvt.icmr_row(corner, float(temp), unit, vdd))
            except pvt.HarnessError as exc:
                print(f"{key} {temp}: {exc}", flush=True)
        config = pvt.CampaignConfig(dut_path=pvt.REPO_ROOT / info["dut"]["snapshot_path"])
        for (c, _, v), step in pvt.plan_icmr_steps(rows).items():
            temp = step["temp_c"]
            # the amendment leaves out the sink's measured, inconclusive FS / 27 C diagnostic
            if not step["usable"] or (dut == "sink" and (c, temp) == ("fs", 27)):
                continue
            with tempfile.TemporaryDirectory() as tmp:
                req, tag = pvt.build_klt_request("tran_sr_icmr", None, v, self.pdk, [c], [float(temp)], Path(tmp),
                                                 "batch", config=config, step=step)
                for path in (req, req.with_name(f"{tag}-body.spice")):
                    shutil.copyfile(path, ARCHIVE / info["record_id"] / path.name)
            with self.lock:
                self.add(dut, tag)
                self.save()
                self.push(f"{dut}/{tag}")

    def worker(self, stop_after):
        while True:
            with self.lock:
                while not self.queue and self.active and not self.stopped:
                    self.lock.wait()
                if self.stopped or not self.queue or time.time() > stop_after:
                    self.lock.notify_all()
                    return
                _, key = heapq.heappop(self.queue)
                self.active += 1
            try:
                outcome = self.attempt(key)
                if outcome == "retry":
                    outcome = self.attempt(key)
                if outcome == "done" and kind_of(self.state["requests"][key]["tag"]) == "icmr":
                    self.follow_icmr(key)
            except Exception as exc:  # lost configuration or artifact access: stop, keep the evidence
                self.stopped = f"{key}: {type(exc).__name__}: {exc}"
                raise
            finally:
                with self.lock:
                    self.active -= 1
                    self.lock.notify_all()

    def submit(self, stop_after):
        pvt.artifact_store.preflight()
        for key, r in self.state["requests"].items():
            if r["status"] == "pending":
                self.push(key)
            elif r["status"] == "in_flight":
                raise SystemExit(f"{key}: an earlier attempt was interrupted (ambiguous launch); not resubmitting")
        threads = [threading.Thread(target=self.worker, args=(stop_after,))
                   for _ in range(pvt.KLT_MAX_PARALLEL_SUBMITS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        count, units = self.totals()
        left = sorted(k for k, r in self.state["requests"].items() if r["status"] == "pending")
        print(f"submissions {count}, unit-attempts {units}, stopped: {self.stopped}, not submitted: {left}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("submit",))
    p.add_argument("--stop-after", type=float, default=float("inf"),
                   help="start no new request after this Unix time")
    args = p.parse_args()
    Campaign().submit(args.stop_after)


if __name__ == "__main__":
    main()
