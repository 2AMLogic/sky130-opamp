"""Guard: every cited item 5 envelope's executed toolchain is pinned or declared.

Keyed on the worker-executed PDK stamp (`worker_environment.pdk`,
`stamp_scope == "executed"`), never a client-scope stamp or hash.

`klt signoff --attest 9 --check` hashes content, not pins, so an envelope run
on another toolchain passes it silently (issue #488, DR-021). PDK-free.
"""

import json
import unittest

from _paths import REPO


def executed_toolchain(env_path):
    """(stamp_sha256, stamp_text, ngspice) the worker executed, or Nones.

    Only `worker_environment.pdk` with `stamp_scope == "executed"` counts: a
    client-scope stamp or hash names the submitting host, not the worker that
    ran the deck, so it must not satisfy the guard.
    """
    env = json.loads(env_path.read_text())["environment"]
    pdk = (env.get("remote") or {}).get("worker_environment", {}).get("pdk", {})
    if pdk.get("stamp_scope") != "executed":
        return None, None, str(env["engine_version"])
    return pdk.get("stamp_sha256"), pdk.get("stamp_text"), str(env["engine_version"])


def undeclared(manifest, inventory, root=REPO):
    pins = inventory["pins"]
    declared = {}
    for ex in pins.get("exceptions", []):
        for ev in ex.get("evidence", []):
            declared[ev] = (
                ex["pdk"].get("stamp_sha256"),
                "open_pdks " + ex["pdk"]["revision"],
                str(ex["tools"]["ngspice"]),
            )
    pin_text = "open_pdks " + pins["pdk"]["revision"]
    pin_engine = str(pins["tools"]["ngspice"])
    bad = []
    for item in manifest["evidence"]["5"]:
        stamp, text, engine = executed_toolchain(root / item["file"])
        decl = declared.get(item["file"])
        pinned = stamp is not None and text == pin_text and engine == pin_engine
        matches = decl and stamp and (stamp, text, engine) == decl
        if not (pinned or matches):
            bad.append((item["file"], stamp, text, engine))
    return bad


class Item5ToolchainProvenance(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((REPO / "manifests/sky130-opamp.json").read_text())
        self.inventory = json.loads((REPO / "manifests/inventory/item9.json").read_text())

    def test_every_cited_envelope_is_pinned_or_declared(self):
        self.assertEqual(undeclared(self.manifest, self.inventory), [])

    def test_removing_the_exceptions_is_caught(self):
        inv = json.loads(json.dumps(self.inventory))
        inv["pins"]["exceptions"] = []
        self.assertGreater(len(undeclared(self.manifest, inv)), 0)

    def test_client_scope_stamp_does_not_satisfy_the_guard(self):
        import tempfile
        import pathlib

        src = self.manifest["evidence"]["5"][0]["file"]
        env = json.loads((REPO / src).read_text())
        env["environment"]["remote"]["worker_environment"]["pdk"]["stamp_scope"] = "client"
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            (root / src).parent.mkdir(parents=True)
            (root / src).write_text(json.dumps(env))
            manifest = {"evidence": {"5": [self.manifest["evidence"]["5"][0]]}}
            self.assertEqual(len(undeclared(manifest, self.inventory, root)), 1)


if __name__ == "__main__":
    unittest.main()
