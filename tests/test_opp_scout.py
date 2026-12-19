from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from opp_scout.calendar_export import build_ics
from opp_scout.cli import main as cli_main
from opp_scout.db import (
    run_named_query,
    search_opportunities,
    seed_demo_data,
    set_bookmark,
    upsert_opportunity,
)
from opp_scout.ingestor import detect_uk_location, parse_rss_xml
from opp_scout.notify import format_digest


class TestOppScout(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_opps.db"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_seed_and_fts5_search(self) -> None:
        count = seed_demo_data(self.db_path)
        self.assertGreaterEqual(count, 6)

        results = search_opportunities(query="python sql", db_path=self.db_path)
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0]["currency"], "GBP")

        grants = search_opportunities(category="grant", db_path=self.db_path)
        self.assertEqual(len(grants), 1)
        self.assertEqual(grants[0]["category"], "grant")

    def test_deduplication_via_fingerprint(self) -> None:
        deadline = (date.today() + timedelta(days=20)).isoformat()
        rec = {
            "title": "UK SQL Builders Grant",
            "organization": "OpenDB UK",
            "category": "grant",
            "prize_amount": 5000,
            "currency": "GBP",
            "location": "London, UK",
            "deadline_date": deadline,
            "url": "https://example.org/uk-sqldb-grant",
            "tags": ["uk", "sql", "python"],
        }
        id1 = upsert_opportunity(rec, db_path=self.db_path)
        rec["prize_amount"] = 7500
        id2 = upsert_opportunity(rec, db_path=self.db_path)
        self.assertEqual(id1, id2)

        rows = search_opportunities(query="OpenDB", db_path=self.db_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["prize_amount"], 7500.0)

    def test_uk_rss_filtering_location_and_discord_digest(self) -> None:
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Sample</title>
        <item>
            <title>Manchester Open Source AI Sprint (£12,000 in prizes)</title>
            <link>https://example.org/mcr-ai-sprint</link>
            <description>Build local Python tools in Manchester, UK for £12,000.</description>
            <pubDate>Mon, 20 Dec 2027 12:00:00 GMT</pubDate>
        </item>
        <item>
            <title>US Citizens Only Local Fair</title>
            <link>https://example.org/us-only</link>
            <description>Open to US citizens only in Ohio.</description>
            <pubDate>Mon, 20 Dec 2027 12:00:00 GMT</pubDate>
        </item>
        <item>
            <title>UK Engineering Biology &amp; Clinical Brain Research Grant</title>
            <link>https://example.org/uk-bio-grant</link>
            <description>UKRI life sciences grant for therapeutic brain disorder biology.</description>
            <pubDate>Mon, 20 Dec 2027 12:00:00 GMT</pubDate>
        </item>
        </channel></rss>"""
        parsed = parse_rss_xml(sample_rss, default_category="grant", default_org="UKFeed", uk_only=True, cs_only=True)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["prize_amount"], 12000.0)
        self.assertEqual(parsed[0]["currency"], "GBP")
        self.assertEqual(parsed[0]["location"], "Manchester, UK")
        self.assertEqual(detect_uk_location("Hackathon in Northampton"), "Northampton, UK")

        opp_id = upsert_opportunity(parsed[0], db_path=self.db_path)
        set_bookmark(opp_id, status="in_progress", db_path=self.db_path)

        pipeline = run_named_query("saved_pipeline", self.db_path)
        self.assertEqual(len(pipeline), 1)

        digest = format_digest(search_opportunities(db_path=self.db_path))
        self.assertIn("Location: Manchester, UK", digest)
        self.assertIn("£12,000", digest)

        ics_text = build_ics(pipeline)
        self.assertIn("BEGIN:VCALENDAR", ics_text)
        self.assertIn("Manchester Open Source AI Sprint", ics_text)

    def test_cli_export_ics_and_csv(self) -> None:
        seed_demo_data(self.db_path)
        out_ics = Path(self.tmp.name) / "deadlines.ics"
        out_csv = Path(self.tmp.name) / "opps.csv"
        self.assertEqual(cli_main(["--db", str(self.db_path), "export-ics", "--out", str(out_ics)]), 0)
        self.assertEqual(cli_main(["--db", str(self.db_path), "export-csv", "--out", str(out_csv)]), 0)
        self.assertIn("BEGIN:VEVENT", out_ics.read_text(encoding="utf-8"))
        self.assertIn("London Open Data", out_csv.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
