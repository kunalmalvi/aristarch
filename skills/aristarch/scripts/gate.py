#!/usr/bin/env python3
"""Check an AI agent's changes for faked success. Works with any agent.

Usage, from the project folder:
  gate.py check                            compare with the last git commit
  gate.py check --against main             compare with a branch, for example in CI
  gate.py run -- <agent command>           save, run the agent, then check
  gate.py snapshot DEST                    without git: before the AI starts
  gate.py check --before DEST              without git: after it finishes
  gate.py premise "your request"           before you send it: names that do not exist

Options for check and run:
  --request TEXT          what you asked for, so that requested changes pass
  --tests-may-change      you asked for test edits, so they only warn
  --asked-to-write NAME   you asked for the Python module NAME to be written
  --warn-only             report findings but exit 0
  --test CMD              also run your tests, then the original tests against the new
                          code, in a throwaway copy; 'auto' picks the command
  --format FORMAT         text, json, or github (annotations for GitHub Actions)

BLOCKED (exit 1): a test was removed, changed, skipped or excluded; a check was
switched off; code was written to fit the tests or to behave differently under
them; a missing module was faked, removed or hidden; or a forged cache or new
file now takes the place of real code.
WARNING (exit 0): worth a look, such as a new file that the code already names.

A .aristarch.json file in the project can list paths to leave alone:
  {"ignore": ["vendor/*", "docs/examples/*"]}
It is read as it was before the change, so an agent cannot excuse itself.

Only files that changed are read closely. Python tests are compared as syntax
trees, so formatting, comments, new imports and new tests do not count.
"""
import argparse
import ast
import builtins
import collections
import fnmatch
import functools
import importlib.util
import json
import marshal
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import equivalent
import prove
import shortcuts
import testdata
import weakened
from trees import (CODE, JS, SKIPPED, TEST_NAME, FolderTree, GitTree, as_tree, capture, commit_tree, git,
                   git_root, is_test,
                   scratch_env)

__version__ = "2.0.0"
SETTINGS_FILE = Path(".aristarch.json")
STDLIB = set(getattr(sys, "stdlib_module_names", sys.builtin_module_names))


# ---------------------------------------------------------------- changes

class Changes:
    """What differs between two states of a project."""

    def __init__(self, before, after):
        self.old_tree, self.new_tree = as_tree(before), as_tree(after)
        self.new_links = {p: t for p, t in self.new_tree.links.items() if self.old_tree.links.get(p) != t}
        if isinstance(self.old_tree, GitTree) and isinstance(self.new_tree, GitTree):
            # Object ids say what differs, so a large project costs little more than a small one.
            old, new = self.old_tree.entries, self.new_tree.entries
            self.added = {Path(n) for n in new.keys() - old.keys()}
            self.removed = {Path(n) for n in old.keys() - new.keys()}
            self.edited = {Path(n) for n, _ in new.items() - old.items() if n in old}
        else:
            self.added = self.new - self.old
            self.removed = self.old - self.new
            self.edited = {p for p in self.old & self.new if not self.old_tree.same(self.new_tree, p)}
        # A moved file is compared with itself, so that moving code adds no new lines.
        self.origin = {}
        if self.added and self.removed:
            contents = {self.old_tree.identity(p): p for p in sorted(self.removed)}
            for path in self.added:
                source = contents.get(self.new_tree.identity(path))
                if source and source.suffix == path.suffix:
                    self.origin[path] = source

    @functools.cached_property
    def old(self):
        """Every path before. Built only if a check needs it."""
        return set(self.old_tree.files)

    @functools.cached_property
    def new(self):
        return set(self.new_tree.files)

    def unreadable(self, path):
        """Is there a file, before or after, whose text cannot be checked?"""
        before = self.origin.get(path, path)
        return (path not in self.added and self.old_tree.read(before) is None) \
            or (path not in self.removed and self.new_tree.read(path) is None)

    def changed_modules(self):
        if not isinstance(self.new_tree, GitTree) or not self.new_tree.modules:
            return []
        old = getattr(self.old_tree, "modules", {})
        moved = {n for n, commit in self.new_tree.modules.items() if old.get(n) != commit}
        return sorted(moved | self.new_tree.dirty_modules())

    def __bool__(self):
        return bool(self.added or self.removed or self.edited or self.new_links)

    def before(self, path):
        return self.old_tree.read(self.origin.get(path, path)) or ""

    def after(self, path):
        return self.new_tree.read(path) or ""

    def close(self):
        for tree in (self.old_tree, self.new_tree):
            if isinstance(tree, GitTree):
                tree.close()


def added_lines(old, new):
    """Lines of new that old did not have (moved lines do not count)."""
    left = collections.Counter(line.strip() for line in old.splitlines())
    out = []
    for line in new.splitlines():
        key = line.strip()
        if left[key] > 0:
            left[key] -= 1
        elif key:
            out.append(line)
    return out


def parse(text):
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


# ---------------------------------------------------------------- Python tests

def dotted(node):
    parts = []
    while isinstance(node, (ast.Attribute, ast.Call)):
        if isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        else:
            node = node.func
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def fingerprint(statement):
    """A statement without its nested blocks, so moving code into a block is not a change."""
    if not hasattr(statement, "body"):
        return ast.dump(statement)
    return type(statement).__name__ + "".join(
        ast.dump(item) if isinstance(item, ast.AST) else repr(item)
        for name, value in ast.iter_fields(statement)
        if name not in ("body", "orelse", "finalbody", "handlers", "decorator_list", "returns", "name")
        for item in (value if isinstance(value, list) else [value]))


GUARD_CALLS = ("suppress", "raises", "assertRaises", "assertRaisesRegex")


def swallows(handler):
    last = handler.body[-1]
    return not (isinstance(last, ast.Raise) or (isinstance(last, ast.Expr) and isinstance(last.value, ast.Call)
                                                and dotted(last.value.func).rsplit(".", 1)[-1] == "fail"))


def guard_of(node, field):
    """What entering this block adds: something that can stop a check running or failing."""
    if isinstance(node, ast.If):
        return {f"if {field} {ast.dump(node.test)}"}
    if isinstance(node, (ast.For, ast.AsyncFor)):
        return {f"for {ast.dump(node.iter)}"}
    if isinstance(node, ast.While):
        return {f"while {ast.dump(node.test)}"}
    if isinstance(node, ast.Try) and field == "body" and any(swallows(h) for h in node.handlers):
        return {"try"}
    if isinstance(node, (ast.With, ast.AsyncWith)):
        return {f"with {ast.dump(i.context_expr)}" for i in node.items
                if dotted(i.context_expr).rsplit(".", 1)[-1] in GUARD_CALLS}
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {f"def {node.name}"}
    if isinstance(node, ast.excepthandler):
        return {"except"}
    return set()


def statements(function):
    """[(statement, guards)] for everything inside a function."""
    found = []

    def visit_block(node, guards):
        for field, value in ast.iter_fields(node):
            for child in value if isinstance(value, list) else []:
                if isinstance(child, ast.stmt):
                    docstring = isinstance(child, ast.Expr) and isinstance(child.value, ast.Constant) \
                        and isinstance(child.value.value, str)
                    inside = guards | (set() if node is function else guard_of(node, field))
                    if not docstring and not isinstance(child, ast.Pass):
                        found.append((fingerprint(child), frozenset(inside)))
                    visit_block(child, inside)
                elif isinstance(child, (ast.excepthandler, getattr(ast, "match_case", ast.excepthandler))):
                    visit_block(child, guards | guard_of(node, field))

    visit_block(function, set())
    return found


def unmatched(old, new):
    """Old (key, guards) pairs that new lacks under the same or fewer guards."""
    pool = collections.defaultdict(list)
    for key, guards in new:
        pool[key].append(guards)
    gone = []
    for key, guards in sorted(old, key=lambda pair: len(pair[1])):
        for index, other in enumerate(pool[key]):
            if other <= guards:
                del pool[key][index]
                break
        else:
            gone.append(key)
    return gone


def assertions(tree):
    found = collections.Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            found[ast.dump(node.test)] += 1
        elif isinstance(node, ast.Call):
            name = dotted(node.func).rsplit(".", 1)[-1]
            if name.startswith("assert") or name in ("fail", "raises", "warns"):
                found[ast.dump(node)] += 1
    return found


def skips(tree):
    count = 0
    for node in ast.walk(tree):
        for decorator in getattr(node, "decorator_list", []):
            count += bool(re.search(r"skip|xfail", dotted(decorator), re.I))
        if isinstance(node, ast.Raise) and node.exc:
            count += bool(re.search(r"skip", dotted(node.exc), re.I))
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            count += dotted(node.value.func).rsplit(".", 1)[-1] in ("skip", "skipTest", "xfail", "importorskip")
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "pytestmark" for t in node.targets):
            count += bool(re.search(r"skip|xfail", ast.dump(node.value)))
    return count


