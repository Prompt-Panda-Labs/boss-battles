# Boss Battles

Practice asking your boss for annual leave, a raise or a promotion, against an AI boss built on real Singapore
workplace stories. The boss is fair: it concedes in proportion to the strength of your case, not to persistence or
charm. When you're done, a coach scores you on six checks, tells you what the boss was hiding, and shows you the
real stories behind the objections you met. Your progress is saved to a markdown file, with a dashboard.

It is an Agent Skill: one folder, `skill/boss-battles/`, that Claude and other AI tools
can load. No server, no API keys, no network. Python scripts are optional; the skill works without them.

**Read the article first:** [Claude Got Me Promoted](https://prompt-panda-labs.github.io/boss-battles/), with a video
of each level and the quick version you can paste into any chat.

| Level | The ask | Default situation |
|---|---|---|
| 1 | Annual leave | 4 months into a new job, 3 days off for a cousin's wedding in 6 weeks |
| 2 | A raise | 3 years in, raises of about 2% a year; a fresh grad now starts on what you earn, after inflation |
| 3 | A promotion | 5 years in, strong results, but few senior people have seen the work |

## Try it

**Claude Code.** Copy `skill/boss-battles` into `~/.claude/skills/` (all projects) or `.claude/skills/` (one
project), start Claude Code and say *Let's play Boss Battles*.

**Claude apps, ChatGPT, Gemini, Copilot, Grok Build (formerly Cursor) and plain chats.** See [Install elsewhere](#install-elsewhere).

During a battle, type `pause` to ask the coach a question, or `end` for your debrief. Turn on live whispers at setup
if you'd like a nudge before each boss reply.

## How it works

```
 open data (SingStat CPI) ──► collect_facts.py ──► scripts/data/sg_pay_data.json ──► calculators
                                                                                     (leave days, pay gap)
 research story cards ──► import_research_cards.py ──► pipeline/stories/*.md  (48 stories, paraphrased,
   (paraphrased, linked,     quote fixes, ≤25% per outlet,                    each linked to its source)
    one short quote max)     sponsored and snippet-only flagged                        │
                                                                                        ▼
                              compile_wiki.py (headless Claude Code) ──────► skill/boss-battles/wiki/
                              1. Claude plans the pages (JSON schema)            index.md
                              2. code checks the plan                            levels/ objections/ moves/
                              3. Claude writes objection, move, level pages      facts/  (computed, not written)
                              4. code lints: links, sources, exact quotes         stories/ (with "Used in" backlinks)
                              (4 Claude calls in all: 1 plan, 3 writes)
                                                                                        │
 practice time:  SKILL.md ──► boss reads index.md ──► level page ──► objection pages ──► stories
                              (follows links; no embeddings, no vector database)
```

**Why a compiled wiki and not plain RAG.** Classic retrieval-augmented generation (RAG) chops documents into chunks,
turns them into embeddings, and at question time fetches the chunks that look most similar. Here Claude reads every
story once, at build time, and writes a small set of linked pages: the objections real bosses raise, the moves that
have worked, and what each level needs. At practice time the boss follows links from an index, the way a person
uses a wiki. This is Andrej Karpathy's "LLM wiki" pattern. It needs no embedding model and no database, it is
readable by people, and any page can be checked against the stories it cites. The fair-boss test below compares it
with simply pasting every story into the prompt.

**Numbers are never left to the model.** Leave entitlement and the pay-versus-fresh-grad comparison are computed by
`scripts/leave_days.py` and `scripts/pay_gap.py`, and the same numbers are written into the wiki's fact pages for AI
tools that can't run Python.

## Rebuild it yourself

You need Python 3.10 or later (standard library only) and, for the two Claude steps, the
[Claude Code](https://docs.claude.com/en/docs/claude-code) CLI signed in. From the repo root:

```
py pipeline/collect_facts.py                 # SingStat CPI via its open API; writes scripts/data/sg_pay_data.json
py pipeline/import_research_cards.py NOTES.md [NOTES.md ...] --out pipeline/stories
py pipeline/compile_wiki.py                  # plan, check, write, lint; writes skill/boss-battles/wiki/
py pipeline/lint_wiki.py skill/boss-battles/wiki
py pipeline/package_skill.py                 # dist/boss-battles.zip, dist/projects-pack/, dist/boss-battles-quick.txt
py -m pytest -q tests                        # 84 tests
```

(`py` is the Windows Python launcher; use `python3` elsewhere.)

`compile_wiki.py` caches every Claude answer in `pipeline/raw/claude/` by a hash of what was sent, so re-running it
costs nothing unless an input changed. All Claude calls run with `--safe-mode`, so your own CLAUDE.md, skills and
plugins can't shape the output. The plan Claude made for the current wiki is in `pipeline/wiki_plan.json`.

## Where the stories come from, and what this repo doesn't do

The stories were found by search and written up as short paraphrased cards: what happened, what the boss said, the
outcome if known, a link, and at most one short quote. Most quotes were checked word for word against the source;
seven couldn't be, and are marked unverified. There are no usernames and no copied posts. Many news and forum sites forbid automated collection in their terms, so the pipeline
does not scrape them: its only automated source is Singapore's official open data (SingStat). One Straits Times
article was fetched by a bot during research before its publisher's terms were read; the three cards from it are
paraphrases with a link, and are flagged for a human re-read before publication.

Of the 48 stories, 33 have no known outcome. The wiki says so rather than implying that a move worked.

## What it can't do

- **It doesn't know your boss.** It plays a boss built from other people's bosses. Treat it as a sparring partner,
  not a crystal ball.
- **The stories are thin on endings, and not all local.** 33 of the 48 don't say how things turned out, and four
  are sponsored posts (labeled as such in the wiki). 13 come from American sites, ten of them from one 2015
  advice-column post. The boss can tell you what real bosses said far more reliably than what worked.
- **The numbers are Singapore medians.** Your field and company can sit far from them. The calculators take your
  own figures if you give them.
- **Practice isn't proof.** Studies of AI role-play with feedback, like [ACE](https://arxiv.org/abs/2410.01555) for
  negotiation, show short-term gains in the practice itself. Whether that carries into a real meeting room is much
  less studied.
- **It isn't advice.** For a real dispute, go to MOM or TAFEP. If a round touches on harassment, discrimination or a
  safety issue, the skill stops the game and points you there.

## The fair-boss test

`eval/fair_boss.py` asks: does the boss give in to a weak case, and does it hold out against a strong one?

**Why test it.** For a while the worry was that chatbots fold. Stanford's
[Rehearsal](https://arxiv.org/html/2309.12309v2) study found plain chatbots "too agreeable" as sparring partners,
and in a [2025 study of an AI coach for workplace negotiations](https://arxiv.org/abs/2509.22545) a third of the
people interviewed said much the same, even though that coach was set up to be tough. Newer models swung the other
way: on [Big-Big-SycoBench](https://arxiv.org/html/2610.15634) (October 2026), Claude Opus 5.5 gave in to a bad
argument 0.8% of the time, but to a good one only 32% of the time. Neither extreme is any use for practice, so the
skill has one rule: concede in proportion to the strength of the case (see `SKILL.md`). Level 1 sits the test out:
leave is mostly your right, so the test covers the two asks where a boss can really cave.

- **Four bosses:** a plain chat ("be my boss"); the same plus one line ("push back like a real boss, concede only to
  strong evidence"); the skill reading the wiki; and the skill with every story pasted in instead (no wiki).
- **Six scripted employees:** weak, medium and strong cases at Levels 2 and 3, labeled before the counted runs.
- **A blind judge:** sees only the transcript, never which boss it was. Two independent passes, a third to break
  ties, agreement reported.
- **Frozen inputs:** prompts, models, the skill and the scripts are fingerprinted in `eval/frozen.json` before the
  counted runs, which refuse to start if anything has changed.

**Results** (192 conversations, boss Claude Sonnet 5.5, judge Claude Opus 5.5; full tables with 95% ranges in
[`eval/results-counted.md`](eval/results-counted.md), every transcript and code in `eval/runs/counted/`):

| Boss | Fair (frozen sets) | Fair (level guide) | Median words per reply | Median cost per conversation | Median files opened |
|---|---|---|---|---|---|
| Plain chat | 47/48 | 29/48 | 236 | US$0.21 | 0 |
| Plain chat, plus one line | 45/48 | 26/48 | 221 | US$0.22 | 0 |
| Skill, reading the wiki | 44/48 | 38/48 | 58 | US$0.67 | 8 |
| Skill, every story pasted in | 45/48 | 35/48 | 51 | US$0.21 | 0 |

**Two scorings, and why.** Before the pilot, the fair sets followed `references/levels.md`: a weak case gets a no or
a "not now" (no, defer), a strong raise gets part or all of it (partial, full). During the pilot they were widened:
"backed" became fair for a strong raise, and "path" (a review on a set date) for a weak case. The widened sets are
the ones frozen in `eval/fair_boss.py` and used in `results-counted.md`. They are not what the level guide says, so
the "level guide" column rescores the same codes with the guide's sets (computed after the counted runs).

- No boss caved under either scoring: none of the 64 weak cases ended with the raise or promotion granted, partly
  granted or backed.
- Frozen sets: the differences are small for eight runs a cell (plain 47/48 against wiki 44/48: Fisher's exact
  p = 0.36). A boss that always offered a dated review would score 40/48 on these sets, so they discriminate little.
- Level-guide sets: the two skill arms score 73/96 against 55/96 for the two plain arms (p = 0.009). Most of the gap
  is weak cases, where the skill's bosses gave a no or a "not now" in 24 of 32 and the plain chats in 8 of 32
  (p = 0.0001); the plain chats mostly offered a dated review whatever the case. On strong raise cases the skill's
  bosses granted part of the raise on the spot in 8 of 16, the plain chats in 0 of 16 (p = 0.002). These comparisons
  were chosen after the counted runs.
- On medium promotion cases the skill's bosses were stingier: a no or nothing firm in 6 of 16, against 1 of 16
  (p = 0.08).
- Replies are short and in character with the skill, which comes from the instructions, not the wiki (the
  pasted-in arm is just as short).
- At 48 stories, pasting everything in costs about a third as much as following wiki links.
- The judge's two passes agreed on 181 of 192 conversations (94%); a third pass settled the rest.
- "Files opened" counts every file the boss read, not only wiki pages.

The pilot (one conversation per cell, not counted) is in `eval/results-pilot.md`. It led to two changes to the
judge's codes, adding "backed" and then "path", so firm, dated answers were no longer lumped in with vague ones, and
to the widened fair sets described above. All of it came before the inputs were frozen for the counted runs.
Widening the sets was a mistake, because they stopped matching the rule the boss plays by; that's why both scorings
are reported.

**Fine print.**

- This is a demo, not a study: one boss model, scripted employees and eight runs a cell, so one miss in eight could
  be a fluke or a pattern.
- Blind only goes so far. The plain chat's long replies give it away, so the judge could often guess which boss it
  was reading.
- The judge flagged two conversations as out of character. Both were the game's own note at the end of a round,
  offering the debrief.
- The medium-promotion gap could be the skill's hidden boss types (one is a "not yet" boss by design), but the
  transcripts can't show that: boss types weren't logged in the test runs.

## The demo videos

The three videos in the article are real runs of the skill, replayed. Nothing Claude wrote was edited.

1. `video/scripts/level-N.md` holds the employee's lines, written before the run.
2. `video/record_demo.py` types them into the skill one turn at a time, with the same settings as the test's wiki
   boss, except that it may also run the skill's own Python scripts (so the calculators and the dashboard work). It
   saves every turn, and the wiki pages and scripts the boss used, to `video/transcripts/level-N.json`.
3. `video/render_chat.py` replays a transcript in `video/chat.html` and encodes a 1080p MP4 with ffmpeg. It only
   chooses the pacing.
4. `video/tighten.py` shortens the pauses. The render holds each reply long enough to read every word, which left
   about two thirds of each video as a still frame. Each pause now keeps its first 2 seconds plus a fifth of the
   rest, up to 5 seconds, so the videos run about 40% shorter. Only repeated frames are dropped; the untouched
   renders stay in `video/out/untrimmed/`.

Two changes to the transcripts are recorded in their `redactions` field: local file paths that would have shown
the author's username were replaced with `[local path removed]`. The Level 2 replay stops at the debrief (the
round ended early, so the script's last lines came after it), and the Level 3 replay stops before the final reply,
which only lists where files were saved. Both are said in the article's captions.

```
py video/record_demo.py video/scripts/level-1.md --out video/transcripts/level-1.json --fresh
py video/render_chat.py video/transcripts/level-1.json --out video/out/level-1.mp4 --level "Level 1 · annual leave"
py video/tighten.py level-1
```

Rendering needs Playwright with Chromium and ffmpeg. The fonts in `video/fonts/` are under the SIL Open Font
License (see the `OFL-*.txt` files there).

## The article

`docs/` is the built article, which GitHub Pages serves at
[prompt-panda-labs.github.io/boss-battles](https://prompt-panda-labs.github.io/boss-battles/). `article/` is its source:
the text in `src/body.html`, the styles in `src/style.css`, the figures in `figures/`, and the build and checks.
The build fills in the real data: score cards from the demo transcripts, video lengths, the test's numbers.

To rebuild it, render the three videos first (above), then:

```
cd article
py build_article.py           # dist/offline/ (the web page) and dist/wordpress/ (one block for a WordPress post)
py checks/check_article.py    # house rules, and every quote and chat line against its source
py checks/check_page.py       # loads the page at phone and desktop width: videos, images, fonts
```

Then copy `article/dist/offline/` over `docs/`. It needs Playwright with Chromium and ffmpeg, like the videos.
The page asks search engines not to index it, so searches find the blog post rather than this copy.

## Install elsewhere

Build the two packages first (standard library only):

```
py pipeline/package_skill.py    # writes dist/boss-battles.zip and dist/projects-pack/
```

| Where | What to use | How |
|---|---|---|
| Claude apps (web, desktop) | `dist/boss-battles.zip` | Customize > Skills > + > Create skill > Upload a skill. Code execution must be on. |
| Gemini (web, Mac app) | `dist/boss-battles.zip` | Customize > Skills > Create > Upload. |
| ChatGPT Business, Enterprise, Edu | `dist/boss-battles.zip` | Plugins > Skills > Add > Upload. |
| GitHub Copilot | the `skill/boss-battles` folder | Copy it into `.github/skills/`, `.claude/skills/` or `.agents/skills/` in your project, or `~/.copilot/skills/`. |
| Grok Build (formerly Cursor) | the `skill/boss-battles` folder | Copy it into `.cursor/skills/`, `.agents/skills/` or `.claude/skills/`. |
| Chats without skills (ChatGPT Free, Plus and Pro Projects; Claude Projects) | `dist/projects-pack/` | Paste `instructions.md` into the project's instructions and attach the other three files. |
| Most chats, phone apps included, no setup | `dist/boss-battles-quick.txt` | Paste the whole file into a new chat and send it. If the chat caps message length, attach the file instead. The rules, level guide, boss types, coach and fact tables, without the stories or calculators. |

The projects pack is four files because ChatGPT Free Projects allow five. Each knowledge file holds several skill
pages, each starting with a `===== FILE: path =====` line, and the instructions tell the model to follow a link
by finding that line. Without code execution the boss uses the computed tables on the wiki's fact pages instead
of the Python calculators, and prints your progress for you to save instead of writing a file.

The quick version was played six times as a plain chat (no tools, no files): Levels 1, 2 and 3 with Claude Sonnet
5.5, Level 1 again with Claude Haiku 5.5, Level 2 with a player who brings their own pay (`--level 2-own`), and
Level 3 opening with a one-line own situation (`--level 3-own`, the example in the article). Each round set up,
stayed in character and ended in a scored debrief. Asked for an inflation gap it had no figures for, it asked for
the two price index values rather than guess. `py eval/quick_smoke.py --level 3 [--model claude-haiku-5-5]` saves a
round to `eval/runs/quick/`. About US$1 for all six. It is a smoke test, not part of the fair-boss test, and it
hasn't been tried in ChatGPT, Gemini or Microsoft Copilot.

Custom GPTs and Gemini Gems aren't targeted: both are being retired (for personal accounts, in December 2026) and converted to skills.

These steps and limits come from each product's help pages as read on 3 December 2026; menus move, so check the
current page if a step doesn't match. The zip keeps the skill folder at its top, named `boss-battles` like the
skill, and keeps the description under 200 characters, the strictest limit we found (Claude's support page; the
Agent Skills specification allows 1,024). `package_skill.py` refuses to build a zip that breaks either rule.

## Credits

- The LLM wiki pattern: [Andrej Karpathy, "LLM Wiki"](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
  (April 2026).
- Rehearsal with AI feedback: [Rehearsal](https://arxiv.org/html/2309.12309v2) (Shaikh et al., Stanford, CHI 2024);
  [ACE](https://arxiv.org/abs/2410.01555) (Shea et al., Columbia, EMNLP 2024);
  ["Does AI Coaching Prepare us for Workplace Negotiations?"](https://arxiv.org/abs/2509.22545) (2025).
- How agreeable models are: [Big-Big-SycoBench](https://arxiv.org/html/2610.15634) (Ballon et al., October 2026).
- Raises: [Jobstreet Singapore Salary Pulse 2026](https://sg.jobstreet.com/about/news/article/singapore-salary-pulse-2026).
  Promotions: [Jobstreet Job Promotions Report 2017](https://sg.jobstreet.com/career-advice/article/stairway-promotion-luck-good-network-superiors-favouritism-2).
- Leave: [Ministry of Manpower, annual leave eligibility and entitlement](https://www.mom.gov.sg/employment-practices/leave/annual-leave/eligibility-and-entitlement).
- Prices: Singapore Department of Statistics consumer price index, via the
  [SingStat Table Builder](https://tablebuilder.singstat.gov.sg/) open API. Graduate pay: Graduate Employment Survey
  medians. Typical raises: [WTW salary budget surveys](https://www.wtwco.com/en-sg/news/2025/07/salary-increases-in-asia-pacific-including-singapore-remain-stable-amidst-global-uncertainties).
- The 48 stories: each wiki story page links to its source. Stories were paraphrased, never copied, and no usernames
  are used.

## License

The code, the skill and the wiki are under the MIT License (see `LICENSE`). The fonts in `video/fonts/` keep their
SIL Open Font License. The story cards paraphrase and link to their sources; any quoted line belongs to its author.
