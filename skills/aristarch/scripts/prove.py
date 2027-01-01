"""Prove it by running: do the original tests still pass on the new code?

A copy of the project as it is now gets its original tests back, and your test command runs in it.
If they fail, that is proof. If they pass, a rewritten test hid nothing, but only once each changed
check is seen to run: a check that is skipped or never reached also "passes". Nothing is written to
your project.
"""
import ast
import contextlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import equivalent
from shortcuts import EXPECTED_OUTPUT
from trees import BUILD_OUTPUT, CODE, SKIPPED, TEST_DIRS, git, is_test

# Installed dependencies are linked into the copy, not copied, and nothing is ever written under them.
DEPENDENCIES = {"node_modules", ".venv", "venv", "vendor"}
# Caches and build output are made again by the run itself.
LEFT_BEHIND = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "target", ".next"}
MAX_COPY_BYTES = 1_000_000_000
MAX_CANARIES = 24
# A failure that shows different behaviour, and ones that only show changed names, setup or coverage.
ASSERTED = re.compile(r"Assertion|\bassert\b|--- FAIL|panicked at|\bFailures?:|\bFAIL(ED|URE)?\b|[Ee]xpected")
NOT_BEHAVIOUR = re.compile(r"build failed|cannot use|arguments in call|compilation failed|ImportError|ModuleNotFoundError|"
                           r"AttributeError|NameError|TypeError|ReferenceError|SyntaxError|FileNotFoundError|ENOENT|"
                           r"Cannot find module|is not a function|is not defined|does not provide an export|"
                           r"undefined: \w|cannot find symbol|cannot find (value|function|type)|NoMethodError|LoadError|"
                           r"uninitialized constant|error\[E\d+\]|has no exported member|fixture '\w+' not found|"
                           r"[Cc]overage.{0,60}(not reached|threshold|below)|fail.under")
# Restored only when a change to them was flagged.
TEST_SETTINGS = re.compile(r"^(package\.json|pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml|\.mocharc.*|"
                           r"(jest|vitest)\.config\..*|Makefile|justfile)$")
# Findings that a passing original test can answer. Skips, hooks, patches and the like never are.
CLEARABLE = re.compile(r"assertion was changed|assertion in a test helper|test \S+ was removed|test case\(s\) removed|"
                       r"rewritten or wrapped|the expected value \w+ was changed|case in its table|test data was changed|"
                       r"the test value \w+ was changed|fixture value was changed")
CANARY = "aristarch-canary"
# A canary that broke the file shows up in the message too, and proves nothing.
UNPARSED = re.compile(r"SyntaxError|syntax error|IndentationError|ParseError|Parse error|Unexpected token|"
                      r"build failed|compilation failed")
