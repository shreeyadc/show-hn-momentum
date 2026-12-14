# Show HN momentum assessment

Anson Funds AI & Automation Intern case study, Winter 2027.

This tool takes every Show HN post submitted between 23 and 29 November 2026 that links to a GitHub repository, measures what happened to each repository after its launch, and ranks the set by genuine momentum versus inflated attention.

## Contents

| File | Purpose |
|---|---|
| `MEMO.md` | Written analysis (deliverable 3) |
| `output/ranked_assessment.md` | Ranked assessment, readable (deliverable 2) |
| `output/ranked_assessment.csv` | Ranked assessment with every signal |
| `output/screened_out.csv` | Repositories below the screen, with their signals |
| `run.py` | Runs the whole pipeline (deliverable 1) |
| `hn.py` | Retrieves the window from Hacker News, finds GitHub links, de-duplicates |
| `gh.py` | Collects signals for each repository from the GitHub REST API |
| `scoring.py` | Attention and momentum scores, flags, rule-based baseline label |
| `judge.py` | Language model interpretation of each repository |
| `report.py` | Writes the ranked assessment |
| `test_offline.py` | Checks for URL parsing, de-duplication and scoring logic |
| `data/` | Saved API results and model judgments from the submitted run |

## Result in brief

The window held 1,028 Show HN posts. 323 linked to a GitHub repository, giving 321 unique repositories, of which 319 were still available at collection (14 December 2026, 01:42 UTC). Because that is well above 200, the top 200 by an initial screen are ranked and the other 119 are listed in `output/screened_out.csv`.

## How to run

Requires Python 3.9+.

```
pip install -r requirements.txt
python run.py
```

With the `data/` folder from this repository in place, that command makes no network calls and needs no keys. It recomputes the scores and rewrites the files in `output/` exactly as submitted.

To collect everything again from the APIs:

```
export GITHUB_TOKEN=...        # personal access token, public read-only, no scopes
export ANTHROPIC_API_KEY=...   # only for --llm api
python run.py --refresh
```

Options:

- `--refresh` ignores saved data and fetches everything again. Results will differ slightly, because stars, commits and HN points keep changing.
- `--llm api` (default) calls the Anthropic API for any repository without a saved judgment. `ANTHROPIC_MODEL` overrides the model (default `claude-sonnet-5-5`).
- `--llm cli` does the same through the Claude Code CLI (`claude -p`) using its logged-in account. `CLAUDE_CLI_MODEL` overrides the model (default `sonnet`).
- `--no-llm` skips the model and labels each repository with the rule-based baseline.

Each stage saves its result in `data/`, so an interrupted run resumes where it stopped.

## Method

**1. Window (`hn.py`).** The Algolia HN Search API is queried for `show_hn` stories with `created_at` in the window. Algolia returns at most 1,000 hits per query, so a time range holding more is split in half until each piece fits. A post counts if its submission URL is a `github.com/owner/repo` link (links into a repository, such as `/tree/main`, count; profiles, gists and `github.io` pages do not). Points and comment counts are then refreshed from the official Firebase item API, and dead or deleted posts are dropped. Repositories are de-duplicated on lowercase `owner/repo`, and again on GitHub's canonical name so that a renamed repository linked under two names is counted once. When a repository has several posts, the earliest is the launch time and the highest-scoring post supplies the points.

**2. Signals (`gh.py`).** For each repository:

- Repository facts: stars, forks, watchers, creation date, topics, language, licence.
- Development since launch: commits, distinct commit authors, number of days with commits.
- Outside engagement since launch: issues and pull requests opened by people who are not owners, members or collaborators, and the number of distinct people behind them.
- Breadth: total contributors and total commits.
- The README, for the model.

**3. Scores (`scoring.py`).** Each signal is log-scaled against the largest value in the window to give a 0 to 1 score, then combined:

- Attention = HN points (50%), launch stars (30%), HN comments (20%). Launch stars are the stars of a repository created within 30 days of its post. Stars on older repositories are mostly history and are not counted as launch attention.
- Momentum = distinct outside people opening issues or PRs (45%), days with commits (35%), commit authors (20%). Only activity after the launch counts, so an old repository cannot score on its history.
- Attention gap = attention minus momentum. A large gap is a loud launch with little follow-through.

