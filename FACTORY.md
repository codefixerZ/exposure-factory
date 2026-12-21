# FACTORY.md

A five-seat band for Band Desktop that builds a multi-stage service from a pasted task and spec. In the submitted run
(Exposure track) it built and accepted all four stages. No human wrote code, chose a design or answered a question; the
three human messages in the room are listed under "The submitted run" below.

## Seats

| Seat (room name) | Mandate | Owns | Never |
|---|---|---|---|
| Lead | [`mandates/lead.md`](mandates/lead.md) | stage lifecycle, requirement ledger, work split, handoffs, stage reports | writes product code or tests |
| Builder A | [`mandates/builder-a.md`](mandates/builder-a.md) | its work items, in disjoint files | edits another item's files |
| Builder B | [`mandates/builder-b.md`](mandates/builder-b.md) | as Builder A, in parallel | edits another item's files |
| Verifier | [`mandates/verifier.md`](mandates/verifier.md) | spec-derived tests, reviews, stage checks, `ACCEPT`/`REJECT`; takes over if the Lead is silent | edits product code |
| Optimiser | [`mandates/optimiser.md`](mandates/optimiser.md) | any measurable objective in the spec: reference behaviour behind a switch, measurement, improvements | trades correctness for score |

Harness and model per seat: one line each in [`factory/seats.conf`](factory/seats.conf); `factory/bin/seats.py render`
writes them into the mandate headers. The factory works with any mix of Anthropic-compatible (Claude Code) and
OpenAI-compatible (Codex: Responses API; OpenCode: chat completions) providers. Recommended: the Verifier on a
different model family from the Builders.

## Design choices and why

- **Independent verification is the multi-agent part that pays.** Tests written from the spec by a seat that has not
  seen the code, and review with execution feedback, catch what self-review misses. Debate without execution does
  not. So the Verifier never edits code and writes its tests in parallel with the build.
- **The whole task and spec travel in every handoff.** A handoff has five fixed sections (Task, Spec, Work item, Done
  means, Constraints), is saved under `factory/work/stage-N/handoffs/`, and is sent in numbered parts by
  `factory/bin/handoff`. Nobody works from a summary.
- **A ledger is the memory, not the chat.** `factory/bin/ledger` cuts the spec into `R<k>` lines; the Lead completes
  it from `skipped.md` (everything the tool did not take) and assigns items; every `DONE`, `REJECT` and `ACCEPT` maps back to R-ids. A seat that restarts reads the ledger
  and `git log` and continues.
- **A pass is worth what the test can catch.** The lesson came from an earlier project whose own grader passed every
  case while ten decisions were wrong, all from misread or skipped rules. So: every requirement must point to a check
  and `factory/bin/stage-gate` blocks the stage while one does not; two seats read every number, its unit and its bound
  independently and a tool compares them; the Verifier breaks the service on purpose and records which breaks its tests
  notice; stage reports start with the weakest points and what the shipped tests do not exercise.
- **Stages are provably sequential.** `factory/bin/next-stage N` tags `stage-(N-1)-final`, copies the folder forward
  without `.git` and records when stage N opened; the spec is read only after that commit.
- **Objective work is measured, not guessed.** The Optimiser builds the spec's reference behaviour first, behind a
  switch, commits its win rule before measuring, and keeps a change only when the spec's own scoring code shows it
  better on at least five fresh seeds with no rule broken.
- **Five seats, not more.** Coordination cost grows with seats; five gives two parallel builders, an independent
  verifier and a seat for the objective.

## Message protocol

First word: `HANDOFF <N>-<item> part i/n`, `DONE <item> <commit>`, `BLOCKED <item>`, `REJECT <item>`,
`ACCEPT stage-<N> <commit>`, `NOTE`, `TAKEOVER`, `STAGE REPORT <N>`. Seats post only through `factory/bin/say`, which
puts a real `@mention` on the message (plain replies reach only the sender). Every `DONE`/`BLOCKED` mentions both
the Lead and the Verifier.

## Catching and recovering from bad work

- Review loop: `DONE` → Verifier runs spec tests in a clean copy (`factory/bin/clean-copy`) → `REJECT` with evidence
  → fixed `DONE` with a new commit. Every round is in the room and in the ledger.
- `factory/bin/trivial-tests` rejects empty, skipped and assertion-free tests.
- Stage close: fault check (`factory/bin/fault-check`), one host-mode check, `factory/bin/stage-gate`, then one isolated
  check (`factory/bin/check-stage`, serialised by a lock). Failures are grouped by cause before anyone fixes.
