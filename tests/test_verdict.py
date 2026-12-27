import unittest

from velella_ebb import Reader


def rule(event, vers="vers:semver/>=2.0.0|<3.0.0", **fields):
    return {"id": event, "purl": "pkg:npm/a", "vers": vers, "event": event, **fields}


class VerdictTests(unittest.TestCase):
    def test_words_match_the_typescript_package(self):
        reader = Reader([rule("end-of-support")])
        self.assertEqual(reader.check("pkg:npm/a", "v2.1.0").verdict, "unsupported")
        self.assertEqual(reader.check("pkg:npm/a", "3.0.0").verdict, "ok")
        self.assertEqual(reader.check("pkg:npm/b", "3.0.0").verdict, "no-data")
        self.assertIsNone(reader.check("pkg:npm/a", "invalid").verdict)

    def test_older_than_every_finished_line_has_no_data(self):
        reader = Reader([rule("end-of-life")])
        self.assertEqual(reader.check("pkg:npm/a", "1.0.0").verdict, "no-data")
        self.assertEqual(reader.check("pkg:npm/a", "1.0.0").status, "no-match")

    def test_extended_support_holds_back_end_of_life(self):
        reader = Reader(
            [rule("end-of-life"), rule("end-of-extended-support", deadline="2030-01-01")]
        )
        self.assertEqual(reader.check("pkg:npm/a", "2.0.0").verdict, "unsupported")
        later = reader.check("pkg:npm/a", "2.0.0", "2030-01-01", historical=False)
        self.assertEqual(later.verdict, "end-of-life")

    def test_symbol_rules_do_not_make_a_component_known(self):
        usage = [{"kind": "symbol", "symbol": "x"}]
        reader = Reader([rule("deprecated", usage=usage)])
        self.assertEqual(reader.check("pkg:npm/a", "2.0.0").verdict, "no-data")

    def test_every_published_scheme_orders_versions(self):
        for scheme, inside, outside in [
            ("gem", "6.1.0.rc1", "6.1.0"),
            ("maven", "2.5.0-alpha", "2.5.0.Final"),
            ("nuget", "5.0.0-beta1", "5.0.0"),
            ("composer", "v9.0.0-beta.1", "9.0.0"),
        ]:
            with self.subTest(scheme=scheme):
                bound = outside.removesuffix(".Final")
                reader = Reader([rule("deprecated", f"vers:{scheme}/<{bound}")])
                self.assertEqual(reader.check("pkg:npm/a", inside).verdict, "deprecated")
                self.assertEqual(reader.check("pkg:npm/a", outside).verdict, "ok")
        for scheme, older in [("deb", "0~rc1"), ("apk", "1.0_rc1"), ("rpm", "0.9~rc1")]:
            with self.subTest(scheme=scheme):
                reader = Reader([rule("end-of-life", f"vers:{scheme}/1.0")])
                self.assertEqual(reader.check("pkg:npm/a", older).verdict, "no-data")
