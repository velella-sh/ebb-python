"""Run the extracted scale profile or the verified weekly CLI comparison."""

import json
import os
import unittest
from pathlib import Path
from time import perf_counter

from velella_ebb import load


class Parity(unittest.TestCase):
    @unittest.skipUnless(os.getenv("EBB_SCALE_DIR"), "requires scale profile")
    def test_scale(self):
        directory = Path(os.environ["EBB_SCALE_DIR"])
        profile = json.loads((directory / "vectors.json").read_bytes())
        self.assertEqual(profile["profile"], "ebb.scale.v1")
        self.assertEqual(profile["rules"], 100000)
        self.assertEqual(len(profile["vectors"]), 1000)
        start = perf_counter()
        readers = {}
        total = count = 0
        for path in sorted(directory.glob("*.json")):
            if path.name == "vectors.json":
                continue
            readers[path.stem] = reader = load(path)
            total += path.stat().st_size
            count += sum(map(len, reader._index.values()))
        self.assertEqual(count, profile["rules"])
        print(f"load and index {total} bytes: {perf_counter() - start:.4f}s")
        self.compare(readers, profile["vectors"])

    @unittest.skipUnless(os.getenv("EBB_VERIFIED_BUNDLE"), "requires verified release")
    def test_published(self):
        path = os.environ["EBB_VERIFIED_BUNDLE"]
        self.compare(
            {None: load(path)}, json.loads(Path(path + ".samples").read_bytes())
        )

    def compare(self, readers, samples):
        self.assertTrue(samples)
        start = perf_counter()
        for sample in samples:
            with self.subTest(sample=sample["id"]):
                query = sample["query"]
                result = readers[sample.get("ecosystem")].check(
                    query["purl"], query["version"]
                )
                self.assertEqual(
                    {
                        "status": result.status,
                        "event": result.event,
                        "deadline": result.deadline,
                        "matchedRuleIds": [r["id"] for r in result.matched_rules],
                    },
                    sample["expected"],
                )
        print(f"{len(samples)} checks: {perf_counter() - start:.4f}s")
