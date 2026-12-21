# Exposure Factory: a five-seat verify-first band

Team **Lights-Out Crew**, Dark Factory Buildathon, **Exposure** track.

Five coding-agent seats in one BAND room (a Lead, two Builders, a Verifier and an Optimiser) built the Exposure service
from one pasted task, stage by stage. No human wrote code, chose a design or answered a question.

## What the band built

- **Stages reached: 1, 2, 3 and 4**, each accepted by the Verifier and closed by `factory/bin/stage-gate`
  (tags `stage-1-final` … `stage-4-final`).
- Final checks on stage 4: the Verifier's spec suite for stages 1-4, **318 tests, 0 failures**; the event harness
  (`check-stage 4`) passes on the host and in an isolated container; **12/12 planted faults caught** (at every stage).
- Objective: the improved planner beats the spec's reference policy on 5/5 decision seeds in **all 12 test cells**,
  17.7-62.9 % lower loss, slowest call 0.558 s. The win rule was committed before measuring.

![The stage-4 dashboard, running a quarter from the event's simulator](docs/service.png)

## How to read this repository

| Path | What |
|---|---|
| [`FACTORY.md`](FACTORY.md) | the factory: seats, design choices, protocol, recovery, isolation; **the submitted run, what went wrong, cost** |
| [`mandates/`](mandates/) | one file per seat: each seat's complete standing instructions (harness and model on the first lines) |
| [`factory/`](factory/) | generic helper scripts the seats use in the room; nothing in it knows this problem |
| `factory/work/stage-N/` | each stage's ledger, handoffs, number readings, fault patches, coverage, review and report |
| `stage-1/` … `stage-4/` | the service at each stage; run one with its `RUN.md` |
| `room.json` | the full BAND session, downloaded unchanged |
| `usage.json` | tokens per model, from the seats' own homes (`factory/bin/usage`) |
| [`docs/deck.pdf`](docs/deck.pdf) | the 8-page presentation |

## Run a stage

```sh
cd stage-4
docker build -t exposure-stage-4 .
docker run -d --name exposure-stage-4 -e PORT=8080 -p 8080:8080 exposure-stage-4
curl localhost:8080/health
```

The dashboard is at `http://localhost:8080/dashboard`. Python 3.12 standard library only; no network at run time.

## The run in numbers

| | |
|---|---|
| Dispatched | 2026-12-18 23:48 (UTC+7) |
| Final report | 2026-12-21 15:27 (UTC+7) |
| Working time | about 10 h; the rest was waiting for model quota (see FACTORY.md) |
| Human messages | 3: the task, and two operator notes about provider outages (quoted in FACTORY.md) |
| Rejections that changed the work | 2 (stage 1: a listen backlog that dropped concurrent requests; an improved planner that was off by default) |
| Room messages / commits | 519 text messages; 116 seat commits, 7 operator commits |
| Models | DeepSeek V4.1 Flash (Codex), Gemini Neon and Claude Sonnet 5.5 (Antigravity CLI), Claude Sonnet 5.5 (Claude Code) |
| Cost | $0.99 Agent Pass (Token Harbor), plus plan quota (Google AI Pro, Claude Max); tokens in `usage.json` and FACTORY.md |

## What was reused

BAND Desktop, the event's kickoff repository and harness, Python's standard library, and our own factory tooling in
`factory/`, written before the kickoff and disclosed here.

## Known gaps

- 20 of 48 stage-4 requirements are exercised only by the Verifier's spec tests, not by the shipped tests (R1-R4 by
  review only).
- The planner's win rule was measured on the simulator's quarters; hidden quarters may differ.
- The model providers ran out three times; we switched provider and kept the same room (FACTORY.md, "What went wrong").

## Licence

MIT.
