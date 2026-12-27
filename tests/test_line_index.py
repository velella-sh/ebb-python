import base64
import json
import unittest
from dataclasses import asdict

from paths import ROOT

from velella_ebb import open_line_index

VECTORS = json.loads((ROOT / "tests/fixtures/line-index.json").read_text(encoding="utf-8"))


class LineIndexVectors(unittest.TestCase):
    def test_valid_files_give_the_same_answers(self):
        for case in VECTORS["files"]:
            index = open_line_index(base64.b64decode(case["file"]))
            for query in VECTORS["queries"]:
                with self.subTest(file=case["name"], purl=query["purl"]):
                    states = [asdict(state) for state in index.lookup(query["purl"])]
                    self.assertEqual(states, query["states"])

    def test_corrupt_and_truncated_files_are_rejected(self):
        for case in VECTORS["reject"]:
            with self.subTest(case["name"]), self.assertRaisesRegex(ValueError, "line index"):
                open_line_index(base64.b64decode(case["file"])).lookup(case["purl"])