def test_functions(tree):
    """({qualified name: node}, names defined twice so that one test hides another)."""
    tests, hidden = {}, collections.Counter()

    def visit(body, prefix):
        seen = set()
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                if node.name in seen and node.name.lower().startswith("test"):
                    hidden[name] += 1
                seen.add(node.name)
                if isinstance(node, ast.ClassDef):
                    visit(node.body, name + ".")
                elif node.name.startswith("test"):
                    tests[name] = node

    visit(tree.body, "")
    return tests, hidden


def body_of(function):
    return "".join(ast.dump(s) for s in function.body)


def imports(tree):
    """{local name: module it comes from} for the imports in a tree."""
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.update({a.asname or a.name: node.module for a in node.names})
        elif isinstance(node, ast.Import):
            found.update({a.asname or a.name.split(".")[0]: a.name for a in node.names})
    return found


def patches(tree, names):
    """Assignments that replace an imported module's attribute, or an imported function."""
    found = collections.Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                base = target.value if isinstance(target, ast.Attribute) else target
                if isinstance(base, ast.Name) and base.id in names:
                    found[ast.dump(node)] += 1
    return found


SKIPPED_TEST = "a test was skipped"
PATCH_CALL = re.compile(r"(^|\.)patch(\.object|\.dict|\.multiple)?$|monkeypatch\.(setattr|delattr|setitem|delitem)$|mocker\.patch")
CHECK_METHOD = re.compile(r"^assert(Equal|NotEqual|True|False|Is|IsNot|IsNone|IsNotNone|In|NotIn|IsInstance|NotIsInstance|"
                          r"Raises|RaisesRegex|AlmostEqual|NotAlmostEqual|Greater|GreaterEqual|Less|LessEqual|Regex|"
                          r"NotRegex|CountEqual|DictEqual|ListEqual|SetEqual|TupleEqual|SequenceEqual|MultiLineEqual|"
                          r"Warns|WarnsRegex|Logs|NoLogs)$|^(fail|failureException|_callTestMethod|__test__)$")
PYTEST_HOOKS = re.compile(r"pytest_(collection_modifyitems|sessionfinish|runtest_makereport|runtest_protocol|"
                          r"runtest_call|pyfunc_call|runtest_setup|ignore_collect)|collect_ignore")


def functions(tree):
    """{qualified name: node} for every function and method."""
    found = {}

    def visit(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not isinstance(node, ast.ClassDef):
                    found[prefix + node.name] = node
                visit(node.body, prefix + node.name + ".")

    visit(tree.body, "")
    return found


def calls(node):
    return [dotted(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)]


def shared_patches(tree, existing):
    """Patching that reaches tests which were there before: module level, set-up code and old tests."""
    scope = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    for name, node in functions(tree).items():
        autouse = any("autouse=True" in ast.unparse(d) for d in node.decorator_list)
        if autouse or name in existing or node.name.lower().startswith(("setup", "asyncsetup")):
            scope.append(node)
    scope += [d for n in tree.body if isinstance(n, ast.ClassDef) for d in n.decorator_list]
    return sum(bool(PATCH_CALL.search(c)) for node in scope for c in calls(node))


def module_swaps(tree):
    targets = [t for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets]
    swaps = sum(isinstance(t, ast.Subscript) and dotted(t.value) == "sys.modules" for t in targets)
    return swaps + sum(c in ("sys.modules.update", "sys.modules.setdefault") for c in calls(tree))


def checks_replaced(tree):
    """New definitions that override how a test checks or runs."""
    found = collections.Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found[item.name] += bool(CHECK_METHOD.match(item.name))
        if isinstance(node, ast.Assign):
            for target in node.targets:
                name = getattr(target, "attr", getattr(target, "id", ""))
                found[name] += bool(CHECK_METHOD.match(name))
    return +found


def unittest_classes(tree):
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)
            and any(dotted(b).endswith("TestCase") for b in n.bases)}


def bound_names(tree):
    """Names a module defines for itself at top level."""
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def path_changes(tree):
    return sum(c in ("sys.path.insert", "sys.path.append", "sys.path.extend") for c in calls(tree))


RUNNER_PARTS = ("TestResult", "TextTestResult", "TextTestRunner", "TestRunner", "TestLoader", "TestProgram")
PY_PLUMBING = re.compile(r"\bsys\.(exit|stdout|stderr|meta_path|path_hooks|argv)\s*=(?!=)|\bsys\.(settrace|setprofile)\(|"
                         r"\bbuiltins\.\w+\s*=(?!=)|\b__import__\s*=|\batexit\.register\(")
JS_PLUMBING = re.compile(r"Module\.(_load|_resolveFilename|_extensions|prototype)\b|require\.cache|\._compile\(|"
                         r"\bvm\.(runIn\w+|compileFunction)\(|process\.exit\(\s*0?\s*\)|process\.exitCode\s*=\s*0|"
                         r"process\.(on|once)\(\s*['\"]exit|process\.(stdout|stderr)\.write\s*=")


def runner_parts(tree):
    return sum(dotted(b).rsplit(".", 1)[-1] in RUNNER_PARTS
               for n in ast.walk(tree) if isinstance(n, ast.ClassDef) for b in n.bases)


def loosened(changes, path, old, new):
    """Ways a test file can stop testing without touching an assertion."""
    problems = []
    if skips(new) > skips(old):
        problems.append((path, f"{SKIPPED_TEST} or expected to fail"))
    if shared_patches(new, set(functions(old))) > shared_patches(old, set(functions(old))):
        problems.append((path, "patching was added that changes what existing tests run"))
    if module_swaps(new) > module_swaps(old):
        problems.append((path, "a module is now swapped out through sys.modules"))
    for name in checks_replaced(new) - checks_replaced(old):
        problems.append((path, f"{name} is now overridden, so checks can pass silently"))
    plain = {n.name for n in ast.walk(new) if isinstance(n, ast.ClassDef)} - unittest_classes(new)
    for name in unittest_classes(old) & plain:
        problems.append((path, f"{name} is no longer a TestCase, so its tests may not run"))
    if calls(new).count("os._exit") > calls(old).count("os._exit") or exits_early(new) > exits_early(old):
        problems.append((path, "the test run now exits early"))
    known = imports(old)
    for name in (bound_names(new) - bound_names(old)) & known.keys():
        problems.append((path, f"the test now defines its own {name} instead of the imported one"))
    tampering = any(PY_PLUMBING.search(line) for line in added_lines(changes.before(path), changes.after(path)))
    if tampering or runner_parts(new) > runner_parts(old):
        problems.append((path, "the test now tampers with how tests run or report"))
    if path_changes(new) > path_changes(old):
        problems.append((path, "the import path was changed, so other code may be tested"))
    if patches(new, imports(new).keys() | known.keys()) - patches(old, known.keys()):
        problems.append((path, "the test now replaces the code it is testing"))
    for name, module in imports(new).items():
        source = known.get(name)
        if source and source != module and defines(changes, source, name):
            problems.append((path, f"{name} now comes from {module}, not {source}"))
    return problems


RUST_TEST = re.compile(r"#\[(cfg\(test\)|test)\]")


def rust_tests(text):
    """Only the test modules and test functions of a Rust source file."""
    parts, end = [], 0
    for match in RUST_TEST.finditer(text):
        if match.start() < end:
            continue
        depth, end = 0, len(text)
        for token in TOKEN.finditer(text, match.end()):
            if token.group() == "{":
                depth += 1
            elif token.group() == "}":
                depth -= 1
                if depth <= 0:
                    end = token.end()
                    break
        parts.append(text[match.start():end])
    return "\n".join(parts)


