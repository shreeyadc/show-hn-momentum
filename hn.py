"""Step 1: enumerate the Show HN window and find the GitHub-linked posts.

Everything here is deterministic: API calls, URL parsing, de-duplication.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

ALGOLIA = "https://hn.algolia.com/api/v1/search_by_date"
FIREBASE = "https://hacker-news.firebaseio.com/v0/item/{}.json"

# 23-29 November 2026 inclusive, interpreted in UTC (end is exclusive).
WINDOW_START = datetime(2026, 11, 23, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 11, 30, tzinfo=timezone.utc)

ALGOLIA_MAX_HITS = 1000  # Algolia will not page past 1000 hits per query

# First path segments on github.com that are not repository owners.
NOT_OWNERS = {
    "orgs", "sponsors", "topics", "features", "marketplace", "apps", "collections",
    "about", "pricing", "login", "signup", "settings", "notifications", "explore",
    "trending", "search", "users", "enterprise", "readme", "events", "issues",
    "pulls", "codespaces", "discussions", "security", "site", "customer-stories",
    "solutions", "resources", "blog", "contact", "join", "new", "organizations",
}


def http_get(url, params=None):
    """GET with retries. Returns parsed JSON."""
    for attempt in range(5):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Request failed after retries: {url} {params}")


def parse_github_repo(url):
    """Return 'owner/repo' (lowercase) if the URL points at a GitHub repository, else None.

    Accepts links into a repo (e.g. /owner/repo/tree/main). Rejects profiles,
    gists, github.io pages and GitHub's own site pages.
    """
    if not url:
        return None
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0].lower(), parts[1].lower()
    if owner in NOT_OWNERS:
        return None
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not repo:
        return None
    return f"{owner}/{repo}"


def fetch_show_hn(start_ts, end_ts):
    """All Show HN stories with start_ts <= created_at < end_ts.

    Algolia caps a query at 1000 hits, so a range that holds more is split in
    half until every piece fits.
    """
    params = {
        "tags": "show_hn",
        "numericFilters": f"created_at_i>={start_ts},created_at_i<{end_ts}",
        "hitsPerPage": ALGOLIA_MAX_HITS,
        "page": 0,
    }
    data = http_get(ALGOLIA, params)
    if data["nbHits"] > ALGOLIA_MAX_HITS and end_ts - start_ts > 1:
        mid = (start_ts + end_ts) // 2
        return fetch_show_hn(start_ts, mid) + fetch_show_hn(mid, end_ts)
    hits = list(data["hits"])
    for page in range(1, data.get("nbPages", 1)):
        params["page"] = page
        hits += http_get(ALGOLIA, params)["hits"]
    return hits


def refresh_from_firebase(post):
    """Overwrite points/comments with the official HN item API values."""
    try:
        item = http_get(FIREBASE.format(post["id"]))
    except RuntimeError:
        return post
    if item:
        post["points"] = item.get("score", post["points"])
        post["comments"] = item.get("descendants", post["comments"])
        post["dead"] = bool(item.get("dead") or item.get("deleted"))
    return post


def build_window():
    """Return (repos, meta). repos maps 'owner/repo' to its HN post(s)."""
    hits = fetch_show_hn(int(WINDOW_START.timestamp()), int(WINDOW_END.timestamp()))
    seen, posts = set(), []
    for h in hits:
        if h["objectID"] in seen:
            continue
        seen.add(h["objectID"])
        repo = parse_github_repo(h.get("url"))
        if repo is None:
            continue
        posts.append({
            "id": int(h["objectID"]),
            "repo": repo,
            "title": h.get("title") or "",
            "url": h.get("url"),
            "author": h.get("author"),
            "points": h.get("points") or 0,
            "comments": h.get("num_comments") or 0,
            "created_at": datetime.fromtimestamp(h["created_at_i"], timezone.utc).isoformat(),
            "dead": False,
        })

    with ThreadPoolExecutor(max_workers=8) as pool:
        posts = list(pool.map(refresh_from_firebase, posts))
    live = [p for p in posts if not p["dead"]]

    repos = {}
    for p in live:
        repos.setdefault(p["repo"], []).append(p)

    meta = {
        "window_start_utc": WINDOW_START.isoformat(),
        "window_end_utc_exclusive": WINDOW_END.isoformat(),
        "show_hn_posts_in_window": len(seen),
        "github_linked_posts": len(posts),
        "dead_or_deleted_posts_dropped": len(posts) - len(live),
        "unique_repos": len(repos),
    }
    return repos, meta


def summarise_posts(posts):
    """Collapse one repo's HN posts into a single launch record."""
    best = max(posts, key=lambda p: p["points"])
    return {
        "launch_at": min(p["created_at"] for p in posts),  # first submission
        "hn_post_id": best["id"],
        "hn_title": best["title"],
        "hn_points": best["points"],
        "hn_comments": max(p["comments"] for p in posts),
        "hn_post_count": len(posts),
        "hn_post_ids": sorted(p["id"] for p in posts),
    }
