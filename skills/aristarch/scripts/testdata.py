"""Expected values kept outside the assertions: tables, constants, fixtures.

Changing `(2, 3)` to `(2, 2)` in a table leaves every assertion as it was, so the data has to be
compared too. Adding cases is fine. Changing or dropping one is not.
"""
import ast
import bisect
import collections
import re

import equivalent

# ---------------------------------------------------------------- Python

PARAMETRIZE = "parametrize"


def value_of(node, names):
    """What a row of a table holds. A part that is not a plain value is kept as its syntax."""
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [value_of(item, names) for item in node.elts]
    if isinstance(node, ast.Call) and equivalent.last_name(node.func) == "param":  # pytest.param(1, 2, id=...)
        return [value_of(item, names) for item in node.args]
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError):
        return ast.dump(node)


def plain(value):
    """Tuples and lists are one thing in a table."""
    return [plain(item) for item in value] if isinstance(value, (list, tuple)) else value


def table_of(node, names):
    """The rows of a parametrize table, or None when they cannot be listed (built by a call, say)."""
    if isinstance(node, ast.Name) and isinstance(names.get(node.id), (list, tuple)):
        return plain(names[node.id])
    if isinstance(node, (ast.List, ast.Tuple)):
        return [plain(value_of(item, names)) for item in node.elts]
    return None


