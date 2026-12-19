import json
import unittest

from paths import FIXTURES as _FIXTURES

from velella_ebb import InvalidVersion, UnsupportedScheme, vers_contains

FIXTURES = _FIXTURES / "vers"


class VersionRangeTests(unittest.TestCase):
    def test_upstream_containment(self):
        for scheme in ("npm", "pypi"):
            file = FIXTURES / f"{scheme}_range_containment_test.json"
            for vector in json.loads(file.read_text())["tests"]:
                with self.subTest(vector=vector["description"]):
                    data = vector["input"]
                    self.assertEqual(
                        vers_contains(data["vers"], data["version"]),
                        vector["expected_output"],
                    )

    def test_semver_order_and_boundaries(self):
        self.assertTrue(vers_contains("vers:semver/>=1.0.0-rc.2|<1.0.0", "1.0.0-rc.10"))
        self.assertFalse(
            vers_contains("vers:semver/>=1.0.0-rc.2|<1.0.0", "1.0.0+build")
        )
        self.assertTrue(vers_contains("vers:semver/1.0.0", "v1.0.0+build"))
        self.assertFalse(vers_contains("vers:npm/<1.0.0|>=2.0.0", "1.5.0"))
        self.assertFalse(vers_contains("vers:npm/>=1.0.0|!=1.1.0|<2.0.0", "1.1.0"))

    def test_pep440_order(self):
        self.assertTrue(vers_contains("vers:pep440/>=1.0.dev1|<1.0a0", "1.0.dev2"))
        self.assertTrue(vers_contains("vers:pypi/>=1.0|<1.0.post1", "1.0+linux.2"))
        self.assertTrue(vers_contains("vers:pypi/1.0.post1", "v1.0-1"))
        self.assertTrue(vers_contains("vers:pypi/1.0", "1.0.0"))
        self.assertTrue(vers_contains("vers:pep440/>=1.0|<1%212.0", "1!1.0"))
        self.assertTrue(vers_contains("vers:pypi/>1.0+linux|<1.0+3", "1.0+2"))

    def test_invalid_is_distinct_from_unsupported(self):
        for expression, version in (
            ("vers:npm/*", "bad"),
            ("vers:semver/*", "1.0.0-01"),
        ):
            with self.assertRaises(InvalidVersion):
                vers_contains(expression, version)
        with self.assertRaises(UnsupportedScheme):
            vers_contains("vers:unknown/*", "1.0.0")
        with self.assertRaises(ValueError):
            vers_contains("vers:semver/>=1.0.0|<=1.0.0", "1.0.0")

    def test_published_ranges(self):
        for expression, version, expected in (
            ("vers:maven/>=9.0.0.Beta2|<=9.0.0.Beta3", "9.0.0.Beta3", True),
            ("vers:maven/>=9.0.0.Beta2|<=9.0.0.Beta3", "9.0.0", False),
            ("vers:nuget/>=1.0.0.14|<=1.8.13%2Bbuild", "1.0.0.9", False),
            ("vers:nuget/>=1.0.0.14|<=1.8.13%2Bbuild", "1.8.13", True),
            ("vers:composer/<13.0.0-0", "13.0.0", False),
            ("vers:intdot/>=9.6|<9.7", "9.6.1", True),
            ("vers:gem/2.17.1.1", "2.17.1", False),
            ("vers:cargo/*", "1.0.0", True),
            ("vers:golang/>=1.21.0", "v1.22.0", True),
        ):
            with self.subTest(expression=expression, version=version):
                self.assertEqual(vers_contains(expression, version), expected)
