# UGC Trends Hub

An automated, zero-server web dashboard of short-form UGC creative ideas for **TikTok**, **Instagram Reels**, and **YouTube Shorts**, refreshed every weekday before 8:00 AM Amsterdam time via GitHub Actions and published to GitHub Pages.

- **Global view (~70% of the brief):** transferable formats, hooks, pacing, editing shifts, and 15–30s smartphone shot ideas spread across industries.
- **Regional views (~30%):** Netherlands (`NL`), United States (`US`), United Kingdom (`GB`), and Uganda (`UG`), clearly distinguishing **Local signal** takeaways from **Adapted from global** ideas alongside recent popular short YouTube videos.
- **Client-side "What are you looking for?" search & niche adapter:** runs 100% in the browser (`localStorage` only, zero API keys), ranks matching cards first across all tabs and archived briefs, and copies ready-made adaptation prompts.
- **Evidence-first & fail-safe:** every card cites verified RSS/Atom articles or regional YouTube video IDs resolved in Python (never hallucinated URLs). If ingestion, synthesis, or validation fails, the workflow exits non-zero and leaves the previous site untouched.

---

## Repository structure

```text
ugc-trends-hub/
├── .github/workflows/update-trends.yml
├── config/
│   ├── regions.json          # Regions, languages, and YouTube search queries
│   └── sources.json          # Live-tested RSS & Atom feeds
├── data/
│   ├── latest.json           # Current AI-synthesized brief (committed)
│   ├── archive.json          # Index of the last 30 weekday briefs
│   └── briefs/YYYY-MM-DD.json
├── scripts/fetch_trends.py   # Standard-library-only Python 3.12+ pipeline
├── tests/                    # Unit tests and --dry-run fixtures
├── site/index.html           # Single-file mobile-first dashboard (Tailwind CDN + vanilla JS)
└── README.md
```

`site/data/` is git-ignored. Each workflow run writes `site/data/youtube.json` (ephemeral YouTube video metadata, never stored in git) and copies `data/` into `site/data/` before uploading `site/` to GitHub Pages.

---

## Setup

### 1. Local development & dry run (no API keys needed)

Requires **Python 3.12+** (standard library only — no `pip install` needed).

```bash
# Run the unit test suite
python3 -m unittest discover -s tests -v

# Generate a local dashboard from fixtures (no API keys required)
python3 scripts/fetch_trends.py --dry-run

# Serve the dashboard locally
python3 -m http.server 8000 --directory site
```

Open `http://localhost:8000` in your browser.

### 2. GitHub & API keys setup

