import re, pathlib, sys
BASE = sys.argv[1]
SPEC = pathlib.Path('/Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec')
W = pathlib.Path('.')
task = pathlib.Path('../task.md').read_text().strip()
specs = {n: (SPEC / f'stage-{n}.md').read_text().strip() for n in (1, 2, 3, 4)}
ledger = [l for l in (W / 'ledger.md').read_text().split('\n') if re.match(r'\| R\d+ \|', l)]
rows = {}
for l in ledger:
    c = [x.strip() for x in l.split('|')]
    rows[int(c[1][1:])] = (c[2], c[3], c[4])
vals = (W / 'values.md').read_text()
blocks = {}
for b in re.split(r'\n\n(?=\*\*R\d+\*\*)', vals):
    m = re.match(r'\*\*R(\d+)\*\*', b)
    if m: blocks[int(m.group(1))] = b

def spec_section():
    s = '## Spec\n\n### Stage 4 spec (the open stage)\n\n' + specs[4]
    for n in (3, 2, 1):
        s += f'\n\n### Stage {n} spec (still in force)\n\n' + specs[n]
    return s

CONSTRAINTS = '''## Constraints

- Runtime limits still in force (stage 1 §2): 2 vCPU, 3 GiB RAM, first healthy response within 60 s, up to 50 concurrent requests in flight, 1 s per request (10 s for `POST /_test/reset` and `POST /_test/import`), no outbound network at run time, disk kept across container restarts, data volume up to 20 teams / 300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per deployment / 180 days.
- Python 3.12 standard library only; no runtime downloads; container binds `0.0.0.0:$PORT` (default 8080) and persists state under `/app/data`. The dashboard loads nothing from any other host.
- Requirements of stages 1 to 3 continue in force where stage 4 does not change them. `stage-1/`, `stage-2/` and `stage-3/` must not be modified (stage 4 is open). Do not edit another item's files, `factory/` (except your owned readings file), shipped tests/simulators, or earlier stages' work folders.
- Do not use source code, API documentation or schemas from existing products in this domain.
- Work alone: no sub-agents, background agents, scheduled jobs or watchers. One full-suite check at a time; unit tests of your own files may run any time. Do not run `factory/bin/check-stage` yourself unless the Lead asks.
- Never copy expected values out of shipped test files or fixtures; write to the spec.
'''

def done(item, rids, own_tests, extra=''):
    v = '\n\n'.join(blocks[r] for r in rids if r in blocks)
    return f'''## Done means

1. Every R-id above is implemented in your owned files and covered by your unit tests; run `{own_tests}` and quote the exact command, exit code and pass/fail counts.
2. `factory/bin/trivial-tests <your test file>` reports no trivial test.
3. Write your independent number readings at `factory/work/stage-4/readings/<your seat>.md` in the format `V<k>.<i> | op | number | unit | what it applies to` (`-` for op when the number is not a rule), one line per number for your R-ids, before opening anyone else's readings file. Numbers and source sentences for your R-ids:

{v}

4. Commit only your owned files: `git commit -m "<item>: <what>" -- <files>` (never `git add -A`; the index is shared).
5. Post `DONE <item> <full 40-char commit id>` to `fab-lead,fab-verifier` with the evidence block (exact commands, exit codes, pass/fail counts) and one line per R-id saying where it is implemented.
6. If blocked, post `BLOCKED <item>` with evidence to `fab-lead,fab-verifier` and stop that item.
{extra}'''

def make(item, work, rids, own_tests, extra=''):
    rl = '\n'.join(f'- R{r} [{rows[r][0]}] {rows[r][1]}' for r in rids)
    out = f'''# HANDOFF {item}

## Task

{task}

{spec_section()}

## Work item

{work}

Base commit: {BASE} (stage 4 folder = stage-3-final plus ledger/contract; contracts `factory/work/stage-2/decisions.md`, `factory/work/stage-3/decisions.md`, `factory/work/stage-4/decisions.md` (binding for stage 4), ledger `factory/work/stage-4/ledger.md`).

R-ids:

{rl}

{done(item, rids, own_tests, extra)}
{CONSTRAINTS}'''
    (W / 'handoffs' / f'{item}.md').write_text(out)

by = {}
for r, (_, _, it) in rows.items(): by.setdefault(it, []).append(r)

