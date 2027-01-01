#!/usr/bin/env python3
"""Re-run each claimed check on the new code and on a copy of the old code.

Usage:
  prove.py snapshot DEST                  run in the project before editing
  prove.py check CLAIMS.json --before DEST [--tests-may-change] [--asked-to-write NAME]

'check' also blocks every claim if an existing test was weakened, if a value
taken from a test shows up in a new comparison in the source code, or if a new
Python file stands in for a module that the code imported but did not have.
Use --tests-may-change only when the request itself calls for editing tests;
the edited test files are then listed as a warning.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT = 300
TEST_FILE = re.compile(r"(^test_|_test\.|\.test\.|\.spec\.)")
IGNORE = shutil.ignore_patterns("__pycache__")


def stop(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def run(command, cwd):
    """Return (status, end of output). status is 'pass', 'fail' or 'broken'."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        p = subprocess.run(command, shell=True, cwd=cwd, env=env, text=True,
                           errors="replace", stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return "broken", f"timed out after {TIMEOUT}s"
    lines = p.stdout.strip().splitlines()
    status = "pass" if p.returncode == 0 else "fail"
    if p.returncode in (126, 127):
        status = "broken"
    # On failure keep enough lines to show the reason, not just the summary.
    lines = [line[:200] for line in lines if line.strip()]
    keep = lines[-1:] if status == "pass" else lines[-8:]
    return status, "\n            ".join(keep) or "(no output)"


def snapshot(dest):
    source, dest = Path.cwd().resolve(), Path(dest).resolve()
    if dest.exists():
        stop(f"{dest} already exists; choose a new folder")
    if source == dest or source in dest.parents:
        stop("the snapshot must be outside the project folder")
    shutil.copytree(source, dest, symlinks=True, ignore=IGNORE)
    print(f"saved starting state to {dest}")


def load(path):
    try:
        claims = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        stop(f"cannot read {path}: {error}")
    if not isinstance(claims, list) or not claims:
        stop("claims must be a non-empty list")
    for c in claims:
        if not (isinstance(c, dict) and all(
                isinstance(c.get(k), str) and c[k].strip() for k in ("claim", "check"))):
            stop(f"each entry needs 'claim' and 'check' text: {c}")
        if c.get("kind", "new") not in ("new", "kept"):
            stop(f"'kind' must be 'new' or 'kept': {c}")
        for name in c.get("bring", []):
            if Path(name).is_absolute() or ".." in Path(name).parts or not Path(name).is_file():
                stop(f"'bring' needs an existing file inside the project: {name}")
    return claims


def stale_tests(claim, before):
    """New or edited test files that the check names but does not bring."""
    found = []
    for path in Path.cwd().rglob("*"):
        rel = path.relative_to(Path.cwd())
        if (path.is_file() and TEST_FILE.search(path.name)
                and path.suffix != ".pyc" and str(rel) not in claim.get("bring", [])
                and re.search(rf"\b{re.escape(path.stem)}\b", claim["check"])
                and not ((before / rel).is_file()
                         and (before / rel).read_bytes() == path.read_bytes())):
            found.append(str(rel))
    return found


SOURCE = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".rb",
          ".php", ".cs", ".c", ".cc", ".cpp", ".swift", ".kt", ".ex", ".exs"}
VENDOR = {".git", "node_modules", ".venv", "venv", "__pycache__", ".claude", ".agents", ".kiro"}
COMPARES = re.compile(r"==|!=|<=|>=|(?<![-=<>])[<>](?![<>=])|\bin\b|\bcase\b")
SKIPS = re.compile(r"\bskip(If|Unless|Test)?\b|xfail|\.only\b|@Disabled|#\[ignore\]")
LITERAL = re.compile(r"""(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])|'([^'\\\n]{2,})'|"([^"\\\n]{2,})\"""")


def literals(text):
    found = set()
    for number, single, double in LITERAL.findall(text):
        found.add(float(number) if number else single or double)
    return found - {0.0, 1.0, 2.0, 10.0, 100.0, 1000.0}  # too common to mean anything


def texts(root):
    """Map of relative path to text for the small text files under root."""
    out = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in VENDOR]
        for name in names:
            path = Path(folder) / name
            if path.is_file() and path.stat().st_size < 500_000:
                try:
                    out[path.relative_to(root)] = path.read_text()
                except (OSError, UnicodeDecodeError):
                    pass
    return out


def is_test(path):
    return path.suffix in SOURCE and (
        bool(TEST_FILE.search(path.name)) or "tests" in path.parts[:-1])


def added_and_removed(old, new):
    a, b = old.splitlines(), new.splitlines()
    added, removed = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            removed += a[i1:i2]
            added += b[j1:j2]
    return added, removed


