#!/usr/bin/env python3
"""Discover GitHub Pages repositories broadly and update the GPF directory.

GitHub's repository Search API returns at most 1,000 results per query. GPF
therefore runs several overlapping searches and paginates every query through
that limit. Results are deduplicated before checking the GitHub Pages API.
"""
import concurrent.futures
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sites.json"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"
CC_INDEX_LIST = "https://index.commoncrawl.org/collinfo.json"
CC_STATE_FILE = ROOT / "data" / "commoncrawl-state.json"
CC_HEADERS = {"Accept": "application/json", "User-Agent": "GPF-CommonCrawl-Indexer/1.0 (public website discovery)"}
CC_MAX_PAGES_PER_RUN = 24
CC_PAGE_SIZE = 5
CC_REQUEST_DELAY = 1.25
MAX_SEARCH_PAGES = 10
PER_PAGE = 100
MAX_WORKERS = 18
SEARCH_DELAY_SECONDS = 2.1
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "GPF-Daily-Indexer",
}
if TOKEN:
    HEADERS["Authorization"] = "Bearer " + TOKEN


def api_get(url, timeout=25):
    """GET JSON from GitHub, respecting secondary and primary rate limits."""
    for attempt in range(6):
        request = Request(url, headers=HEADERS)
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (403, 429):
                retry_after = exc.headers.get("Retry-After")
                reset_at = exc.headers.get("X-RateLimit-Reset")
                if retry_after:
                    wait_seconds = int(retry_after) + 2
                elif exc.headers.get("X-RateLimit-Remaining") == "0" and reset_at:
                    wait_seconds = max(5, int(reset_at) - int(time.time()) + 3)
                else:
                    wait_seconds = min(60, 5 * (attempt + 1))
                print("GitHub rate limit; waiting", wait_seconds, "seconds.", flush=True)
                time.sleep(wait_seconds)
                continue
            raise
        except (URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(min(20, 2 ** attempt))
    raise RuntimeError("GitHub API request failed after rate-limit retries")


def search_repositories(query):
    """Fetch every page GitHub exposes for this search (up to 1,000 results)."""
    found = {}
    total_count = 0
    for page in range(1, MAX_SEARCH_PAGES + 1):
        params = urlencode({
            "q": query,
            "sort": "updated",
            "order": "desc",
            "per_page": PER_PAGE,
            "page": page,
        })
        try:
            result = api_get(API + "/search/repositories?" + params)
        except Exception as exc:
            print("Search failed on page", page, "for", repr(query), ":", exc, flush=True)
            break
        total_count = result.get("total_count", total_count)
        items = result.get("items", [])
        for repo in items:
            full_name = repo.get("full_name")
            if full_name:
                found[full_name.lower()] = repo
        print("  page", page, "of", min(MAX_SEARCH_PAGES, (total_count + PER_PAGE - 1) // PER_PAGE),
              "returned", len(items), "repositories for", repr(query), flush=True)
        if len(items) < PER_PAGE or page * PER_PAGE >= total_count:
            break
        # Search API has a separate, comparatively small rate limit.
        time.sleep(SEARCH_DELAY_SECONDS)
    return list(found.values()), total_count


def pages_record(repo):
    full_name = repo.get("full_name", "")
    if not full_name:
        return None
    try:
        pages = api_get(API + "/repos/" + full_name + "/pages")
        page_url = pages.get("html_url") or repo.get("homepage")
        if not page_url or not page_url.startswith("https://"):
            return None
        return {
            "name": repo.get("name"),
            "full_name": full_name,
            "description": repo.get("description") or "",
            "language": repo.get("language"),
            "stars": repo.get("stargazers_count", 0),
            "forks": repo.get("forks_count", 0),
            "topics": repo.get("topics", []),
            "html_url": repo.get("html_url"),
            "homepage": repo.get("homepage"),
            "pages_url": page_url.rstrip("/"),
            "updated_at": repo.get("pushed_at") or repo.get("updated_at"),
            "created_at": repo.get("created_at"),
            "default_branch": repo.get("default_branch"),
            "online": True,
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }
    except HTTPError as exc:
        # A 404 means Pages is not configured for this candidate. Other HTTP
        # errors are treated as temporary/unknown and do not erase old entries.
        if exc.code == 404:
            return {"_not_pages": True, "full_name": full_name}
        print("Pages check failed for", full_name, ":", exc, flush=True)
        return None
    except (URLError, TimeoutError, ValueError) as exc:
        print("Pages check failed for", full_name, ":", exc, flush=True)
        return None


def commoncrawl_fetch(url, timeout=70):
    """Fetch public Common Crawl data without ever sending the GitHub token."""
    for attempt in range(5):
        request = Request(url, headers=CC_HEADERS)
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except HTTPError as exc:
            if exc.code in (429, 503, 502):
                retry_after = exc.headers.get("Retry-After")
                wait_seconds = int(retry_after) + 2 if retry_after else min(90, 8 * (attempt + 1))
                print("Common Crawl is rate-limiting; waiting", wait_seconds, "seconds.", flush=True)
                time.sleep(wait_seconds)
                continue
            raise
        except (URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(min(30, 2 ** attempt))
    raise RuntimeError("Common Crawl request failed after retries")


def load_commoncrawl_state():
    if not CC_STATE_FILE.exists():
        return {}
    try:
        return json.loads(CC_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_commoncrawl_state(state):
    CC_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CC_STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def discover_commoncrawl():
    """Incrementally discover GitHub Pages hostnames from Common Crawl.

    Each run reads a limited number of index pages, records distinct *.github.io
    hosts, and saves a cursor so later daily runs continue where this one stopped.
    A crawl sighting is historical evidence, not a claim that the site is online now.
    """
    state = load_commoncrawl_state()
    discovered = {}

    try:
        collections = json.loads(commoncrawl_fetch(CC_INDEX_LIST, timeout=35))
        latest = collections[0]
        crawl_id = latest["id"]
        index_url = latest["cdx-api"]
        if state.get("crawl_id") != crawl_id:
            state = {
                "crawl_id": crawl_id,
                "next_page": 0,
                "total_pages": None,
                "completed": False,
            }

        if state.get("completed"):
            print("Common Crawl index already completely scanned:", crawl_id, flush=True)
            return [], state

        if state.get("total_pages") is None:
            params = [
                ("url", "*.github.io/*"),
                ("output", "json"),
                ("showNumPages", "true"),
                ("pageSize", str(CC_PAGE_SIZE)),
                ("filter", "=status:200"),
                ("filter", "=mime:text/html"),
            ]
            metadata_url = index_url + "?" + urlencode(params)
            metadata = json.loads(commoncrawl_fetch(metadata_url, timeout=90))
            state["total_pages"] = int(metadata.get("pages", 0))
            state["page_size"] = int(metadata.get("pageSize", CC_PAGE_SIZE))
            print("Common Crawl", crawl_id, "has", state["total_pages"], "index pages for GitHub.io.", flush=True)

        total_pages = int(state.get("total_pages") or 0)
        start_page = int(state.get("next_page") or 0)
        if total_pages <= 0:
            state["completed"] = True
            state["last_scanned_at"] = datetime.now(timezone.utc).isoformat()
            save_commoncrawl_state(state)
            return [], state

        end_page = min(total_pages, start_page + CC_MAX_PAGES_PER_RUN)
        for page in range(start_page, end_page):
            params = [
                ("url", "*.github.io/*"),
                ("output", "json"),
                ("pageSize", str(state.get("page_size", CC_PAGE_SIZE))),
                ("page", str(page)),
                ("filter", "=status:200"),
                ("filter", "=mime:text/html"),
            ]
            page_url = index_url + "?" + urlencode(params)
            body = commoncrawl_fetch(page_url, timeout=90)
            for line in body.splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                captured_url = row.get("url", "")
                host = (urlsplit(captured_url).hostname or "").lower().rstrip(".")
                if not host.endswith(".github.io") or host == "github.io":
                    continue
                timestamp = row.get("timestamp", "")
                observed_at = None
                if len(timestamp) >= 8:
                    try:
                        observed_at = datetime.strptime(timestamp[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).isoformat()
                    except ValueError:
                        pass
                previous = discovered.get(host)
                if previous and (previous.get("observed_at") or "") >= (observed_at or ""):
                    continue
                root_url = "https://" + host + "/"
                discovered[host] = {
                    "name": host,
                    "full_name": "commoncrawl:" + host,
                    "description": "Found in Common Crawl. Last captured " + (observed_at or "date unknown") + "; current availability has not been checked.",
                    "language": None,
                    "stars": 0,
                    "forks": 0,
                    "topics": ["github-pages", "common-crawl"],
                    "html_url": None,
                    "homepage": root_url,
                    "pages_url": root_url,
                    "updated_at": observed_at,
                    "created_at": None,
                    "default_branch": None,
                    "online": False,
                    "source": "common_crawl",
                    "observed_at": observed_at,
                }
            state["next_page"] = page + 1
            # Common Crawl asks clients to keep requests slow and sequential.
            time.sleep(CC_REQUEST_DELAY)

        state["completed"] = int(state.get("next_page", 0)) >= total_pages
        state["last_scanned_at"] = datetime.now(timezone.utc).isoformat()
        save_commoncrawl_state(state)
        print("Common Crawl pages scanned:", start_page, "to", end_page - 1,
              "of", total_pages, "| new hosts:", len(discovered), flush=True)
    except Exception as exc:
        print("Common Crawl discovery was unavailable this run:", repr(exc), flush=True)
        # Keep the cursor intact so the next scheduled run can resume.
        if state:
            save_commoncrawl_state(state)

    return list(discovered.values()), state


def load_previous_sites():
    if not OUT.exists():
        return {}
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        return {
            site["full_name"].lower(): site
            for site in data.get("sites", [])
            if site.get("full_name") and site.get("pages_url")
        }
    except (OSError, ValueError, TypeError) as exc:
        print("Could not read previous catalogue:", exc, flush=True)
        return {}


def main():
    queries = [
        "topic:github-pages",
        "github-pages in:name",
        "github.io in:name",
        '"github pages" in:description',
        "github.io in:readme",
    ]
    previous = load_previous_sites()
    try:
        old_index = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    except (OSError, ValueError):
        old_index = {}
    current_year = datetime.now(timezone.utc).year
    scan_year = int(old_index.get("next_historical_year", 2008))
    if scan_year < 2008 or scan_year > current_year:
        scan_year = 2008

    found = {}
    truncated = []
    search_totals = {}

    print("Starting broad GitHub Pages discovery.", flush=True)
    search_plan = list(queries)
    # Rotate a created-year shard through the full history of GitHub. This
    # recovers older and less-recent repositories hidden beyond Search API's
    # 1,000-result ceiling on broad queries.
    historical_base = queries[(scan_year - 2008) % len(queries)]
    historical_query = f"{historical_base} created:{scan_year}-01-01..{scan_year}-12-31"
    search_plan.append(historical_query)

    for query in search_plan:
        repos, total_count = search_repositories(query)
        search_totals[query] = total_count
        if total_count > MAX_SEARCH_PAGES * PER_PAGE:
            truncated.append(query)
        for repo in repos:
            found[repo["full_name"].lower()] = repo

    candidates = list(found.values())
    print("Unique candidates found:", len(candidates), flush=True)
    print("Previously indexed sites:", len(previous), flush=True)

    # All returned candidates are checked; there is no arbitrary 260/500
    # repository cutoff. Parallel requests make the expanded scan practical.
    verified_now = {}
    removed = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(pages_record, repo): repo for repo in candidates}
        for future in concurrent.futures.as_completed(futures):
            try:
                record = future.result()
            except Exception as exc:
                repo = futures[future]
                print("Unexpected check error for", repo.get("full_name"), ":", exc, flush=True)
                continue
            if not record:
                continue
            key = record["full_name"].lower()
            if record.get("_not_pages"):
                removed.add(key)
            else:
                verified_now[key] = record

    # Preserve earlier verified entries when a transient API failure or a
    # search qualifier omission prevents a fresh check in this particular run.
    combined = dict(previous)
    for key in removed:
        combined.pop(key, None)
    combined.update(verified_now)

    # Add the free Common Crawl hostname discovery stream. These records are
    # deliberately marked online=False because archive sightings are not live checks.
    commoncrawl_sites, commoncrawl_state = discover_commoncrawl()
    for site in commoncrawl_sites:
        combined[site["full_name"].lower()] = site

    sites = list(combined.values())
    sites.sort(key=lambda site: (
        int(site.get("stars") or 0),
        site.get("updated_at") or ""
    ), reverse=True)

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Paginated GitHub repository search + GitHub Pages API + Common Crawl",
        "catalogue_count": len(sites),
        "verified_count": sum(1 for site in sites if site.get("online") is True),
        "commoncrawl_site_count": sum(1 for site in sites if site.get("source") == "common_crawl"),
        "candidate_count": len(candidates),
        "freshly_verified_count": len(verified_now),
        "previously_indexed_count": len(previous),
        "search_queries": search_totals,
        "historical_year_scanned": scan_year,
        "next_historical_year": 2008 if scan_year >= current_year else scan_year + 1,
        "queries_at_1000_result_limit": truncated,
        "commoncrawl_index": commoncrawl_state.get("crawl_id"),
        "commoncrawl_pages_scanned": commoncrawl_state.get("next_page", 0),
        "commoncrawl_total_pages": commoncrawl_state.get("total_pages"),
        "commoncrawl_scan_complete": commoncrawl_state.get("completed", False),
        "commoncrawl_last_scanned_at": commoncrawl_state.get("last_scanned_at"),
        "coverage_note": (
            "Broad discovery combines GitHub repository search with incremental "
            "Common Crawl sightings for github.io hosts. GitHub Search caps each "
            "query at 1,000 results, and Common Crawl only covers domains its "
            "crawler has observed. This is a growing catalogue, not a complete "
            "or fully live-verified inventory of every GitHub Pages website."
        ),
        "sites": sites,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved", len(sites), "verified GitHub Pages sites.", flush=True)
    print("New/updated checks:", len(verified_now), "| removed no-longer-Pages:", len(removed), flush=True)
    if truncated:
        print("Some queries reached GitHub's 1,000-result search limit:", truncated, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