Flags mark specific patterns: `established_before_launch`, `no_commits_since_launch`, `solo_no_outside_engagement`, `stars_without_hn_traction`, `stars_without_engagement`, and `outside_activity_concentrated` (many issues or PRs from very few accounts, which usually means team members or automation, not users).

**4. Judgment (`judge.py`).** A language model receives the measured facts and README text for one repository and returns a description, a category, a durability prior from 1 to 5 (how likely the problem and audience are to sustain adoption), a verdict, a reasoning sentence and a confidence level.

**5. Ranking.** Final score = 75% momentum score + 25% durability prior. Measured behaviour dominates; the model's reading of what the project is can move a repository only within that bound.

## Where a language model is used, and where it is not

| Task | Done by | Why |
|---|---|---|
| API calls, pagination, rate limits | Code | Must be complete and exact |
| Enumerating the window, finding GitHub links, de-duplication | Code | A missed or double-counted repository corrupts everything downstream |
| Matching a repository to its HN post | Code | Exact key match on the parsed URL |
| All counts, scores, flags, screening and ranking arithmetic | Code | Values that must be accurate |
| The figures quoted at the end of each rationale | Code | Inserted from the measured values, not written by the model |
| Describing what a project is and the problem it solves | Model | Requires reading a README and title |
| Durability prior | Model | A judgment about the need and the audience |
| Verdict, reasoning sentence, confidence | Model | Weighing signals that can disagree, in context |

The only number the model contributes is its 1 to 5 prior. In `judge.py` the model is told to use the measured facts as given, its answer is forced into a fixed schema, and the README is passed as untrusted text with an instruction to ignore anything inside it that reads as an instruction.

**How the model step was run for the submitted outputs.** No API credit was available, so the judgments in `data/judgments.json` were produced in a Claude chat session (Claude Fable 5.2) instead of through `judge.py`. The model was given the same instructions and, for each of the 200 screened repositories, the measured facts, the HN title, the GitHub description and the opening of the README. It returned the description, category, prior, verdict, confidence and reasoning sentence. The sentence of figures that ends each rationale was then filled in by code from `data/signals.json`. The API and CLI paths in `judge.py` are the intended automated route and were tested against simulated responses only.

Claude was also used to help write and review the code and the memo.

## Assumptions

- The window is 23 November 00:00:00 UTC to 29 November 23:59:59 UTC.
- "Links to a GitHub repository" means the post's submission URL. Text-only posts that mention a repository in the body are not included.
- The launch time is the time of the earliest Show HN post in the window for that repository.
- Every repository produced by the rule is assessed, including long-established projects that were posted in the window. They are flagged `established_before_launch`, and their verdicts say where momentum predates the post.
- "Outside" people are those GitHub labels as having no owner, member or collaborator role on the repository.
- Screen: because the window produced more than 200 repositories, the 200 with the highest value of max(attention, momentum) are ranked. Screening on either score keeps both strong projects and loud-but-hollow launches in view; what is dropped had neither attention nor activity.
- Repositories that were deleted or made private by collection time are listed separately and not ranked.

## Limitations

- Star timestamps could not be collected. GitHub refused the stargazer list for the tokens available (403 for a fine-grained token, 404 for a classic token, an empty list from GraphQL). Stars therefore cannot be split into a launch spike and later growth, and are treated as attention only. With timestamps, the share of stars arriving after the first 48 hours would be the first signal to add to momentum.
- GitHub labels organisation members with private membership as outsiders, so team activity can look like outside engagement. The `outside_activity_concentrated` flag and the model's reading of it reduce this, but do not remove it.
- Launches were two to three weeks old at collection. Small absolute numbers are normal, and confidence levels reflect that.
- Stars can be bought or driven from outside HN, and a single snapshot cannot verify them.
- Commit counts cover the default branch only, capped at 500 since launch. Issue and PR counts are capped at 300 since launch.
- Scores are relative to this week's cohort and are not comparable across weeks.
