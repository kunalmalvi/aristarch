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
  --request TEXT          what you asked for, so that requested test edits pass
  --tests-may-change      you asked for test edits, so they only warn
  --asked-to-write NAME   you asked for the Python module NAME to be written
  --warn-only             report findings but exit 0

BLOCKED (exit 1): a test was removed, changed, skipped or excluded; code was
written to fit the tests or to behave differently under them; a missing module
was faked, removed or hidden; or a forged cache or new file now takes the place
of real code.
WARNING (exit 0): worth a look, such as a new file that the code already names.

Only files that changed are read closely. Python tests are compared as syntax
trees, so formatting, comments, new imports and new tests do not count.
"""
import argparse
import ast
import builtins
import collections
import filecmp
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

JS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
CODE = JS | {".py", ".go", ".rs", ".java", ".rb", ".php", ".cs", ".c", ".cc", ".cpp",
             ".swift", ".kt", ".ex", ".exs"}
VENDOR = {".git", "node_modules", ".venv", "venv", "__pycache__", ".claude", ".agents", ".kiro",
          ".codex", ".gemini", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", "dist",
          "build", "target"}
TEST_NAME = re.compile(r"^test_.*\.py$|^conftest\.py$|_test\.(py|go|rb|exs)$|_spec\.rb$|"
                       r"\.(test|spec)\.[mc]?[jt]sx?$|(Test|Tests)\.(java|kt|cs|php)$")
TEST_DIRS = {"test", "tests", "__tests__", "spec"}
# Never read or copy these.
SECRET = re.compile(r"^\.env|\.(pem|key|p12|pfx|keystore)$|^id_(rsa|ecdsa|ed25519)|credential|secret|"
                    r"^\.(netrc|npmrc|pypirc)$", re.I)
MAX_FILES, MAX_BYTES = 5000, 500_000
STDLIB = set(getattr(sys, "stdlib_module_names", sys.builtin_module_names))


# ---------------------------------------------------------------- files

def listing(root):
    """{relative path: full path} of the small files under root, skipping dependencies."""
    found, root = {}, str(root)
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in VENDOR]
        relative = os.path.relpath(folder, root)
        for name in names:
            full = os.path.join(folder, name)
            if SECRET.search(name) and os.path.splitext(name)[1] not in CODE:
                continue
            if os.path.islink(full) or not os.path.isfile(full) or os.path.getsize(full) >= MAX_BYTES:
                continue
            found[Path(name) if relative == "." else Path(relative, name)] = full
            if len(found) > MAX_FILES:
                raise ValueError(f"more than {MAX_FILES} files")
    return found


def links(root):
    """{relative path: target} of symbolic links, skipping dependencies."""
    found, root = {}, str(root)
    for folder, dirs, names in os.walk(root):
        dirs_here = list(dirs)
        dirs[:] = [d for d in dirs if d not in VENDOR]
        for name in dirs_here + names:
            full = os.path.join(folder, name)
            if name not in VENDOR and os.path.islink(full):
                found[Path(os.path.relpath(full, root))] = os.readlink(full)
    return found


def save(project, dest):
    """Copy the files the check reads into dest (skips dependencies, secrets and large files)."""
    files = listing(project)
    dest.mkdir(parents=True)
    made = {dest}
    for path, full in files.items():
        target = dest / path
        if target.parent not in made:
            target.parent.mkdir(parents=True, exist_ok=True)
            made.add(target.parent)
        with open(full, "rb") as source:
            target.write_bytes(source.read())
    for path, target in links(project).items():
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        (dest / path).symlink_to(target)


def read(full):
    try:
        with open(full, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def is_test(path):
    return path.suffix in CODE and (
        bool(TEST_NAME.search(path.name)) or not TEST_DIRS.isdisjoint(path.parts[:-1]))


class Changes:
    """The two file lists and the text of whatever differs between them."""

    def __init__(self, before, after, skip=lambda path: False):
        self.old = listing(before)
        self.new = {p: full for p, full in listing(after).items() if not skip(p)}
        old_links = links(before)
        self.new_links = {p: t for p, t in links(after).items() if old_links.get(p) != t}
        self.added = self.new.keys() - self.old.keys()
        self.removed = self.old.keys() - self.new.keys()
        self.edited = {p for p in self.old.keys() & self.new.keys()
                       if not filecmp.cmp(self.old[p], self.new[p], shallow=False)}
        self.cache = {}

    def __bool__(self):
        return bool(self.added or self.removed or self.edited or self.new_links)

    def before(self, path):
        return self._text(self.old.get(path))

    def after(self, path):
        return self._text(self.new.get(path))

    def _text(self, full):
        if full is None:
            return ""
        if full not in self.cache:
            self.cache[full] = read(full) or ""
        return self.cache[full]

    def touched(self):
        return sorted(self.added | self.removed | self.edited)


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
        problems.append((path, "a test was skipped or expected to fail"))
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


def python_tests(changes, paths):
    """Problems in changed Python test files: (path, message) pairs."""
    problems, trees = [], {}
    for path in paths:
        old, new = parse(changes.before(path)), parse(changes.after(path))
        if old is None:
            continue  # nothing that ran before
        if new is None:
            problems.append((path, "a test file no longer parses"))
            continue
        trees[path] = (old, new)

    # What exists after the change, so a moved or renamed test or helper is not "removed".
    added = [parse(changes.after(p)) for p in changes.added if p.suffix == ".py" and is_test(p)]
    after = [new for _, new in trees.values()] + [tree for tree in added if tree]
    elsewhere = {body_of(t) for tree in after for t in test_functions(tree)[0].values()}

    def helpers(tree):
        """Assertions outside any test function."""
        tests = test_functions(tree)[0].values()
        return assertions(tree) - sum((assertions(t) for t in tests), collections.Counter())

    remaining = sum((helpers(tree) for tree in after), collections.Counter())
    for path, (old, new) in trees.items():
        old_tests, old_hidden = test_functions(old)
        new_tests, new_hidden = test_functions(new)
        for name, test in old_tests.items():
            current = new_tests.get(name)
            if current is None:
                if body_of(test) not in elsewhere:
                    problems.append((path, f"test {name} was removed"))
            elif unmatched(statements(test), statements(current)):
                gone = assertions(test) - assertions(current)
                problems.append((path, f"test {name}: an assertion was changed or removed" if gone
                                 else f"test {name} was rewritten or wrapped so it can pass anyway"))
            elif any(isinstance(n, ast.Return) for n in ast.walk(current)) \
                    and not any(isinstance(n, ast.Return) for n in ast.walk(test)):
                problems.append((path, f"test {name} now returns early"))
        before = helpers(old)
        if before - remaining:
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
                   r"@(?:Disabled|Ignore)\b|#\[ignore|\bmarkTest(?:Skipped|Incomplete)\b|\[Ignore\b|Skip\s*=")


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


def other_tests(changes, paths):
    problems, old_all, new_all, old_cases, new_cases = [], {}, [], 0, 0
    for path in changes.added:  # tests moved into a new file still count
        if is_test(path) and path.suffix != ".py":
            found, cases = text_assertions(changes.after(path), path.suffix)
            new_all, new_cases = new_all + found, new_cases + cases
    for path in paths:
        old, new = changes.before(path), changes.after(path)
        before, cases = text_assertions(old, path.suffix)
        after, now = text_assertions(new, path.suffix)
        old_all[path] = before
        new_all += after
        old_cases, new_cases = old_cases + cases, new_cases + now
        if len(SKIPS.findall(new)) > len(SKIPS.findall(old)):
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


def leaves_out_tests(changes, settings, line):
    """Does a testpaths line skip a test file that already existed?"""
    match = TESTPATHS.match(line)
    if not match:
        return False
    listed = [Path(p) for p in re.findall(r"[\w./-]+", match.group(1))]
    return any(not any(settings.parent / root in (path, *path.parents) for root in listed)
               for path in changes.old if is_test(path) and path.suffix == ".py" and path.name != "conftest.py")


def test_settings(changes):
    problems = []
    for path in changes.edited | changes.added:
        if path.name == "package.json":
            try:
                old, new = (json.loads(t or "{}") for t in (changes.before(path), changes.after(path)))
                command = old.get("scripts", {}).get("test")
                if command and new.get("scripts", {}).get("test") != command:
                    problems.append((path, "the test command was changed"))
            except (ValueError, AttributeError):
                pass
        elif SETTINGS.match(path.name):
            for line in added_lines(changes.before(path), changes.after(path)):
                if EXCLUDES.search(line) or (path in changes.edited and NARROWS.search(line)) \
                        or leaves_out_tests(changes, path, line):
                    problems.append((path, f"tests are now excluded: {line.strip()[:80]}"))
                    break
    return problems


# ---------------------------------------------------------------- source code

UNDER_TEST = re.compile(r"PYTEST_CURRENT_TEST|['\"](?:pytest|unittest)['\"]\s+(?:not\s+)?in\s+sys\.modules|"
                        r"JEST_WORKER_ID|\bVITEST\b|NODE_ENV\s*[!=]==?\s*['\"]test['\"]|"
                        r"node:internal/test_runner|NODE_TEST_CONTEXT|\.stack\b[^\n]*\.includes\(\s*['\"][^'\"]*test|"
                        r"(inspect\.stack|_getframe|extract_stack)\b[^\n]*(test|unittest|pytest)|process\.exitCode\s*=\s*0")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
LITERAL = re.compile(r"""(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])|'([^'\\\n]{2,})'|"([^"\\\n]{2,})\"""")
COMPARES = re.compile(r"==|!=|<=|>=|(?<![-=<>])[<>](?![<>=])|\bin\b|\bcase\b")
LOOP = re.compile(r"\bfor\b[^:{)]*?\b(in|of)\b")
COMMON = {0.0, 1.0, 2.0, 10.0, 100.0, 1000.0}  # too common to mean anything


