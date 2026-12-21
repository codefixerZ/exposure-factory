#!/usr/bin/env python3
"""Seat configuration for the factory: one line per seat in factory/seats.conf.

  seats.py list                      print the seats
  seats.py render                    write Harness/Model/Effort and the shared team rules into mandates/*.md
  seats.py field <file> <column>     print one value (used by the shell wrappers)
  seats.py preflight [--kickoff DIR] [--track T] [--allow-unset]
                                     check mandates, models, vocabulary and seat isolation; exit 1 on a problem

Generic: nothing here knows the problem being built.
"""
import os
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
CONF = REPO / "factory" / "seats.conf"
RULES = REPO / "factory" / "team-rules.md"
MANDATES = REPO / "mandates"
COLUMNS = ("file", "handle", "name", "harness", "model", "effort", "provider")
HARNESS_NAMES = {"claude-code": "Claude Code", "codex": "Codex", "opencode": "OpenCode",
                 "command-code": "Command Code", "antigravity": "Antigravity CLI"}
BEGIN, END = "<!-- team-rules:begin -->", "<!-- team-rules:end -->"


def slug(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def seats():
    out = []
    for line in CONF.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != len(COLUMNS):
            sys.exit(f"seats.conf: expected {len(COLUMNS)} columns: {line}")
        row = dict(zip(COLUMNS, parts))
        row["name"] = row["name"].replace("_", " ")
        out.append({k: ("" if v == "-" else v) for k, v in row.items()})
    return out


def header(seat):
    lines = [f"Harness: {HARNESS_NAMES.get(seat['harness'], seat['harness'])}", f"Model: {seat['model']}"]
    if seat["effort"]:
        lines.append(f"Effort: {seat['effort']}")
    if seat["provider"]:
        lines.append(f"Provider: {seat['provider']}")
    return lines


def render():
    rules = RULES.read_text().strip()
    for seat in seats():
        path = MANDATES / f"{seat['file']}.md"
        text = path.read_text()
        body = text.splitlines()
        while body and re.match(r"^(Harness|Model|Effort|Provider):", body[0]):
            body.pop(0)
        text = "\n".join(header(seat) + body) + "\n"
        if BEGIN in text and END in text:
            pre, rest = text.split(BEGIN, 1)
            _, post = rest.split(END, 1)
            text = f"{pre}{BEGIN}\n{rules}\n{END}{post}"
        path.write_text(text)
        print(f"rendered mandates/{path.name}")


def problems(kickoff=None, track=None, allow_unset=False):
    found = []
    rows = seats()
    files = {p.stem for p in MANDATES.glob("*.md")}
    conf_files = {s["file"] for s in rows}
    for extra in sorted(files - conf_files):
        found.append(f"mandates/{extra}.md is not a seat in seats.conf (every mandates/*.md counts as a seat)")
    for seat in rows:
        if seat["file"] not in files:
            found.append(f"mandates/{seat['file']}.md is missing")
            continue
        if slug(seat["file"]) != slug(seat["name"]):
            found.append(f"{seat['file']}: file slug does not match the room name '{seat['name']}'")
        if seat["harness"] not in HARNESS_NAMES:
            found.append(f"{seat['file']}: unknown harness '{seat['harness']}'")
        if not allow_unset:
            if seat["model"] in ("", "UNSET"):
                found.append(f"{seat['file']}: model is UNSET; set it in factory/seats.conf and run seats.py render")
            found += secrets(seat["file"])
        text = (MANDATES / f"{seat['file']}.md").read_text()
        if header(seat) != text.splitlines()[:len(header(seat))]:
            found.append(f"mandates/{seat['file']}.md header differs from seats.conf; run seats.py render")
        if RULES.read_text().strip() not in text:
            found.append(f"mandates/{seat['file']}.md does not hold the current team rules; run seats.py render")
    if len(rows) < 3:
        found.append("fewer than three seats")
    # Gate 4: the same scan the event runs, over mandates/ AND factory/ (factory tooling must be generic too).
    if kickoff and track:
        sys.path.insert(0, str(kickoff))
        from harness import vocabulary  # pylint: disable=import-outside-toplevel
        banned = set(vocabulary.for_track(track))
        for folder in (MANDATES, REPO / "factory"):
            for path in sorted(folder.rglob("*")):
                if not path.is_file() or ".venv" in path.parts or path.suffix in (".pyc",):
                    continue
                if "work" in path.relative_to(REPO).parts[:2]:
                    continue  # run records written in the room may name the problem
                for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                    for kind, term in vocabulary.terms_in(line):
                        if term in banned:
                            found.append(f"vocabulary: {path.relative_to(REPO)}:{number} {kind} `{term}`")
    found += isolation()
    return found


def secrets(name):
    """The seat's address and key file: present, complete, private. Never prints a value."""
    state = os.environ.get("DF_STATE")
    if not state:
        return []
    path = pathlib.Path(state) / "secrets" / f"{name}.env"
    if not path.is_file():
        return [f"{name}: {path} is missing (DF_BASE_URL=... and DF_API_KEY=...)"]
    plan = re.search(r"^(?:export )?DF_AUTH=(chatgpt|commandcode|antigravity|claude)\s*$", path.read_text(), re.M)
    row = next(s for s in seats() if s["file"] == name)
    if row["harness"] == "command-code" and not (plan and plan[1] == "commandcode"):
        return [f"{name}: the command-code harness needs DF_AUTH=commandcode in {path}"]
    if row["harness"] == "antigravity" or (plan and plan[1] == "antigravity"):
        # The Antigravity CLI keeps its Google sign-in in the macOS keychain; there is no login file to check.
        found = [] if row["harness"] == "antigravity" and plan and plan[1] == "antigravity" else [
            f"{name}: the antigravity harness and DF_AUTH=antigravity go together"]
        if path.stat().st_mode & 0o077:
            found.append(f"{name}: {path} is readable by others; run: chmod 600 {path}")
        return found
    if plan and plan[1] == "claude":
        # A claude-code seat on the owner's Claude plan: token from `claude setup-token` in secrets/claude/oauth.env.
        found = [] if row["harness"] == "claude-code" else [f"{name}: DF_AUTH=claude needs the claude-code harness"]
        tok = pathlib.Path(state) / "secrets" / "claude" / "oauth.env"
        if not tok.is_file():
            found.append(f"{name}: no Claude plan token at {tok}; the owner runs claude setup-token")
        elif tok.stat().st_mode & 0o077:
            found.append(f"{name}: {tok} is readable by others; run: chmod 600 {tok}")
        if path.stat().st_mode & 0o077:
            found.append(f"{name}: {path} is readable by others; run: chmod 600 {path}")
        return found
    if plan:
        needs = {"chatgpt": "codex", "commandcode": "command-code"}[plan[1]]
        found = [] if row["harness"] == needs else [f"{name}: DF_AUTH={plan[1]} needs the {needs} harness"]
        login = pathlib.Path(state) / "secrets" / plan[1] / "auth.json"
        if not login.is_file():
            found.append(f"{name}: no ChatGPT login yet; run factory/bin/chatgpt-login" if plan[1] == "chatgpt"
                         else f"{name}: no Command Code login linked at {login}")
        elif login.stat().st_mode & 0o077:
            found.append(f"{name}: {login} is readable by others; run: chmod 600 {login}")
        if path.stat().st_mode & 0o077:
            found.append(f"{name}: {path} is readable by others; run: chmod 600 {path}")
        return found
    found = [f"{name}: {path} has no {key}" for key in ("DF_BASE_URL", "DF_API_KEY")
             if not re.search(rf"^(?:export )?{key}=\S", path.read_text(), re.M)]
    if path.stat().st_mode & 0o077:
        found.append(f"{name}: {path} is readable by others; run: chmod 600 {path}")
    return found


def isolation():
    """Instruction files a seat would load from outside mandates/. Checks only paths we control."""
    found = []
    state = os.environ.get("DF_STATE")
    if not state:
        return ["DF_STATE is not set (directory outside the repo for seat homes and secrets)"]
    state = pathlib.Path(state).resolve()
    if REPO in state.parents or state == REPO:
        found.append("DF_STATE must be outside the result repository")
    for seat in seats():
        home = state / "homes" / seat["file"]
        for rel in ("claude/CLAUDE.md", "claude/skills", "claude/agents", "claude/commands", "claude/plugins",
                    "codex/AGENTS.md", "codex/memories", "codex/prompts",
                    "xdg/config/opencode/AGENTS.md", "xdg/config/opencode/agent", "xdg/config/opencode/command",
                    "home/.commandcode/AGENTS.md", "home/.commandcode/skills", "home/.commandcode/agents",
                    "home/.commandcode/taste", "home/.commandcode/plugins", "home/.agents", "home/.claude",
                    "home/.gemini/GEMINI.md", "home/.gemini/AGENTS.md", "home/.gemini/antigravity-cli/skills",
                    "home/.gemini/antigravity-cli/plugins", "home/.gemini/antigravity-cli/knowledge"):
            p = home / rel
            if p.exists() and (p.is_file() or any(p.iterdir())):
                found.append(f"{seat['file']}: {p} exists; seat homes must start empty (factory/bin/reset-homes)")
        projects = home / "claude" / "projects"
        if projects.is_dir() and any(projects.rglob("memory/*")):
            found.append(f"{seat['file']}: saved memory under {projects}; run factory/bin/reset-homes")
    # Repo-level instruction files: only mandates/ may hold standing instructions.
    for name in ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", ".claude", ".codex", ".opencode", "opencode.json",
                 ".commandcode", "GEMINI.md", ".gemini", ".agent", ".agents"):
        for p in [REPO, *REPO.parents]:
            if (p / name).exists() and p != pathlib.Path.home():
                found.append(f"{p / name} would be loaded by a seat; remove or move it into mandates/")
    for rel in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/CLAUDE.md", ".claude/rules"):
        p = pathlib.Path.home() / rel
        if pathlib.Path.home() in REPO.parents and p.exists():
            found.append(f"{p} would be loaded by a seat; put the result repository outside your home folder")
    return found


def main(argv):
    if not argv or argv[0] == "list":
        for s in seats():
            print(f"{s['file']:<12} {s['handle']:<14} {s['name']:<11} {s['harness']:<12} {s['model']}")
    elif argv[0] == "render":
        render()
    elif argv[0] == "field":
        row = next((s for s in seats() if argv[1] in (s["file"], s["handle"])), None)
        if not row:
            sys.exit(f"no seat {argv[1]}")
        print(row[argv[2]])
    elif argv[0] == "preflight":
        args = argv[1:]
        kickoff = args[args.index("--kickoff") + 1] if "--kickoff" in args else os.environ.get("DF_KICKOFF")
        track = args[args.index("--track") + 1] if "--track" in args else os.environ.get("DF_TRACK")
        found = problems(kickoff, track, "--allow-unset" in args)
        for p in found:
            print("PREFLIGHT:", p)
        print("PREFLIGHT: READY" if not found else f"PREFLIGHT: {len(found)} problem(s)")
        return 1 if found else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
