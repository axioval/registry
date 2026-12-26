"""What the index does without the network."""

import sys
import unittest
from pathlib import Path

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

    def test_an_archive_needs_an_https_address(self) -> None:
        with self.assertRaises(index.Refused):
            index.download("http://example.org/x.mcs", Path("/nonexistent"))


if __name__ == "__main__":
    unittest.main()
