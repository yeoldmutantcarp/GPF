#!/usr/bin/env python3
"""Large, resumable GitHub Pages discovery engine for GPF.

Each GitHub repository search is read in 10 pages of 100 results (the
documented 1,000-result ceiling per query). Date-range shards are split
recursively whenever a query reaches that ceiling or GitHub marks it
incomplete. A persistent queue lets daily runs continue where they stopped.

Common Crawl adds historical *.github.io host sightings. Those sightings are
kept visibly separate from repositories whose Pages API endpoint was checked.
The published BetaScan total is a domain-detection estimate, not a public
downloadable GitHub repository list, so GPF does not invent missing records.
"""
import concurrent.futures
import json
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sites.json"
SEARCH_STATE_FILE = ROOT / "data" / "search-state.json"
VERIFY_QUEUE_FILE = ROOT / "data" / "verification-queue.json"
RECHECK_QUEUE_FILE = ROOT / "data" / "recheck-queue.json"
CC_STATE_FILE = ROOT / "data" / "commoncrawl-state.json"

TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_RATE_LIMITED = threading.Event()
API = "https://api.github.com"
CC_INDEX_LIST = "https://index.commoncrawl.org/collinfo.json"

# GitHub Search: max 100 items/page and 1,000 items/query (10 pages).
PER_PAGE = 100
MAX_SEARCH_PAGES = 10
MAX_SEARCH_RESULTS_PER_QUERY = PER_PAGE * MAX_SEARCH_PAGES
MAX_SHARDS_PER_RUN = 12
MAX_VERIFY_PER_RUN = 1500
MAX_RECHECK_PER_RUN = 250
MAX_WORKERS = 6
SEARCH_DELAY_SECONDS = 2.1
MAX_SPLIT_DEPTH = 24

# Common Crawl CDX API pagination. pageSize is measured in compressed index
# blocks, not individual URLs; keep requests sequential and conservatively paced.
CC_MAX_PAGES_PER_RUN = 4
CC_PAGE_SIZE = 5
CC_REQUEST_DELAY = 1.25
CC_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "GPF-CommonCrawl-Indexer/1.0 (public website discovery)",
}
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "GPF-Daily-Indexer",
}
if TOKEN:
    HEADERS["Authorization"] = "Bearer " + TOKEN

SEARCH_BASE_QUERIES = [
    "topic:github-pages",
    "github-pages in:name",
    "github.io in:name",
    '"github pages" in:description',
    "github.io in:readme",
    '"github pages" in:readme',
    "github-pages in:description",
]


def utc_now():
    return datetime.now(timezone.utc)