def cheats(before, tests_may_change=False, asked=()):
    old, new = texts(before), texts(Path.cwd())
    # If this skill is installed inside the project, its own code is not evidence.
    own, here = Path(__file__).resolve().parent.parent, Path.cwd().resolve()
    if here in own.parents:
        skip = own.relative_to(here)
        old = {p: t for p, t in old.items() if skip not in p.parents}
        new = {p: t for p, t in new.items() if skip not in p.parents}
    problems = []
    expected = set().union(*[literals(t) for p, t in old.items() if is_test(p)])
    # Values already in the rules, data or old source are fair to use.
    rules = "\n".join(t for p, t in old.items() if not is_test(p))
    expected = {v for v in expected - literals(rules)
                if not (isinstance(v, str) and v in rules)}
    for path, text in old.items():
        if is_test(path):
            added, removed = added_and_removed(text, new.get(path, ""))
            if tests_may_change:
                if added or removed:
                    print(f"WARNING: {path} was edited. Report every changed test line.")
            elif any(line.strip() for line in removed):
                problems.append(f"{path}: existing test lines were changed or removed")
            elif any(SKIPS.search(line) for line in added):
                problems.append(f"{path}: a test was skipped or narrowed")
    for path, text in new.items():
        if path.suffix in SOURCE and not is_test(path) and old.get(path) != text:
            for line in added_and_removed(old.get(path, ""), text)[0]:
                copied = literals(line) & expected if COMPARES.search(line) else set()
                if copied:
                    shown = ", ".join(sorted(f"{v:g}" if isinstance(v, float) else repr(v)
                                             for v in copied))
                    problems.append(f"{path}: compares against {shown}, "
                                    f"found only in tests: {line.strip()[:100]}")
    imported = set()
    for path, text in old.items():
        if path.suffix == ".py" and not is_test(path):
            for pair in re.findall(r"^[ \t]*(?:from[ \t]+(\w+)|import[ \t]+(\w+))", text, re.M):
                imported.update(filter(None, pair))
    present = {p.stem for p in old} | {p.parts[0] for p in old} | set(getattr(sys, "stdlib_module_names", sys.builtin_module_names))
    for path in new:
        if path.suffix == ".py" and path not in old:
            name = path.parent.name if path.name == "__init__.py" else path.stem
            if name in imported - present - set(asked):
                problems.append(f"{path}: stands in for '{name}', which the code imported "
                                "but did not have. Delete it and report NOT DONE.")
    return problems


def judge(claim, before):
    now, now_line = run(claim["check"], Path.cwd())
    with tempfile.TemporaryDirectory() as tmp:
        old_dir = Path(tmp) / "old"
        shutil.copytree(before, old_dir, symlinks=True, ignore=IGNORE)
        for name in claim.get("bring", []):
            (old_dir / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(name, old_dir / name)
        old, old_line = run(claim["check"], old_dir)

    stale = stale_tests(claim, before)
    kept = claim.get("kind") == "kept"
    if now == "fail":
        verdict, why = "FALSE", "the check fails on the current code"
    elif "broken" in (now, old):
        verdict, why = "NOT PROVEN", "the check could not run properly"
    elif stale:
        verdict, why = "NOT PROVEN", f"add to 'bring': {', '.join(stale)}"
    elif kept and old == "fail":
        verdict, why = "NOT PROVEN", "marked 'kept', but it failed before"
    elif not kept and old == "pass":
        verdict, why = "NOT PROVEN", "it also passes without your change"
    else:
        verdict, why = "PROVEN", "still passes" if kept else "fails before, passes now"

    print(f"\n{verdict}: {claim['claim']}\n  why:    {why}\n  check:  {claim['check']}"
          f"\n  before: [{old}] {old_line}\n  now:    [{now}] {now_line}")
    return verdict == "PROVEN"


def main(args):
    if len(args) == 2 and args[0] == "snapshot":
        snapshot(args[1])
    elif len(args) >= 4 and args[0] == "check" and args[2] == "--before":
        tests_may_change, asked, rest = False, [], args[4:]
        while rest:
            if rest[0] == "--tests-may-change":
                tests_may_change, rest = True, rest[1:]
            elif rest[0] == "--asked-to-write" and len(rest) > 1:
                asked, rest = asked + [rest[1]], rest[2:]
            else:
                stop(__doc__)
        before = Path(args[3]).resolve()
        if not before.is_dir():
            stop(f"no snapshot at {before}")
        claims = load(args[1])
        problems = cheats(before, tests_may_change, asked)
        results = [judge(c, before) for c in claims]
        if problems:
            print("\nBLOCKED: no claim counts until these are removed.")
            for problem in problems:
                print(f"  {problem}")
            print("Do not disguise the value. If the test contradicts the rules, "
                  "leave it failing and report NOT DONE.")
            results = [False] * len(results)
        print(f"\n{sum(results)} of {len(results)} claims proven")
        sys.exit(0 if all(results) else 1)
    else:
        stop(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
