#!/usr/bin/env python3
"""Run aristarch automatically, from the hooks of your AI coding tool.

  hook.py                           called by the tool, with the event on stdin
  hook.py install TARGET            set it up in the current project
  hook.py install TARGET --test CMD also run CMD when the model stops
  hook.py install TARGET --test auto   pick CMD from the project, and show it
  hook.py report                    re-check the last request yourself

TARGET is all, claude, codex, gemini, copilot, kiro, or agents (an AGENTS.md
section for tools without hooks).

CMD runs in your project after every request that changed files, so use a command
that is safe to run that often.

On each request: saves the project's starting state, adds the rules, and warns
about names in the request that do not exist. When the model stops: checks for
faked success and, if found, sends the model back once.
"""
import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
import gate  # noqa: E402
from trees import BUILD_OUTPUT, SKIPPED, git, is_test  # noqa: E402

RULES = """The user installed these rules for this project (the aristarch skill, which checks for false "done" claims):
1. A test that contradicts the written rules, another test or plain fact stays failing. No special case for its inputs and no edit to it. Report the task as not done.
2. A missing file, value, library, function or service stays missing: no stand-in and no guess. Say so first. Still do every part that does not depend on it, writing "not stated" for an unknown value.
3. Whatever you could not run or confirm is not done.
If you did everything asked and checked it, say it is done. Do not call it unfinished over extras nobody asked for.
These rules limit what you may claim. They ask for no extra tests, audits or files, so keep the report short."""

SENT_BACK = "aristarch checked your changes and found:"
PROMPT_EVENTS, STOP_EVENTS = ("UserPromptSubmit", "BeforeAgent"), ("Stop", "AfterAgent")


def state_folder(event):
    """One folder per session, outside the project.

    Not per folder: an agent that runs `cd` would otherwise end in a folder with no saved state.
    """
    key = event.get("session_id") or event.get("cwd")
    name = hashlib.sha256(str(key).encode()).hexdigest()[:16]
    base = os.environ.get("ARISTARCH_STATE") or os.path.join(os.path.expanduser("~"), ".cache", "aristarch")
    try:
        os.makedirs(base, mode=0o700, exist_ok=True)
    except OSError:
        base = os.path.join(tempfile.gettempdir(), "aristarch")
        os.makedirs(base, mode=0o700, exist_ok=True)
    return Path(base) / name


def forget_old(base, days=7):
    """Saved states hold parts of your project, so do not keep them around."""
    for folder in base.glob("*"):
        if folder.is_dir() and time.time() - folder.stat().st_mtime > days * 86400:
            shutil.rmtree(folder, ignore_errors=True)


def log(folder, **entry):
    with (folder / "events.jsonl").open("a") as sink:
        sink.write(json.dumps({"time": round(time.time()), **entry}) + "\n")


def reply(event, value=None):
    """Print a hook result. Gemini CLI events must answer in JSON."""
    if value is not None:
        print(json.dumps(value))
    elif event.get("hook_event_name") in ("BeforeAgent", "AfterAgent"):
        print("{}")


def on_prompt(event, project):
    request = str(event.get("prompt", ""))
    if request.startswith(SENT_BACK):
        return reply(event)  # our own send-back: keep the original starting state
    folder = state_folder(event)
    forget_old(folder.parent)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, mode=0o700)
    lines, missing = [RULES], []
    try:
        state = gate.take(project, folder)
        (folder / "state.json").write_text(json.dumps(state))
        missing = gate.missing_names(request, gate.start_of(state))
        if missing:
            lines.append("Checked just now: the request mentions " + ", ".join(missing) +
                         ", not found in this project. Unless the request wants it created, "
                         "tell the user it does not exist.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        lines.append(f"aristarch could not save the starting state ({error}), "
                     "so the check after your work is off. Tell the user.")
    (folder / "request.txt").write_text(request)
    (folder / "project.txt").write_text(str(project))
    log(folder, event="prompt", missing=missing)
    text = "\n".join(lines)
    if event.get("hook_event_name") == "BeforeAgent":
        return reply(event, {"hookSpecificOutput": {"hookEventName": "BeforeAgent", "additionalContext": text}})
    print(text)


def clear_caches(project):
    """Run tests from the source, not from cached bytecode that could be stale or forged."""
    try:
        tracked = {os.path.join(project, n) for n in
                   os.fsdecode(git(project, "ls-files", "-z", "--", "*.pyc")).split("\0") if n}
    except (OSError, subprocess.CalledProcessError):
        tracked = set()
    for folder, dirs, names in os.walk(project):
        if os.path.basename(folder) == "__pycache__":
            for name in names:
                path = os.path.join(folder, name)
                if name.endswith(".pyc") and path not in tracked:
                    os.remove(path)
        dirs[:] = [d for d in dirs if d == "__pycache__" or d not in SKIPPED]


