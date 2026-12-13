#!/usr/bin/env python3
"""Build the GPF directory from GitHub's public repository and Pages APIs."""
import concurrent.futures
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sites.json"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"
HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "GPF-Daily-Indexer"}
if TOKEN:
    HEADERS["Authorization"] = "Bearer " + TOKEN

def api_get(url, timeout=18):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))

def search_repositories(query):
    url = API + "/search/repositories?" + urlencode({"q": query, "sort": "updated", "order": "desc", "per_page": 100})
    try:
        return api_get(url).get("items", [])
    except Exception as exc:
        print("Search failed:", query, exc)
        return []

def check_pages(repo):
    full = repo.get("full_name", "")
    if not full:
        return None
    try:
        pages = api_get(API + "/repos/" + full + "/pages")
        url = pages.get("html_url") or repo.get("homepage")
        if not url or not url.startswith("https://"):
            return None
        return {
            "name": repo.get("name"),
            "full_name": full,
            "description": repo.get("description") or "",
            "language": repo.get("language"),
            "stars": repo.get("stargazers_count", 0),
            "forks": repo.get("forks_count", 0),
            "topics": repo.get("topics", []),
            "html_url": repo.get("html_url"),
            "homepage": repo.get("homepage"),
            "pages_url": url.rstrip("/"),
            "updated_at": repo.get("pushed_at") or repo.get("updated_at"),
            "created_at": repo.get("created_at"),
            "default_branch": repo.get("default_branch"),
            "online": True
        }
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None

def main():
    queries = [
        "topic:github-pages",
        "github-pages in:name",
        "github.io in:name",
        "github pages in:description"
    ]
    found = {}
    for query in queries:
        for repo in search_repositories(query):
            found[repo.get("full_name", "")] = repo
        time.sleep(0.4)
    candidates = list(found.values())
    print("Found", len(candidates), "candidate repositories.")
    # Prioritise projects with more stars and recent activity; cap the daily verification workload.
    candidates.sort(key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""), reverse=True)
    candidates = candidates[:260]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        verified = [x for x in pool.map(check_pages, candidates) if x]
    verified.sort(key=lambda x: (x["stars"], x.get("updated_at") or ""), reverse=True)
    # Keep the index useful and compact. A daily run refreshes metadata and drops repositories
    # whose Pages API endpoint is no longer available.
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "GitHub repository search + GitHub Pages API",
        "verified_count": len(verified),
        "candidate_count": len(candidates),
        "sites": verified
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved", len(verified), "verified GitHub Pages sites to", OUT)
    if not verified:
        print("No verified sites returned; preserving the empty valid index.")
    return 0

if __name__ == "__main__":
    sys.exit(main())