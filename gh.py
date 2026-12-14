"""Step 2: pull raw facts for each repository from the GitHub REST API.

Deterministic. Every number in the final report comes from here or hn.py.
"""
import os
import re
import time
from datetime import datetime

import requests

API = "https://api.github.com"
OUTSIDER = {"NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER"}

_session = requests.Session()


def _headers(accept):
    h = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def http_get(path, params=None, accept="application/vnd.github+json"):
    """GET against the GitHub API. Returns the Response, or None on 404/409/451.

    Waits out rate limits and retries server errors.
    """
    url = path if path.startswith("http") else API + path
    for attempt in range(6):
        try:
            r = _session.get(url, params=params, headers=_headers(accept), timeout=30)
        except requests.RequestException:
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 200:
            return r
        if r.status_code in (404, 409, 410, 422, 451):  # gone, empty repo, blocked
            return None
        if r.status_code in (403, 429):
            limited = (r.headers.get("X-RateLimit-Remaining") == "0" or "Retry-After" in r.headers
                       or "rate limit" in r.text.lower())
            if not limited:  # e.g. contributor list too large to compute
                return None
            if r.headers.get("X-RateLimit-Remaining") == "0":
                wait = int(r.headers.get("X-RateLimit-Reset", time.time() + 60)) - time.time()
            else:
                wait = int(r.headers.get("Retry-After", 60))
            time.sleep(max(5, min(wait + 2, 3700)))
            continue
        time.sleep(3 * (attempt + 1))
    return None


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def last_page(resp):
    """Number of the last page from the Link header (1 if there is none)."""
    m = re.search(r'[?&]page=(\d+)[^>]*>;\s*rel="last"', resp.headers.get("Link", ""))
    return int(m.group(1)) if m else 1


def count_items(path, params=None):
    """Exact item count for a list endpoint, using per_page=1 and the Link header."""
    resp = http_get(path, {**(params or {}), "per_page": 1})
    if resp is None:
        return None
    if 'rel="last"' in resp.headers.get("Link", ""):
        return last_page(resp)
    return len(resp.json())


def commits_since(repo, cutoff):
    """Commits on the default branch at or after `cutoff` (up to 500)."""
    commits = []
    for page in range(1, 6):
        resp = http_get(f"/repos/{repo}/commits",
                        {"since": cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"), "per_page": 100, "page": page})
        if resp is None:
            break
        batch = resp.json()
        commits += batch
        if len(batch) < 100:
            break
    authors, days = set(), set()
    for c in commits:
        login = (c.get("author") or {}).get("login")
        ident = login or ((c.get("commit") or {}).get("author") or {}).get("email") or "unknown"
        if not ident.endswith("[bot]"):
            authors.add(ident.lower())
        date = ((c.get("commit") or {}).get("author") or {}).get("date")
        if date:
            days.add(date[:10])
    return {
        "commits_since_launch": len(commits),
        "commit_authors_since_launch": len(authors),
        "active_commit_days_since_launch": len(days),
    }


def outside_engagement(repo, cutoff):
    """Issues and PRs opened since launch by people outside the project."""
    items = []
    for page in range(1, 4):
        resp = http_get(f"/repos/{repo}/issues",
                        {"state": "all", "since": cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"), "sort": "created",
                         "direction": "desc", "per_page": 100, "page": page})
        if resp is None:
            break
        batch = resp.json()
        items += batch
        if len(batch) < 100:
            break
    issues = prs = 0
    people = set()
    for it in items:
        user = it.get("user") or {}
        if parse_time(it["created_at"]) < cutoff:
            continue
        if user.get("type") == "Bot" or it.get("author_association") not in OUTSIDER:
            continue
        if "pull_request" in it:
            prs += 1
        else:
            issues += 1
        people.add(user.get("login"))
    return {
        "outside_issues_since_launch": issues,
        "outside_prs_since_launch": prs,
        "outside_people_since_launch": len(people),
    }


def collect(repo, launch_at, collected_at):
    """All raw signals for one repo. `repo` is 'owner/repo' as linked on HN."""
    launch = parse_time(launch_at)
    now = parse_time(collected_at)
    resp = http_get(f"/repos/{repo}")
    if resp is None:
        return {"repo": repo, "available": False}
    info = resp.json()
    name = info["full_name"]  # canonical name, follows renames
    out = {
        "repo": name,
        "available": True,
        "url": info["html_url"],
        "gh_description": info.get("description") or "",
        "language": info.get("language"),
        "topics": info.get("topics") or [],
        "license": (info.get("license") or {}).get("spdx_id"),
        "created_at": info["created_at"],
        "pushed_at": info.get("pushed_at"),
        "is_fork": info.get("fork", False),
        "archived": info.get("archived", False),
        "stars_now": info.get("stargazers_count", 0),
        "forks": info.get("forks_count", 0),
        "watchers": info.get("subscribers_count", 0),
        "repo_age_days_at_launch": round((launch - parse_time(info["created_at"])).total_seconds() / 86400, 1),
        "days_since_launch": round((now - launch).total_seconds() / 86400, 1),
    }

    out.update(commits_since(name, launch))
    out["commits_total"] = count_items(f"/repos/{name}/commits")
    out["contributors_total"] = count_items(f"/repos/{name}/contributors", {"anon": "true"})
    out.update(outside_engagement(name, launch))

    readme = http_get(f"/repos/{name}/readme", accept="application/vnd.github.raw+json")
    out["readme_excerpt"] = readme.text[:4000] if readme is not None else ""
    return out
