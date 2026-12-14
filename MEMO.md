# Written analysis: Show HN launches, 23-29 November 2026

## The most misleading launch: rxliuli/sim-drop

SimDrop, a utility that shows running iOS simulators in the macOS Finder sidebar, drew 64 points and 21 comments, the fourth-highest score among the 319 GitHub-linked launches in the window and the third-highest attention score (0.68). In the 17 days that followed, the repository received 4 commits on 2 days from a single author, 1 issue from 1 outside person, no pull requests, 79 stars and 1 fork. Its momentum score is 0.21, which ranks 149th of 319, and its gap between attention and momentum is the widest of any loud launch.

The attention was real but it measured the wrong thing. Readers rewarded a neat, finished idea that is understood in one sentence. A single-purpose utility that is complete on day one gives nobody a reason to return or contribute, so the score says nothing about adoption.

Two launches from the same week show what the score missed. gary23w/f-ck_data_brokers (262 points) converted its attention: 54 outside people opened 50 issues and 63 pull requests, and 28 authors committed on 18 days. danieldaeschle/rusty-teams received 8 points, yet 55 outside people opened 111 issues and 158 pull requests. Across all 319 repositories the rank correlation between HN points and the momentum score is 0.04, and 14 of the 20 highest-momentum repositories had 3 points or fewer.

## How the approach separates signal from noise

1. **Attention and momentum are measured separately.** Attention is what happened at launch: HN points, comments, and stars on a newly created repository. Momentum uses only what people did afterwards: distinct outside people opening issues and pull requests, days with commits, and the number of commit authors. A project is judged by the second, and flagged when the first is much larger.
2. **People are counted, not volume.** Distinct outside participants carry the most weight because they are the hardest signal to manufacture. High issue or PR volume from very few accounts is flagged as likely team or automated activity; two repositories had over 100 "outside" pull requests from one or two accounts.
3. **History is excluded.** Old repositories posted in the window cannot score on existing stars, forks or contributors, and their verdicts state where momentum predates the post.
4. **Code decides what is measurable; a model judges what is not.** Every count, score and rank is computed deterministically. The model reads what each project is and assigns a durability prior and verdict, limited to 25% of the ranking score.
5. **Confidence is stated.** With two to three weeks of history most signals are small, so only 15 of 200 verdicts are rated High.

## Limits

GitHub refused access to star timestamps, so stars could not be split into launch spike and later growth and are treated as attention only. Stars driven from outside HN, such as the 4,458 on pierridotite/mobile-agent-testers against 1 HN point, cannot be verified from a single snapshot.