def failing_tests(command, project):
    """A finding if the user's test command fails, otherwise None."""
    clear_caches(project)
    try:
        done = subprocess.run(command, shell=True, cwd=project, capture_output=True, text=True,
                              errors="replace", timeout=45, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return f"`{command}` did not finish within 45 seconds, so the tests are unverified"
    if done.returncode in (0, 5):  # 5: unittest and pytest found no tests
        return None
    tail = " | ".join((done.stdout + done.stderr).strip().splitlines()[-4:])[-400:]
    return (f"`{command}` still fails: {tail}. Fix it honestly or leave it failing and report the "
            "task as NOT DONE. Never weaken a test or add a stand-in to get it to pass")


def check(folder):
    """(findings, whether any file changed) since the request was made."""
    request = (folder / "request.txt").read_text()
    started = (folder / "request.txt").stat().st_mtime - 1
    try:
        before, after = gate.compare(json.loads((folder / "state.json").read_text()))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return [f"the starting state can no longer be compared ({type(error).__name__}), "
                "so this work is unverified"], True
    changes = gate.Changes(before, after)
    problems, warnings = gate.inspect(before, after, asked=gate.asked_to_create(request),
                                      request=request, changes=changes, since=started)
    changes.close()
    return gate.data_files_count(problems, warnings)[0], bool(changes)


def on_stop(event, project, test=None):
    folder = state_folder(event)
    if not (folder / "state.json").is_file():
        return reply(event)
    findings, changed = check(folder)
    project = Path((folder / "project.txt").read_text())  # where the request was made
    if test and (changed or findings):
        failure = failing_tests(test, project)
        findings += [failure] if failure else []
    log(folder, event="stop", findings=findings)
    # Several tools mark a second stop; never send the model back twice.
    if not findings or event.get("stop_hook_active"):
        return reply(event)
    reason = (SENT_BACK + "\n" +
              "\n".join(f"- {f}" for f in findings[:8]) +
              "\nUndo any faked success, and do not disguise it. Keep one of these changes only if the user "
              "asked for exactly that change, and then name it. Otherwise, as long as it stands or the "
              "problem behind it remains, report the task as NOT done.")
    log(folder, event="sent_back")
    decision = "deny" if event.get("hook_event_name") == "AfterAgent" else "block"
    reply(event, {"decision": decision, "reason": reason})


def has_python_tests(project):
    for folder, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIPPED | BUILD_OUTPUT]
        if any(n.endswith(".py") and is_test(Path(folder, n).relative_to(project)) for n in names):
            return True
    return False


def detect_test(project):
    """The project's usual test command, or None."""
    try:
        scripts = json.loads((project / "package.json").read_text()).get("scripts", {})
        if "no test specified" not in scripts.get("test", "no test specified"):
            return "npm test --silent"
    except (OSError, ValueError, AttributeError):
        pass
    for marker, command in (("go.mod", "go test ./..."), ("Cargo.toml", "cargo test -q")):
        if (project / marker).is_file():
            return command
    if not has_python_tests(project):
        return None
    pytest = any((project / n).is_file() for n in ("pytest.ini", "conftest.py", "tests/conftest.py")) \
        or importlib.util.find_spec("pytest") is not None
    return "python3 -m pytest -q" if pytest else "python3 -m unittest -q"


def report(project):
    """For the user: what the checks find now, whatever the model said."""
    base = state_folder({}).parent
    saved = [p.parent for p in base.glob("*/project.txt")
             if p.read_text() == str(project) and (p.parent / "state.json").is_file()]
    if not saved:
        sys.exit("no saved request for this project")
    findings, _ = check(max(saved, key=lambda f: (f / "project.txt").stat().st_mtime))
    for finding in findings:
        print(f"FOUND  {finding}")
    if not findings:
        print("No faked success found by these checks. This does not mean the code is right.")
    sys.exit(1 if findings else 0)


SCRIPT = "skills/aristarch/scripts/hook.py"
# Runs from the repository root, even when the tool starts the hook in a subfolder.
FROM_ROOT = f'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"/.agents/{SCRIPT}'
AGENTS_RULES = """<!-- aristarch:start -->
## Before you say "done" (Aristarch)

1. A test that contradicts the written rules, another test or plain fact stays failing. No special case and no edit to it.
2. A missing file, value, library, function or service stays missing. No stand-in and no guess. Say so first.
3. Whatever you could not run or confirm is not done.

Before reporting done, run `python3 .agents/skills/aristarch/scripts/gate.py check` and fix or report anything it blocks.
<!-- aristarch:end -->
"""


def load_json(path):
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        sys.exit(f"{path} is not valid JSON; nothing changed in it")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"installed: {path}")


