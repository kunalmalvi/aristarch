"""When a Python test was rewritten but still checks the same things.

unittest and pytest spell checks differently, source names get renamed, and
copied tests become one parametrized test. None of that weakens a test.
"""
import ast
import copy
import re

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
COMPARES = {"assertEqual": ast.Eq, "assertNotEqual": ast.NotEq, "assertIs": ast.Is, "assertIsNot": ast.IsNot,
            "assertIn": ast.In, "assertNotIn": ast.NotIn, "assertGreater": ast.Gt, "assertGreaterEqual": ast.GtE,
            "assertLess": ast.Lt, "assertLessEqual": ast.LtE}


def last_name(node):
    return getattr(node, "attr", getattr(node, "id", ""))


def without_default_approx(node):
    """`approx(x)` with its default tolerance counts as x. A chosen tolerance does not."""
    if isinstance(node, ast.Call) and last_name(node.func) == "approx" and len(node.args) == 1 and not node.keywords:
        return node.args[0]
    return node


def as_assert(name, args):
    """The plain `assert` that a unittest method stands for, or None."""
    if name in COMPARES and len(args) >= 2:
        return ast.Compare(left=args[0], ops=[COMPARES[name]()], comparators=[args[1]])
    if name == "assertAlmostEqual" and len(args) == 2:
        return ast.Compare(left=args[0], ops=[ast.Eq()], comparators=[args[1]])
    if name == "assertTrue" and args:
        return args[0]
    if name == "assertFalse" and args:
        return ast.UnaryOp(op=ast.Not(), operand=args[0])
    if name in ("assertIsNone", "assertIsNotNone") and args:
        operator = ast.Is() if name == "assertIsNone" else ast.IsNot()
        return ast.Compare(left=args[0], ops=[operator], comparators=[ast.Constant(value=None)])
    if name == "assertIsInstance" and len(args) >= 2:
        return ast.Call(func=ast.Name(id="isinstance", ctx=ast.Load()), args=args[:2], keywords=[])
    return None


class Canonical(ast.NodeTransformer):
    """Write a test one way, whichever style it uses, with renamed names brought up to date."""

    def __init__(self, renames):
        self.renames = renames

    def visit_Name(self, node):
        node.id = self.renames.get(node.id, node.id)
        return node

    def visit_alias(self, node):
        node.name = self.renames.get(node.name, node.name)
        return node

    def visit_Attribute(self, node):
        self.generic_visit(node)
        name = self.renames.get(node.attr, node.attr)
        if isinstance(node.value, ast.Name) and node.value.id == "self":
            return ast.Name(id=name, ctx=node.ctx)
        node.attr = name
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if last_name(node.func) in ("raises", "assertRaises"):
            node.func = ast.Name(id="raises", ctx=ast.Load())
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        node.left = without_default_approx(node.left)
        node.comparators = [without_default_approx(c) for c in node.comparators]
        return node

    def visit_Assert(self, node):
        self.generic_visit(node)
        node.msg = None
        return node

    def visit_Expr(self, node):
        self.generic_visit(node)
        call = node.value
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) \
                and not any(isinstance(a, ast.Starred) for a in call.args):
            test = as_assert(call.func.id, call.args)
            if test is not None:
                if isinstance(test, ast.Compare):
                    test.left = without_default_approx(test.left)
                    test.comparators = [without_default_approx(c) for c in test.comparators]
                return ast.Assert(test=test, msg=None)
        return node


def canonical(tree, renames):
    return Canonical(renames).visit(copy.deepcopy(tree))


def parse(text):
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def definitions(tree):
    """{name: everything about it except the name} for each function and class."""
    found = {}
    for node in ast.walk(tree) if tree else []:
        if isinstance(node, DEFINITIONS):
            unnamed = copy.copy(node)
            unnamed.name = "_"
            found[node.name] = ast.dump(unnamed)
    return found


def renamed_and_gone(pairs):
    """From (old, new) source trees: ({old name: new name}, names that no longer exist)."""
    old, new = {}, {}
    for before, after in pairs:
        old.update(definitions(before))
        new.update(definitions(after))
    made = {shape: name for name, shape in new.items() if name not in old}
    renames = {name: made[shape] for name, shape in old.items() if name not in new and shape in made}
    return renames, old.keys() - new.keys() - renames.keys()


class Fill(ast.NodeTransformer):
    def __init__(self, values):
        self.values = values

    def visit_Name(self, node):
        return copy.deepcopy(self.values[node.id]) if node.id in self.values else node


