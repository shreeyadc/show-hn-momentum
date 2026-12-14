"""Step 3: turn raw signals into scores. Deterministic, no model involved.

Each signal is log-scaled against the largest value in the window, giving a
0-1 score. The log keeps one outlier from flattening everyone else while
still separating a 5-point post from a 250-point one.
"""
from math import log1p

FRESH_DAYS = 30  # a repo created within this many days of its post is a fresh launch

# Attention: how loud the launch was.
ATTENTION_WEIGHTS = {
    "hn_points": 0.50,
    "hn_comments": 0.20,
    "launch_stars": 0.30,   # stars on a fresh repo (see score())
}

# Momentum: what people did after the launch. Only since-launch signals count,
# so an old repository cannot score on its history.
MOMENTUM_WEIGHTS = {
    "outside_people_since_launch": 0.45,        # distinct outsiders filing issues and PRs
    "active_commit_days_since_launch": 0.35,    # sustained development
    "commit_authors_since_launch": 0.20,        # more than one person building
}


def scaled(values):
    """log(1 + v) / log(1 + largest v in the cohort). None counts as 0."""
    clean = [v or 0 for v in values]
    top = max(clean, default=0)
    if top <= 0:
        return [0.0] * len(clean)
    return [log1p(v) / log1p(top) for v in clean]


def weighted(rows, weights):
    cols = {k: scaled([r.get(k) for r in rows]) for k in weights}
    return [round(sum(w * cols[k][i] for k, w in weights.items()), 3) for i in range(len(rows))]


def flags_for(r):
    f = []
    fresh = r["launch_stars"] is not None
    if not fresh:
        f.append("established_before_launch")
    if r["commits_since_launch"] == 0:
        f.append("no_commits_since_launch")
    if r["outside_people_since_launch"] == 0 and r["commit_authors_since_launch"] <= 1:
        f.append("solo_no_outside_engagement")
    if fresh and r["stars_now"] >= 50 and r["hn_points"] <= 5:
        f.append("stars_without_hn_traction")
    if fresh and r["stars_now"] >= 100 and r["outside_people_since_launch"] == 0:
        f.append("stars_without_engagement")
    outside_items = r["outside_issues_since_launch"] + r["outside_prs_since_launch"]
    if outside_items >= 20 and outside_items / max(r["outside_people_since_launch"], 1) >= 10:
        f.append("outside_activity_concentrated")  # few accounts, many items: likely insiders or bots
    if r.get("archived"):
        f.append("archived")
    return f


def baseline_verdict(attention, momentum):
    """Rule-based label. Used as a fallback and as context for the model."""
    if attention >= 0.45 and attention - momentum >= 0.2:
        return "Inflated attention"
    if momentum >= 0.45:
        return "Genuine momentum"
    if attention < 0.2 and momentum < 0.2:
        return "No meaningful traction"
    return "Mixed / unclear"


def score(rows):
    """Add attention, momentum, gap, flags and a baseline verdict to each row."""
    rows = [r for r in rows if r.get("available")]
    for r in rows:
        # Stars on a fresh repo were earned around the launch. On an older repo
        # they are mostly history, so they are not counted as launch attention.
        r["launch_stars"] = r["stars_now"] if r["repo_age_days_at_launch"] <= FRESH_DAYS else None
    att = weighted(rows, ATTENTION_WEIGHTS)
    mom = weighted(rows, MOMENTUM_WEIGHTS)
    for r, a, m in zip(rows, att, mom):
        r["attention_score"] = a
        r["momentum_score"] = m
        r["attention_gap"] = round(a - m, 3)
        r["flags"] = flags_for(r)
        r["baseline_verdict"] = baseline_verdict(a, m)
    return rows


def final_score(r):
    """Ranking score: 75% measured momentum, 25% the model's durability prior."""
    prior = (r.get("judgment") or {}).get("durability_prior")
    if prior is None:
        return r["momentum_score"]
    return round(0.75 * r["momentum_score"] + 0.25 * (prior - 1) / 4, 3)
