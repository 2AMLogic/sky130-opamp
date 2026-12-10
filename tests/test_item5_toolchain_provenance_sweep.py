"""Guard: every cited item 5 envelope's executed toolchain is pinned or declared.

`klt signoff --attest 9 --check` hashes content, not pins, so an envelope run
on another toolchain passes it silently (issue #488, DR-021). PDK-free.
"""

import json
import re
import unittest

from _paths import REPO

STAMP = re.compile(r"open_pdks ([0-9a-f]{40})")


def executed_toolchain(env_path):
    text = env_path.read_text()
    revs = set(STAMP.findall(text))
    engine = str(json.loads(text)["environment"]["engine_version"])
    return revs, engine


def undeclared(manifest, inventory, root=REPO):
    pins = inventory["pins"]
    declared = {}
    for ex in pins.get("exceptions", []):
        for ev in ex.get("evidence", []):
            declared[ev] = (ex["pdk"]["revision"], str(ex["tools"]["ngspice"]))
    pin = (pins["pdk"]["revision"], str(pins["tools"]["ngspice"]))
    bad = []
    for item in manifest["evidence"]["5"]:
        revs, engine = executed_toolchain(root / item["file"])
        for allowed in (pin, declared.get(item["file"])):
            if allowed and revs == {allowed[0]} and engine == allowed[1]:
                break
        else:
            bad.append((item["file"], sorted(revs), engine))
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
        self.assertEqual(
            len(undeclared(self.manifest, inv)), len(self.manifest["evidence"]["5"])
        )


if __name__ == "__main__":
    unittest.main()