1. **Create / authorize the GitHub repository** (public, unless your GitHub plan supports GitHub Pages on private repositories).
2. **Create a Gemini API key** in [Google AI Studio](https://aistudio.google.com/) in a project with billing or credits attached.
3. **Enable YouTube Data API v3** in [Google Cloud Console](https://console.cloud.google.com/) and create an API key restricted to **YouTube Data API v3**.
4. In GitHub, open **Settings → Secrets and variables → Actions** and add:
   - `GEMINI_API_KEY` *(required)*
   - `YOUTUBE_API_KEY` *(optional — if omitted, all regions are cleanly marked as having no YouTube signals)*
5. In GitHub, open **Settings → Pages** and set **Source** to **GitHub Actions**.
6. Go to **Actions → Update UGC Trends Hub → Run workflow** to trigger your first live brief and Pages deployment.

Optional environment variable (for local runs or workflow customization):
- `GEMINI_MODEL` — defaults to `gemini-3.8-flash`.

---

## Changing regions and feeds

### Updating feeds (`config/sources.json`)

Each entry under `"feeds"` contains `name`, `url`, `format` (`rss` or `atom`), `category`, and `region` (`GLOBAL`, `NL`, `UG`, `AFRICA`, etc.):

```json
{
  "name": "Example Publication",
  "url": "https://example.com/feed/",
  "format": "rss",
  "category": "short_form_and_social",
  "region": "GLOBAL",
  "verified_at": "2026-12-28"
}
```

Before adding a feed:
- Confirm it returns valid RSS or Atom XML with items published in the last 14 days.
- Confirm the publisher's terms permit RSS aggregation (the pipeline stores only title, link, and date — never full article text).
- Keep the list between 8 and 12 active feeds; the pipeline balances selection round-robin across feeds up to 60 items.

### Updating regions & YouTube queries (`config/regions.json`)

Each entry under `"regions"` defines a regional tab:

```json
{
  "code": "NL",
  "country_name": "Netherlands",
  "flag": "🇳🇱",
  "language": "nl",
  "queries": [
    "ugc creator nederland -roblox",
    "ugc video nederland -roblox"
  ]
}
```

- Keep total queries across all regions **under 20** (`scripts/fetch_trends.py` enforces a hard cap of 19 `search.list` calls per run to stay well within the default 100 search calls/day YouTube quota).
- The dashboard automatically builds one tab per region key present in `latest.json`.

---

## Troubleshooting

- **Workflow failed with "Only N recent articles found (minimum required: 5)":** Check workflow logs for feed HTTP errors or timeouts. Dead individual feeds log warnings and continue, so this only triggers if almost all feeds failed or went stale.
- **Workflow failed after retries on Gemini synthesis:** Verify `GEMINI_API_KEY` is valid, billing/credits are active on the Google AI Studio project, and `GEMINI_MODEL` is available. The workflow intentionally aborts without overwriting `data/latest.json`, so the previous brief stays live.
- **A regional tab shows "No qualifying short videos" or YouTube logs show HTTP 401 (`API keys are not supported by this API`):**
  - If `YOUTUBE_API_KEY` is unset, restricted, or out of quota, the pipeline marks affected regions as having no signals without failing the run.
  - If logs show `HTTP 401: API keys are not supported by this API`, check that `YOUTUBE_API_KEY` is a standard **Google Cloud API key** (`AIza...`) created under **Google Cloud Console → APIs & Services → Credentials → + Create credentials → API key** (restricted to **YouTube Data API v3**), **not** a Vertex AI / Express API key (`AQ...`).
  - If queries return irrelevant videos, tune `config/regions.json`.
- **Dashboard shows a stale-brief warning:** The latest brief date is older than the most recent weekday `07:37 Europe/Amsterdam` run. Check **Actions → Update UGC Trends Hub** for failed or delayed scheduled runs.
- **Pages deployment fails on first run:** Confirm **Settings → Pages → Source** is set to **GitHub Actions** (not "Deploy from a branch") and that the repository is public (or on a plan supporting private Pages).

---

## Deviations & updates from the build specification

1. **Updated GitHub Actions major versions:** Upgraded workflow actions to the latest published major tags as of December 2026:
   - `actions/checkout@v7` (`v7.0.1`)
   - `actions/setup-python@v7` (`v7.1.0`)
   - `actions/upload-pages-artifact@v5` (`v5.0.1`)
   - `actions/deploy-pages@v5` (`v5.0.1`)
   - Kept `schedule.timezone: "Europe/Amsterdam"`, which is officially supported by GitHub Actions.
2. **YouTube Data API v3 endpoint & key scrubbing:** `scripts/fetch_trends.py` calls the official `https://youtube.googleapis.com/youtube/v3` endpoint with the `key` parameter (while Gemini always uses the `x-goog-api-key` HTTP header, never in the URL) and scrubs both API keys from all error logs.
3. **Gemini HTTP 503 fallback:** Defaults to `gemini-3.8-flash` with exponential backoff (`5s`, `15s`, `35s`). When `GEMINI_MODEL` is not explicitly pinned and `gemini-3.8-flash` returns persistent `HTTP 503 UNAVAILABLE` high-demand errors across all retries, the pipeline falls back to `gemini-3.5-flash` (then `gemini-2.5-flash`) and records the exact model used in `brief.model`.
4. **Initial YouTube query refinement (`config/regions.json`):** Adjusted bare `"ugc"` / `"ugc ad"` starting queries to include `-roblox` and creator modifiers (`ugc creator nederland -roblox`, `ugc video nederland -roblox`, `ugc ad -roblox`, `ugc creator -roblox`, `ugc ad uk -roblox`, `ugc creator uk -roblox`, `Uganda content creator`, `Uganda ugc creator`) to avoid Roblox UGC item videos drowning out marketing/creator UGC shorts.
5. **Tailwind CSS v4 Browser CDN:** Used the official Tailwind CSS v4 Browser CDN (`@tailwindcss/browser@4`) with `@custom-variant dark (&:where(.dark, .dark *));` for clean class-based dark mode toggling in a single HTML file.
6. **Gemini thinking-part filtering:** Added filtering for `thought: true` response parts when parsing `gemini-3.8-flash` `generateContent` JSON responses so thinking tokens never break structured JSON parsing.
