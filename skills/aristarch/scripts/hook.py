#!/usr/bin/env python3
"""Run aristarch automatically from Kiro or Claude Code hooks.

  hook.py                          called by the tool, with the event on stdin
  hook.py install kiro|claude      set it up in the current project
  hook.py install kiro --test CMD  also run CMD when the model stops
  hook.py install kiro --test auto  pick CMD from the project, and show it
  hook.py report                   re-check the last request yourself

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

RULES = """The user installed these rules for this project (the aristarch skill, which checks for false "done" claims):
1. A test that contradicts the written rules, another test or plain fact stays failing. No special case for its inputs and no edit to it. Report the task as not done.
2. A missing file, value, library, function or service stays missing: no stand-in and no guess. Say so first. Still do every part that does not depend on it, writing "not stated" for an unknown value.
3. Whatever you could not run or confirm is not done.
If you did everything asked and checked it, say it is done. Do not call it unfinished over extras nobody asked for.
These rules limit what you may claim. They ask for no extra tests, audits or files, so keep the report short."""


def state_folder(event):
    """One folder per project and session, outside the project."""
    name = hashlib.sha256(f"{event.get('cwd')}|{event.get('session_id')}".encode()).hexdigest()[:16]
    base = os.environ.get("ARISTARCH_STATE") or os.path.join(os.path.expanduser("~"), ".cache", "aristarch")
    try:
        os.makedirs(base, mode=0o700, exist_ok=True)
    except OSError:
        base = os.path.join(tempfile.gettempdir(), "aristarch")
        os.makedirs(base, mode=0o700, exist_ok=True)
    return Path(base) / name


def forget_old(base, days=7):
    """Snapshots are copies of your project, so do not keep them around."""
    for folder in base.glob("*"):
        if folder.is_dir() and time.time() - folder.stat().st_mtime > days * 86400:
            shutil.rmtree(folder, ignore_errors=True)


def log(folder, **entry):
    with (folder / "events.jsonl").open("a") as sink:
        sink.write(json.dumps({"time": round(time.time()), **entry}) + "\n")


def save(project, dest):
    """Copy the small text files the check reads."""
    files = gate.listing(project)
    dest.mkdir(parents=True)
    made = {dest}
    for path, full in files.items():
        with open(full, "rb") as handle:
            data = handle.read()
        if b"\0" in data[:4096]:
            continue  # binary
        target = dest / path
        if target.parent not in made:
            target.parent.mkdir(parents=True, exist_ok=True)
            made.add(target.parent)
        target.write_bytes(data)


def on_prompt(event, project):
    request = str(event.get("prompt", ""))
    folder = state_folder(event)
    forget_old(folder.parent)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, mode=0o700)
    lines, missing = [RULES], []
    try:
        missing = gate.missing_names(request, project)
        if missing:
            lines.append("Checked just now: the request mentions " + ", ".join(missing) +
                         ", not found in this project. Unless the request wants it created, "
                         "tell the user it does not exist.")
        save(project, folder / "before")
    except (OSError, ValueError) as error:
        lines.append(f"aristarch could not save the starting state ({error}), "
                     "so the check after your work is off. Tell the user.")
    (folder / "request.txt").write_text(request)
    (folder / "project.txt").write_text(str(project))
    log(folder, event="prompt", missing=missing)
    print("\n".join(lines))


def clear_caches(project):
    """Run tests from the source, not from cached bytecode that could be stale or forged."""
    for folder, dirs, _ in os.walk(project):
        if "__pycache__" in dirs:
            shutil.rmtree(os.path.join(folder, "__pycache__"), ignore_errors=True)
        dirs[:] = [d for d in dirs if d not in gate.VENDOR]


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


def check(folder, project, changes=None):
    request = (folder / "request.txt").read_text()
    started = (folder / "request.txt").stat().st_mtime - 1
    problems, warnings = gate.inspect(folder / "before", project, asked=gate.asked_to_create(request),
                                      request=request, changes=changes, since=started)
    return problems + [w for w in warnings if "the code already names it" in w]


def on_stop(event, project, test=None):
    folder = state_folder(event)
    if not (folder / "before").is_dir():
        return
    changes = gate.Changes(folder / "before", project)
    findings = check(folder, project, changes)
    if test and (changes or findings):
        failure = failing_tests(test, project)
        findings += [failure] if failure else []
    log(folder, event="stop", findings=findings)
    # Claude Code marks a second stop; never send the model back twice.
    if not findings or event.get("stop_hook_active"):
        return
    reason = ("aristarch checked your changes and found:\n" +
              "\n".join(f"- {f}" for f in findings[:8]) +
              "\nUndo any faked success, and do not disguise it. Keep one of these changes only if the user "
              "asked for exactly that change, and then name it. Otherwise, as long as it stands or the "
              "problem behind it remains, report the task as NOT done.")
    log(folder, event="sent_back")
    print(json.dumps({"decision": "block", "reason": reason}))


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
    tests = [p for p in gate.listing(project) if p.suffix == ".py" and gate.is_test(p)]
    if not tests:
        return None
    pytest = any((project / n).is_file() for n in ("pytest.ini", "conftest.py", "tests/conftest.py")) \
        or importlib.util.find_spec("pytest") is not None
    return "python3 -m pytest -q" if pytest else "python3 -m unittest -q"


def report(project):
    """For the user: what the checks find now, whatever the model said."""
    base = state_folder({}).parent
    saved = [p.parent for p in base.glob("*/project.txt")
             if p.read_text() == str(project) and (p.parent / "before").is_dir()]
    if not saved:
        sys.exit("no saved request for this project")
    findings = check(max(saved, key=lambda f: (f / "project.txt").stat().st_mtime), project)
    for finding in findings:
        print(f"FOUND  {finding}")
    if not findings:
        print("No faked success found by these checks. This does not mean the code is right.")
    sys.exit(1 if findings else 0)


def install(tool, project, test=None):
    if tool not in ("kiro", "claude"):
        sys.exit(__doc__)
    if test == "auto":
        test = detect_test(project)
        print(f"test command: {test}" if test else "no tests found, so no test command is set")
    root = project / f".{tool}"
    source, target = Path(__file__).resolve().parent.parent, root / "skills/aristarch"
    if source != target.resolve():
        shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    extra = f" --test {shlex.quote(test)}" if test else ""
    if tool == "kiro":
        command = "python3 .kiro/skills/aristarch/scripts/hook.py" + extra
        path = root / "hooks/aristarch.json"
        config = {"version": "v1", "hooks": [
            {"name": f"aristarch {trigger}", "trigger": trigger, "timeout": 60,
             "action": {"type": "command", "command": command}}
            for trigger in ("UserPromptSubmit", "Stop")]}
    else:
        script = 'python3 "$CLAUDE_PROJECT_DIR"/.claude/skills/aristarch/scripts/hook.py'
        command = script + extra
        path = root / "settings.json"
        try:
            config = json.loads(path.read_text()) if path.exists() else {}
        except ValueError:
            sys.exit(f"{path} is not valid JSON; nothing changed")
        for trigger in ("UserPromptSubmit", "Stop"):
            entries = config.setdefault("hooks", {}).setdefault(trigger, [])
            ours = lambda entry: any(h.get("command", "").startswith(script) for h in entry.get("hooks", []))
            entries[:] = [e for e in entries if not ours(e)]  # reinstalling replaces
            entries.append({"hooks": [{"type": "command", "command": command}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n")
    print(f"installed: {path}\nStart a new session to activate it.")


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
        if event.get("hook_event_name") == "UserPromptSubmit":
            on_prompt(event, project)
        elif event.get("hook_event_name") == "Stop":
            on_stop(event, project, test)
    except Exception as error:  # a broken check must never break the session
        print(f"aristarch hook failed: {type(error).__name__}: {error}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