- A silent Lead: the Verifier posts `TAKEOVER` and runs the stage loop from the ledger.
- A crashed seat: Band starts its process again, but the message it was working on is lost and nobody is told. The Lead
  (after 10 quiet minutes) and the Verifier (after 25) notice through `factory/bin/wait-room`, which only reads the
  room, and the Lead posts `NOTE resume <item>`. This stays inside the room.
- We add no restarts of our own and no posting from outside the room during a submitted run. If a run dies for an external
  reason, we start a fresh room and a fresh repository.

## Isolation: what each seat loads

Each seat runs through `factory/bin/seat-run` with a private, initially empty config home under `$DF_STATE/homes/<seat>`
(outside this repository): `CLAUDE_CONFIG_DIR` for Claude Code, `CODEX_HOME` for Codex, `XDG_*` for OpenCode, a private `HOME` for Command Code. No user
`CLAUDE.md`, `AGENTS.md`, skills, plugins or saved memory are loaded; Band team guidelines are not used. The mandate is
the seat's whole standing instruction. Sub-agents, web
access, scheduling and skills are switched off by `seat-run` (Command Code cannot switch off sub-agents; there the mandates forbid them). Every commit carries the name of
the seat that made it. The provider key is read from a private file and is not in the seat's shell environment. Docker
runs without the operator's stored logins. `factory/bin/seats.py preflight` fails if any instruction file outside `mandates/` would load.
`factory/bin/reset-homes` empties all homes before the submitted run.

## Factory tooling (`factory/`)

Generic helpers, used by the seats in the room; none of them knows the problem. Nothing in `factory/` is copied into a
stage folder.

| Tool | Does |
|---|---|
| `bin/say`, `bin/handoff` | post with real mentions; split long handoffs into numbered parts |
| `bin/ledger` | spec → numbered requirement lines, the numbers in them, and the text it did not take |
| `bin/fault-check` | applies the Verifier's fault patches one at a time in throwaway clones; caught / missed per class |
| `bin/stage-gate` | lists requirements without a check, tests never seen red, number readings that differ; blocks stage close |
| `bin/next-stage` | tag, copy forward, record open time |
| `bin/clean-copy`, `bin/trivial-tests` | review in a clean clone; find tests that cannot fail |
| `bin/check-stage` | the event harness, one check at a time |
| `bin/wait-room` | lets a coordinating seat wait for its next message and notice a stuck room |
| `bin/new-result`, `bin/setup-venv`, `bin/seats.py`, `bin/seat-run`, `bin/create-seats`, `bin/reset-homes` | operator setup |
| `bin/open-room`, `bin/start-run`, `bin/dispatch`, `bin/usage` | operator: open the room, send the one task, collect usage |

## Stand it up

1. `factory/bin/new-result <new-folder> <kickoff-checkout>`; work in that folder from now on. Put it where no parent
   folder holds agent instruction files.
2. `export DF_STATE=<dir outside the repo>`. Per seat, `$DF_STATE/secrets/<seat>.env` (mode 600) with `DF_BASE_URL` and
   `DF_API_KEY`, or `DF_AUTH=chatgpt` for a codex seat on a ChatGPT plan (sign in once: `factory/bin/chatgpt-login`). Programs that are not on the `PATH` go into `$DF_STATE/machine.env` (header of `factory/bin/seat-run`).
3. One line per seat in `factory/seats.conf`: harness and model. Changing provider is that line plus the secrets file.
   `factory/bin/seat-run <seat> --hello` makes one tiny real call.
4. `factory/bin/reset-homes`; `factory/bin/create-seats <result-repo>` (also renders the mandate headers); commit.
5. `factory/bin/open-room "<name>" <kickoff> <track>` (must print READY).
6. `factory/bin/dispatch <task.md>`. Send nothing else until the Lead's final report.
7. After `STAGE REPORT final`, stop the seats (`band stop --as <owner>/<handle>` each): late messages still in their queues
   would cost turns for nothing. Then `factory/bin/usage <kickoff>` writes `usage.json`; download `room.json` from the Band console, unchanged.

## The submitted run

Room "Exposure factory run", one task dispatched at 2026-12-18 23:48 (UTC+7). `STAGE REPORT final` at 2026-12-21 15:27.