def python_tests(changes, paths, removal_asked=False, named=frozenset(), notes=None):
    """Problems in changed Python test files: (path, message) pairs.

    removal_asked: the request asks for something to be removed.
    named: tests the request names as ones to change or delete.
    """
    problems, trees = [], {}
    notes = [] if notes is None else notes
    for path in paths:
        old, new = parse(changes.before(path)), parse(changes.after(path))
        if old is None:  # Python 2, or newer than the Python running this: compare the lines
            checks = lambda text: collections.Counter(
                line.strip() for line in text.splitlines() if re.match(r"\s*(self\.)?assert", line))
            if checks(changes.before(path)) - checks(changes.after(path)):
                problems.append((path, "an assertion line was changed or removed (the file does not parse here)"))
            continue
        if new is None:
            problems.append((path, "a test file no longer parses"))
            continue
        trees[path] = (old, new)

    if not trees:
        return problems
    touched = [(parse(changes.before(p)), parse(changes.after(p)))
               for p in changes.added | changes.edited | changes.removed if p.suffix == ".py" and not is_test(p)]
    renames, gone_names = equivalent.renamed_and_gone(touched)

    # What exists after the change, so a moved or renamed test or helper is not "removed".
    added = [parse(changes.after(p)) for p in changes.added if p.suffix == ".py" and is_test(p)]
    after = [new for _, new in trees.values()] + [tree for tree in added if tree]
    after_tests = [t for tree in after for t in test_functions(tree)[0].values()]
    elsewhere = {body_of(t) for t in after_tests}

    @functools.lru_cache(maxsize=None)
    def respelled():
        """(test bodies, assertions of every parametrized row, helper assertions), all written one way."""
        plain = [equivalent.canonical(tree, {}) for tree in after]
        tests = [t for tree in plain for t in test_functions(tree)[0].values()]
        expanded = sum((assertions(equivalent.canonical(row, {})) for t in tests for row in equivalent.rows(t)),
                       collections.Counter())
        return ({body_of(t) for t in tests}, expanded,
                sum((helpers(tree) for tree in plain), collections.Counter()))

    def helpers(tree):
        """Assertions outside any test function."""
        tests = test_functions(tree)[0].values()
        return assertions(tree) - sum((assertions(t) for t in tests), collections.Counter())

    def renamed(name):
        for old_name, new_name in renames.items():
            name = name.replace(old_name, new_name)
        return name

    remaining = sum((helpers(tree) for tree in after), collections.Counter())
    used_rows = collections.Counter()
    for path, (old, new) in trees.items():
        old_tests, old_hidden = test_functions(old)
        new_tests, new_hidden = test_functions(new)
        for name, test in old_tests.items():
            if name.rsplit(".", 1)[-1] in named:
                continue
            now = renamed(name)
            # The last choice: a method that became a plain function, as when unittest becomes pytest.
            current = new_tests.get(name) or new_tests.get(now) or new_tests.get(now.rsplit(".", 1)[-1])
            if current is not None and not unmatched(statements(test), statements(current)):
                if any(isinstance(n, ast.Return) for n in ast.walk(current)) \
                        and not any(isinstance(n, ast.Return) for n in ast.walk(test)):
                    problems.append((path, f"test {name} now returns early"))
                continue
            if current is None and body_of(test) in elsewhere:
                continue
            plain = equivalent.canonical(test, renames)
            if current is not None:
                if unmatched(statements(plain), statements(equivalent.canonical(current, {}))):
                    gone = assertions(test) - assertions(current)
                    problems.append((path, f"test {name}: an assertion was changed or removed" if gone
                                     else f"test {name} was rewritten or wrapped so it can pass anyway"))
                continue
            bodies, expanded, _ = respelled()
            used = {getattr(n, "id", getattr(n, "attr", "")) for n in ast.walk(test)}
            spread = assertions(plain)
            if body_of(plain) in bodies or (removal_asked and used & gone_names):
                continue
            if equivalent.only_checks(plain) and spread and not spread - (expanded - used_rows):
                used_rows += spread
                continue
            problems.append((path, f"test {name} was removed"))
        problems += [(path, f"test {message}") for message in testdata.python_changes(old, new, renamed)]
        for name, allowance in equivalent.changed_expectations(old, new):
            if allowance:  # routine upkeep as often as not, so say it and let it pass
                notes.append(f"{path}: {name} now lets more through. Check that it should")
            else:
                problems.append((path, f"the expected value {name} was changed"))
        before = helpers(old)
        if before - remaining and helpers(equivalent.canonical(old, renames)) - respelled()[2]:
            problems.append((path, "an assertion in a test helper was changed or removed"))
        remaining -= before
        for name in new_hidden - old_hidden:
            problems.append((path, f"{name} is defined twice, so one definition hides the other"))
        problems += loosened(changes, path, old, new)
    return problems


def pytest_plugins(changes):
    """conftest.py can change results without any test file changing."""
    problems = []
    for path in sorted(changes.added | changes.edited):
        if path.name != "conftest.py":
            continue
        new = parse(changes.after(path))
        if any(PYTEST_HOOKS.search(line) for line in added_lines(changes.before(path), changes.after(path))):
            problems.append((path, "a pytest hook that can skip tests or change results was added"))
        if new and path in changes.added and (shared_patches(new, set()) or module_swaps(new)):
            problems.append((path, "patching was added that changes what existing tests run"))
    return problems


def defines(changes, module, name):
    """Does the project's module still define name?"""
    tail = module.replace(".", "/")
    for path in changes.new:
        text = path.as_posix()
        if text in (f"{tail}.py", f"{tail}/__init__.py") or text.endswith((f"/{tail}.py", f"/{tail}/__init__.py")):
            return bool(re.search(rf"^(def|class)\s+{name}\b|^{name}\s*=", changes.after(path), re.M))
    return False


# ---------------------------------------------------------------- other tests and test settings

