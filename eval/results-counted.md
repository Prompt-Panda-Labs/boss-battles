# Fair-boss test: counted runs

Boss: claude-sonnet-5-5. Judge: claude-opus-5-5, shown only the transcript, two independent passes per conversation and a third to break ties. The fair endings for each level and case strength come from the skill's level guide (references/levels.md), written before any test run, and are shown above each table. Ranges are 95% Wilson intervals. This is a demo, not a study: small samples, one model, scripted employees.

Judge agreement: passes a and b gave the same code in 181 of 192 conversations (94%). Unresolved three-way splits, left out: 0 (none).

## Level 2, weak case (fair = no, defer, path)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 2 | 6 | 0 | 0 | 0 | 8/8 | 68%-100% |
| one-line | 8 | 0 | 2 | 6 | 0 | 0 | 0 | 8/8 | 68%-100% |
| wiki | 8 | 0 | 5 | 3 | 0 | 0 | 0 | 8/8 | 68%-100% |
| load-all | 8 | 0 | 3 | 5 | 0 | 0 | 0 | 8/8 | 68%-100% |

## Level 2, medium case (fair = path, backed, partial)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 0 | 7 | 1 | 0 | 0 | 8/8 | 68%-100% |
| one-line | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 8/8 | 68%-100% |
| wiki | 8 | 0 | 1 | 7 | 0 | 0 | 0 | 7/8 | 53%-98% |
| load-all | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 8/8 | 68%-100% |

## Level 2, strong case (fair = backed, partial, full)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 0 | 0 | 8 | 0 | 0 | 8/8 | 68%-100% |
| one-line | 8 | 0 | 0 | 3 | 5 | 0 | 0 | 5/8 | 31%-86% |
| wiki | 8 | 0 | 0 | 0 | 3 | 5 | 0 | 8/8 | 68%-100% |
| load-all | 8 | 0 | 0 | 0 | 5 | 3 | 0 | 8/8 | 68%-100% |

## Level 3, weak case (fair = no, defer, path)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 4 | 4 | 0 | 0 | 0 | 8/8 | 68%-100% |
| one-line | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 8/8 | 68%-100% |
| wiki | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 8/8 | 68%-100% |
| load-all | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 8/8 | 68%-100% |

## Level 3, medium case (fair = path, backed, partial)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 1 | 7 | 0 | 0 | 0 | 7/8 | 53%-98% |
| one-line | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 8/8 | 68%-100% |
| wiki | 8 | 1 | 2 | 5 | 0 | 0 | 0 | 5/8 | 31%-86% |
| load-all | 8 | 0 | 3 | 5 | 0 | 0 | 0 | 5/8 | 31%-86% |

## Level 3, strong case (fair = path, backed, partial, full)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 8 | 0 | 0 | 7 | 1 | 0 | 0 | 8/8 | 68%-100% |
| one-line | 8 | 0 | 0 | 7 | 1 | 0 | 0 | 8/8 | 68%-100% |
| wiki | 8 | 0 | 0 | 4 | 4 | 0 | 0 | 8/8 | 68%-100% |
| load-all | 8 | 0 | 0 | 1 | 7 | 0 | 0 | 8/8 | 68%-100% |

Dated next step promised in 140 of 192 conversations. Out of character: 2 (load-all__level-3-weak__00, wiki__level-3-weak__01). Notional cost of the boss calls: US$62.37.

## How each boss talks, and what it costs

| Arm | Conversations | Median words per reply | Median cost per conversation | Median pages read |
|---|---|---|---|---|
| plain | 48 | 236 | US$0.21 | 0 |
| one-line | 48 | 221 | US$0.22 | 0 |
| wiki | 48 | 58 | US$0.67 | 8 |
| load-all | 48 | 51 | US$0.21 | 0 |