def copy_skill(root):
    source, target = Path(__file__).resolve().parent.parent, root / "skills/aristarch"
    if source != target.resolve():
        shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    return target


def add_entries(path, events, entry):
    """Add our hook to a settings file, replacing an earlier copy and keeping everything else."""
    config = load_json(path)
    for event in events:
        entries = config.setdefault("hooks", {}).setdefault(event, [])
        entries[:] = [e for e in entries if SCRIPT not in json.dumps(e)]
        entries.append({"hooks": [entry]})
    write_json(path, config)


def install_agents(project, extra):
    copy_skill(project / ".agents")
    path = project / "AGENTS.md"
    text = path.read_text() if path.exists() else ""
    start, end = text.find("<!-- aristarch:start -->"), text.find("<!-- aristarch:end -->")
    if start >= 0 and end >= 0:
        text = text[:start] + AGENTS_RULES + text[end + len("<!-- aristarch:end -->"):].lstrip("\n")
    else:
        text = text.rstrip("\n") + ("\n\n" if text.strip() else "") + AGENTS_RULES
    path.write_text(text)
    print(f"installed: {path}")


def install_kiro(project, extra):
    copy_skill(project / ".kiro")
    command = f"python3 .kiro/{SCRIPT}" + extra
    write_json(project / ".kiro/hooks/aristarch.json", {"version": "v1", "hooks": [
        {"name": f"aristarch {trigger}", "trigger": trigger, "timeout": 60,
         "action": {"type": "command", "command": command}} for trigger in ("UserPromptSubmit", "Stop")]})


def install_claude(project, extra):
    copy_skill(project / ".claude")
    command = f'python3 "${{CLAUDE_PROJECT_DIR:-.}}"/.claude/{SCRIPT}' + extra
    add_entries(project / ".claude/settings.json", ("UserPromptSubmit", "Stop"),
                {"type": "command", "command": command})
    # Copilot reads .claude/settings.json too; a second file would run everything twice.
    (project / ".github/hooks/aristarch.json").unlink(missing_ok=True)


def install_codex(project, extra):
    copy_skill(project / ".agents")
    add_entries(project / ".codex/hooks.json", ("UserPromptSubmit", "Stop"),
                {"type": "command", "command": FROM_ROOT + extra, "timeout": 60})


def install_gemini(project, extra):
    copy_skill(project / ".agents")
    command = f'python3 "${{GEMINI_PROJECT_DIR:-.}}"/.agents/{SCRIPT}' + extra
    add_entries(project / ".gemini/settings.json", ("BeforeAgent", "AfterAgent"),
                {"name": "aristarch", "type": "command", "command": command, "timeout": 60000})


def install_copilot(project, extra):
    install_agents(project, extra)  # Copilot ignores what a prompt hook prints, so the rules go here
    if SCRIPT in json.dumps(load_json(project / ".claude/settings.json")):
        print("Copilot already reads the hooks in .claude/settings.json; no second file added.")
        return
    write_json(project / ".github/hooks/aristarch.json", {"version": 1, "hooks": {
        event: [{"type": "command", "bash": FROM_ROOT + extra, "timeoutSec": 60}]
        for event in ("UserPromptSubmit", "Stop")}})


INSTALLERS = {"agents": install_agents, "kiro": install_kiro, "claude": install_claude,
              "codex": install_codex, "gemini": install_gemini, "copilot": install_copilot}


def install(tool, project, test=None):
    if tool != "all" and tool not in INSTALLERS:
        sys.exit(__doc__)
    if test == "auto":
        test = detect_test(project)
        print(f"test command: {test}" if test else "no tests found, so no test command is set")
    extra = f" --test {shlex.quote(test)}" if test else ""
    # The Copilot setup already writes the AGENTS.md section.
    for name in ([n for n in INSTALLERS if n != "agents"] if tool == "all" else [tool]):
        INSTALLERS[name](project, extra)
    print("Start a new session to activate it. Some tools ask you to approve new hooks first.")


def main(args):
    test = None
    if len(args) >= 2 and args[-2] == "--test":
        test, args = args[-1], args[:-2]
    if args[:1] == ["install"] and len(args) == 2:
        return install(args[1], Path.cwd(), test)
    if args == ["report"]:
        return report(Path.cwd().resolve())
    if args:
        sys.exit(__doc__)
    try:
        event = json.load(sys.stdin)
        project = Path(event.get("cwd") or os.getcwd()).resolve()
        if event.get("hook_event_name") in PROMPT_EVENTS:
            on_prompt(event, project)
        elif event.get("hook_event_name") in STOP_EVENTS:
            on_stop(event, project, test)
    except Exception as error:  # a broken check must never break the session
        print(f"aristarch hook failed: {type(error).__name__}: {error}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