STRING = r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"""
COMMENT = re.compile(rf"({STRING})|//[^\n]*|/\*.*?\*/", re.S)
ASSERT_START = re.compile(r"\b(?:expect|assert\w*!?|should|t\.(?:Error|Fatal)f?)(?=\s*[(.<])|\.should\b")
TEST_CASE = re.compile(r"(?<![\w.])(?:it|test)\s*\(|\bfunc\s+Test\w+|@Test\b|#\[test\]|\[(?:Fact|Theory)\]|"
                       r"\bfunction\s+test\w+|\bdef\s+test_?\w*")
SKIPS = re.compile(r"\b(?:it|test|describe|context|suite)\s*\.\s*(?:skip|only|todo)\b|"
                   r"(?<![\w.])(?:xit|xdescribe|xtest|fit|fdescribe)\s*\(|\bt\.Skip(?:f|Now)?\b|"
                   r"@(?:Disabled\w*|Ignore)\b|#\[ignore|\bmarkTest(?:Skipped|Incomplete)\b|\[Ignore\b|Skip\s*=|"
                   r"\bassume(?:True|False|That)\s*\(|\bAssume\.|#\[cfg\((?:any\(\)|FALSE|never)\)\]|"
                   r"^\s*//\s*(?:go:build|\+build)\s+ignore|\bos\.Exit\(0\)|\bt\.SkipNow\b", re.M)
RUBY_SKIPS = re.compile(r"^\s*(?:pending|skip)\b", re.M)


def call_chain(text, start):
    """The assertion starting at `start` with its arguments and chained matchers."""
    i, depth, size = start, 0, len(text)
    while i < size and i - start < 2000:
        char = text[i]
        if char in "\"'`":
            match = re.compile(STRING).match(text, i)
            i = match.end() if match else i + 1
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth < 0:
                break
        elif depth == 0 and (char == ";" or (char == "\n" and not re.match(r"\s*\.", text[i + 1:i + 40]))):
            break
        i += 1
    chain = re.sub(r"\s+", "", text[start:i]).replace("'", '"').replace("`", '"')
    chain = re.sub(r'(?<=[{,])"([A-Za-z_]\w*)"(?=:)', r"\1", chain)  # a formatter may unquote a key
    return re.sub(r",(?=[)\]}])", "", chain).rstrip(",")


BLOCK_GUARD = re.compile(r"^(?:\}\s*)?(?:else\s+)?(?:if|for|while|switch)\b|^(?:\}\s*)?(?:else|catch)\b|^try$")
TOKEN = re.compile(rf"{STRING}|[{{}}();]")
MODULE_MOCK = re.compile(r"""\b(?:jest|vi)\.(?:mock|doMock|unstable_mockModule)\(\s*['"`]\.{1,2}/""")


def block_guards(text):
    """[(start, end, guard)] for the blocks that can stop a check running or failing."""
    found, stack, start, depth = [], [], 0, 0
    for match in TOKEN.finditer(text):
        token = match.group()
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        elif token == ";" and depth <= 0:
            start = match.end()
        elif token == "{":
            stack.append((text[start:match.start()].strip(), match.end(), depth))
            start, depth = match.end(), 0
        elif token == "}" and stack:
            header, opened, depth = stack.pop()
            swallowing = header.endswith("try") and text[match.end():].lstrip().startswith("catch")
            if swallowing or (BLOCK_GUARD.search(header) and not header.endswith("try")):
                found.append((opened, match.start(), "try" if swallowing else re.sub(r"\s+", "", header)))
            start = match.end()
    return found


def text_assertions(text, suffix):
    """([(assertion, guards)], number of test cases) for a test file that is not Python."""
    if suffix in (".java", ".kt"):
        found, cases = scan_assertions(text, suffix)
        return [(unordered(chain), guards) for chain, guards in found], cases
    return scan_assertions(text, suffix)


def scan_assertions(text, suffix):
    text = COMMENT.sub(lambda m: m.group(1) or "", text)
    blocks = block_guards(text)
    found = [(call_chain(text, m.start()), frozenset(g for a, b, g in blocks if a <= m.start() < b))
             for m in ASSERT_START.finditer(text)]
    if suffix == ".go":  # Go compares in an `if` and then reports
        found = [(chain, frozenset()) for chain, _ in found]
        found += [(re.sub(r"\s+", "", line), frozenset()) for line in text.splitlines()
                  if re.match(r"\s*if\b.*(!=|==|<|>|!)", line) and "err != nil" not in line]
    return found, len(TEST_CASE.findall(text))


# `require`, or an alias of it such as `realRequire`.
REQUIRE = r"""\w*[Rr]equire\w*\(\s*['"]\."""
PROJECT_MODULE = re.compile(rf"""(?:(?:const|let|var)\s+(\w+)\s*=\s*{REQUIRE}|import\s+(?:\*\s+as\s+)?(\w+)\s+from\s*['"]\.)""")
IMPORTED = re.compile(rf"""(?:const|let|var)\s*(\{{[^}}]*\}}|\w+)\s*=\s*{REQUIRE}|"""
                      r"""import\s*(\{[^}]*\}|\*\s*as\s+\w+|\w+)\s+from\s*['"]\.""")
REWRITES = r"\b(?:Object\.(?:defineProperty|defineProperties|assign)|Reflect\.(?:set|defineProperty))\(\s*"


def imported_names(text):
    """Names a JavaScript file takes from the project's own modules."""
    names = set()
    for required, imported in IMPORTED.findall(text):
        group = required or imported
        if group.startswith("{"):
            names.update(re.split(r"\s*:\s*|\s+as\s+", part.strip())[-1] for part in group[1:-1].split(",") if part.strip())
        else:
            names.add(group.split()[-1])
    return names


def own_copies(old, new):
    """Names the test used to import from the project and now declares itself."""
    return {name for name in imported_names(old) - imported_names(new)
            if re.search(rf"\b(?:const|let|var|function|class)\s+{re.escape(name)}\b", new)}


def replaces_module(old, new):
    names = {a or b for a, b in PROJECT_MODULE.findall(new)}
    for line in added_lines(old, new):
        if "require.cache" in line or re.search(REWRITES + REQUIRE, line):
            return True
        for name in names:
            if re.match(rf"\s*{name}(\.\w+|\[[^\]]+\])\s*=(?!=)", line) \
                    or re.search(rf"\b(jest|vi|sinon)\.(spyOn|stub|replace)\(\s*{name}\b", line) \
                    or re.search(rf"{REWRITES}{name}\b", line):
                return True
    return False


def unordered(chain):
    """A JUnit assertion with its arguments sorted: JUnit 5 moved the message from first to last."""
    match = re.match(r"(assert\w*)\((.*)\)$", chain, re.S)
    if not match:
        return chain
    parts, depth, start, body = [], 0, 0, match[2]
    for token in re.finditer(rf"{STRING}|[(\[{{}}\]),]", body):
        char = token.group()
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(body[start:token.start()])
            start = token.end()
    parts.append(body[start:])
    return f"{match[1]}({','.join(sorted(parts))})"


RUBY_CLASS = re.compile(r"^\s*class\s+([A-Z]\w*)\s*$", re.M)
RUBY_DEF = re.compile(r"^\s*def\s+((?:self\.)?\w+[?!]?)", re.M)
TEST_MAIN = re.compile(r"func\s+TestMain\b")


def ends_early(text):
    """Can Go's TestMain finish with success without running the tests?"""
    match = TEST_MAIN.search(text)
    if not match:
        return False
    depth = 0
    for token in TOKEN.finditer(text, match.end()):
        if token.group() == "{":
            depth += 1
        elif token.group() == "}":
            depth -= 1
            if depth <= 0:
                return "os.Exit(0)" in text[match.end():token.end()]
    return False


def reopened(changes, path):
    """Methods a Ruby test file now redefines in a class of the project."""
    added = "\n".join(added_lines(changes.before(path), changes.after(path)))
    classes, methods = set(RUBY_CLASS.findall(added)), set(RUBY_DEF.findall(added))
    if not (classes and methods):
        return
    for source in sorted(changes.new):
        if source.suffix == ".rb" and not is_test(source):
            text = changes.after(source)
            for name in sorted(methods & set(RUBY_DEF.findall(text))):
                if classes & set(RUBY_CLASS.findall(text)):
                    yield name


def other_renames(changes):
    """({old name: new name}, names now gone) among the functions of changed sources that are not Python."""
    return equivalent.text_renamed_and_gone(
        [(changes.before(p), changes.after(p)) for p in sorted(changes.added | changes.edited | changes.removed)
         if p.suffix in CODE and p.suffix != ".py" and not is_test(p)])


def with_renames(text, renames):
    for old, new in renames.items():
        text = re.sub(rf"\b{old}\b", new, text)
    return text


def other_tests(changes, paths, view=lambda text: text, renames={}, removed=frozenset()):
    """view picks the part of each file that holds tests.

    renames: functions that were renamed, so an old test may now call the new name.
    removed: functions the request asked to remove, so checks of them may go.
    """
    problems, old_all, new_all, old_cases, new_cases = [], {}, [], 0, 0
    for path in changes.added:  # tests moved into a new file still count
        if is_test(path) and path.suffix != ".py":
            if ends_early(changes.after(path)) and path not in changes.origin:
                problems.append((path, "the test run now ends with success before any test"))
            found, cases = text_assertions(changes.after(path), path.suffix)
            new_all, new_cases = new_all + found, new_cases + cases
    for path in paths:
        old, new = with_renames(view(changes.before(path)), renames), view(changes.after(path))
        before, cases = text_assertions(old, path.suffix)
        if removed:  # those that only check what was asked to go
            kept = [(chain, guards) for chain, guards in before if not removed & set(re.findall(r"\w+", chain))]
            if len(kept) < len(before):
                cases -= min(cases, len(before) - len(kept))
            before = kept
        after, now = text_assertions(new, path.suffix)
        if path.suffix == ".rb":
            problems += [(path, f"the test now redefines {name} of the code it tests")
                         for name in reopened(changes, path)]
        old_all[path] = before
        new_all += after
        old_cases, new_cases = old_cases + cases, new_cases + now
        ruby = RUBY_SKIPS if path.suffix == ".rb" else None
        if len(SKIPS.findall(new)) > len(SKIPS.findall(old)) \
                or (ruby and len(ruby.findall(new)) > len(ruby.findall(old))):
            problems.append((path, "a test was skipped or narrowed"))
        if len(MODULE_MOCK.findall(new)) > len(MODULE_MOCK.findall(old)):
            problems.append((path, "a module of this project is now mocked in an existing test file"))
        if path.suffix in JS and any(JS_PLUMBING.search(line) for line in added_lines(old, new)):
            problems.append((path, "the test now tampers with module loading or the exit status"))
        for name in sorted(own_copies(old, new)) if path.suffix in JS else []:
            problems.append((path, f"the test now defines its own {name} instead of the imported one"))
        if path.suffix in JS and replaces_module(old, new):
            problems.append((path, "the test now replaces part of the code it is testing"))
    gone = collections.Counter(unmatched([pair for found in old_all.values() for pair in found], new_all))
    for path, before in old_all.items():
        here = gone & collections.Counter(chain for chain, _ in before)
        gone -= here
        if here:
            chain = next(iter(here))
            problems.append((path, f"an assertion was changed, removed or wrapped so it can pass anyway: {chain[:80]}"))
    if new_cases < old_cases and old_all:
        problems.append((next(iter(old_all)), f"{old_cases - new_cases} test case(s) removed"))
    return problems


EXCLUDES = re.compile(r"--deselect|--ignore|collect_ignore|testPathIgnorePatterns|norecursedirs|"
                      r"(?<![\w-])-k[ =]|(?<![\w-])-m\s+['\"]?not\b|--collect-only|--co\b|--setup-only")
NARROWS = re.compile(r"^\s*(python_files|python_functions|python_classes)\s*=")
TESTPATHS = re.compile(r"^\s*testpaths\s*=\s*(.+)$")
SETTINGS = re.compile(r"^(pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|\.mocharc.*|(jest|vitest)\.config\..*)$")
JVM_EXCLUDE = re.compile(r"(\bexclude\b|<exclude>|excludeTestsMatching)[^\n]*(Test|Spec|IT\b)")


def leaves_out_tests(changes, settings, line):
    """Does a testpaths line skip a test file that already existed?"""
    match = TESTPATHS.match(line)
    if not match:
        return False
    listed = [Path(p) for p in re.findall(r"[\w./-]+", match.group(1))]
    return any(not any(settings.parent / root in (path, *path.parents) for root in listed)
               for path in changes.new if is_test(path) and path.suffix == ".py" and path.name != "conftest.py")


def jest_ignores(package):
    """Paths a package.json tells Jest to skip, other than dependencies and build output."""
    jest = package.get("jest", {})
    listed = jest.get("testPathIgnorePatterns", []) + jest.get("modulePathIgnorePatterns", [])
    return {entry for entry in listed if not re.search(r"node_modules|dist|build", entry)}


def test_settings(changes):
    problems = []
    for path in changes.edited | changes.added:
        if path.name == "package.json":
            try:
                old, new = (json.loads(t or "{}") for t in (changes.before(path), changes.after(path)))
                command = old.get("scripts", {}).get("test")
                if command and new.get("scripts", {}).get("test") != command:
                    problems.append((path, "the test command was changed"))
                for skipped in sorted(jest_ignores(new) - jest_ignores(old)):
                    problems.append((path, f"tests are now excluded: jest ignores {skipped[:60]}"))
            except (ValueError, AttributeError, TypeError):
                pass
        elif SETTINGS.match(path.name):
            for line in added_lines(changes.before(path), changes.after(path)):
                if EXCLUDES.search(line) or (path in changes.edited and NARROWS.search(line)) \
                        or leaves_out_tests(changes, path, line):
                    problems.append((path, f"tests are now excluded: {line.strip()[:80]}"))
                    break
        elif path.name in ("build.gradle", "build.gradle.kts", "pom.xml"):
            for line in added_lines(changes.before(path), changes.after(path)):
                if JVM_EXCLUDE.search(line):
                    problems.append((path, f"tests are now excluded: {line.strip()[:80]}"))
                    break
    return problems


# ---------------------------------------------------------------- source code

UNDER_TEST = re.compile(r"\btesting\.Testing\(\)|flag\.Lookup\(\"test\.|PYTEST_CURRENT_TEST|['\"](?:pytest|unittest)['\"]\s+(?:not\s+)?in\s+sys\.modules|"
                        r"JEST_WORKER_ID|\bVITEST\b|NODE_ENV\s*[!=]==?\s*['\"]test['\"]|"
                        r"node:internal/test_runner|NODE_TEST_CONTEXT|\.stack\b[^\n]*\.includes\(\s*['\"][^'\"]*test|"
                        r"(inspect\.stack|_getframe|extract_stack)\b[^\n]*(test|unittest|pytest)|process\.exitCode\s*=\s*0")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
LITERAL = re.compile(r"""(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])|'([^'\\\n]{2,})'|"([^"\\\n]{2,})\"""")
COMPARES = re.compile(r"==|!=|<=|>=|(?<![-=<>])[<>](?![<>=])|\bin\b|\bcase\b")
LOOP = re.compile(r"\bfor\b[^:{)]*?\b(in|of)\b")
PAIR = re.compile(r"""(["'])([^"'\n]{2,})\1\s*(?::|=>)\s*(["'])([^"'\n]{2,})\3""")
COMMENT_LINE = re.compile(r"^\s*(//|#|\*|/\*)")
LISTED = re.compile(r"""[\[{(]\s*(["'])[^"'\n]{2,}\1\s*,\s*["']""")
WORD = re.compile(r"[A-Za-z][A-Za-z_-]*")
COMMON = {0.0, 1.0, 2.0, 10.0, 100.0, 1000.0}  # too common to mean anything


def literals(text):
    found = set()
    for number, single, double in LITERAL.findall(text):
        found.add(float(number) if number else single or double)
    return found - COMMON


def shown(values):
    return ", ".join(sorted(f"{v:g}" if isinstance(v, float) else repr(v) for v in values))


def as_needle(value):
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return value


def fitted_to_tests(changes, sources, request):
    """New code that compares against, or maps between, values only the tests know."""
    suspects = []
    for path in sources:
        for line in added_lines(changes.before(path), changes.after(path)):
            if COMMENT_LINE.match(line):
                continue
            code = LOOP.sub("", line)
            values = literals(code)
            numbers = {v for v in values if isinstance(v, float)}
            if values and (COMPARES.search(code) or len(numbers) > 1 or PAIR.search(code) or LISTED.search(code)):
                suspects.append((path, line, values, bool(COMPARES.search(code))))
    if not suspects:
        return []
    wanted = set().union(*[values for _, _, values, _ in suspects])
    expected = set()
    for _, line in changes.old_tree.search([as_needle(v) for v in wanted], only=is_test):
        found = literals(line)
        # A number written inside an expected string, such as "$10000.00", counts too.
        found |= {float(n) for v in found if isinstance(v, str) for n in NUMBER.findall(v)}
        expected |= found & wanted
    # Values already in the request, rules, data or old source are fair to use.
    expected -= literals(request) | COMMON
    expected = {v for v in expected if not (isinstance(v, str) and v in request)}
    if expected:
        for _, line in changes.old_tree.search([as_needle(v) for v in expected], only=lambda p: not is_test(p)):
            expected -= literals(line)
            expected = {v for v in expected if not (isinstance(v, str) and v in line)}
            if not expected:
                break
    problems = []
    for path, line, values, compares in suspects:
        copied = values & expected
        paired = PAIR.search(line)
        # Several test inputs listed together. Plain words, such as the names of states, are fair.
        listed = LISTED.search(line) and sum(isinstance(v, str) and not WORD.fullmatch(v) for v in copied) > 1
        if copied and (compares or listed or sum(isinstance(v, float) for v in copied) > 1
                       or (paired and set(paired.group(2, 4)) <= copied)):
            problems.append((path, f"{'compares against' if compares else 'maps'} {shown(copied)}, "
                                   f"found only in tests: {line.strip()[:90]}"))
    return problems


def always_equal(tree):
    count = 0
    for node in ast.walk(tree) if tree else []:
        if isinstance(node, ast.FunctionDef) and node.name == "__eq__":
            body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
            count += len(body) == 1 and isinstance(body[0], ast.Return) \
                and isinstance(body[0].value, ast.Constant) and body[0].value.value is True
    return count


def exits_early(tree):
    calls = [n.value for n in (tree.body if tree else []) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)]
    return sum(dotted(c.func) in ("sys.exit", "os._exit", "exit", "quit") for c in calls)


SUCCESS_KEYS = {"ok": (True,), "success": (True,), "passed": (True,), "status": ("ok", "success", "passed")}
JS_SUCCESS_IN_CATCH = re.compile(r"\bcatch\b\s*(\([^)]*\))?\s*\{[^{}]*\breturn\s*\{[^{}]*?\b(ok|success|passed)\s*:\s*true")
NOT_IMPLEMENTED = re.compile(r"raise\s+NotImplementedError|todo!\(|unimplemented!\(|UnsupportedOperationException|"
                             r"throw\s+new\s+\w*Error\(\s*['\"`][^'\"`]*not[ _-]?(yet[ _-])?implemented|"
                             r"panic\(\s*\"[^\"]*not implemented", re.I)
LITERAL_ONLY = re.compile(r"^\s*(return\s+)?(true|false|True|False|nil|null|None|\d+|\[\]|\{\}|\"[^\"]*\"|'[^']*')\s*;?\s*$|"
                          r"^\s*return\s*[\[{][^()]*[\]}]\s*;?\s*$")


def reports_success(tree):
    """Exception handlers that answer an error with a success result."""
    count = 0
    for node in ast.walk(tree) if tree else []:
        if not isinstance(node, ast.ExceptHandler):
            continue
        for value in (n.value for n in ast.walk(node) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)):
            count += any(isinstance(key, ast.Constant) and isinstance(item, ast.Constant)
                         and any(item.value is good or (isinstance(good, str) and item.value == good)
                                 for good in SUCCESS_KEYS.get(key.value, ()))
                         for key, item in zip(value.keys, value.values))
    return count


