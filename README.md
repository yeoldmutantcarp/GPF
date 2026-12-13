# GPF — GitHub Pages Finder

A static GitHub Pages discovery directory backed by a daily GitHub Actions indexer.

## Features

- Search the indexed directory by project name, description, language and topics.
- Browse categories, filter by language, sort by stars or recent activity.
- Run live GitHub repository searches with up to 1,000 results per query (10 pages × 100 results); live matches are labelled as candidates until verified.
- Each GitHub query fetches up to 1,000 results (10 pages × 100 results).
- Large result sets are split into smaller repository-creation date/time ranges, saved in a persistent queue and processed across daily runs.
- New candidates have a resumable Pages API verification queue. Existing verified sites use a separate rotating recheck queue (up to 250 existing sites per run), so a small catalogue can be rechecked every day.
- Incremental Common Crawl discovery of `*.github.io` hosts, using a saved pagination cursor and respecting the public index service's request pacing.
- Daily scheduled refresh of the catalogue.
- GitHub API records and Common Crawl sightings are both indexed, with archive sightings clearly marked as not live-verified.
- Static frontend: no paid services, server, database, API key or account required for visitors.

## Deploy with GitHub Pages

1. Open **Settings → Pages** in this repository.
2. Under **Build and deployment**, set **Source** to **GitHub Actions**.
3. The `Deploy GPF to GitHub Pages` workflow publishes the root website after repository updates.
4. Your site URL is `https://yeoldmutantcarp.github.io/GPF/` once the deployment workflow succeeds.

## Daily directory refresh

The workflow at `.github/workflows/daily-refresh.yml` runs daily at 03:17 UTC and can also be started manually from **Actions → GPF Daily Directory Refresh → Run workflow**.

The indexer searches GitHub for repositories related to GitHub Pages. It processes up to twelve date-bounded search shards per run, with up to 1,000 results per query. New candidates are checked against the Pages API, while existing verified sites are refreshed through a rotating queue. Search, verification and Common Crawl cursors are saved between runs so daily progress can resume.

The workflow needs repository Actions permissions that allow the workflow to write contents. If commits are blocked, open **Settings → Actions → General → Workflow permissions** and select **Read and write permissions**.

## Local preview

Open `index.html` using a local static server (for example, Python's built-in server):

```bash
python -m http.server 8000
```

Then visit `http://localhost:8000`.

## Important notes

- GitHub repository search is not a complete list of every GitHub Pages website. Each search query is capped by GitHub at 1,000 results, so GPF combines overlapping and historical searches.
- Common Crawl adds observed `*.github.io` hostnames from its public URL index over multiple daily runs. A crawl sighting is historical evidence, not proof that the website is currently online.
- The 1,189,200 BetaScan statistic is a detected-domain count that includes custom domains; it is not a public GitHub repository export. GPF combines multiple free discovery sources, but cannot guarantee that it has the identical 1,189,200 domains or every current Pages site.
- A successful Pages API check confirms Pages is configured; the daily indexer does not currently perform a full browser-render test of every site's content.
- Live search uses GitHub's public API and is subject to its unauthenticated rate limits. It retrieves up to 1,000 matches per query, but those live candidates are not marked as verified until the scheduled indexer checks the Pages API.
- A Pages API success confirms that Pages is configured. It does not guarantee that every page path loads or that the site's content has been browser-tested.
- This is a static site. No visitor data or search history is sent to a GPF server.


## Publishing status

The site is deployed through the GitHub Actions workflow at `.github/workflows/deploy-pages.yml`.
