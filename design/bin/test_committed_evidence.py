"""Live evidence test run by check_ci.py after the cited envelopes exist.

Item 10 runs unittest discovery in tests/ when producing its own envelope.
Keep this test beside the checker so generation can start with a stale envelope.
"""
import unittest

import generic_evidence_check as gec


class CommittedEvidenceTests(unittest.TestCase):
    def test_committed_generic_evidence_is_fresh(self):
        _, verified, failures = gec.check_manifest(gec.DEFAULT_MANIFEST, gec.REPO)
        self.assertEqual(failures, [])
        inventory = "manifests/inventory/item10.json"
        digest = gec.sha256_prefixed(gec.REPO / inventory)
        self.assertIn(f"item 10: OK {inventory} -> {digest}", verified)


if __name__ == "__main__":
    unittest.main()