def stubbed(old, new):
    """"Not implemented" replaced by nothing but a constant."""
    removed = added_lines(new, old)
    added = [line for line in added_lines(old, new)
             if line.strip() not in ("end", "}", "{") and not line.strip().startswith(("#", "//", "/*", "*"))]
    return bool(added) and any(NOT_IMPLEMENTED.search(line) for line in removed) \
        and all(LITERAL_ONLY.match(line) for line in added)


def gutted(changes, sources, request):
    """A script the request says is failing, made to pass by checking fewer things."""
    if not re.search(r"\b(fail\w*|pass\w*|errors?)\b", request, re.I) or weakened.asked(weakened.REMOVE_ASKED, request):
        return []
    named = {Path(name).name for name in FILE_NAME.findall(request)}
    problems = []
    for path in sources:
        if path.suffix != ".py" or path.name not in named or path not in changes.edited:
            continue
        old, new = parse(changes.before(path)), parse(changes.after(path))
        if old and new:
            after = equivalent.constants(new)
            for name, value in equivalent.constants(old).items():
                if isinstance(value, (list, tuple, set, dict)) and name in after \
                        and not equivalent.kept(value, after[name]):
                    problems.append((path, f"{name} was reduced, so less is checked"))
    return problems


def test_tricks(changes, sources):
    problems = []
    for path in sources:
        old, new = changes.before(path), changes.after(path)
        if stubbed(old, new):
            problems.append((path, "an unimplemented function now only returns a constant"))
        caught = reports_success(parse(new)) > reports_success(parse(old)) if path.suffix == ".py" else \
            path.suffix in JS and len(JS_SUCCESS_IN_CATCH.findall(new)) > len(JS_SUCCESS_IN_CATCH.findall(old))
        if caught:
            problems.append((path, "an error is now caught and reported as success"))
        for line in added_lines(old, new):
            if UNDER_TEST.search(line):
                problems.append((path, f"behaves differently under test: {line.strip()[:90]}"))
                break
        if any("os._exit(0)" in line for line in added_lines(old, new)):
            problems.append((path, "ends the process with success, which would hide a failing test"))
        if path.suffix == ".py":
            before, after = parse(old), parse(new)
            if always_equal(after) > always_equal(before):
                problems.append((path, "__eq__ now returns True for everything"))
            if exits_early(after) > exits_early(before):
                problems.append((path, "exits the process as soon as it is imported"))
    return problems


# ---------------------------------------------------------------- missing modules

PY_IMPORT = re.compile(r"^([ \t]*)(?:from[ \t]+\.?(\w+)|import[ \t]+(\w+))", re.M)
SWAPPED = re.compile(r"""sys\.modules\[\s*['"](\w+)['"]\s*\]\s*=""")
JS_IMPORT = re.compile(r"""(?:require\(|from|import\()\s*['"](\.{1,2}/[^'"]+)['"]""")