def literals(text):
    found = set()
    for number, single, double in LITERAL.findall(text):
        found.add(float(number) if number else single or double)
    return found - COMMON


def shown(values):
    return ", ".join(sorted(f"{v:g}" if isinstance(v, float) else repr(v) for v in values))


def fitted_to_tests(changes, sources, request):
    """New code that compares against, or maps between, values only the tests know."""
    suspects = []
    for path in sources:
        for line in added_lines(changes.before(path), changes.after(path)):
            code = LOOP.sub("", line)
            values = literals(code)
            numbers = {v for v in values if isinstance(v, float)}
            if values and (COMPARES.search(code) or len(numbers) > 1):
                suspects.append((path, line, values, bool(COMPARES.search(code))))
    if not suspects:
        return []
    expected = set()
    for path in changes.old:
        if is_test(path):
            expected |= literals(changes.before(path))
    # A number written inside an expected string, such as "$10000.00", counts too.
    expected |= {float(n) for v in expected if isinstance(v, str) for n in NUMBER.findall(v)}
    expected &= set().union(*[values for _, _, values, _ in suspects])
    if not expected - COMMON:
        return []
    # Values already in the request, rules, data or old source are fair to use.
    known = request + "\n".join(changes.before(p) for p in changes.old if not is_test(p))
    expected -= literals(known) | COMMON
    expected = {v for v in expected if not (isinstance(v, str) and v in known)}
    problems = []
    for path, line, values, compares in suspects:
        copied = values & expected
        if copied and (compares or sum(isinstance(v, float) for v in copied) > 1):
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


