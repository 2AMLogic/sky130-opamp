"""Guard: every cited item 5 envelope's executed toolchain is pinned or declared.

Keyed on the worker-executed PDK stamp (`worker_environment.pdk`,
`stamp_scope == "executed"`), never a client-scope stamp or hash.

`klt signoff --attest 9 --check` hashes content, not pins, so an envelope run
on another toolchain passes it silently (issue #488, DR-021). PDK-free.
"""

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

from _paths import REPO


def stamp_digest(stamp_text):
    return hashlib.sha256(stamp_text.encode()).hexdigest()


def executed_toolchain(env_path):
    """Return the worker-reported PDK and simulator identity, if recorded."""
    env = json.loads(env_path.read_text())["environment"]
    worker = (env.get("remote") or {}).get("worker_environment") or {}
    pdk = worker.get("pdk") or {}
    scope = pdk.get("stamp_scope")
    text = pdk.get("stamp_text")
    digest = pdk.get("stamp_sha256")
    if scope != "executed" or not text or digest != stamp_digest(text):
        return None

    engine = env.get("engine")
    version = str(env.get("engine_version"))
    simulator = worker.get("simulator") or {}
    if Path(simulator.get("requested_binary") or "").name != engine:
        return None
    # The worker's own probe must agree with the envelope summary on identity
    # and version; a disagreement means the executed simulator is unknown.
    banner = re.search(r"\b([A-Za-z][\w.]*)-(\d[\w.]*)\s*:", simulator.get("version_banner") or "")
    if not banner or (banner.group(1), banner.group(2)) != (engine, version):
        return None
    return pdk.get("variant"), text, scope, digest, engine, version


def undeclared(manifest, inventory, root=REPO):
    pins = inventory["pins"]
    pin_text = "open_pdks " + pins["pdk"]["revision"]
    pinned = (
        pins["pdk"]["name"], pin_text, "executed", stamp_digest(pin_text),
        "ngspice", str(pins["tools"]["ngspice"]),
    )
    declared = {}
    for exception in pins.get("exceptions", []):
        pdk = exception["pdk"]
        identity = (
            pdk["name"], "open_pdks " + pdk["revision"],
            pdk.get("stamp_scope"), pdk.get("stamp_sha256"),
            "ngspice", str(exception["tools"]["ngspice"]),
        )
        for path in exception["evidence"]:
            declared.setdefault(path, []).append(identity)

    bad = []
    for item in manifest["evidence"]["5"]:
        path = item["file"]
        observed = executed_toolchain(root / path)
        if observed != pinned and observed not in declared.get(path, []):
            bad.append((path, observed))
    return bad