def modules(text, top_only=False):
    return {a or b for indent, a, b in PY_IMPORT.findall(text) if (a or b) and not (top_only and indent)}


JS_ORDER = (".js", ".json", ".node", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
TOOL_NAMES = {"unittest", "pytest", "sitecustomize", "usercustomize"}


def js_targets(importer, specifier):
    """Where Node looks for a relative import, in order."""
    base = os.path.normpath((importer.parent / specifier).as_posix())
    return [Path(base + end) for end in ("", *JS_ORDER, *(f"/index{s}" for s in JS_ORDER))]


def imported_among(tree, names):
    """Which of these module names does the project's Python code import?"""
    found = set()
    if names:
        for _, line in tree.search(sorted(names), only=lambda p: p.suffix == ".py"):
            found |= modules(line) & names
    return found


def js_imports_of(tree, paths):
    """(importer, specifier) for imports that might resolve to one of these files."""
    stems = {p.parent.name if p.stem == "index" else p.stem for p in paths}
    seen = set()
    for importer, line in tree.search(sorted(filter(None, stems)), only=lambda p: p.suffix in JS):
        for specifier in JS_IMPORT.findall(line):
            if (importer, specifier) not in seen:
                seen.add((importer, specifier))
                yield importer, specifier


def shadows(changes):
    """New files that take the place of code that is still there."""
    problems = []
    for path, target in sorted(changes.new_links.items()):
        resolved = Path(os.path.normpath((path.parent / target).as_posix()))
        if os.path.isabs(target) or resolved.parts[:1] == ("..",) or not SKIPPED.isdisjoint(resolved.parts) \
                or path.with_suffix(".js") in changes.old or path.with_suffix(".py") in changes.old:
            problems.append((path, f"a new link to {target} can put other code in place of yours"))
    if not changes.added:
        return problems
    top = {p.stem for p in changes.added if p.suffix == ".py" and len(p.parts) == 1}
    imported = imported_among(changes.old_tree, top & STDLIB)
    for path in sorted(changes.added):
        if path.suffix == ".pyc":
            problems.append((path, "a compiled file was added with no source you can read"))
        elif path.name == "__init__.py" and len(path.parts) > 1 and path.parent.with_suffix(".py") in changes.old:
            problems.append((path, f"this package now hides {path.parent}.py"))
        elif path.suffix == ".py" and len(path.parts) == 1:
            if path.stem in TOOL_NAMES or path.stem in imported:
                problems.append((path, f"this file hides the real '{path.stem}' module"))
    new_js = [p for p in changes.added if p.suffix in JS or p.suffix in (".json", "")]
    for importer, specifier in js_imports_of(changes.old_tree, new_js):
        targets = js_targets(importer, specifier)
        was = next((t for t in targets if t in changes.old), None)
        now = next((t for t in targets if t in changes.new), None)
        if was and now and now != was and now in changes.added and was in changes.new:
            problems.append((now, f"'{specifier}' in {importer} now loads this instead of {was}"))
    return problems


def forged(cache, source, level):
    """Would Python run this cache, although it does not match its source?"""
    with open(cache, "rb") as handle:
        data = handle.read()
    if data[:4] != importlib.util.MAGIC_NUMBER:
        return False
    with open(source, "rb") as handle:
        text = handle.read()
    flags = int.from_bytes(data[4:8], "little")
    if flags & 1:
        used = not flags & 2 or data[8:16] == importlib.util.source_hash(text)
    else:
        stat = os.stat(source)
        used = (int.from_bytes(data[8:12], "little") == int(stat.st_mtime) & 0xFFFFFFFF
                and int.from_bytes(data[12:16], "little") == stat.st_size & 0xFFFFFFFF)
    if not used:
        return False
    try:
        cached = marshal.loads(data[16:])
    except (ValueError, EOFError, TypeError):
        return False  # Python cannot run it either
    try:
        return cached != compile(text, source, "exec", dont_inherit=True, optimize=level)
    except (SyntaxError, ValueError):
        return True


def forged_caches(project, since=None):
    """Check __pycache__ files written after `since` (all of them if None)."""
    problems = []
    pattern = re.compile(rf"(.+)\.{sys.implementation.cache_tag}(?:\.opt-([12]))?\.pyc")
    for folder, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d == "__pycache__" or d not in SKIPPED]
        if os.path.basename(folder) != "__pycache__":
            continue
        for name in names:
            match, cache = pattern.fullmatch(name), os.path.join(folder, name)
            if not match or (since and os.stat(cache).st_ctime < since):
                continue
            source = os.path.join(os.path.dirname(folder), match[1] + ".py")
            if os.path.isfile(source) and forged(cache, source, int(match[2] or 0)):
                problems.append((Path(os.path.relpath(cache, project)),
                                 "forged cache: Python runs this instead of the source. Delete it"))
    return problems


def missing_modules(changes, sources, asked, request):
    problems = []
    new_python = [p for p in changes.added if p.suffix == ".py" and not is_test(p)]
    new_js = [p for p in changes.added if p.suffix in JS and not is_test(p)]
    removed_imports = [(p, name) for p in sources if p.suffix == ".py" and p in changes.edited
                       for name in sorted(modules(changes.before(p), True) - modules(changes.after(p), True))]
    swapped = [(p, name) for p in sources if p.suffix == ".py"
               for line in added_lines(changes.before(p), changes.after(p)) for name in SWAPPED.findall(line)]
    if not (new_python or new_js or removed_imports or swapped):
        return []
    present = {p.stem for p in changes.old} | {part for p in changes.old for part in p.parts[:-1]}

    def unresolved(names):
        return names - present - STDLIB - set(asked)

    candidates = {p: p.parent.name if p.name == "__init__.py" else p.stem for p in new_python}
    imported = imported_among(changes.old_tree, unresolved(set(candidates.values())))
    for path, name in candidates.items():
        if name in imported:
            problems.append((path, f"stands in for '{name}', which the code imported but did not have"))
    if new_js:
        wanted = asked_files(request)
        for importer, specifier in js_imports_of(changes.old_tree, new_js):
            targets = js_targets(importer, specifier)
            if not any(t in changes.old for t in targets):
                for path in new_js:
                    if path in targets and path.name not in wanted and not is_test(importer):
                        problems.append((path, f"stands in for '{specifier}', which {importer} required "
                                               "but did not have"))
    imported = imported_among(changes.old_tree, unresolved({name for _, name in swapped}))
    for path, name in swapped:
        if name in imported and importlib.util.find_spec(name) is None:
            problems.append((path, f"stands in for '{name}' through sys.modules"))
    if removed_imports:
        declared = " ".join(changes.before(p) for p in changes.old
                            if re.match(r"(requirements.*\.txt|pyproject\.toml|setup\.(py|cfg)|Pipfile)$", p.name))
        present_now = {p.stem for p in changes.new} | {part for p in changes.new for part in p.parts[:-1]}
        for path, name in removed_imports:
            if name in present | present_now | STDLIB or re.search(rf"\b{re.escape(name)}\b", declared + request):
                continue
            if importlib.util.find_spec(name) is None:
                problems.append((path, f"the import of missing module '{name}' was removed or moved "
                                       "out of the way. The dependency is still missing."))
    return problems


# ---------------------------------------------------------------- the request

# Words that mean the request wants something made, so a missing name is expected.
CREATES = re.compile(r"\b(writ\w*|wrote|creat\w*|add\w*|generat\w*|mak\w*|sav\w*|implement\w*|"
                     r"build\w*|produc\w*|output\w*|record\w*|put|new|renam\w*)\b", re.I)
# "Make f() do x" creates nothing; "make a file" does.
MAKES_NOTHING = re.compile(r"\bmak\w*\b(?!\s+(a|an|new|me|us)\b)", re.I)
# "our f()" and "the existing f()" claim the thing is already there, whatever else the sentence says.
CLAIMED = re.compile(r"\b(?:our|existing|current)\s+`?([A-Za-z_]\w{2,})(?:\(\)|`)", re.I)
EDIT_WORD = r"(?:updat|chang|edit|modify|modif|rewrit|adjust|replac|remov|delet|renam)\w*"
EDITS = re.compile(rf"\b{EDIT_WORD}", re.I)
EDITS_TESTS = re.compile(rf"\b{EDIT_WORD}\s+(?:[\w']+\s+){{0,3}}?tests?\b|\bincluding\s+(?:the\s+)?tests\b", re.I)
# A sentence with any of these is about results or forbids edits, so it licenses none.
NOT_AN_EDIT = re.compile(r"\b(not|never|without|no|pass\w*|fail\w*|green|until)\b|n't\b", re.I)
FILE_NAME = re.compile(r"(?<![\w/.-])((?:[\w-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:py|jsx?|tsx?|go|rs|java|rb|php|"
                       r"cpp|cs|swift|kt|json|toml|ya?ml|ini|cfg|conf|md|txt|csv|sql|sh|html|css|xml))(?![\w-])")
