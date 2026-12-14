"""Show HN momentum assessment. Run: python run.py

Stages (each saves its result in data/ and is skipped on rerun unless --refresh):
  1. window    Show HN posts in the window that link to GitHub, de-duplicated
  2. signals   GitHub facts per repository
  3. scoring   attention and momentum scores (deterministic)
  4. judgment  model interpretation per repository (skipped with --no-llm)
  5. report    output/ranked_assessment.csv and .md
"""
import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import gh
import hn
import judge
import report
import scoring

DATA, OUT = "data", "output"
SCREEN_LIMIT = 200


def load(name):
    path = f"{DATA}/{name}"
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


def save(name, obj):
    with open(f"{DATA}/{name}", "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="ignore saved data and fetch everything again")
    ap.add_argument("--no-llm", action="store_true", help="skip the model step and use rule-based labels")
    ap.add_argument("--llm", choices=["api", "cli"], default="api",
                    help="api = Anthropic API (needs ANTHROPIC_API_KEY); cli = Claude Code CLI (uses its login)")
    args = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)

    use_llm = not args.no_llm

    def need_github_token():
        if not os.environ.get("GITHUB_TOKEN"):
            sys.exit("Set GITHUB_TOKEN first (see README). Without it GitHub allows only 60 requests an hour.")

    # 1. Window
    window = None if args.refresh else load("window.json")
    if window is None:
        need_github_token()
        print("1/5 Fetching the Show HN window from Hacker News...")
        repos, meta = hn.build_window()
        meta["collected_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        window = {"meta": meta, "repos": repos}
        save("window.json", window)
    meta = window["meta"]
    print(f"    {meta['show_hn_posts_in_window']} Show HN posts, {meta['github_linked_posts']} link to GitHub, "
          f"{meta['unique_repos']} unique repositories")

    # 2. GitHub signals (resumable)
    signals = {} if args.refresh else (load("signals.json") or {})
    todo = [k for k in window["repos"] if k not in signals]
    if todo:
        need_github_token()
        print(f"2/5 Collecting GitHub signals for {len(todo)} repositories...")

        def work(key):
            launch = hn.summarise_posts(window["repos"][key])
            try:
                return key, {**gh.collect(key, launch["launch_at"], meta["collected_at"]), **launch, "linked_repo": key}
            except Exception as e:  # leave it out of the saved data so a rerun retries it
                print(f"    failed on {key}: {e!r}")
                return key, None

        with ThreadPoolExecutor(max_workers=4) as pool:
            for n, (key, row) in enumerate(pool.map(work, todo), 1):
                if row is not None:
                    signals[key] = row
                if n % 10 == 0 or n == len(todo):
                    save("signals.json", signals)
                    print(f"    {n}/{len(todo)}")

    missing = [k for k in window["repos"] if k not in signals]
    if missing:
        sys.exit(f"{len(missing)} repositories failed to collect. Run again to retry them.")

    # Renamed repos can be linked under two names. Merge on the canonical name.
    merged = {}
    for row in signals.values():
        key = row["repo"].lower()
        if key in merged and row.get("available"):
            keep, other = merged[key], row
            keep["hn_post_ids"] = sorted(set(keep["hn_post_ids"]) | set(other["hn_post_ids"]))
            keep["hn_post_count"] = len(keep["hn_post_ids"])
            keep["hn_comments"] = max(keep["hn_comments"], other["hn_comments"])
            if other["hn_points"] > keep["hn_points"]:
                keep.update({k: other[k] for k in ("hn_points", "hn_post_id", "hn_title")})
            continue
        merged[key] = row
    rows = list(merged.values())
    unavailable = [r for r in rows if not r.get("available")]

    # 3. Scores
    print("3/5 Scoring...")
    scored = scoring.score(rows)

    # Screen only if the window is unusually large: keep the 200 repos with the
    # highest max(attention, momentum), so loud-but-hollow launches stay in.
    screened_out = []
    if len(scored) > SCREEN_LIMIT:
        scored.sort(key=lambda r: (max(r["attention_score"], r["momentum_score"]), r["repo"]), reverse=True)
        scored, screened_out = scored[:SCREEN_LIMIT], scored[SCREEN_LIMIT:]
        print(f"    screened {len(scored) + len(screened_out)} down to {len(scored)}")

    # 4. Model judgment. Saved answers are reused, so a model is only called
    # for repositories that have no saved judgment yet.
    if use_llm:
        cache = {} if args.refresh else (load("judgments.json") or {})
        todo = [r for r in scored if r["repo"] not in cache]
        if todo:
            if args.llm == "cli":
                if not shutil.which("claude"):
                    sys.exit("The `claude` command was not found. Install Claude Code and log in, or run with --no-llm.")
                ask, label, workers = judge.judge_cli, f"Claude Code CLI ({judge.CLI_MODEL})", 3
            else:
                if not os.environ.get("ANTHROPIC_API_KEY"):
                    sys.exit("Set ANTHROPIC_API_KEY, or run with --llm cli or --no-llm.")
                import anthropic
                client = anthropic.Anthropic()
                ask, label, workers = (lambda r: judge.judge(client, r)), judge.MODEL, 4
            print(f"4/5 Asking {label} to assess {len(todo)} repositories...")
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for n, (r, j) in enumerate(zip(todo, pool.map(ask, todo)), 1):
                    if j:
                        cache[r["repo"]] = j
                    if n % 5 == 0 or n == len(todo):
                        save("judgments.json", cache)
                        print(f"    {n}/{len(todo)}")
        else:
            print(f"4/5 Using {len(scored)} saved judgments from data/judgments.json")
        for r in scored:
            r["judgment"] = cache.get(r["repo"])
    else:
        print("4/5 Skipping the model step (--no-llm)")

    # 5. Report
    for r in scored:
        r["final_score"] = scoring.final_score(r)
    scored.sort(key=lambda r: (r["final_score"], r["momentum_score"], r["repo"]), reverse=True)
    report.write(scored, unavailable, screened_out, meta, OUT)
    print(f"5/5 Wrote {OUT}/ranked_assessment.csv and {OUT}/ranked_assessment.md ({len(scored)} repositories ranked)")


if __name__ == "__main__":
    main()