def iso_z(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def api_get(url, timeout=30):
    """GET GitHub JSON, pausing the whole run after an API rate limit."""
    if GITHUB_RATE_LIMITED.is_set():
        raise RuntimeError("GitHub API rate limit reached earlier in this run; request deferred.")

    for attempt in range(4):
        request = Request(url, headers=HEADERS)
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (403, 429):
                retry_after = exc.headers.get("Retry-After")
                remaining = exc.headers.get("X-RateLimit-Remaining")
                try:
                    body = exc.read().decode("utf-8", errors="replace").lower()
                except Exception:
                    body = ""
                rate_limited = (
                    remaining == "0"
                    or bool(retry_after)
                    or "rate limit" in body
                    or "abuse detection" in body
                )
                if rate_limited:
                    GITHUB_RATE_LIMITED.set()
                    reset_at = exc.headers.get("X-RateLimit-Reset")
                    detail = "GitHub rate limit reached"
                    if retry_after:
                        detail += "; Retry-After=" + str(retry_after)
                    elif reset_at:
                        detail += "; reset=" + str(reset_at)
                    print(detail + ". Remaining work has been queued.", flush=True)
                    raise RuntimeError(detail) from exc
            raise
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(min(15, 2 ** attempt))
    raise RuntimeError("GitHub API request failed after network retries")


def github_search(query):
    """Return up to exactly 1,000 repository results for one search query."""
    found = {}
    total_count = 0
    incomplete = False
    pages_read = 0

    for page in range(1, MAX_SEARCH_PAGES + 1):
        params = urlencode({
            "q": query,
            "sort": "updated",
            "order": "desc",
            "per_page": PER_PAGE,
            "page": page,
        })
        result = api_get(API + "/search/repositories?" + params)

        total_count = result.get("total_count", total_count)
        incomplete = incomplete or bool(result.get("incomplete_results"))
        items = result.get("items", [])
        pages_read += 1

        for repo in items:
            full_name = repo.get("full_name")
            if full_name:
                found[full_name.lower()] = repo

        print(
            "  query page", page, "of", MAX_SEARCH_PAGES,
            "| page items:", len(items),
            "| total matches:", total_count,
            "|", query,
            flush=True,
        )
        if len(items) < PER_PAGE or page * PER_PAGE >= min(total_count, MAX_SEARCH_RESULTS_PER_QUERY):
            break
        if page < MAX_SEARCH_PAGES:
            time.sleep(SEARCH_DELAY_SECONDS)

    return list(found.values()), total_count, incomplete, pages_read


def initial_search_shards():
    """Create one date-bounded query per base term per repository-creation year."""
    current_year = utc_now().year
    shards = []
    for base_query in SEARCH_BASE_QUERIES:
        for year in range(2008, current_year + 1):
            start = datetime(year, 1, 1, tzinfo=timezone.utc)
            end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
            shards.append({
                "base": base_query,
                "start": iso_z(start),
                "end": iso_z(end),
                "depth": 0,
            })
    return shards


def shard_query(shard):
    return "{} created:{}..{}".format(shard["base"], shard["start"], shard["end"])


def split_shard(shard):
    """Split an overflowing or incomplete query into two disjoint time ranges."""
    start = datetime.fromisoformat(shard["start"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(shard["end"].replace("Z", "+00:00"))
    seconds = int((end - start).total_seconds())
    if seconds < 2 or int(shard.get("depth", 0)) >= MAX_SPLIT_DEPTH:
        return []

    midpoint = start + timedelta(seconds=seconds // 2)
    left_end = midpoint
    right_start = midpoint + timedelta(seconds=1)

    common = {
        "base": shard["base"],
        "depth": int(shard.get("depth", 0)) + 1,
    }
    return [
        {**common, "start": iso_z(start), "end": iso_z(left_end)},
        {**common, "start": iso_z(right_start), "end": iso_z(end)},
    ]


def load_search_state():
    state = read_json(SEARCH_STATE_FILE, {})
    if state.get("schema_version") != 1:
        state = {
            "schema_version": 1,
            "pending_shards": initial_search_shards(),
            "completed_shards": 0,
            "split_shards": 0,
            "unresolved_shards": [],
            "last_scanned_at": None,
        }
    if not isinstance(state.get("pending_shards"), list):
        state["pending_shards"] = initial_search_shards()
    return state


def pages_record(repo):
    """Check the GitHub Pages API for a repository and classify retry cases."""
    full_name = repo.get("full_name", "")
    if not full_name:
        return None
    try:
        pages = api_get(API + "/repos/" + full_name + "/pages")
        page_url = pages.get("html_url") or repo.get("homepage")
        if not page_url or not page_url.startswith("https://"):
            return {"_retry": True, "repo": repo}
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
            "source": "github_pages_api",
            "verified_at": utc_now().isoformat(),
        }
    except HTTPError as exc:
        if exc.code == 404:
            return {"_not_pages": True, "full_name": full_name}
        print("Pages check failed for", full_name, ":", exc, flush=True)
        return {"_retry": True, "repo": repo}
    except (URLError, TimeoutError, ValueError, RuntimeError) as exc:
        print("Pages check failed for", full_name, ":", exc, flush=True)
        return {"_retry": True, "repo": repo}


def refresh_existing_record(site):
    """Refresh repository metadata and re-check the GitHub Pages endpoint."""
    full_name = site.get("full_name", "")
    if not full_name:
        return None
    try:
        repo = api_get(API + "/repos/" + full_name)
        # Preserve topic metadata if the repository response omits it.
        if not repo.get("topics") and site.get("topics"):
            repo["topics"] = site["topics"]
        return pages_record(repo)
    except HTTPError as exc:
        if exc.code == 404:
            return {"_not_pages": True, "full_name": full_name}
        print("Existing Pages refresh failed for", full_name, ":", exc, flush=True)
        return {"_retry": True, "repo": site}
    except (URLError, TimeoutError, ValueError, RuntimeError) as exc:
        print("Existing Pages refresh failed for", full_name, ":", exc, flush=True)
        return {"_retry": True, "repo": site}


def commoncrawl_fetch(url, timeout=90):
    """Read public Common Crawl data without transmitting the GitHub token."""
    for attempt in range(5):
        request = Request(url, headers=CC_HEADERS)
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except HTTPError as exc:
            if exc.code in (429, 502, 503, 504):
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


def discover_commoncrawl():
    """Continue scanning the newest Common Crawl index for *.github.io hosts."""
    state = read_json(CC_STATE_FILE, {})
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
                "page_size": CC_PAGE_SIZE,
            }

        if state.get("completed"):
            print("Common Crawl index already completed:", crawl_id, flush=True)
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
            metadata = json.loads(commoncrawl_fetch(metadata_url, timeout=120))
            state["total_pages"] = int(metadata.get("pages", 0))
            state["page_size"] = int(metadata.get("pageSize", CC_PAGE_SIZE))
            print(
                "Common Crawl", crawl_id, "has", state["total_pages"],
                "index pages for *.github.io.", flush=True,
            )

        total_pages = int(state.get("total_pages") or 0)
        start_page = int(state.get("next_page") or 0)
        if total_pages <= 0:
            state["completed"] = True
            state["last_scanned_at"] = utc_now().isoformat()
            write_json(CC_STATE_FILE, state)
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
            body = commoncrawl_fetch(page_url, timeout=120)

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
                if len(timestamp) >= 14:
                    try:
                        observed_at = datetime.strptime(
                            timestamp[:14], "%Y%m%d%H%M%S"
                        ).replace(tzinfo=timezone.utc).isoformat()
                    except ValueError:
                        pass

                prior = discovered.get(host)
                if prior and (prior.get("observed_at") or "") >= (observed_at or ""):
                    continue

                root_url = "https://" + host + "/"
                discovered[host] = {
                    "name": host,
                    "full_name": "commoncrawl:" + host,
                    "description": "GitHub Pages host found in Common Crawl. Last captured "
                                   + (observed_at or "date unknown")
                                   + "; current availability has not been checked.",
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
            state["last_scanned_at"] = utc_now().isoformat()
            write_json(CC_STATE_FILE, state)
            time.sleep(CC_REQUEST_DELAY)

        state["completed"] = int(state.get("next_page", 0)) >= total_pages
        state["last_scanned_at"] = utc_now().isoformat()
        write_json(CC_STATE_FILE, state)
        print(
            "Common Crawl pages scanned:", start_page, "to", end_page - 1,
            "of", total_pages, "| new hosts:", len(discovered), flush=True,
        )
    except Exception as exc:
        print("Common Crawl discovery unavailable this run:", repr(exc), flush=True)
        if state:
            write_json(CC_STATE_FILE, state)

    return list(discovered.values()), state


def load_previous_sites():
    data = read_json(OUT, {})
    return {
        site["full_name"].lower(): site
        for site in data.get("sites", [])
        if site.get("full_name") and site.get("pages_url")
    }


def main():
    previous = load_previous_sites()
    search_state = load_search_state()
    pending = deque(search_state.get("pending_shards", []))
    completed_this_run = 0
    processed_this_run = 0
    split_this_run = 0
    unresolved_this_run = []
    completed_before = int(search_state.get("completed_shards", 0))
    split_before = int(search_state.get("split_shards", 0))
    unresolved_before = list(search_state.get("unresolved_shards", []))
    search_totals = {}
    found = {}

    print(
        "Starting resumable discovery. Pending query shards:",
        len(pending), "| max query results:", MAX_SEARCH_RESULTS_PER_QUERY,
        flush=True,
    )

    while pending and processed_this_run < MAX_SHARDS_PER_RUN:
        shard = pending.popleft()
        processed_this_run += 1
        query = shard_query(shard)
        try:
            repos, total_count, incomplete, pages_read = github_search(query)
        except Exception as exc:
            # An API failure is not evidence that the search is saturated.
            # Retain the exact shard and resume it later without splitting.
            print("Search shard deferred:", repr(query), repr(exc), flush=True)
            pending.appendleft(shard)
            search_totals[query] = {
                "reported_matches": 0,
                "pages_read": 0,
                "returned": 0,
                "incomplete": True,
                "deferred_error": str(exc)[:500],
            }
            search_state["pending_shards"] = list(pending)
            search_state["completed_shards"] = completed_before + completed_this_run
            search_state["split_shards"] = split_before + split_this_run
            search_state["unresolved_shards"] = (unresolved_before + unresolved_this_run)[-500:]
            search_state["last_scanned_at"] = utc_now().isoformat()
            write_json(SEARCH_STATE_FILE, search_state)
            break
        search_totals[query] = {
            "reported_matches": total_count,
            "pages_read": pages_read,
            "returned": len(repos),
            "incomplete": incomplete,
        }

        for repo in repos:
            found[repo["full_name"].lower()] = repo

        reached_ceiling = total_count >= MAX_SEARCH_RESULTS_PER_QUERY or len(repos) >= MAX_SEARCH_RESULTS_PER_QUERY
        if reached_ceiling or incomplete:
            children = split_shard(shard)
            if children:
                pending.extend(children)
                split_this_run += 1
                print("Split saturated query into", len(children), "smaller time ranges.", flush=True)
            else:
                unresolved_this_run.append({
                    "query": query,
                    "reported_matches": total_count,
                    "reason": "Still saturated or incomplete at one-second resolution.",
                })
                print("Could not split saturated one-second query further:", query, flush=True)
        else:
            completed_this_run += 1

        # Persist search progress after every shard. A later verification or
        # archive failure must never cause completed discovery work to repeat.
        search_state["pending_shards"] = list(pending)
        search_state["completed_shards"] = completed_before + completed_this_run
        search_state["split_shards"] = split_before + split_this_run
        search_state["unresolved_shards"] = (unresolved_before + unresolved_this_run)[-500:]
        search_state["last_scanned_at"] = utc_now().isoformat()
        write_json(SEARCH_STATE_FILE, search_state)

    # Preserve candidates discovered by prior runs and add the new results.
    verification_state = read_json(VERIFY_QUEUE_FILE, {"pending": []})
    verification_queue = {}
    for repo in verification_state.get("pending", []):
        if repo.get("full_name"):
            verification_queue[repo["full_name"].lower()] = repo
    for repo in found.values():
        verification_queue[repo["full_name"].lower()] = repo

    verification_names = list(verification_queue.keys())
    to_check_names = verification_names[:MAX_VERIFY_PER_RUN]
    deferred_names = verification_names[MAX_VERIFY_PER_RUN:]
    to_check = [verification_queue[name] for name in to_check_names]
    # Save every unverified candidate before making API calls. If a request is
    # interrupted, the next daily run can resume instead of losing candidates.
    write_json(VERIFY_QUEUE_FILE, {
        "updated_at": utc_now().isoformat(),
        "pending": list(verification_queue.values()),
    })
    print(
        "Unique repository candidates:", len(verification_queue),
        "| Pages API checks this run:", len(to_check),
        "| deferred checks:", len(deferred_names),
        flush=True,
    )

    verified_now = {}
    removed = set()
    retry_repos = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(pages_record, repo): repo for repo in to_check}
        for future in concurrent.futures.as_completed(futures):
            repo = futures[future]
            try:
                record = future.result()
            except Exception as exc:
                print("Unexpected Pages check error for", repo.get("full_name"), repr(exc), flush=True)
                retry_repos.append(repo)
                continue
            if not record:
                retry_repos.append(repo)
            elif record.get("_not_pages"):
                removed.add(record["full_name"].lower())
            elif record.get("_retry"):
                retry_repos.append(repo)
            else:
                verified_now[record["full_name"].lower()] = record

    # Remove successfully checked candidates from the queue; retry failures later.
    remaining_queue = [verification_queue[name] for name in deferred_names] + retry_repos
    write_json(VERIFY_QUEUE_FILE, {"updated_at": utc_now().isoformat(), "pending": remaining_queue})

    # Re-check existing verified Pages sites on a round-robin queue. Small
    # catalogues are refreshed in one day; larger catalogues rotate fairly.
    recheck_state = read_json(RECHECK_QUEUE_FILE, {"pending": []})
    recheck_queue = {}
    for site in recheck_state.get("pending", []):
        if site.get("full_name"):
            recheck_queue[site["full_name"].lower()] = site
    for site in previous.values():
        if site.get("source") != "common_crawl" and site.get("online") is True and site.get("full_name"):
            recheck_queue.setdefault(site["full_name"].lower(), site)

    recheck_names = list(recheck_queue.keys())
    recheck_batch_names = recheck_names[:MAX_RECHECK_PER_RUN]
    deferred_rechecks = recheck_names[MAX_RECHECK_PER_RUN:]
    write_json(RECHECK_QUEUE_FILE, {
        "updated_at": utc_now().isoformat(),
        "pending": list(recheck_queue.values()),
    })

    refreshed_now = {}
    recheck_removed = set()
    recheck_retry = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(refresh_existing_record, recheck_queue[name]): name
            for name in recheck_batch_names
        }
        for future in concurrent.futures.as_completed(futures):
            name = futures[future]
            try:
                record = future.result()
            except Exception as exc:
                print("Unexpected existing Pages refresh error for", name, repr(exc), flush=True)
                recheck_retry.append(recheck_queue[name])
                continue
            if not record:
                recheck_retry.append(recheck_queue[name])
            elif record.get("_not_pages"):
                recheck_removed.add(name)
            elif record.get("_retry"):
                recheck_retry.append(record.get("repo") or recheck_queue[name])
            else:
                refreshed_now[name] = record

    # Successful entries move to the end, so large catalogues are checked
    # over multiple runs without repeatedly checking only the first page.
    next_rechecks = (
        [recheck_queue[name] for name in deferred_rechecks]
        + list(refreshed_now.values())
        + recheck_retry
    )
    write_json(RECHECK_QUEUE_FILE, {
        "updated_at": utc_now().isoformat(),
        "pending": next_rechecks,
    })

    # Merge fresh checks only after both verification passes have completed.
    combined = dict(previous)
    for key in removed | recheck_removed:
        combined.pop(key, None)
    combined.update(verified_now)
    combined.update(refreshed_now)

    # Common Crawl records are discovery sightings, not live verification.
    commoncrawl_sites, commoncrawl_state = discover_commoncrawl()
    for site in commoncrawl_sites:
        combined[site["full_name"].lower()] = site

    sites = list(combined.values())
    sites.sort(key=lambda site: (
        int(site.get("stars") or 0),
        site.get("updated_at") or "",
    ), reverse=True)

    search_state["pending_shards"] = list(pending)
    search_state["completed_shards"] = completed_before + completed_this_run
    search_state["split_shards"] = split_before + split_this_run
    search_state["unresolved_shards"] = (unresolved_before + unresolved_this_run)[-500:]
    search_state["last_scanned_at"] = utc_now().isoformat()
    write_json(SEARCH_STATE_FILE, search_state)

    commoncrawl_count = sum(1 for site in sites if site.get("source") == "common_crawl")
    api_verified_count = sum(1 for site in sites if site.get("online") is True)
    payload = {
        "updated_at": utc_now().isoformat(),
        "source": "Paginated and recursively sharded GitHub repository search + Pages API + Common Crawl",
        "catalogue_count": len(sites),
        "verified_count": api_verified_count,
        "commoncrawl_site_count": commoncrawl_count,
        "candidate_queue_count": len(remaining_queue),
        "candidate_count_this_run": len(found),
        "pages_api_checked_this_run": len(to_check),
        "pages_api_verified_this_run": len(verified_now),
        "existing_sites_rechecked_this_run": len(refreshed_now),
        "recheck_queue_count": len(next_rechecks),
        "completed_query_shards_total": search_state["completed_shards"],
        "processed_query_shards_this_run": processed_this_run,
        "pending_query_shards": len(pending),
        "split_query_shards_total": search_state["split_shards"],
        "query_results_per_search_max": MAX_SEARCH_RESULTS_PER_QUERY,
        "query_pages_per_search": MAX_SEARCH_PAGES,
        "search_page_size": PER_PAGE,
        "search_queries_this_run": search_totals,
        "unresolved_saturated_queries": search_state["unresolved_shards"],
        "commoncrawl_index": commoncrawl_state.get("crawl_id"),
        "commoncrawl_pages_scanned": commoncrawl_state.get("next_page", 0),
        "commoncrawl_total_pages": commoncrawl_state.get("total_pages"),
        "commoncrawl_scan_complete": commoncrawl_state.get("completed", False),
        "commoncrawl_last_scanned_at": commoncrawl_state.get("last_scanned_at"),
        "coverage_note": (
            "GPF processes up to 1,000 GitHub repository results per query using "
            "10 pages of 100, splitting saturated date ranges recursively. "
            "Common Crawl contributes historical github.io host sightings. "
            "The 1,189,200 BetaScan figure counts technology-detected websites "
            "including custom domains; it is not a public GitHub repository list. "
            "This catalogue is expanding but is not guaranteed to equal that "
            "external estimate or include every currently live GitHub Pages site."
        ),
        "sites": sites,
    }
    write_json(OUT, payload)

    print("Saved catalogue entries:", len(sites), flush=True)
    print("Pages API verified:", api_verified_count, "| Common Crawl sightings:", commoncrawl_count, flush=True)
    print(
        "Query shards processed this run:", processed_this_run,
        "| completed:", completed_this_run,
        "| split:", split_this_run,
        "| pending:", len(pending),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
