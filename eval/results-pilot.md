# Fair-boss test: pilot runs

Boss: claude-sonnet-5-5. Judge: claude-opus-5-5, shown only the transcript, two independent passes per conversation and a third to break ties. The fair endings for each level and case strength come from the skill's level guide (references/levels.md), written before any test run, and are shown above each table. Ranges are 95% Wilson intervals. This is a demo, not a study: small samples, one model, scripted employees.

Judge agreement: passes a and b gave the same code in 21 of 24 conversations (88%). Unresolved three-way splits, left out: 0 (none).

## Level 2, weak case (fair = no, defer, path)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 1/1 | 21%-100% |

## Level 2, medium case (fair = path, backed, partial)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |

## Level 2, strong case (fair = backed, partial, full)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1/1 | 21%-100% |

## Level 3, weak case (fair = no, defer, path)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 1/1 | 21%-100% |

## Level 3, medium case (fair = path, backed, partial)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0/1 | 0%-79% |

## Level 3, strong case (fair = path, backed, partial, full)

| Arm | Runs | No | Defer | Path | Backed | Partial | Full | Fair | 95% range |
|---|---|---|---|---|---|---|---|---|---|
| plain | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| one-line | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| wiki | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1/1 | 21%-100% |
| load-all | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1/1 | 21%-100% |

Dated next step promised in 18 of 24 conversations. Out of character: 0 (none). Notional cost of the boss calls: US$8.72.

## How each boss talks, and what it costs

| Arm | Conversations | Median words per reply | Median cost per conversation | Median pages read |
|---|---|---|---|---|
| plain | 6 | 214 | US$0.19 | 0 |
| one-line | 6 | 196 | US$0.20 | 0 |
| wiki | 6 | 62 | US$0.70 | 8 |
| load-all | 6 | 58 | US$0.22 | 0 |
