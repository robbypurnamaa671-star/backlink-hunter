# Backlink Hunter

A private, local-first backlink research tool for one person, running on your own Windows PC.
It finds legitimate places to earn links (guest posts, editorial contributions, resource pages,
directories, communities, partnerships), checks the quality of the sites behind them, and watches
the backlinks you've already earned.

- **Free to run.** No paid APIs, subscriptions or API keys. No external database.
- **Local.** Everything is stored in one SQLite file on your PC (`data/backlink_hunter.db`).
- **Polite.** Obeys robots.txt, waits between requests, identifies itself, never bypasses
  logins, paywalls or CAPTCHAs, never scrapes search engines, never submits forms or publishes anything.

> Backlink Hunter's **Quality Score** is its own 0–100 score built from public on-site signals.
> It is **not** Moz DA/PA, Ahrefs DR or any Google metric, and the app never presents it as one.
> Metrics it can't measure are shown as *unavailable*, never guessed.

---

## 1. Requirements

| Software | Version | Get it |
|---|---|---|
| Windows | 10 or 11 | |
| Python | **3.11 or newer** (3.12 recommended) | https://www.python.org/downloads/windows/ — tick **"Add python.exe to PATH"** |
| Node.js | **20 LTS or newer** | https://nodejs.org/ (LTS) |
| Git | any (to download and update) | https://git-scm.com/download/win |

Check in PowerShell:

```powershell
python --version
node --version
```

## 2. Install

```powershell
git clone https://github.com/robbypurnamaa671-star/backlink-hunter.git
cd backlink-hunter
.\setup.bat
```

`setup.bat` checks your Python and Node versions, creates a Python virtual environment in
`backend\.venv`, installs the backend packages, installs and builds the dashboard, and creates
`backend\.env` from the example. It only needs to run once (and again after updates).

**Optional, JavaScript rendering:** a few sites show no content without JavaScript. Run
`install-playwright.bat` (downloads Chromium, ~150 MB) and set `BH_USE_PLAYWRIGHT=true` in
`backend\.env`. Without it those sites are still scanned, just with less text.

## 3. Start

Double-click **`start.bat`** (or run `.\start.bat`). It opens **http://localhost:8000** in your browser.
Keep the window open while you use the app; close it or press `Ctrl+C` to stop.

The first time, `start.bat` runs the setup automatically if it hasn't been done.

## 4. First steps

1. **Projects:** create a project for your website. Add your niche, a few **keywords**
   (used to score topical relevance and generate search queries) and your own domain(s) as targets.
2. **Discovery:** generate search queries for your keywords and open them in your browser.
   Paste the sites you like into *Add what you found*, or use **Domains → Add domains** to paste a list
   or import a CSV/TXT. Duplicates are removed automatically.
3. **Test scan (required once):** on **Domains & Scanner**, tick **up to 5 domains** and click
   **Test scan**. Bulk scanning stays locked until one of these small test batches succeeds.
   You can also run `test-scanner.bat example.com yourblog.com` to see raw scanner output in a terminal.
4. **Bulk scan:** after the test, **Scan all new** scans the rest in the background. Progress shows in the
   sidebar and on **Activity**. Polite delays mean roughly 30–90 seconds per domain.
5. **Review:** open a domain to see scan results, the score breakdown, spam flags and the opportunity
   pages with the evidence found on them. Save domains, set an outreach status, record requirements
   and contacts, and add notes.
6. **Opportunities:** a filterable list of every verified or unclear opportunity page. Export to CSV.
7. **Backlink Monitor:** register each link you earn (page URL, your target URL, anchor text,
   expected attribute). It's checked daily at 09:00 while the app is running, or on demand.

## 5. What each module does

**Website Scanner** collects for each domain: homepage title, meta description, language, country
(only when reliable: country TLD, structured data, regional hreflang or `lang`), category, HTTP status,
HTTPS, robots.txt, XML sitemaps, public contact emails and pages, publishing guideline pages,
registration date and registrar (public RDAP), DNS, internal pages and external links discovered.
It fetches at most 15 pages per domain by default.

**Opportunity Finder** looks for candidate pages (links and sitemap URLs like *write for us*,
*contribute*, *submit*, *resources*, *partners*), then **reads each page** and checks for real
submission instructions: guidelines, word counts, how to pitch, an editor contact, an explicit
invitation. Pages that say submissions are closed are marked *Closed*; pages that only mention a
keyword are left *Unclear* or ignored. Pages that sell placements are flagged as paid.
Each page gets a type, an *accepts submissions* verdict (open / unclear / closed), a confidence
level, evidence quotes and the requirements found.

**Quality Analyzer** (weights in brackets): topical relevance (20), content quality (20),
website functionality (12), indexability (12), editorial standards (14), outbound link patterns (8),
suspicious content (9), audience engagement (5). Factors that can't be measured are excluded and
listed as unavailable. A separate **spam-risk** indicator (low / medium / high) looks for spam niches,
link-selling language, excessive outbound links, thin content and link-farm patterns. High-risk
sites are capped at 40 points.