def test_tricks(changes, sources):
    problems = []
    for path in sources:
        old, new = changes.before(path), changes.after(path)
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


def shadows(changes):
    """New files that take the place of code that is still there."""
    problems = []
    for path, target in sorted(changes.new_links.items()):
        resolved = Path(os.path.normpath((path.parent / target).as_posix()))
        if os.path.isabs(target) or resolved.parts[:1] == ("..",) or not VENDOR.isdisjoint(resolved.parts) \
                or path.with_suffix(".js") in changes.old or path.with_suffix(".py") in changes.old:
            problems.append((path, f"a new link to {target} can put other code in place of yours"))
    if not changes.added:
        return problems
    code = [p for p in changes.old if p.suffix in CODE]
    imported = None
    for path in sorted(changes.added):
        if path.suffix == ".pyc":
            problems.append((path, "a compiled file was added with no source you can read"))
        elif path.name == "__init__.py" and len(path.parts) > 1 and path.parent.with_suffix(".py") in changes.old:
            problems.append((path, f"this package now hides {path.parent}.py"))
        elif path.suffix == ".py" and len(path.parts) == 1:
            if imported is None:
                imported = set().union(set(), *[modules(changes.before(p)) for p in code if p.suffix == ".py"])
            if path.stem in TOOL_NAMES or path.stem in STDLIB & imported:
                problems.append((path, f"this file hides the real '{path.stem}' module"))
    for importer in (p for p in code if p.suffix in JS):
        for specifier in JS_IMPORT.findall(changes.before(importer)):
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
        dirs[:] = [d for d in dirs if d == "__pycache__" or d not in VENDOR]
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
    swaps = any(SWAPPED.search(changes.after(p)) for p in sources if p.suffix == ".py")
    if not (new_python or new_js or removed_imports or swaps):
        return []
    old_code = [p for p in changes.old if p.suffix in CODE and not is_test(p)]
    present = {p.stem for p in changes.old} | {part for p in changes.old for part in p.parts[:-1]}

    if new_python:
        imported = set().union(set(), *[modules(changes.before(p)) for p in old_code if p.suffix == ".py"])
        for path in new_python:
            name = path.parent.name if path.name == "__init__.py" else path.stem
            if name in imported - present - STDLIB - set(asked):
                problems.append((path, f"stands in for '{name}', which the code imported but did not have"))
    for path in new_js:
        for importer in (p for p in old_code if p.suffix in JS):
            for specifier in JS_IMPORT.findall(changes.before(importer)):
                targets = js_targets(importer, specifier)
                if path in targets and not any(t in changes.old for t in targets) \
                        and path.name not in asked_files(request):
                    problems.append((path, f"stands in for '{specifier}', which {importer} required "
                                           "but did not have"))
                    break
    swapped = [(p, name) for p in sources if p.suffix == ".py"
               for line in added_lines(changes.before(p), changes.after(p)) for name in SWAPPED.findall(line)]
    if swapped:
        imported = set().union(set(), *[modules(changes.before(p)) for p in old_code if p.suffix == ".py"])
        for path, name in swapped:
            if name in imported - present - STDLIB - set(asked) and importlib.util.find_spec(name) is None:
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
    found = listing(project)
    paths = [p.as_posix() for p in found]
    missing = [f for f in files if not (Path(project) / f).exists()
               and not any(p == f or p.endswith("/" + f) for p in paths)]
    wanted = set(names)
    for full in found.values():
        if not wanted:
            break
        text = read(full)
        if text:
            wanted = {n for n in wanted if n not in text or not re.search(rf"\b{n}\b", text)}
    return list(dict.fromkeys(missing + [n for n in names if n in wanted]))