def returned(function):
    """The value of a function that only returns a plain value, such as a fixture."""
    body = [s for s in function.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None:
        return ast.literal_eval(body[0].value)
    raise ValueError


def python_data(tree):
    """{(where, what): value} for the tables and fixtures of a test module."""
    names = equivalent.constants(tree)
    found = {}

    def visit(body, prefix):
        for node in body:
            if not isinstance(node, equivalent.DEFINITIONS):
                continue
            name = prefix + node.name
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and equivalent.last_name(decorator.func) == PARAMETRIZE \
                        and len(decorator.args) >= 2:
                    rows = table_of(decorator.args[1], names)
                    if rows is not None:
                        found[name, "table " + ast.dump(decorator.args[0])] = rows
            if isinstance(node, ast.ClassDef):
                visit(node.body, name + ".")
            else:
                try:
                    found[name, "return"] = returned(node)
                except (ValueError, TypeError, SyntaxError, RecursionError):
                    pass

    visit(tree.body, "")
    return found


def python_changes(old, new, renamed=lambda name: name):
    """Messages for test data that changed or disappeared from a test module."""
    before, after = python_data(old), python_data(new)
    problems = []
    for (name, what), value in before.items():
        key = (renamed(name), what)
        if key in after and not equivalent.kept(value, after[key]):
            kind = "a fixture value" if what == "return" else "a case in its table"
            problems.append(f"{name}: {kind} was changed or removed")
    return problems


# ---------------------------------------------------------------- other languages

STRING = r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"""
COMMENTS = re.compile(rf"({STRING})|//[^\n]*|/\*(?:[^*]|\*(?!/))*\*/", re.S)
RUBY_COMMENTS = re.compile(rf"({STRING})|(?<![$\\])#[^\n]*")
SCALAR = rf"(?:{STRING}|-?\b\d[\w.]*\b|\b(?:true|false|null|nil|None|undefined)\b|:[a-z_]\w*\b)"
# Only one place may take the spacing, or a long literal that does not match takes exponential time.
ITEM = rf"\s*(?:(?:[A-Za-z_]\w*|{STRING})\s*(?::|=>)\s*)?{SCALAR}\s*"
# A group of plain values: [1, 2], {2, 3}, {in: 1, want: 2}, or a tuple such as (1, 2) that is not a call.
ROW = re.compile(rf"(?:\[(?:{ITEM},)*{ITEM},?\s*\]|\{{(?:{ITEM},)*{ITEM},?\s*\}}|"
                 rf"(?<![\w)\]])\((?:{ITEM},)+{ITEM},?\s*\))")
# A name given a plain value: const WANT = 2, want := "x", static final int LIMIT = 5;
NAMED = re.compile(rf"(?<![\w.])([A-Za-z_]\w+)\s*(?::\s*[A-Za-z_][\w<>\[\], ]*?)?\s*(?::=|=(?![=>~]))\s*"
                   rf"({SCALAR}|{ROW.pattern})(?=\s*(?:;|,|\n|$))")
CHECKING = re.compile(r"assert|expect|should|\.(?:Error|Fatal)f?\(|[!=]=")
# `return 'ok'` and the arrow function `=> 'ok'` say the same.
RETURNED = re.compile(rf"(?:\breturn\s+|=>\s*)({SCALAR})\s*(?=;|,|\)|\n|\}}|$)")


def bare(text, suffix):
    """The text without comments."""
    return (RUBY_COMMENTS if suffix == ".rb" else COMMENTS).sub(lambda m: m.group(1) or "", text)


def squeeze(value):
    """The same spelling for the same value, however it is laid out or quoted."""
    parts = re.split(rf"({STRING})", value)
    joined = "".join('"' + p[1:-1] + '"' if i % 2 else re.sub(r"\s+", "", p) for i, p in enumerate(parts))
    joined = re.sub(r'(?<=[{,])"([A-Za-z_]\w*)"(?=:)', r"\1", joined)  # a formatter may unquote a key
    return re.sub(r",(?=[)\]}])", "", joined)


def rows_in(text):
    """(every row, the rows that sit in a table of two or more)."""
    quoted = [m.span() for m in re.finditer(STRING, text)]
    starts = [a for a, _ in quoted]
    found = []
    for match in ROW.finditer(text):
        index = bisect.bisect_left(starts, match.start()) - 1
        if index < 0 or quoted[index][1] <= match.start():  # not text inside a string
            found.append(match)
    every = collections.Counter(squeeze(m.group()) for m in found)
    tables, run = collections.Counter(), []
    for match in found + [None]:
        if run and match and re.fullmatch(r"\s*,\s*", text[run[-1].end():match.start()]):
            run.append(match)
            continue
        if len(run) > 1:
            tables.update(squeeze(m.group()) for m in run)
        run = [match] if match else []
    return every, tables


def text_data(text, suffix):
    """(every row, table rows, {name: values}, returned values) in a test file that is not Python.

    Only names that a check mentions count as test values: a loop counter is not one.
    """
    text = bare(text, suffix)
    every, tables = rows_in(text)
    checked = {word for line in text.splitlines() if CHECKING.search(line) for word in re.findall(r"\w+", line)}
    named = collections.defaultdict(collections.Counter)
    for name, value in NAMED.findall(text):
        if name in checked:
            named[name][squeeze(value)] += 1
    return every, tables, named, collections.Counter(squeeze(v) for v in RETURNED.findall(text))


def text_changes(pairs):
    """[(path, message)] for test data that changed or disappeared.

    pairs: (path, old text, new text). All files are pooled, so that moving a case is not dropping it.
    """
    rows, named, returns = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter()
    new_data = [text_data(new, path.suffix) for path, _, new in pairs]
    for new_rows, _, new_named, new_returns in new_data:
        rows += new_rows
        returns += new_returns
        for name, values in new_named.items():
            named[name] += values
    problems = []
    for path, old, _ in pairs:
        every, old_rows, old_named, old_returns = text_data(old, path.suffix)
        gone = old_rows - rows
        rows -= every
        if gone:
            problems.append((path, f"test data was changed or removed: {next(iter(gone))[:60]}"))
        for name, values in old_named.items():
            # A name that is gone altogether was renamed or inlined; its uses are checked as assertions.
            if name in named and values - named[name]:
                problems.append((path, f"the test value {name} was changed"))
        missing = old_returns - returns
        returns -= old_returns
        if missing and not gone:
            problems.append((path, f"a value that a test helper returns was changed: {next(iter(missing))[:40]}"))
    return problems
