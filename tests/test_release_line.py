import json
import tempfile
import unittest
from pathlib import Path

from paths import VECTORS

from velella_ebb import Reader, load


def vectors(name):
    cases = json.loads((VECTORS / name).read_text())
    return [case for case in cases if "release-line" in case["id"]]


class ReleaseLineTests(unittest.TestCase):
    def test_loader_vectors(self):
        cases = vectors("producer.json")
        self.assertEqual(len(cases), 5)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            for case in cases:
                with self.subTest(vector=case["id"]):
                    path.write_text(json.dumps(case["document"]))
                    if case["expected"]["status"] == "valid":
                        load(path)
                    else:
                        with self.assertRaises(ValueError):
                            load(path)

    def test_metadata_preserves_verdict(self):
        [case] = vectors("requirements.json")
        query = case["query"]
        rule = dict(case["rules"][0])

        def check():
            return Reader([rule]).check(query["purl"], query["version"], query["asOf"])

        with_fields = check()
        match = with_fields.matched_rules[0]
        self.assertEqual(match["releaseDate"], "2025-10-28")
        self.assertIs(match["lts"], True)
        self.assertEqual(match["id"], case["expected"]["matches"][0]["ruleId"])
        del rule["releaseDate"], rule["lts"]
        without = check()
        for field in ("status", "event", "deadline"):
            self.assertEqual(getattr(with_fields, field), getattr(without, field))
