import datetime
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import fetch_trends as ft  # noqa: E402


FIXED_NOW = datetime.datetime(2026, 12, 28, 6, 40, 0, tzinfo=datetime.timezone.utc)


def _sample_regions_cfg():
    return {
        "regions": [
            {"code": "NL", "country_name": "Netherlands", "flag": "🇳🇱", "language": "nl"},
            {"code": "US", "country_name": "United States", "flag": "🇺🇸", "language": "en"},
            {"code": "GB", "country_name": "United Kingdom", "flag": "🇬🇧", "language": "en"},
            {"code": "UG", "country_name": "Uganda", "flag": "🇺🇬", "language": "en"},
        ]
    }


def _sample_articles(count=6):
    articles = []
    for i in range(1, count + 1):
        dt = FIXED_NOW - datetime.timedelta(days=i)
        region = "GLOBAL"
        if i == count - 1:
            region = "NL"
        elif i == count:
            region = "UG"
        articles.append(
            {
                "id": f"a{i}",
                "title": f"Article {i} Short-Form Insight",
                "url": f"https://publisher.example/post-{i}",
                "published_dt": dt,
                "published": dt.strftime("%Y-%m-%d"),
                "source": "Test Feed",
                "region": region,
                "excerpt": f"Summary {i}",
            }
        )
    return articles


def _valid_model_output(article_ids_override=None):
    aids = article_ids_override or ["a1", "a2", "a3"]
    return {
        "global": {
            "summary": "Short-form creators are leaning into faster proof-first hooks.",
            "formats": [
                {
                    "title": f"Format {idx}",
                    "platforms": ["TikTok", "Reels"],
                    "hook_example": f"Open fast on point {idx}.",
                    "why_it_works": f"Keeps viewers past second three ({idx}).",
                    "best_verticals": ["Retail", "Apps"],
                    "shot_idea": f"Shoot a 20-second phone clip for format {idx}.",
                    "article_ids": [aids[(idx - 1) % len(aids)]],
                }
                for idx in range(1, 5)
            ],
            "editing_shift": {
                "title": "Natural Lighting Shift",
                "description": "Less synthetic polish, more natural daylight.",
                "article_ids": [aids[0]],
            },
        },
        "regions": {
            "NL": {
                "takeaways": [
                    {
                        "angle": "Dutch Utility Angle",
                        "why_local_now": "Grounded in Dutch marketing coverage.",
                        "shot_idea": "Record a 20s handheld kitchen test.",
                        "basis": "local_signal",
                        "article_ids": ["a5"],
                    }
                ]
            },
            "US": {
                "takeaways": [
                    {
                        "angle": "US Hook Adaptation",
                        "why_local_now": "Adapted from global evidence.",
                        "shot_idea": "Record a 15s side-by-side comparison.",
                        "basis": "global_adaptation",
                        "article_ids": [aids[1]],
                    }
                ]
            },
            "GB": {
                "takeaways": [
                    {
                        "angle": "UK Practical Demo",
                        "why_local_now": "Adapted from global evidence.",
                        "shot_idea": "Film a 20s commute test.",
                        "basis": "global_adaptation",
                        "article_ids": [aids[2]],
                    }
                ]
            },
            "UG": {
                "takeaways": [
                    {
                        "angle": "Uganda Peer Discovery",
                        "why_local_now": "Backed by local Ugandan coverage.",
                        "shot_idea": "Film a 20s handheld peer recommendation clip.",
                        "basis": "local_signal",
                        "article_ids": ["a6"],
                    }
                ]
            },
        },
    }