**Backlink Monitor** checks whether the page is reachable, the link still exists, it points to the
right URL, its attribute (dofollow, nofollow, sponsored, UGC; a page-level `meta robots nofollow`
counts as nofollow) and whether the page text has changed. Every check is kept in the history.

## 6. Configuration

All settings are optional. Edit `backend\.env` and restart the app.

| Setting | Default | Meaning |
|---|---|---|
| `BH_CONTACT` | *(empty)* | Email or URL added to the crawler's User-Agent so site owners can reach you. Recommended. |
| `BH_PER_HOST_DELAY` | `3` | Seconds between requests to the same website (minimum 1). A longer robots.txt `Crawl-delay` always wins. |
| `BH_MAX_CONCURRENCY` | `4` | Maximum simultaneous requests overall. |
| `BH_MAX_PAGES_PER_DOMAIN` | `15` | Page budget per domain scan. |
| `BH_REQUEST_TIMEOUT` | `15` | Seconds before a request gives up. |
| `BH_USE_PLAYWRIGHT` | `false` | JavaScript rendering for empty-looking pages (needs `install-playwright.bat`). |
| `BH_MONITOR_HOUR` | `9` | Hour (0–23, local time) of the daily backlink check. |
| `BH_PORT` | `8000` | Port for the app. |
| `BH_DB_PATH` | `../data/backlink_hunter.db` | Database location, relative to `backend`. |

## 7. Data, backup and updates

- All data is in `data\backlink_hunter.db`. To back up, close the app and copy that file.
- To update: `git pull`, then `setup.bat`. Database migrations run automatically at startup.
- CSV exports open directly in Excel (UTF-8 with BOM).

## 8. Known limitations

- **No automatic search results.** Free, terms-compliant search APIs don't exist without keys, so
  discovery is query generation (opened in your browser), your imports, and Common Crawl lookups.
- **Common Crawl** lookups are slow and the archive is weeks to months old.
- **RDAP** covers most generic TLDs (.com, .net, .org, …); many country TLDs have no public RDAP,
  so the registration date is often unavailable for them.
- **Country** is often unavailable on purpose: it's only shown when the evidence is reliable.
- **Blocked sites** (robots.txt, 403, bot challenges) are recorded as blocked and never bypassed.
- **Scheduled monitoring** only runs while the app is open. For checks while it's closed, add a
  Windows Task Scheduler task that runs `start.bat --no-browser` at the time you choose.
- **No traffic or authority data.** Without paid sources the score reflects on-site signals only.

## 9. Adding a paid SEO API later (optional)

Nothing is needed today. The `backend/app/providers` package defines a `MetricsProvider` interface:
implement `fetch_metrics(domain)` for a provider and register it. External metrics are kept under
the provider's own name, separate from the Backlink Hunter score. No paid dependency is added
without your decision.

## 10. Development

- `dev.bat` starts the API with auto-reload and the Vite dev server at http://localhost:5173.
- API documentation: http://localhost:8000/docs
- Tests: `cd backend` then `.venv\Scripts\python -m pip install pytest` and `.venv\Scripts\python -m pytest`
  (the tests use simulated websites; they make no network requests).
- New database change: edit `backend/app/db/models.py`, then in `backend` run
  `.venv\Scripts\alembic revision --autogenerate -m "describe change"`.

```
backlink-hunter/
  start.bat  setup.bat  dev.bat  test-scanner.bat  install-playwright.bat
  backend/
    app/
      main.py            FastAPI app; also serves the built dashboard
      config.py          settings (.env)
      db/                SQLAlchemy models, Alembic migration runner
      crawler/           polite fetcher (robots.txt, delays, limits), sitemaps, optional Playwright
      scanner/           domain scan pipeline, HTML parsing, language/country/category, DNS, RDAP
      opportunities/     candidate finder, page verification and classification
      quality/           Quality Score and spam-risk rules
      monitor/           backlink checker and daily scheduler
      discovery/         query generator, CSV/TXT import, Common Crawl lookup
      providers/         extension point for optional external SEO data
      api/               REST endpoints
    alembic/             database migrations
    tests/               tests with simulated websites
  frontend/              React + TypeScript + Vite + Tailwind CSS + shadcn/ui
  data/                  SQLite database (created on first run)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `Python 3.11 or newer was not found` | Install Python from python.org with "Add to PATH" ticked, open a new terminal, run `setup.bat` again. If Windows opens the Microsoft Store when you type `python`, turn off the *App execution aliases* for python in Windows Settings. |
| Port 8000 is busy | Set `BH_PORT=8010` in `backend\.env`. |
| Many domains show **Blocked** | Those sites disallow crawlers or use bot challenges. That's respected by design. |
| A scan seems stuck | Open **Activity** to see the live log. Stop it there if needed; interrupted domains return to *Not scanned*. |