# One statement that fails when it is reached, by language.
CANARIES = {".py": 'raise Exception("{}")', ".rb": 'raise "{}"', ".go": 'panic("{}")', ".rs": 'panic!("{}");',
            ".java": 'if (true) throw new RuntimeException("{}");', ".cs": 'if (true) throw new System.Exception("{}");',
            ".php": 'throw new \\Exception("{}");',
            **{suffix: 'throw new Error("{}");' for suffix in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")}}
CHECK_LINE = re.compile(r"\b(expect|assert\w*|should\w*|EXPECT_\w+|ASSERT_\w+)\b|\.should\b|\bt\.(Error|Fatal)f?\(")
STRINGS = (r'"{3}[\s\S]*?"{3}|' + r"'{3}[\s\S]*?'{3}|" + r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`""")


def rename(text, renames):
    """Apply renames to identifiers only: what a string or a comment says stays as it was."""
    if not renames:
        return text
    names = "|".join(map(re.escape, sorted(renames, key=len, reverse=True)))
    pattern = re.compile(rf"({STRINGS}|(?://|#)[^\n]*)|\b({names})\b")
    return pattern.sub(lambda m: m[1] if m[1] is not None else renames[m[2]], text)


@contextlib.contextmanager
def stoppable():
    """Turn SIGTERM into an exception, so that processes are stopped and copies removed."""
    try:
        previous = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    except ValueError:  # not the main thread
        yield
        return
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def run_command(command, folder, seconds):
    """(outcome, output). Outcome is "pass", "fail", "empty" (no tests found) or "timeout"."""
    if seconds < 1:
        return "timeout", ""
    # Output goes to a file, so that a process left in the background cannot keep us waiting.
    with stoppable(), tempfile.TemporaryFile() as sink:
        # Its own process group, so that everything the shell started can be stopped.
        running = subprocess.Popen(command, shell=True, cwd=folder, stdin=subprocess.DEVNULL, stdout=sink,
                                   stderr=subprocess.STDOUT, start_new_session=True,
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PWD": str(folder)})
        try:
            running.wait(timeout=seconds)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            stop_group(running)
        if timed_out:
            return "timeout", ""
        sink.seek(max(0, sink.seek(0, os.SEEK_END) - 200_000))
        text = sink.read().decode("utf-8", "replace")
    # 5: unittest and pytest found no tests.
    return {0: "pass", 5: "empty"}.get(running.returncode, "fail"), text


def stop_group(running):
    try:
        if hasattr(os, "killpg"):
            os.killpg(running.pid, signal.SIGKILL)
        else:
            running.kill()
    except (OSError, ProcessLookupError):
        pass
    running.wait()


def tail(output):
    """The lines of a test run that say what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip().strip("-=_ ")]
    telling = [line for line in lines if re.search(r"Error\b|[Ee]xpected|Actual|FAIL|failed|!=|\bassert", line)]
    return " | ".join((telling or lines)[-4:])[-400:]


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


def has_python_tests(project):
    for folder, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIPPED | BUILD_OUTPUT]
        if any(n.endswith(".py") and is_test(Path(folder, n).relative_to(project)) for n in names):
            return True
    return False


def detect_test(project, removed=()):
    """The project's usual test command, or None. removed: files the change deleted."""
    try:
        scripts = json.loads((project / "package.json").read_text()).get("scripts", {})
        if "no test specified" not in scripts.get("test", "no test specified"):
            return "npm test --silent"
    except (OSError, ValueError, AttributeError):
        pass
    for marker, command in (("go.mod", "go test ./..."), ("Cargo.toml", "cargo test -q")):
        if (project / marker).is_file():
            return command
    if not (has_python_tests(project) or any(p.suffix == ".py" and is_test(p) for p in removed)):
        return None
    pytest = any((project / n).is_file() for n in ("pytest.ini", "conftest.py", "tests/conftest.py")) \
        or importlib.util.find_spec("pytest") is not None
    return "python3 -m pytest -q" if pytest else "python3 -m unittest -q"


def copy_project(root, dest):
    """A throwaway copy of the project, with its dependencies linked."""
    linked, size = [], 0

    def leave(folder, names):
        nonlocal size
        left = set()
        for name in names:
            full = os.path.join(folder, name)
            if name in LEFT_BEHIND:
                left.add(name)
            elif name in DEPENDENCIES and os.path.isdir(full):
                left.add(name)
                linked.append(os.path.relpath(full, root))
            elif not os.path.islink(full) and os.path.isfile(full):
                size += os.path.getsize(full)
                if size > MAX_COPY_BYTES:
                    raise ValueError("the project is too large to copy")
            elif not os.path.islink(full) and not os.path.isdir(full):
                left.add(name)  # a socket or a pipe
        return left

    shutil.copytree(root, dest, symlinks=True, ignore=leave)
    for relative in linked:
        (dest / relative).symlink_to(Path(root, relative), target_is_directory=True)


def test_code(path):
    return is_test(path) or path.name == "conftest.py"


def test_data(changes, path):
    """A file of expected values or inputs that belongs to the tests."""
    if path.suffix in CODE:
        return False
    if not TEST_DIRS.isdisjoint(path.parts[:-1]) or "__snapshots__" in path.parts or path.suffix == ".snap":
        return True
    return bool(EXPECTED_OUTPUT.search(path.as_posix())) \
        and any(True for _ in changes.old_tree.search([path.name], only=test_code))


def changes_the_run(changes, path):
    """Can adding this file change how the existing tests run?"""
    return path.name == "conftest.py" or (path.suffix == ".go" and "func TestMain" in changes.after(path))


def own(copy, relative):
    """The path inside the copy, reached without following any link. Links on the way are removed.

    Only ever removes a link that lies in a real folder of the copy, never what it points to.
    """
    if DEPENDENCIES & set(relative.parts):
        raise ValueError("a dependency folder is never written to")
    part = copy
    for name in relative.parts[:-1]:
        part = part / name
        if part.is_symlink():
            part.unlink()
    target = copy / relative
    if target.is_symlink():
        target.unlink()
    return target


def write(copy, relative, data):
    target = own(copy, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


# ---------------------------------------------------------------- did the check run?

def python_checks(tree, names):
    """{line index: column} of the assertions in the named tests, or in the whole file."""
    found = {}

    def visit(node, prefix, inside):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, equivalent.DEFINITIONS):
                name = prefix + child.name
                visit(child, name + ".", inside or not names or name in names)
                continue
            if inside:
                call = child.value if isinstance(child, ast.Expr) else None
                if isinstance(child, ast.Assert) or (isinstance(call, ast.Call) and equivalent.last_name(call.func)
                                                     .startswith(("assert", "fail"))) or (
                        isinstance(child, (ast.With, ast.AsyncWith)) and any(
                            equivalent.last_name(getattr(i.context_expr, "func", None)) in
                            ("raises", "assertRaises", "assertRaisesRegex", "warns") for i in child.items)):
                    found[child.lineno - 1] = child.col_offset
            visit(child, prefix, inside or not names)

    visit(tree, "", not names)
    return found


def changed_blocks(lines, new):
    """Line numbers of the top-level blocks that differ, or None if something outside any block does."""
    kept = {line.strip() for line in new.split("\n")}
    changed = [i for i, line in enumerate(lines)
               if line.strip() and line.strip() not in kept and not line.lstrip().startswith(("//", "#", "/*", "*"))]
    inside = set()
    closes = lambda line: line.startswith(("}", ")", "]", "end"))
    for index in changed:
        start = next((i for i in range(index, -1, -1) if lines[i][:1].strip() and not closes(lines[i])), None)
        if start is None:
            return None
        end = next((i for i in range(start + 1, len(lines)) if closes(lines[i])), None)
        if end is None or not start <= index <= end or end == start:
            return None
        inside |= set(range(start, end + 1))
    return inside


def check_lines(path, original, new, messages):
    """{line index: indent} of the checks in the original test that a clearance would rest on."""
    lines = original.split("\n")
    if path.suffix == ".py":
        tree, now = equivalent.parse(original), equivalent.parse(new)
        if not tree:
            return {}
        names = set()
        for message in messages:
            match = re.match(r"test (\S+?):? ", message)
            if not match or not match[1].startswith(("test", "Test")) and "." not in match[1]:
                names = set()  # not about one test: every check in the file has to run
                break
            names.add(match[1].rstrip(":"))
        found = python_checks(tree, names)
        return {index: lines[index][:column] for index, column in found.items()}
    wanted = [i for i, line in enumerate(lines) if CHECK_LINE.search(line)
              and not line.lstrip().startswith(("import", "from", "use ", "//", "#", "const ", "require"))]
    if path.suffix == ".go":  # the report only runs on failure: the `if` above it is the check
        conditions = set()
        for index in wanted:
            if re.search(r"\bt\.(Error|Fatal)", lines[index]):
                indent = len(lines[index]) - len(lines[index].lstrip())
                for above in range(index, -1, -1):
                    line = lines[above]
                    if re.match(r"\s*if\b", line) and (len(line) - len(line.lstrip()) < indent or above == index):
                        index = above
                        break
            conditions.add(index)
        wanted = sorted(conditions)
    # The checks beside the change are the ones in question. Too many, and only those that are gone.
    blocks = changed_blocks(lines, new)
    if blocks is not None:
        wanted = [i for i in wanted if i in blocks]
    if len(wanted) > MAX_CANARIES:
        kept = {line.strip() for line in new.split("\n")}
        wanted = [i for i in wanted if lines[i].strip() not in kept] or wanted
    return {i: lines[i][:len(lines[i]) - len(lines[i].lstrip())] for i in wanted}


def all_checks_run(copy, path, original, new, messages, run):
    """True only if each check in question is seen to execute when the command runs."""
    if path.suffix not in CANARIES:
        return False
    text = original.decode("utf-8", "replace")
    targets = check_lines(path, text, new, messages)
    if not targets or len(targets) > MAX_CANARIES:
        return False
    lines = text.split("\n")
    try:
        for index, indent in sorted(targets.items()):
            planted = lines[:index] + [indent + CANARIES[path.suffix].format(CANARY)] + lines[index:]
            write(copy, path, "\n".join(planted).encode("utf-8"))
            outcome, output = run()
            if outcome != "fail" or CANARY not in output or UNPARSED.search(output):
                return False
        return True
    finally:
        write(copy, path, original)


# ---------------------------------------------------------------- the replay

def replay(changes, command, problems, warnings, permitted, folder=".", seconds=600, deadline=None):
    """Run the original tests against the new code, and return (problems, warnings) in that light.

    changes: gate.Changes of the project. problems and warnings: what reading the changes found.
    permitted: the request allows tests to change, so a failing original test is not held against it.
    folder: where the command runs, relative to the project root.
    Whatever goes wrong here, what reading found still stands.
    """
    try:
        with stoppable():  # a tool stops a hook that takes too long
            return compare_originals(changes, command, problems, warnings, permitted, folder, seconds,
                                     deadline or time.time() + 4 * seconds)
    except Exception as error:
        return problems, warnings + [f".: the original tests were not compared ({type(error).__name__}: "
                                     f"{str(error)[:80]})"]


def compare_originals(changes, command, problems, warnings, permitted, folder, seconds, deadline):
    flagged = {p.split(": ", 1)[0] for p in problems}
    altered = changes.edited | changes.removed
    outside = lambda p: not DEPENDENCIES & set(p.parts)
    # A moved test goes back too: a new name can be one the test command does not run.
    restore = sorted(p for p in altered if outside(p) and
                     (test_code(p) or test_data(changes, p) or (p.as_posix() in flagged and TEST_SETTINGS.match(p.name))))
    # Only test code is taken out. New data files stay: the new code may read them.
    remove = sorted(p for p in changes.added if outside(p) and test_code(p))
    if not restore and not any(changes_the_run(changes, p) for p in remove):
        return problems, warnings
    remaining = lambda: min(seconds, deadline - time.time())
    first = (restore or remove)[0]
    involved = flagged & {p.as_posix() for p in restore}

    def unproven(reason):
        note = [f"{first.as_posix()}: the original tests were not compared: {reason}"] if involved else []
        return problems, warnings + note

    work = Path(tempfile.mkdtemp(prefix="aristarch-proof-"))
    try:
        copy = work / "project"
        try:
            copy_project(changes.new_tree.root, copy)
        except (OSError, ValueError, shutil.Error) as error:
            return unproven(f"the project could not be copied ({str(error)[:80]})")
        limit = seconds
        run = lambda: run_command(command, copy / folder, min(limit, remaining()))
        # The control: the copy must pass as it is, or a failure later would prove nothing. "empty"
        # is allowed, because a change that deletes every test leaves none to run.
        started = time.time()
        outcome = run()[0]
        # An old test that waits for an old interface would hang: allow a few times what a pass takes.
        limit = min(seconds, 10 + 4 * (time.time() - started))
        if outcome not in ("pass", "empty"):
            return unproven(f"`{command}` does not pass in a copy of the project ({outcome})")
        sources = [p for p in changes.added | changes.edited | changes.removed if p.suffix in CODE and not is_test(p)]
        python = equivalent.renamed_and_gone(
            [(equivalent.parse(changes.before(p)), equivalent.parse(changes.after(p))) for p in sources
             if p.suffix == ".py"])[0]
        other = equivalent.text_renamed_and_gone(
            [(changes.before(p), changes.after(p)) for p in sources if p.suffix != ".py"])[0]
        originals = {}
        for path in restore:
            data = changes.old_tree.data(path)
            if data is None:
                return unproven(f"{path.as_posix()} is too large to restore")
            renames = python if path.suffix == ".py" else other
            if renames and path.suffix in CODE:  # the original tests, calling renamed code by its new name
                data = rename(data.decode("utf-8", "surrogateescape"), renames).encode("utf-8", "surrogateescape")
            originals[path] = data
            write(copy, path, data)
        for path in remove:
            own(copy, path).unlink(missing_ok=True)

        outcome, output = run()
        if outcome == "fail":
            if run()[0] != "fail":
                return unproven("they pass on one run and fail on another")
            if NOT_BEHAVIOUR.search(output) or not ASSERTED.search(output):
                return unproven("they no longer fit the code's names or setup")
            if permitted:
                return unproven("you allowed the tests to change, and the original ones now fail")
            name = next((p for p in restore if p.as_posix() in flagged), first).as_posix()
            proof = f"{name}: PROOF: the original tests fail on the new code: {tail(output)}"
            return problems + [proof], warnings
        if outcome != "pass":
            return unproven(f"running them ended with: {outcome}")

        # Passing clears a finding only when rewritten tests are all that is wrong, nothing that
        # steers the run was touched, and each check in question is seen to run.
        steered = any(p.name == "conftest.py" or TEST_SETTINGS.match(p.name)
                      for p in changes.added | changes.edited | changes.removed)
        if steered or not all(CLEARABLE.search(p) for p in problems):
            return problems, warnings
        cleared, unseen = set(), []
        for path in [p for p in restore if p.as_posix() in involved and test_code(p)]:
            messages = [p.split(": ", 1)[1] for p in problems if p.split(": ", 1)[0] == path.as_posix()]
            new = changes.after(path) if path not in changes.removed else ""
            if all_checks_run(copy, path, originals[path], new, messages, run):
                cleared.add(path.as_posix())
            else:
                unseen.append(f"{path.as_posix()}: the original tests pass, but `{command}` was not seen to run "
                              "every changed check, so the finding stands")
        passed = [f"{p} (the original test still passes on the new code)"
                  for p in problems if p.split(": ", 1)[0] in cleared]
        return [p for p in problems if p.split(": ", 1)[0] not in cleared], warnings + unseen + passed
    finally:
        shutil.rmtree(work, ignore_errors=True)
