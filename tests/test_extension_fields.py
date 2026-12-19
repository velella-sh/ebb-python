import json
import unittest

from paths import FIXTURES, VECTORS

from velella_ebb import Reader


class ExtensionFieldsTests(unittest.TestCase):
    def test_vectors(self):
        asset = VECTORS / "extension-fields.json"
        vectors = json.loads(
            (asset if asset.is_file() else FIXTURES / asset.name).read_text()
        )
        self.assertEqual(len(vectors), 3)
        for vector in vectors:
            with self.subTest(vector=vector["id"]):
                query = vector["query"]
                result = Reader(vector["rules"]).check(
                    query["purl"], query["version"], query["asOf"], historical=False
                )
                self.assertEqual(
                    {
                        "status": result.status,
                        "event": result.event,
                        "deadline": result.deadline,
                        "matchedRuleIds": [rule["id"] for rule in result.matched_rules],
                    },
                    vector["expected"],
                )

    def test_legacy_and_dual_written_rules(self):
        rule = {
            "purl": "pkg:npm/%40org/lib",
            "vers": "vers:npm/*",
            "event": "end-of-life",
            "deadline": "2025-12-31",
            "x-npm": {"package": "wrong"},
            "x-release-line-deadlines": {"1": "2020-01-01"},
            "x-custom": {"endOfLifeMonth": "2020-01"},
            "x-ruby": {"estimated": True},
            "x-ical": {"sequence": 7},
        }
        old = Reader([rule]).check(rule["purl"], "1.5.0").matched_rules[0]
        self.assertEqual(old["package"], "@org/lib")
        self.assertEqual(old["deadline"], "2020-01-01")
        self.assertEqual(old["endOfLifeMonth"], "2020-01")
        self.assertIs(old["estimated"], True)
        self.assertEqual(old["calendarSequence"], 7)
        self.assertNotIn("package", rule)
        self.assertNotIn("releaseLineDeadlines", rule)

        rule.update(
            releaseLineDeadlines={"1": "2025-01-01", "1.5": "2024-01-01"},
            estimated=False,
            calendarSequence=0,
            endOfLifeMonth="2024-01",
        )
        reader = Reader([rule])
        match = reader.check(rule["purl"], "1.5.0").matched_rules[0]
        self.assertEqual(match["deadline"], "2024-01-01")
        self.assertEqual(match["endOfLifeMonth"], "2024-01")
        self.assertIs(match["estimated"], False)
        self.assertEqual(match["calendarSequence"], 0)
        self.assertEqual(reader.check(rule["purl"], "1.6.0").deadline, "2025-01-01")
        self.assertIsNone(reader.check(rule["purl"], "2.0.0").deadline)
        rule["x-usage"] = {"scope": "source"}
        self.assertEqual(Reader([rule]).check(rule["purl"], "1.5.0").status, "no-match")

    def test_derived_names(self):
        for purl, ecosystem, package, action in [
            ("pkg:pub/my%5Flib", "dart", "my_lib", None),
            (
                "pkg:github/actions/check%6Fut",
                "github-actions",
                None,
                "actions/checkout",
            ),
            ("pkg:github/python/cpython", "python", None, None),
        ]:
            rule = {
                "purl": purl,
                "ecosystem": ecosystem,
                "vers": "vers:npm/*",
                "event": "deprecated",
            }
            match = Reader([rule]).check(purl, "1.0.0").matched_rules[0]
            self.assertEqual(match.get("package"), package)
            self.assertEqual(match.get("action"), action)
