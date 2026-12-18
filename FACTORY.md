# FACTORY.md

A five-seat band for Band Desktop that builds a multi-stage service from a pasted task and spec, with no human input
after the dispatch. Draft v2 (2026-12-15): models are not chosen yet, so cost and time sections are empty until the
first measured run.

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

## Cost and time

To be filled from the submitted run: per seat model, tokens, spend, wall time per stage (Claude Code and Codex from
`usage.json`; OpenCode seats self-reported here).