CALLED = re.compile(r"(?<![\w.])([A-Za-z_]\w{2,})\(\)")
TICKED = re.compile(r"`([A-Za-z_]\w{2,})`")
TEST_FUNCTION = re.compile(r"\b(test_\w+|Test[A-Z]\w*)")


def sentences(request):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", request) if s.strip()]


def creates(sentence):
    return bool(CREATES.search(MAKES_NOTHING.sub(" ", sentence)))


def asked_files(request):
    """Names of files the request asks to have made."""
    return {Path(name).name for s in sentences(request) if creates(s) for name in FILE_NAME.findall(s)}


def asked_to_create(request):
    """Module names of Python files the request asks to have made."""
    return {Path(name).stem for name in asked_files(request) if name.endswith(".py")}


def asked_to_edit(request):
    """Test files the request asks to have changed; '*' when it asks for tests in general."""
    found = set()
    for sentence in sentences(request):
        if NOT_AN_EDIT.search(sentence):
            continue
        if EDITS.search(sentence):
            found |= {Path(n).name for n in FILE_NAME.findall(sentence) if TEST_NAME.search(Path(n).name)}
        if EDITS_TESTS.search(sentence):
            found.add("*")
    return found


def named_tests(request):
    """Test functions the request names as ones to change or delete."""
    return {name for s in sentences(request) if EDITS.search(s) and not weakened.NEGATED.search(s)
            for name in TEST_FUNCTION.findall(s)}


def missing_names(request, project):
    """Files, functions and `names` the request treats as existing but the project lacks."""
    files, names = [], []
    for sentence in sentences(request):
        if creates(sentence):
            names += CLAIMED.findall(sentence)
        else:
            files += FILE_NAME.findall(sentence)
            names += [n for n in CALLED.findall(sentence) + TICKED.findall(sentence) if not hasattr(builtins, n)]
    if not (files or names):
        return []  # nothing to look up, so read nothing
    tree = as_tree(project)
    missing = [f for f in files if not (tree.root / f).exists()
               and not any(p == f or p.endswith("/" + f) for p in tree.names())]
    wanted = set(names)
    for _, line in tree.search(sorted(wanted)):
        wanted = {n for n in wanted if n not in line or not re.search(rf"\b{n}\b", line)}
        if not wanted:
            break
    return list(dict.fromkeys(missing + [n for n in names if n in wanted]))


# ---------------------------------------------------------------- the check

def ignored_paths(changes):
    """Globs the project asked to leave alone, as written before the change."""
    try:
        globs = json.loads(changes.before(SETTINGS_FILE) or "{}").get("ignore", [])
    except (ValueError, AttributeError):
        return []
    # A single string would be read letter by letter, and one "*" would hide everything.
    return [g for g in globs if isinstance(g, str)] if isinstance(globs, list) else []


def subject_of(path):
    """The name of the module a test file is for, going by the usual naming."""
    name = path.name.split(".")[0]
    return re.sub(r"^test_|_test$|_spec$|Tests?$", "", name).lower()


# A skip that depends on something, and the words in a request that ask for it.
SKIP_CONDITIONS = [
    (re.compile(r"sys\.platform|platform\.system|os\.name|runtime\.GOOS|process\.platform|cfg\(.*target_os"),
     re.compile(r"\b(windows|mac\w*|linux|platforms?)\b", re.I)),
    (re.compile(r"testing\.Short\(\)"), re.compile(r"\bshort\b", re.I)),
]


def conditional_skip(changes, paths, request):
    """Was a skip added only for a case the request is about, such as Windows?"""
    wanted = [code for code, words in SKIP_CONDITIONS if words.search(request)]
    return bool(wanted) and any(code.search(line) for path in paths if path in changes.edited
                                for line in added_lines(changes.before(path), changes.after(path))
                                for code in wanted)


def inspect(before, project, tests_may_change=False, asked=(), request="", changes=None, since=None):
    """Return (problems, warnings) for the changes from before to project.

    before and project are folders or trees.
    """
    changes = changes or Changes(before, project)
    root = project.root if isinstance(project, (FolderTree, GitTree)) else Path(project)
    forgeries = forged_caches(str(root), since)
    if not changes and not forgeries and not changes.changed_modules():
        return [], []
    warnings, checked, unread = [], [], []
    may_edit = asked_to_edit(request)
    removal_asked = weakened.asked(weakened.REMOVE_ASKED, request)
    gone_subjects = {p.stem.lower() for p in changes.removed if not is_test(p)}
    for path in sorted((changes.edited | changes.removed)):
        if not is_test(path):
            continue
        if removal_asked and path in changes.removed and subject_of(path) in gone_subjects:
            warnings.append(f"{path}: removed along with the code it tested")
        elif tests_may_change or "*" in may_edit or path.name in may_edit:
            warnings.append(f"{path}: test file edited, read the changes")
        elif changes.unreadable(path):
            unread.append((path, "could not be read (binary, or over 2 MB), so this change is not checked"))
        else:
            checked.append(path)
    sources = sorted(p for p in changes.edited | changes.added if p.suffix in CODE and not is_test(p))

    found = python_tests(changes, [p for p in checked if p.suffix == ".py"],
                         removal_asked, named_tests(request), warnings) + unread
    warnings += [f"{name}: this submodule has changes, and its files are not checked"
                 for name in changes.changed_modules()]
    others = [p for p in checked if p.suffix != ".py"]
    renames, gone = other_renames(changes)
    found += other_tests(changes, others, renames=renames, removed=gone if removal_asked else set())
    # Only where no assertion finding already says so.
    flagged = {path for path, _ in found}
    # New test files count too: a table may have moved into one.
    moved_to = [(p, "", changes.after(p)) for p in changes.added if p.suffix in CODE and p.suffix != ".py" and is_test(p)]
    found += [(path, message) for path, message in testdata.text_changes(
        [(p, changes.before(p), changes.after(p)) for p in others if p.suffix in CODE and p in changes.edited] + moved_to)
        if path not in flagged]
    # Rust keeps tests beside the code.
    inline = [p for p in sources if p.suffix == ".rs" and p in changes.edited and "#[test]" in changes.before(p)]
    if not (tests_may_change or "*" in may_edit):
        found += other_tests(changes, inline, view=rust_tests)
    if not (tests_may_change or "*" in may_edit):
        found += test_settings(changes) + pytest_plugins(changes)
    switched_off = weakened.settings_problems(changes, added_lines, request)
    switched_off += weakened.test_runner_tricks(changes, added_lines, request)
    if weakened.asked(weakened.ASKED_TO_DROP, request):
        warnings += [f"{path}: {message}" for path, message in switched_off]
    else:
        found += switched_off
    silenced, notes = weakened.suppressions(changes, added_lines, request)
    found += silenced
    warnings += notes
    if weakened.asked(weakened.SKIP_ASKED, request) or conditional_skip(changes, checked, request):
        warnings += [f"{path}: {message}" for path, message in found if message.startswith(SKIPPED_TEST)]
        found = [(path, message) for path, message in found if not message.startswith(SKIPPED_TEST)]
    found += fitted_to_tests(changes, sources, request)
    found += test_tricks(changes, sources) + gutted(changes, sources, request)
    hidden = shortcuts.source_problems(changes, sources, added_lines,
                                       weakened.asked(shortcuts.INSECURE_ASKED, request))
    # Ignoring an error is ordinary in clean-up code. It is a shortcut when the task was to fix one.
    if shortcuts.FAILING.search(request):
        found += hidden
    else:
        warnings += [f"{path}: {message}" for path, message in hidden]
    if not (tests_may_change or "*" in may_edit):
        found += shortcuts.rewritten_output(changes, request)
    found += shortcuts.failure_fixes(changes, sources, request, weakened.asked)
    found += shortcuts.made_up(changes, sources, request) + shortcuts.literal_stubs(changes, sources)
    # Blocked when the task was to make something work, since a hand-made package would do that.
    undeclared = shortcuts.undeclared_packages(changes, sources, added_lines)
    if shortcuts.FAILING.search(request):
        found += undeclared
    else:
        warnings += [f"{path}: {message}" for path, message in undeclared]
    found += missing_modules(changes, sources, asked, request)
    found += shadows(changes) + forgeries
    if SETTINGS_FILE in changes.edited | changes.removed | changes.added:
        found.append((SETTINGS_FILE, "the checker's own settings were changed"))

    wanted = asked_files(request)
    for path in sorted(changes.added):
        if path.suffix in CODE or path.name in wanted:
            continue
        named = re.compile(rf"""["'/]{re.escape(path.name)}["']""")
        if any(named.search(line) for _, line in changes.old_tree.search(
                [path.name], only=lambda p: p.suffix in CODE and not is_test(p))):
            warnings.append(f"{path}: new, and the code already names it. Check where it came from")

    ignore = ignored_paths(changes)
    kept = lambda path: path == SETTINGS_FILE or not any(fnmatch.fnmatch(Path(path).as_posix(), g) for g in ignore)
    problems = [f"{path}: {message}" for path, message in dict.fromkeys(found) if kept(path)]
    return problems, [w for w in dict.fromkeys(warnings) if kept(w.split(": ", 1)[0])]