| Stage | Opened | Accepted / reported | Working time | Requirements | Faults caught | REJECTs |
|---|---|---|---|---|---|---|
| 1 | 18/12 23:48 | 19/12 02:04 | 2 h 16 | 138 | 12/12 | 2 |
| 2 | 19/12 02:04 | 21/12 10:20 | about 2 h 40, in three pieces (provider outages, below) | 91 | 12/12 | 0 |
| 3 | 21/12 10:20 | 21/12 12:36 | 2 h 16 | 42 | 12/12 | 0 |
| 4 | 21/12 12:36 | 21/12 15:27 | 2 h 51 | 48 | 12/12 | 0 |

Final checks (stage 4): Verifier spec suite for stages 1-4, 318 tests, 0 failures; `check-stage 4` passes on host and
isolated; planted faults 12/12 caught plus 2 controls. Objective: the improved planner beats the spec's reference policy
on 5/5 decision seeds in all 12 cells (17.7-62.9 % lower loss, slowest call 0.558 s), with the win rule committed
before measuring. The Lead's open risks: 20 of 48 stage-4 requirements are exercised only by the Verifier's spec tests
(R1-R4 by hand); the win rule was measured on the simulator's quarters only. Reports: `factory/work/stage-N/report.md`.

Room: 519 text messages (Lead 310, Builder A 103, Verifier 53, Builder B 27, Optimiser 23, human 3), of them 192 handoff
parts. Git: 116 seat commits and 7 operator commits: the factory set-up before the dispatch, and the provider switches,
which touch only `factory/seats.conf`, `factory/bin/seat-run`, `factory/bin/seats.py`, `factory/bin/create-seats` and the
harness and model lines of the mandates.

### What went wrong: the model budget

The factory never stopped for a reason of its own; the providers did. We had a $0 budget plus small prepaid plans, and
ran out three times. We did not start a fresh room each time, as the section above says we would; we kept the same room
and repository so the work done was not thrown away. Every change is an operator commit, and every human message is here:

1. 18/12: all five seats on Codex with DeepSeek V4.1 Flash through Token Harbor (Agent Pass). At 19/12 03:09 the
   prepaid allowance ran out (HTTP 402) in the middle of stage 2. Seats stopped.
2. 20/12 02:14: seats moved to the Antigravity CLI (Google AI Pro plan): Lead and Verifier on Claude Sonnet 5.5, the
   others on Gemini Neon. Human message 2 (NOTE to the Lead, 19/12 19:17 UTC) said the provider had refused every
   call, that the seats now ran on another provider, and to resume stage 2 from the ledger, the handoffs and git log
   (posting `NOTE resume <item>` for items in progress). It said nothing about what to build. The weekly quota was used up within
   the hour; seats stopped.
3. 21/12 09:23: Lead and Verifier on Claude Code with Claude Sonnet 5.5 (the owner's Claude plan); Builders and
   Optimiser on Codex with DeepSeek V4.1 Flash (free tier, Token Harbor). At 11:05 the free allowance ran out (429);
   Builders and Optimiser moved to Claude Sonnet 5.5 too. Their new sessions had lost the turn they were in, so human
   message 3 (OPERATOR NOTE, 21/12 04:13 UTC) told those three seats to re-read their handoff and the ledger and
   continue. It said nothing about the work. Stages 2 (rest), 3 and 4 ran on Claude Sonnet 5.5 only.

Human message 1 is the task. No other human message was sent, and nothing was edited in `stage-N/` or `factory/work/`
by hand.

## Cost

| Model (harness) | Seats, period | Tokens | Spend |
|---|---|---|---|
| DeepSeek V4.1 Flash 1214 (Codex, Token Harbor) | all, 18-19/12 | 18.4 M input, 175.6 M cache read, 2.6 M output | the $0.99 Agent Pass ($2.50 weekly allowance, used up) |
| Gemini Neon / Claude Sonnet 5.5 (Antigravity CLI) | all, 20/12 | not recorded by the harness | Google AI Pro plan quota (weekly limit reached) |
| DeepSeek V4.1 Flash free (Codex, Token Harbor) | Builders, Optimiser, 21/12 | 1.3 M input, 23.4 M cache read, 0.4 M output | $0 (free tier, used up) |
| Claude Sonnet 5.5 (Claude Code) | Lead, Verifier from 21/12 09:23; all from 11:05 | 3.1 M cache write, 86.3 M cache read, 0.8 M output | Claude Max plan quota: about 15 % of one 5-hour window per hour with five seats |

`usage.json` holds the Codex and Claude Code sessions (`factory/bin/usage`, plus each seat's earlier Codex home); the
Antigravity sessions are not in it because the event's usage command cannot read them.