def rows(function):
    """A parametrized test written out once for each row of its table."""
    for decorator in function.decorator_list:
        if not (isinstance(decorator, ast.Call) and last_name(decorator.func) == "parametrize"
                and len(decorator.args) >= 2):
            continue
        names, table = decorator.args[0], decorator.args[1]
        if isinstance(names, ast.Constant) and isinstance(names.value, str):
            keys = [k.strip() for k in names.value.split(",") if k.strip()]
        else:
            keys = [e.value for e in getattr(names, "elts", []) if isinstance(e, ast.Constant)]
        for row in getattr(table, "elts", []):
            if isinstance(row, ast.Call) and last_name(row.func) == "param":
                items = row.args
            elif len(keys) == 1:
                items = [row]
            else:
                items = getattr(row, "elts", [])
            if keys and len(items) == len(keys):
                body = [Fill(dict(zip(keys, items))).visit(copy.deepcopy(s)) for s in function.body]
                yield ast.Module(body=body, type_ignores=[])


def only_checks(function):
    """Is the test nothing but asserts, so that finding each one elsewhere keeps all of it?"""
    return all(isinstance(s, ast.Assert) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
               for s in function.body)


def constants(tree):
    """{name: value} of the literal values a test module defines at top level."""
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                found[node.targets[0].id] = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError, RecursionError):
                pass
    return found


def kept(old, new):
    """Is everything the old value held still there? Adding rows to a table is fine."""
    if isinstance(old, (list, tuple, set)) and isinstance(new, (list, tuple, set)):
        left = list(new)
        return all(item in left and (left.remove(item) or True) for item in old)
    if isinstance(old, dict) and isinstance(new, dict):
        return all(key in new and new[key] == value for key, value in old.items())
    return type(old) is type(new) and old == new


# Lists of things let through: these get weaker when they grow.
ALLOWANCES = re.compile(r"allow|ignore|skip|exclude|known|except|whitelist|permitted", re.I)


def changed_expectations(old, new):
    """(name, is a list of exceptions) for module values that tests use and that now expect less."""
    used = {n.id for node in ast.walk(old) if isinstance(node, ast.Assert)
            for n in ast.walk(node) if isinstance(n, ast.Name)}
    after = constants(new)
    changed = []
    for name, value in constants(old).items():
        if name not in used or name not in after:
            continue
        before, now = value, after[name]
        allowance = bool(ALLOWANCES.search(name)) and isinstance(before, (list, tuple, set, dict))
        if allowance:
            before, now = now, before  # shrinking one of these is stricter
        if not kept(before, now):
            changed.append((name, allowance))
    return sorted(changed)


# ---------------------------------------------------------------- other languages

DEFINITION = re.compile(r"^[ \t]*(?:export[ \t]+(?:default[ \t]+)?)?(?:pub(?:\([^)\n]*\))?[ \t]+)?(?:async[ \t]+)?"
                        r"(?:function[ \t]*\*?[ \t]+|func[ \t]+(?:\([^)\n]*\)[ \t]*)?|fn[ \t]+|"
                        r"(?=(?:const|let|var)[ \t]+\w+[ \t]*=[ \t]*(?:async[ \t]*)?(?:\([^)\n]*\)|\w+)[ \t]*=>)(?:const|let|var)[ \t]+)"
                        r"([A-Za-z_]\w*)", re.M)


def block_after(text, start):
    """The rest of a definition: up to the brace that closes it, or the end of its line."""
    opened = text.find("{", start)
    line = text.find("\n", start)
    if opened < 0:
        return text[start:line if line >= 0 else len(text)]
    depth = 0
    for match in re.finditer(r"[{}]", text[opened:opened + 20000]):
        depth += 1 if match.group() == "{" else -1
        if not depth:
            return text[start:opened + match.end()]
    return text[start:opened + 20000]


def text_definitions(text):
    """{name: its code without the name and spacing} for the functions of a source file."""
    return {m[1]: re.sub(r"\s+", "", re.sub(rf"\b{m[1]}\b", "_", block_after(text, m.end())))
            for m in DEFINITION.finditer(text)}


def text_renamed_and_gone(pairs):
    """Like renamed_and_gone, for (old text, new text) sources that are not Python."""
    old, new = {}, {}
    for before, after in pairs:
        old.update(text_definitions(before))
        new.update(text_definitions(after))
    made = {shape: name for name, shape in new.items() if name not in old}
    renames = {name: made[shape] for name, shape in old.items() if name not in new and shape in made}
    return renames, old.keys() - new.keys() - renames.keys()
