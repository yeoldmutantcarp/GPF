# GPF — GitHub Pages Site Finder

Advanced GitHub Pages site finder. Live-searches GitHub's full repository corpus
(which hosts ~1,189,200 Pages sites), up to 1,000 results per search and up to
~5,000 per Deep Scan, plus a bundled instant index, collections directory,
README excerpts per card, bookmarks, and CSV/JSON export.

## Use

- Open https://yeoldmutantcarp.github.io/GPF/ (enable Pages: Settings → Pages → Deploy from branch, folder `/` (root)).
- Or open `index.html` locally / served over any static host.
- Optional: paste a free GitHub token (no scopes needed) in the app to raise
  search limits from ~10 to ~30 requests/min. It stays in your browser.

## Files

- `index.html` — the whole app (single file, no build step).
- `perchance-main.pjs` — reference copy of the Perchance generator source
  (`$meta` + plugin import; only needed on Perchance).
- `.nojekyll` — lets GitHub Pages serve the file exactly as-is.

## Notes

- GitHub's Search API caps at 1,000 results per single query; Deep Scan merges
  8 sliced queries (star bands, recency, age) for up to ~5,000 unique sites.
- Search runs against GitHub's full public corpus, so the ~1.19M Pages sites
  are in the searchable universe; no single result list contains all of them.