class TestFeedParsingAndFiltering(unittest.TestCase):
    def test_parse_rss_and_atom_feeds(self):
        rss = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Test RSS</title>
            <item>
              <title>Reels &amp; Shorts Hooks</title>
              <link>https://blog.example/reels-hooks?utm_source=rss</link>
              <pubDate>Sat, 26 Dec 2026 10:00:00 GMT</pubDate>
              <description>&lt;p&gt;Lead with proof.&lt;/p&gt;</description>
            </item>
            <item>
              <title>Bad Javascript Scheme</title>
              <link>javascript:alert(1)</link>
              <pubDate>Sat, 26 Dec 2026 10:00:00 GMT</pubDate>
            </item>
          </channel>
        </rss>"""

        atom = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <title>Test Atom</title>
          <entry>
            <title>Creator Pacing Report</title>
            <link rel="self" href="https://atom.example/feed"/>
            <link rel="alternate" href="https://atom.example/pacing-report"/>
            <published>2026-12-25T09:30:00Z</published>
            <summary>Short cuts keep retention high.</summary>
          </entry>
        </feed>"""

        rss_items = ft.parse_feed_xml(rss, "Test RSS")
        atom_items = ft.parse_feed_xml(atom, "Test Atom")

        self.assertEqual(len(rss_items), 1)
        self.assertEqual(rss_items[0]["title"], "Reels & Shorts Hooks")
        self.assertEqual(rss_items[0]["published"], "2026-12-26")
        self.assertEqual(rss_items[0]["excerpt"], "Lead with proof.")

        self.assertEqual(len(atom_items), 1)
        self.assertEqual(atom_items[0]["url"], "https://atom.example/pacing-report")
        self.assertEqual(atom_items[0]["published"], "2026-12-25")

    def test_date_filtering_dedup_and_dead_feed_tolerance(self):
        good_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item><title>Recent 1</title><link>https://a.example/1?utm_source=x</link><pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate></item>
          <item><title>Recent 1 Duplicate</title><link>https://a.example/1/</link><pubDate>Sun, 27 Dec 2026 11:00:00 GMT</pubDate></item>
          <item><title>Recent 2</title><link>https://a.example/2</link><pubDate>Fri, 25 Dec 2026 12:00:00 GMT</pubDate></item>
          <item><title>Recent 3</title><link>https://a.example/3</link><pubDate>Wed, 23 Dec 2026 12:00:00 GMT</pubDate></item>
          <item><title>Recent 4</title><link>https://a.example/4</link><pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item>
          <item><title>Recent 5</title><link>https://a.example/5</link><pubDate>Tue, 15 Dec 2026 12:00:00 GMT</pubDate></item>
          <item><title>Too Old</title><link>https://a.example/old</link><pubDate>Thu, 10 Dec 2026 12:00:00 GMT</pubDate></item>
        </channel></rss>""".encode("utf-8")

        sources_cfg = {
            "feeds": [
                {"name": "Dead Feed", "url": "https://dead.example/rss"},
                {"name": "Good Feed", "url": "https://good.example/rss"},
            ]
        }

        def fake_fetch(url):
            if "dead" in url:
                raise TimeoutError("feed unreachable")
            return good_rss

        articles = ft.fetch_articles(sources_cfg, now_utc=FIXED_NOW, fetcher=fake_fetch)
        self.assertEqual(len(articles), 5)
        self.assertEqual([a["id"] for a in articles], ["a1", "a2", "a3", "a4", "a5"])
        self.assertTrue(all("Too Old" not in a["title"] for a in articles))

    def test_fewer_than_five_recent_articles_fails(self):
        tiny_rss = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item><title>Only One</title><link>https://a.example/1</link><pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate></item>
        </channel></rss>"""
        sources_cfg = {"feeds": [{"name": "Tiny", "url": "https://tiny.example/rss"}]}
        with self.assertRaises(ft.PipelineError):
            ft.fetch_articles(sources_cfg, now_utc=FIXED_NOW, fetcher=lambda _: tiny_rss)


class TestValidationUnknownIDsAndRetries(unittest.TestCase):
    def test_unknown_evidence_ids_are_dropped_and_basis_downgraded(self):
        articles = _sample_articles(6)
        articles_by_id = {a["id"]: a for a in articles}
        raw = _valid_model_output()
        # Add an unsupported format citing only unknown IDs -> must be dropped
        raw["global"]["formats"].append(
            {
                "title": "Hallucinated Format",
                "platforms": ["TikTok"],
                "hook_example": "Fake hook",
                "why_it_works": "Fake reason",
                "best_verticals": ["Travel"],
                "shot_idea": "Fake shot",
                "article_ids": ["a999"],
            }
        )
        # Mix a valid + unknown ID on format 0 -> unknown must disappear
        raw["global"]["formats"][0]["article_ids"] = ["a1", "a404"]
        # Editing shift cites only unknown ID -> must become None
        raw["global"]["editing_shift"]["article_ids"] = ["a888"]
        # US takeaway claims local_signal with only a global article -> downgraded
        raw["regions"]["US"]["takeaways"][0]["basis"] = "local_signal"

        brief = ft.validate_and_resolve_brief(
            raw_output=raw,
            articles_by_id=articles_by_id,
            regions_cfg=_sample_regions_cfg(),
            generated_at="2026-12-28T06:40:00Z",
            date_str="2026-12-28",
            date_label="Monday, December 28, 2026",
            model_name="gemini-3.8-flash",
        )

        self.assertEqual(len(brief["global"]["formats"]), 4)
        self.assertEqual(len(brief["global"]["formats"][0]["sources"]), 1)
        self.assertEqual(brief["global"]["formats"][0]["sources"][0]["url"], "https://publisher.example/post-1")
        self.assertIsNone(brief["global"]["editing_shift"])
        self.assertEqual(brief["regions"]["NL"]["takeaways"][0]["basis"], "local_signal")
        self.assertEqual(brief["regions"]["US"]["takeaways"][0]["basis"], "global_adaptation")
        self.assertEqual(brief["regions"]["UG"]["takeaways"][0]["basis"], "local_signal")

    def test_invalid_platform_or_url_in_prose_fails_validation(self):
        articles_by_id = {a["id"]: a for a in _sample_articles(6)}
        raw = _valid_model_output()
        raw["global"]["formats"][0]["platforms"] = ["Snapchat"]
        with self.assertRaises(ft.ValidationError):
            ft.validate_and_resolve_brief(
                raw, articles_by_id, _sample_regions_cfg(),
                "2026-12-28T06:40:00Z", "2026-12-28", "Monday, December 28, 2026", "gemini-3.8-flash"
            )

        raw2 = _valid_model_output()
        raw2["global"]["summary"] = "Check https://hallucinated.example/link for details."
        with self.assertRaises(ft.ValidationError):
            ft.validate_and_resolve_brief(
                raw2, articles_by_id, _sample_regions_cfg(),
                "2026-12-28T06:40:00Z", "2026-12-28", "Monday, December 28, 2026", "gemini-3.8-flash"
            )

    def test_malformed_model_output_retries_then_leaves_old_data_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            briefs_dir = data_dir / "briefs"
            briefs_dir.mkdir(parents=True)
            sentinel = {"date": "2026-12-25", "sentinel": "preserve-me"}
            (data_dir / "latest.json").write_text(json.dumps(sentinel), encoding="utf-8")
            (briefs_dir / "2026-12-25.json").write_text(json.dumps(sentinel), encoding="utf-8")

            articles_by_id = {a["id"]: a for a in _sample_articles(6)}
            attempts = []

            def broken_model(_feedback):
                attempts.append(1)
                return {"global": {"summary": "broken", "formats": []}}

            with self.assertRaises(ft.PipelineError):
                ft.synthesize_brief_with_retries(
                    synthesize_fn=broken_model,
                    articles_by_id=articles_by_id,
                    regions_cfg=_sample_regions_cfg(),
                    generated_at="2026-12-28T06:40:00Z",
                    date_str="2026-12-28",
                    date_label="Monday, December 28, 2026",
                    model_name="gemini-3.8-flash",
                    max_retries=3,
                    backoff_seconds=(0.0, 0.0, 0.0),
                    sleep_fn=lambda _: None,
                )

            self.assertEqual(len(attempts), 4)
            self.assertEqual(
                json.loads((data_dir / "latest.json").read_text(encoding="utf-8")),
                sentinel,
            )
            self.assertTrue((briefs_dir / "2026-12-25.json").exists())


