import unittest

from velella_ebb import Reader

RULE = {
    "purl": "pkg:generic/ghc",
    "vers": "vers:semver/>=9.2.0|<9.6.0-0",
    "event": "deprecated",
}


class SupportStatementTests(unittest.TestCase):
    def test_listed_line_keeps_its_verdict(self):
        result = Reader([RULE]).check("pkg:generic/ghc", "v9.8.2")
        self.assertEqual((result.verdict, result.reason), ("ok", None))
        self.assertEqual(result.support_statement["accessedAt"], "2026-12-29")

    def test_unlisted_line_is_unknown(self):
        for reader, purl, version in [
            (Reader([RULE]), "pkg:generic/ghc", "9.0.2"),
            (Reader([]), "pkg:generic/unreal-engine", "5.5"),
            (Reader([]), "pkg:chocolatey/unity", "2022.3"),
        ]:
            result = reader.check(purl, version)
            self.assertEqual(
                (result.verdict, result.reason), ("no-data", "support-not-stated")
            )
            self.assertTrue(result.support_statement["url"].startswith("https://"))

    def test_matched_rule_and_other_components_are_unchanged(self):
        matched = Reader([RULE]).check("pkg:generic/ghc", "9.4.8")
        self.assertEqual((matched.verdict, matched.support_statement), ("deprecated", None))
        other = Reader([]).check("pkg:npm/missing", "1.0.0")
        self.assertEqual((other.verdict, other.reason), ("no-data", None))