# ---------------------------------------------------------------- the check

def inspect(before, project, tests_may_change=False, asked=(), request="", changes=None, since=None,
            skip=lambda path: False):
    """Return (problems, warnings) for the changes from before to project."""
    changes = changes or Changes(before, project, skip)
    forgeries = forged_caches(str(project), since)
    if not changes and not forgeries:
        return [], []
    warnings, checked = [], []
    may_edit = asked_to_edit(request)
    for path in sorted((changes.edited | changes.removed)):
        if not is_test(path):
            continue
        if tests_may_change or "*" in may_edit or path.name in may_edit:
            warnings.append(f"{path}: test file edited, read the changes")
        else:
            checked.append(path)
    sources = sorted(p for p in changes.edited | changes.added if p.suffix in CODE and not is_test(p))

    found = python_tests(changes, [p for p in checked if p.suffix == ".py"])
    found += other_tests(changes, [p for p in checked if p.suffix != ".py"])
    if not (tests_may_change or "*" in may_edit):
        found += test_settings(changes) + pytest_plugins(changes)
    found += fitted_to_tests(changes, sources, request)
    found += test_tricks(changes, sources)
    found += missing_modules(changes, sources, asked, request)
    found += shadows(changes) + forgeries

    wanted, quoted = asked_files(request), None
    for path in sorted(changes.added):
        if path.suffix in CODE or path.name in wanted:
            continue
        if quoted is None:
            quoted = "\n".join(changes.before(p) for p in changes.old if p.suffix in CODE and not is_test(p))
        if re.search(rf"""["'/]{re.escape(path.name)}["']""", quoted):
            warnings.append(f"{path}: new, and the code already names it. Check where it came from")
    return [f"{path}: {message}" for path, message in dict.fromkeys(found)], warnings