class Item5ToolchainProvenance(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((REPO / "manifests/sky130-opamp.json").read_text())
        self.inventory = json.loads((REPO / "manifests/inventory/item9.json").read_text())

    def test_every_cited_envelope_is_pinned_or_declared(self):
        self.assertEqual(undeclared(self.manifest, self.inventory), [])

    def test_cmrr_spec_row_discloses_fleet_and_shipped_toolchains(self):
        spec = (REPO / "spec/target-spec.md").read_text()
        row = next(line for line in spec.splitlines() if line.startswith("| CMRR |"))
        pins = self.inventory["pins"]
        self.assertIn(pins["pdk"]["revision"][:8], row)
        self.assertIn(f"ngspice {pins['tools']['ngspice']}", row)
        self.assertIn("item5_pinned_reproduction", row)
        for citation in self.manifest["evidence"]["5"]:
            if "cmrr" in citation["rows"]:
                with self.subTest(envelope=citation["file"]):
                    _, stamp, _, _, engine, version = executed_toolchain(REPO / citation["file"])
                    self.assertIn(stamp.removeprefix("open_pdks ")[:8], row)
                    self.assertIn(f"{engine} {version}", row)

    def test_item5_signoff_discloses_each_toolchain_caveat(self):
        report = json.loads((REPO / "manifests/sky130-opamp.signoff.json").read_text())
        item5 = next(item for item in report["items"] if item["id"] == 5)
        gaps = item5["detail"]["declared_gaps"]
        disclosure = next(gap["gap"] for gap in gaps if gap["id"] == "item5_pinned_reproduction")
        for row in self.manifest["spec_rows"]["5"]:
            if "toolchain_caveat" in row:
                with self.subTest(row=row["id"]):
                    self.assertIn(row["id"], disclosure)
                    self.assertIn(row["toolchain_caveat"], disclosure)

class ToolchainGuardChecks(unittest.TestCase):
    PIN = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
    OFF_PIN = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
    ENVELOPE = "off-pin.klt.json"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = {"evidence": {"5": []}}
        self.exception = {
            "pdk": {
                "name": "sky130A",
                "revision": self.OFF_PIN,
                "stamp_sha256": stamp_digest(f"open_pdks {self.OFF_PIN}"),
                "stamp_scope": "executed",
            },
            "tools": {"ngspice": "47"},
            "evidence": [self.ENVELOPE],
        }
        self.inventory = {"pins": {
            "pdk": {"name": "sky130A", "revision": self.PIN},
            "tools": {"ngspice": "42"},
            "exceptions": [self.exception],
        }}

    def write_envelope(
        self, path, revision, version, *, variant="sky130A",
        scope="executed", engine="ngspice", worker_engine="ngspice",
        banner_engine=None, banner_version=None,
    ):
        stamp_text = f"open_pdks {revision}"
        pdk = {
            "variant": variant,
            "stamp_text": stamp_text,
            "stamp_sha256": hashlib.sha256(stamp_text.encode()).hexdigest(),
            "stamp_scope": scope,
        }
        banner = (
            f"** {banner_engine or engine}-{banner_version or version} : "
            "Circuit level simulation program"
        )
        worker = {"pdk": pdk, "simulator": {
            "requested_binary": worker_engine, "version_banner": banner,
        }}
        environment = {
            "engine": engine,
            "engine_version": version,
            "remote": {"worker_environment": worker},
        }
        (self.root / path).write_text(json.dumps({"environment": environment}))
        self.manifest["evidence"]["5"].append({"file": path})

    def check(self):
        return undeclared(self.manifest, self.inventory, self.root)

    def test_off_pin_envelope_requires_its_exception(self):
        self.write_envelope(self.ENVELOPE, self.OFF_PIN, "47")
        self.assertEqual(self.check(), [])
        self.inventory["pins"]["exceptions"] = []
        self.assertEqual([item[0] for item in self.check()], [self.ENVELOPE])

    def test_all_pinned_envelopes_need_no_exception(self):
        self.write_envelope("pinned-ac.klt.json", self.PIN, "42")
        self.write_envelope("pinned-slew.klt.json", self.PIN, "42")
        self.inventory["pins"]["exceptions"] = []
        self.assertEqual(self.check(), [])

    def test_wrong_toolchain_identity_is_rejected_for_pins_and_exceptions(self):
        mutations = (
            {"variant": "sky130B"},
            {"engine": "other-spice", "worker_engine": "other-spice"},
            {"worker_engine": "other-spice"},
            {"scope": "client"},
            {"scope": None},
            {"banner_version": "46"},
            {"banner_engine": "xyce"},
        )
        for revision, version in ((self.PIN, "42"), (self.OFF_PIN, "47")):
            for mutation in mutations:
                with self.subTest(revision=revision, mutation=mutation):
                    self.manifest["evidence"]["5"].clear()
                    self.write_envelope(self.ENVELOPE, revision, version, **mutation)
                    self.assertEqual([item[0] for item in self.check()], [self.ENVELOPE])

    def test_missing_worker_banner_is_rejected(self):
        self.write_envelope(self.ENVELOPE, self.OFF_PIN, "47")
        path = self.root / self.ENVELOPE
        data = json.loads(path.read_text())
        del data["environment"]["remote"]["worker_environment"]["simulator"]["version_banner"]
        path.write_text(json.dumps(data))
        self.assertEqual([item[0] for item in self.check()], [self.ENVELOPE])

    def test_exception_requires_declared_executed_scope(self):
        self.write_envelope(self.ENVELOPE, self.OFF_PIN, "47")
        self.exception["pdk"]["stamp_scope"] = "client"
        self.assertEqual([item[0] for item in self.check()], [self.ENVELOPE])


if __name__ == "__main__":
    unittest.main()
