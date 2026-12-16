"""Standard library only: python -m unittest discover -s site-crawler/tests"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chunking import body_lines, chunk_markdown, chunk_records, drop_repeats, drop_sections  # noqa: E402

PAGE = """# Some Track
Intro text.

## Description
### Hut A to Hut B
**Time:** 3 hr
### Hut B to Hut C
**Time:** 4 hr
## Fees
### Hut fees
$30
"""


class Chunking(unittest.TestCase):
    def test_sections_join_only_within_a_level_2_heading(self):
        chunks = chunk_markdown("Some Track", PAGE)
        self.assertEqual([c["heading"] for c in chunks], ["", "Description", "Fees > Hut fees"])
        self.assertEqual(chunks[1]["chunk"],
                         "# Some Track\n## Description\n### Hut A to Hut B\n**Time:** 3 hr\n\n"
                         "### Hut B to Hut C\n**Time:** 4 hr")

    def test_long_text_stays_in_limit_and_keeps_its_headings(self):
        body = "## Long\n" + "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(20))
        chunks = chunk_markdown("T", body, 1000)
        self.assertGreater(len(chunks), 3)
        for c in chunks:
            self.assertLessEqual(len(c["chunk"]), 1000)
            self.assertTrue(c["chunk"].startswith("# T\n## Long\n"))
        joined = " ".join(c["chunk"] for c in chunks)
        self.assertEqual(len(set(re.findall(r"Paragraph \d+", joined))), 20)

    def test_cut_table_repeats_its_header(self):
        table = "| Day | Tide |\n|---|---|\n" + "\n".join(f"| {i} | 07:07 |" for i in range(100))
        chunks = chunk_markdown("T", "## Tides\n" + table, 500)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertIn("| Day | Tide |\n|---|---|\n", c["chunk"])
            self.assertLessEqual(len(c["chunk"]), 500)

    def test_drop_sections_takes_subsections_and_stops_at_the_next_heading(self):
        body = "## Keep\na\n## Footer\nb\n### Below\nc\n## Contacts\nd"
        self.assertEqual(drop_sections(body, re.compile("^Footer$")), "## Keep\na\n## Contacts\nd")

    def test_repeats_are_dropped_from_the_page_above_only(self):
        def rec(url, body):
            return chunk_records("https://a/website-content/x.md", url, "T", "", "", body)
        pages = {
            "https://s/one/": rec("https://s/one/", "## Fees\n$30\n## Other\nonly here"),
            "https://s/one/fees/": rec("https://s/one/fees/", "## Introduction\nWhat it costs.\n$30"),
            "https://s/two/": rec("https://s/two/", "## Fees\n$30"),
        }
        self.assertEqual(drop_repeats(pages), 1)
        self.assertEqual([r["heading"] for r in pages["https://s/one/"]], ["Other"])
        self.assertEqual(len(pages["https://s/one/fees/"]), 1)
        self.assertEqual(len(pages["https://s/two/"]), 1)

    def test_body_lines_ignore_url_and_headings(self):
        self.assertEqual(body_lines("url: https://s/\n# A\n## B\nSame  text"), body_lines("# C\nsame text"))

    def test_every_chunk_names_its_page(self):
        for r in chunk_records("https://a/website-content/h/p.md", "https://h/p/", "T", "", "", PAGE):
            self.assertTrue(r["chunk"].startswith("url: https://h/p/\n# Some Track\n") or
                            r["chunk"].startswith("url: https://h/p/\n# T\n"))

    def test_ids_are_unique_and_valid_search_keys(self):
        records = chunk_records("https://a/website-content/h/p.md", "https://h/p/", "T", "", "", PAGE)
        ids = [r["chunk_id"] for r in records]
        self.assertEqual(len(set(ids)), len(ids))
        for i in ids:
            self.assertRegex(i, r"^[0-9a-f]+_[\w=-]+_pages_\d+$")


if __name__ == "__main__":
    unittest.main()