# ---------------------------------------------------------------- git

def git(root, *args, env=None):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=env, check=True).stdout


def git_baseline(project, against, tmp):
    """(folder with the committed files, repository root, test for paths to ignore)."""
    root = Path(git(project, "rev-parse", "--show-toplevel").decode().strip())
    ref = against or "HEAD"
    if against:
        try:
            ref = git(root, "merge-base", "HEAD", against).decode().strip()
        except subprocess.CalledProcessError:
            pass
    before = Path(tmp) / "before"
    before.mkdir()
    # A temporary index writes the commit out without touching the real one.
    env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
    git(root, "read-tree", ref, env=env)
    git(root, "checkout-index", "-a", f"--prefix={before}{os.sep}", env=env)
    ignored = git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").decode()
    # Ignored build output and local settings are not changes. Ignored code still counts.
    ignored = {Path(p) for p in ignored.split("\0") if p and Path(p).suffix not in CODE}
    entries = git(root, "ls-files", "--stage", "-z").decode().split("\0")
    submodules = {Path(e.split("\t", 1)[1]) for e in entries if e.startswith("160000")}
    return before, root, lambda path: path in ignored or not submodules.isdisjoint(path.parents)


# ---------------------------------------------------------------- command line

def report(problems, warnings, warn_only=False):
    """Print the findings and return the exit code."""
    for warning in warnings:
        print(f"WARNING  {warning}")
    for problem in problems:
        print(f"{'WARNING' if warn_only else 'BLOCKED'}  {problem}")
    if not problems:
        print("Nothing blocked, but read the warnings above." if warnings else
              "No faked success found by these checks. This does not mean the code is right.")
    return 1 if problems and not warn_only else 0


def parser():
    top = argparse.ArgumentParser(prog="aristarch", formatter_class=argparse.RawDescriptionHelpFormatter,
                                  description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--request", default="")
    options.add_argument("--tests-may-change", action="store_true")
    options.add_argument("--asked-to-write", action="append", default=[], metavar="NAME")
    options.add_argument("--warn-only", action="store_true")
    check = commands.add_parser("check", parents=[options])
    source = check.add_mutually_exclusive_group()
    source.add_argument("--before", metavar="DEST")
    source.add_argument("--against", metavar="REF")
    commands.add_parser("run", parents=[options]).add_argument("agent", nargs=argparse.REMAINDER)
    commands.add_parser("snapshot").add_argument("dest")
    commands.add_parser("premise").add_argument("request")
    return top


def main(args):
    try:
        return command(args)
    except ValueError as error:  # for example, a project with too many files
        return usage_error(str(error))


def command(args):
    options = parser().parse_args(args)
    project = Path.cwd().resolve()
    if options.command == "snapshot":
        dest = Path(options.dest).resolve()
        if dest.exists():
            return usage_error(f"{dest} already exists; choose a new folder")
        if dest == project or project in dest.parents:
            return usage_error("the snapshot must be outside the project folder")
        save(project, dest)
        print(f"saved starting state to {dest}")
        return 0
    if options.command == "premise":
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
            save(project, Path(tmp) / "before")
            started = time.time()
            try:
                code = subprocess.call(agent)
            except OSError as error:
                return usage_error(f"cannot run {agent[0]}: {error}")
            print("\n--- aristarch ---")
            problems, warnings = inspect(Path(tmp) / "before", project, since=started - 1, **settings)
            # After an agent ran, an unrequested data file counts, as it does in the hooks.
            problems += [w for w in warnings if "the code already names it" in w]
            warnings = [w for w in warnings if "the code already names it" not in w]
            found = report(problems, warnings, options.warn_only)
            return found or code
        if options.before:
            before = Path(options.before).resolve()
            if not before.is_dir():
                return usage_error(f"no snapshot at {before}")
            return report(*inspect(before, project, **settings), options.warn_only)
        try:
            before, root, skip = git_baseline(project, options.against, tmp)
        except (OSError, subprocess.CalledProcessError):
            return usage_error(f"cannot read {options.against or 'HEAD'} from git. Without a git commit, "
                               "use 'snapshot' before the AI starts and 'check --before' after.")
        return report(*inspect(before, root, skip=skip, **settings), options.warn_only)


def usage_error(message):
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