class TestArchiveTrimmingAndDryRun(unittest.TestCase):
    def test_archive_trims_to_30_newest_and_deletes_older_briefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            site_data_dir = root / "site" / "data"
            start_day = datetime.date(2026, 11, 20)

            for offset in range(32):
                d = start_day + datetime.timedelta(days=offset)
                d_str = d.strftime("%Y-%m-%d")
                brief = {
                    "generated_at": f"{d_str}T06:40:00Z",
                    "date": d_str,
                    "date_label": d.strftime("%A, %B %d, %Y"),
                    "model": "gemini-3.8-flash",
                    "global": {
                        "summary": f"Summary for {d_str}",
                        "formats": [{"title": "F1", "platforms": ["TikTok"]}],
                        "editing_shift": None,
                    },
                    "regions": {},
                }
                ft.save_outputs(brief, data_dir=data_dir, site_data_dir=site_data_dir, max_archive=30)

            # Re-run on the same latest date -> must NOT create a duplicate archive entry
            ft.save_outputs(brief, data_dir=data_dir, site_data_dir=site_data_dir, max_archive=30)

            archive = json.loads((data_dir / "archive.json").read_text(encoding="utf-8"))
            self.assertEqual(len(archive), 30)
            dates = [entry["date"] for entry in archive]
            self.assertEqual(dates, sorted(dates, reverse=True))
            self.assertEqual(len(set(dates)), 30)

            brief_files = sorted(p.stem for p in (data_dir / "briefs").glob("*.json"))
            self.assertEqual(len(brief_files), 30)
            self.assertNotIn("2026-11-20", brief_files)
            self.assertNotIn("2026-11-21", brief_files)
            self.assertIn("2026-12-21", brief_files)

            site_brief_files = sorted(p.stem for p in (site_data_dir / "briefs").glob("*.json"))
            self.assertEqual(site_brief_files, brief_files)
            self.assertFalse((site_data_dir / "youtube.json").exists())

    def test_dry_run_end_to_end_without_api_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp) / "repo"
            shutil.copytree(ROOT_DIR / "config", temp_root / "config")
            shutil.copytree(ROOT_DIR / "tests" / "fixtures", temp_root / "tests" / "fixtures")

            brief = ft.run_dry_run(temp_root, now_utc=FIXED_NOW)
            self.assertGreaterEqual(len(brief["global"]["formats"]), 3)
            self.assertEqual(brief["date"], "2026-12-28")
            self.assertTrue((temp_root / "data" / "latest.json").exists())
            self.assertTrue((temp_root / "data" / "archive.json").exists())
            self.assertTrue((temp_root / "data" / "briefs" / "2026-12-28.json").exists())
            self.assertFalse((temp_root / "site" / "data" / "youtube.json").exists())


if __name__ == "__main__":
    unittest.main()
