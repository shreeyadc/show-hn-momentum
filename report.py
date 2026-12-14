"""Step 5: write the ranked assessment as CSV (full detail) and Markdown (readable)."""
import csv

CSV_COLUMNS = [
    "rank", "repo", "url", "hn_url", "description", "category", "verdict", "confidence", "rationale",
    "final_score", "momentum_score", "attention_score", "attention_gap", "durability_prior", "flags",
    "hn_points", "hn_comments", "hn_post_count", "launch_at", "days_since_launch", "repo_age_days_at_launch",
    "stars_now", "launch_stars",
    "commits_total", "commits_since_launch", "commit_authors_since_launch",
    "active_commit_days_since_launch", "contributors_total", "forks", "watchers",
    "outside_issues_since_launch", "outside_prs_since_launch", "outside_people_since_launch",
    "language", "topics", "baseline_verdict", "judged_by",
]


def flatten(r, rank):
    j = r.get("judgment") or {}
    row = dict(r)
    row.update({
        "rank": rank,
        "hn_url": f"https://news.ycombinator.com/item?id={r['hn_post_id']}",
        "description": j.get("description") or r.get("gh_description") or r.get("hn_title"),
        "category": j.get("category", ""),
        "verdict": j.get("verdict") or r["baseline_verdict"],
        "confidence": j.get("confidence", "Low"),
        "rationale": j.get("rationale") or "Rule-based label from the measured scores; no model judgment available.",
        "durability_prior": j.get("durability_prior", ""),
        "judged_by": j.get("model", "rules only"),
        "flags": "; ".join(r.get("flags", [])),
        "topics": "; ".join(r.get("topics", [])),
    })
    return row


def cell(v):
    return "n/a" if v is None else str(v).replace("|", "/").replace("\n", " ")


def commits(r):
    """Commit counts are capped at 500 by the collector."""
    return "500+" if r["commits_since_launch"] >= 500 else str(r["commits_since_launch"])


def write(rows, unavailable, screened_out, meta, out_dir):
    flat = [flatten(r, i + 1) for i, r in enumerate(rows)]

    with open(f"{out_dir}/ranked_assessment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(flat)

    lines = [
        "# Ranked assessment: Show HN launches, 23-29 November 2026",
        "",
        f"Data collected {meta['collected_at']} UTC. {meta['show_hn_posts_in_window']} Show HN posts in the window, "
        f"{meta['github_linked_posts']} linking to a GitHub repository, {meta['unique_repos']} unique repositories "
        f"after de-duplication, {len(rows)} ranked below.",
        "",
        "Ranked from most to least genuine momentum. Scores are 0-1. Full signals for every repository are in `ranked_assessment.csv`.",
        "",
        "| # | Repository | What it is | HN pts / comments | Stars (repo age at launch, days) | Commits (authors, active days) since launch | Outside people (issues / PRs) since launch | Momentum | Attention | Verdict | Confidence | Rationale |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in flat:
        lines.append("| " + " | ".join([
            str(r["rank"]),
            f"[{r['repo']}]({r['url']}) ([HN]({r['hn_url']}))",
            cell(r["description"]),
            f"{r['hn_points']} / {r['hn_comments']}",
            f"{r['stars_now']} ({r['repo_age_days_at_launch']})",
            f"{commits(r)} ({r['commit_authors_since_launch']}, {r['active_commit_days_since_launch']})",
            f"{r['outside_people_since_launch']} ({r['outside_issues_since_launch']} / {r['outside_prs_since_launch']})",
            str(r["momentum_score"]), str(r["attention_score"]),
            r["verdict"], r["confidence"], cell(r["rationale"]),
        ]) + " |")

    loud = sorted((r for r in flat if r["attention_score"] >= 0.45),
                  key=lambda r: r["attention_gap"], reverse=True)[:8]
    if loud:
        lines += ["", "## Largest gaps between attention and momentum",
                  "", "Among the loudest launches (attention score of 0.45 or more), these have the widest gap between how loud the launch was and what followed.",
                  "", "| Repository | Attention | Momentum | Gap | HN pts / comments | Stars | Commits since launch | Outside people |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in loud:
            lines.append(f"| {r['repo']} | {r['attention_score']} | {r['momentum_score']} | {r['attention_gap']} | "
                         f"{r['hn_points']} / {r['hn_comments']} | {r['stars_now']} | "
                         f"{commits(r)} | {r['outside_people_since_launch']} |")

    if unavailable:
        lines += ["", "## Repositories no longer available",
                  "", "Linked from a Show HN post in the window but deleted, private or renamed away by collection time. Not ranked.", ""]
        lines += [f"- {u['linked_repo']} ([HN](https://news.ycombinator.com/item?id={u['hn_post_id']}), {u['hn_points']} points)"
                  for u in unavailable]

    if screened_out:
        lines += ["", f"## Screened out ({len(screened_out)})",
                  "", "Below the top 200 by max(attention, momentum). Signals are in `screened_out.csv`."]
        with open(f"{out_dir}/screened_out.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(flatten(r, "") for r in screened_out)

    with open(f"{out_dir}/ranked_assessment.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