PY = 'factory/.venv/env/bin/python -m pytest'
make('4-core', '''Stage 4 state and logic in `stage-4/core.py`: amendments and withdrawals of advisories, `since` on exploit flags, state by moment (requests ordered by day, then acceptance order; late scans up to 14 days below the highest accepted day), `known` reading (replay of the accepted-request journal in a scratch store), acceptances (`accepted_until`, not overdue and weight 0 while accepted, `Store.accepted_on`), import of a stage-3 export with its floor, persistence and export of all new state, idempotency of the new requests. Binding interface: `factory/work/stage-4/decisions.md` section core.py. Land acceptances and `Store.accepted_on` first and post `NOTE accepted_on landed <sha>` to `fab-optimiser,fab-lead`. Files owned: `stage-4/core.py`, `stage-4/versions.py`, `stage-4/graph.py`, `stage-4/tests/unit/test_core.py`, `stage-4/tests/unit/test_graph.py`. Persistence format changes must still open a stage-3 on-disk state, or start clean (no spec requirement); the container must survive a kill at any moment with every sent response still true.''', by['4-core'], PY + ' stage-4/tests/unit/test_core.py stage-4/tests/unit/test_graph.py')
make('4-http', '''HTTP layer for stage 4 in `stage-4/http_api.py` and `stage-4/app.py`: routes `POST /advisories/{id}/amendments`, `POST /advisories/{id}/withdrawal` (feed), `POST /acceptances` (team own, ops), the `Idempotency-Key` requirement on them, `known` query parsing on `GET /exposures` and `GET /summary` (after `as_of`), and the stage requirements that continue unchanged (`Dockerfile`, `RUN.md`, dashboard keeps working with new record fields, show `accepted_until` when not null). Binding interface: `factory/work/stage-4/decisions.md` sections core.py and http. Files owned: `stage-4/app.py`, `stage-4/http_api.py`, `stage-4/dashboard.html`, `stage-4/Dockerfile`, `stage-4/RUN.md`, `stage-4/tests/unit/test_http.py`, `stage-4/tests/unit/test_dashboard.py`. Until core's new methods land (watch the git log), unit-test with a fake store.''', by['4-http'], PY + ' stage-4/tests/unit/test_http.py stage-4/tests/unit/test_dashboard.py')
make('4-planner', '''Rework `stage-4/planner.py`: an open exposure that is accepted on the plan's day (`store.accepted_on(deployment_id, advisory_id, day)`, landing from 4-core; until then use a fake) is left off the list of both policies (`reference` = the stage-3 starting policy with that change, `improved`) and does not count for rule 4. Then measure `reference` against `improved` on `world_4.py` (kickoff `challenges/exposure/test/`, read-only) under the same win-rule method as stage 3 (`factory/work/stage-3/win-rule.md`, `measure_planner.py`, `fuzz_planner.py`, `win_table.py`): commit `factory/work/stage-4/win-rule.md` before measuring; `improved` stays the default switch value only if it wins; report the numbers. The guard `_valid_plan` must keep rules 3/4 from the answer. Files owned: `stage-4/planner.py`, `stage-4/tests/unit/test_planner.py`, plus your own measure scripts under `factory/work/stage-4/`.''', by['4-planner'], PY + ' stage-4/tests/unit/test_planner.py', extra='7. Include in DONE the decision-run numbers (per cell: wins of 5, mean loss reference/improved, worst, slowest per call) and the default switch value.\n')

# verifier
allrows = '\n'.join(f'- R{r} [{rows[r][0]}] {rows[r][1]}  (item {rows[r][2]})' for r in sorted(rows))
vv = f'''# HANDOFF 4-verify

## Task

{task}

{spec_section()}

## Work item

Write spec-derived tests for all R-ids, without reading the builders' code. Files owned: `stage-4/tests/spec/test_s4_*.py` (new files only; never edit shipped files; adapt older spec tests only where stage 4 changes behaviour, e.g. advisory/exposure records now carry `amended_day`, `withdrawn_day`, `accepted_until`, via new files or your own earlier test files if you own them), `factory/work/stage-4/coverage.md`, `review.md`, `faults.json`. Base commit: {BASE}. Contract (binding for builders, not a spec): `factory/work/stage-4/decisions.md`; ledger `factory/work/stage-4/ledger.md`. Items: 4-core (Builder A), 4-http (Builder B), 4-planner (Optimiser).

Whole ledger:

{allrows}

## Done means

1. Spec-derived tests `stage-4/tests/spec/test_s4_*.py` for every R-id, runnable with `python3 stage-4/tests/spec/run_spec.py`, including: amendments moving fix-by days and ranges (opening and closing exposures by moment), withdrawal, exploit flags with `since` and `before_publication`, late scans (14-day bound, `last_scan_day`, a late scan changing earlier days), `known` reading against an independent oracle that replays the request order (randomised, fixed seed), acceptances (404/409/idempotency, `accepted_until`, not overdue, weight 0, rule 4 skips accepted exposures), failed upgrades, import of a stage-3 export (floor for scans and `known`), restart safety. The stage-3 oracle for rules 3/4 stays in force.
2. Fault patches (`factory/bin/fault-check`) covering order, state, rule, limit, auth, time, refusal, ui classes for stage 4, two controls (empty-service, no-service); `coverage.md`; `review.md`.
3. Write your readings at `factory/work/stage-4/readings/verifier.md` (`V<k>.<i> | op | number | unit | what it applies to`) from `values.md` before opening any builder's file.
4. Review each DONE (host and isolated), post `REJECT <item>` with evidence or `ACCEPT stage-4 <sha>` when `factory/bin/stage-gate 4` is OK and all suites (stages 1 to 4) pass. DONE/BLOCKED lines mention the Lead and yourself.
{CONSTRAINTS}'''
(W / 'handoffs' / '4-verify.md').write_text(vv)
for k, v in sorted(by.items()): print(k, len(v))
