"""Offline checks for the exact-logic pieces. Run: python test_offline.py"""
from hn import parse_github_repo, summarise_posts
from scoring import baseline_verdict, scaled

assert parse_github_repo("https://github.com/Foo/Bar") == "foo/bar"
assert parse_github_repo("https://github.com/foo/bar.git") == "foo/bar"
assert parse_github_repo("https://www.github.com/foo/bar/tree/main/docs?x=1#y") == "foo/bar"
assert parse_github_repo("http://github.com/foo/bar/") == "foo/bar"
assert parse_github_repo("https://github.com/foo") is None            # profile
assert parse_github_repo("https://github.com/orgs/foo/projects") is None
assert parse_github_repo("https://gist.github.com/foo/abc123") is None
assert parse_github_repo("https://foo.github.io/bar") is None
assert parse_github_repo("https://example.com/github.com/foo/bar") is None
assert parse_github_repo(None) is None

assert scaled([0, 3, 15]) == [0.0, 0.5, 1.0]     # log(4) / log(16) = 0.5
assert scaled([None, 7]) == [0.0, 1.0]
assert scaled([0, 0]) == [0.0, 0.0]

posts = [
    {"id": 2, "title": "second", "points": 90, "comments": 4, "created_at": "2026-11-25T10:00:00+00:00"},
    {"id": 1, "title": "first", "points": 3, "comments": 9, "created_at": "2026-11-23T10:00:00+00:00"},
]
s = summarise_posts(posts)
assert s["launch_at"] == "2026-11-23T10:00:00+00:00" and s["hn_post_id"] == 2
assert s["hn_points"] == 90 and s["hn_comments"] == 9 and s["hn_post_ids"] == [1, 2]

assert baseline_verdict(0.7, 0.3) == "Inflated attention"
assert baseline_verdict(0.7, 0.6) == "Genuine momentum"
assert baseline_verdict(0.1, 0.1) == "No meaningful traction"
assert baseline_verdict(0.3, 0.3) == "Mixed / unclear"
print("all offline checks passed")