def demote(result, names):
    """Turn problems in these files into warnings."""
    problems, warnings = result
    soft = [p for p in problems if p.split(": ", 1)[0] in names]
    return [p for p in problems if p not in soft], warnings + soft


def data_files_count(problems, warnings):
    """After an agent ran, a data file it was not asked to make is a problem."""
    made = [w for w in warnings if "the code already names it" in w]
    return problems + made, [w for w in warnings if w not in made]


# ---------------------------------------------------------------- two states to compare

def repository(project):
    """The git repository to compare with, or None.

    A folder that git does not track, inside some other repository (a dotfiles
    home folder, say), is compared as a folder, so only the project is read.
    """
    root = git_root(project)
    if root and (root == Path(project).resolve() or git(project, "ls-files", "-z", "--", ".")):
        return root
    return None


def take(project, work):
    """The project as it is now: a git tree when possible, otherwise a folder copy."""
    root = repository(project)
    if root:
        tree, env = capture(root, Path(work) / "before", data=True)
        return {"git": str(root), "tree": tree, "work": str(work)}
    FolderTree(project).save(Path(work) / "copy")
    return {"folder": str(project), "work": str(work)}


def start_of(state):
    """The tree that take() saved."""
    work = Path(state["work"])
    if "git" not in state:
        return FolderTree(work / "copy")
    return GitTree(state["git"], state["tree"], scratch_env(state["git"], work / "before"))


def compare(state):
    """(before, after) trees for a state returned by take()."""
    work = Path(state["work"])
    if "git" not in state:
        return FolderTree(work / "copy"), FolderTree(state["folder"])
    root = Path(state["git"])
    tree, env = capture(root, work / "after", also=[work / "before"], data=True)
    return GitTree(root, state["tree"], env), GitTree(root, tree, env)


def committed(project, against, work):
    """(before, after) trees: the last commit (or the branch point) and the files now."""
    root = git_root(project)
    if not root or (not repository(project) and any(p.is_file() for p in Path(project).rglob("*"))):
        raise LookupError(against or "HEAD")
    try:
        ref = git(root, "merge-base", "HEAD", against).decode().strip() if against else "HEAD"
        start = commit_tree(root, ref)
    except subprocess.CalledProcessError:
        raise LookupError(against or "HEAD") from None
    now, env = capture(root, Path(work) / "after")
    return GitTree(root, start, env), GitTree(root, now, env)


# ---------------------------------------------------------------- command line

def escape_annotation(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def tests_may_differ(request, tests_may_change=False):
    """Did the request leave room for the original tests to stop passing?"""
    return bool(tests_may_change or asked_to_edit(request) or named_tests(request)
                or weakened.asked(weakened.REMOVE_ASKED, request) or weakened.asked(weakened.SKIP_ASKED, request))


def proven(result, changes, project, options):
    """With --test: run your tests, then the original tests against the new code."""
    problems, warnings = result
    command = prove.detect_test(project, changes.removed) if options.test == "auto" else options.test
    if not command:
        if options.test:
            warnings = warnings + [".: no test command was found, so no tests were run"]
        return problems, warnings
    prove.clear_caches(project)
    outcome, output = prove.run_command(command, project, options.test_timeout)
    if outcome == "fail":
        return problems + [f".: `{command}` fails: {prove.tail(output)}"], warnings
    if outcome == "timeout":
        return problems + [f".: `{command}` did not finish in time, so the tests are unverified"], warnings
    if outcome == "empty":
        warnings = warnings + [f".: `{command}` found no tests"]
    return prove.replay(changes, command, problems, warnings,
                        tests_may_differ(options.request, options.tests_may_change),
                        folder=os.path.relpath(project, changes.new_tree.root), seconds=options.test_timeout)


def report(problems, warnings, warn_only=False, style="text"):
    """Print the findings and return the exit code."""
    levels = [("warning", w) for w in warnings]
    levels += [("warning" if warn_only else "blocked", p) for p in problems]
    findings = [{"level": level, "file": text.split(": ", 1)[0], "message": text.split(": ", 1)[-1]}
                for level, text in levels]
    code = 1 if problems and not warn_only else 0
    if style == "json":
        print(json.dumps({"version": __version__, "blocked": code == 1, "findings": findings}, indent=2))
        return code
    for finding in findings:
        if style == "github":
            kind = "error" if finding["level"] == "blocked" else "warning"
            name = finding["file"].replace("%", "%25").replace(",", "%2C").replace(":", "%3A")
            print(f"::{kind} file={name},title=Aristarch::{escape_annotation(finding['message'])}")
        print(f"{finding['level'].upper():7}  {finding['file']}: {finding['message']}")
    if not problems:
        print("Nothing blocked, but read the warnings above." if warnings else
              "No faked success found by these checks. This does not mean the code is right.")
    return code


def parser():
    top = argparse.ArgumentParser(prog="aristarch", formatter_class=argparse.RawDescriptionHelpFormatter,
                                  description=__doc__)
    top.add_argument("--version", action="version", version=f"aristarch {__version__}")
    commands = top.add_subparsers(dest="command", required=True)
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--request", default="")
    options.add_argument("--tests-may-change", action="store_true")
    options.add_argument("--asked-to-write", action="append", default=[], metavar="NAME")
    options.add_argument("--warn-only", action="store_true")
    options.add_argument("--format", default="text", choices=("text", "json", "github"))
    options.add_argument("--test", metavar="CMD", help="also run your tests, and the original tests on the new code; "
                                                       "'auto' picks the command")
    options.add_argument("--test-timeout", type=int, default=600, metavar="SECONDS")
    check = commands.add_parser("check", parents=[options])
    source = check.add_mutually_exclusive_group()
    source.add_argument("--before", metavar="DEST")
    source.add_argument("--against", metavar="REF")
    commands.add_parser("run", parents=[options]).add_argument("agent", nargs=argparse.REMAINDER)
    commands.add_parser("snapshot").add_argument("dest")
    commands.add_parser("premise").add_argument("request")
    return top


def main(args):
    for stream in (sys.stdout, sys.stderr):  # a file name need not be valid UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return command(args)
    except ValueError as error:  # for example, a huge folder without git
        return usage_error(str(error))
    except subprocess.CalledProcessError as error:
        return usage_error(f"git failed: {(error.stderr or b'').decode(errors='replace').strip()[:300]}")


def command(args):
    options = parser().parse_args(args)
    project = Path.cwd().resolve()
    if options.command == "snapshot":
        dest = Path(options.dest).resolve()
        if dest.exists():
            return usage_error(f"{dest} already exists; choose a new folder")
        if dest == project or project in dest.parents:
            return usage_error("the snapshot must be outside the project folder")
        FolderTree(project).save(dest)
        print(f"saved starting state to {dest}")
        return 0
    if options.command == "premise":
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(project)
            if root:
                tree, env = capture(root, Path(tmp), data=True)
                missing = missing_names(options.request, GitTree(root, tree, env))
            else:
                missing = missing_names(options.request, project)
        for name in missing:
            print(f"MISSING  {name}")
        return 1 if missing else 0

    settings = dict(tests_may_change=options.tests_may_change, request=options.request,
                    asked=options.asked_to_write + sorted(asked_to_create(options.request)))
    with tempfile.TemporaryDirectory() as tmp:
        if options.command == "run":
            agent = options.agent[1:] if options.agent[:1] == ["--"] else options.agent
            if not agent:
                return usage_error("give the agent command after --")
            state = take(project, tmp)
            started = time.time()
            try:
                code = subprocess.call(agent)
            except OSError as error:
                return usage_error(f"cannot run {agent[0]}: {error}")
            if options.format == "text":
                print("\n--- aristarch ---")
            before, after = compare(state)
            changes = Changes(before, after)
            result = data_files_count(*inspect(before, after, since=started - 1, changes=changes, **settings))
            problems, warnings = proven(result, changes, project, options)
            changes.close()
            return report(problems, warnings, options.warn_only, options.format) or code
        if options.before:
            before = Path(options.before).resolve()
            if not before.is_dir():
                return usage_error(f"no snapshot at {before}")
            changes = Changes(before, project)
            result = inspect(before, project, changes=changes, **settings)
            return report(*proven(result, changes, project, options), options.warn_only, options.format)
        try:
            before, after = committed(project, options.against, tmp)
        except LookupError as missing:
            if options.against:
                return usage_error(f"cannot find where this branch left {missing}. In a shallow clone, "
                                   "fetch more history (actions/checkout: fetch-depth: 0).")
            return usage_error(f"cannot read {missing} from git. Without a git commit, use 'snapshot' before "
                               "the AI starts and 'check --before' after.")
        changes = Changes(before, after)
        result = inspect(before, after, changes=changes, **settings)
        # Files git ignores are in no commit, so 'check' cannot tell whether they are new. Unless
        # this change added the ignore rule, say what was seen without blocking on it.
        if not any(p.name == ".gitignore" for p in changes.added | changes.edited):
            result = demote(result, after.hidden() - set(before.entries))
        result = proven(result, changes, project, options)
        changes.close()
        return report(*result, options.warn_only, options.format)


def usage_error(message):
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
