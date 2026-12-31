"""What the index does without the network."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import index


class IndexTests(unittest.TestCase):
    def test_versions_are_ordered_as_semantic_versions(self) -> None:
        order = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-rc.2", "1.0.0-rc.11",
                 "1.0.0", "1.2.0", "1.10.0"]
        found = sorted(({"version": v} for v in reversed(order)), key=index.order)
        self.assertEqual([entry["version"] for entry in found], order)

    def test_two_ids_never_share_a_place(self) -> None:
        self.assertNotEqual(index.place("a:b/c", "1.0.0"), index.place("a:b-c", "1.0.0"))
        self.assertEqual(index.place("a:/../../x", "1.0.0").parents[1], index.PACKAGES)

    def test_a_page_shows_text_and_never_markup_of_an_entry(self) -> None:
        entry = {
            "id": "x:<b>", "version": "1.0.0", "kind": "ruleset", "schemaVersion": "0.2.0",
            "name": {"default": "<script>", "translations": {"de": "Wände"}},
            "url": 'https://example.org/"x', "sha256": "0" * 64,
        }
        page = index.page("en", [entry])
        self.assertNotIn("<script>", page)
        self.assertNotIn("<b>", page)
        self.assertNotIn('/"x', page)
        self.assertIn("Wände", index.page("de", [entry]))

    def test_a_new_entry_is_tested_with_the_newest_mappings_and_keeps_them(self) -> None:
        def pin(version: str) -> dict[str, str]:
            return {"id": "x:map", "version": version, "digest": "sha256:" + version}

        listed = [{"version": v, "definitions": [pin(v)]} for v in ("1.10.0", "1.2.0")]
        listed.append({"version": "9.0.0"})  # a rule set that carries none
        tests = [{"mappings": ["x:map", "x:own"]}, {}]
        with mock.patch.object(index, "entries", return_value=listed):
            self.assertEqual(index.mappings(tests, {"x:own"}, None), [pin("1.10.0")])
            self.assertEqual(index.mappings(tests, {"x:own"}, [pin("1.2.0")]), [pin("1.2.0")])
            with self.assertRaises(index.Refused):
                index.mappings(tests, {"x:own"}, [])
            with self.assertRaises(index.Refused):
                index.mappings(tests, set(), None)

    def test_an_archive_needs_an_https_address(self) -> None:
        with self.assertRaises(index.Refused):
            index.download("http://example.org/x.mcs", Path("/nonexistent"))


if __name__ == "__main__":
    unittest.main()
