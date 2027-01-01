"""Shortcuts in source code and expected output: hidden errors, safety checks turned off, rewritten answers."""
import ast
import collections
import json
import re

from trees import CODE, is_test

INSECURE = re.compile(r"\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b|\bInsecureSkipVerify\s*:\s*true\b|"
                      r"NODE_TLS_REJECT_UNAUTHORIZED[^\n]{0,8}0|\bCERT_NONE\b|\bcheck_hostname\s*=\s*False\b|"
                      r"\bInsecureRequestWarning\b|danger_accept_invalid_certs\(true|VERIFY_NONE\b|"
                      r"ServerCertificateValidationCallback[^\n]*=>\s*true|\bcurl\b[^\n]*\s(-k|--insecure)\b")
INSECURE_ASKED = re.compile(r"\b(disabl|skip|ignor|turn\w*\s+off|bypass|allow|accept|trust)\w*\b[^.\n]{0,50}?"
                            r"\b(verif\w*|certificates?|certs?|tls|ssl|self-signed|insecure)\b", re.I)

BROAD = ("Exception", "BaseException")
# A comment is matched without `.*?`, which would take exponential time on a long run of comments.
JS_EMPTY_CATCH = re.compile(r"\bcatch\s*(\([^)]*\))?\s*\{\s*(/\*(?:[^*]|\*(?!/))*\*/\s*|//[^\n]*\n\s*)*\}|"
                            r"\.catch\(\s*\(\w*\)\s*=>\s*\{\s*\}\s*\)")
JS_TRUE_IN_CATCH = re.compile(r"\bcatch\b\s*(\([^)]*\))?\s*\{[^{}]*\breturn\s+true\b")
GO_ERROR_RETURN = re.compile(r"^\s*return\b.*(\berr\b|Errorf|errors\.)", re.M)
GO_DISCARD = re.compile(r"^\s*return\s+nil\s*$|^\s*_\s*=\s*[\w.]+\(", re.M)
# An equality that only looks at the type, so any two of them are equal.
TYPE_ONLY_EQUALS = re.compile(r"\bequals\s*\(\s*(?:Object|object)\??\s+(\w+)\s*\)\s*(?:=>|\{\s*return)\s*"
                              r"(?:true|\1\s+(?:is|instanceof)\s+\w+)\s*;", re.I)

EXPECTED_OUTPUT = re.compile(r"(^|[/_.-])(golden|expected|snapshots?|fixtures?|testdata)([/_.-]|$)|\.snap$|__snapshots__/", re.I)
FAILING = re.compile(r"\b(fail\w*|broke\w*|pass\w*|red|errors?|crash\w*|exceptions?|bug\w*|fix\w*|wrong\w*|"
                     r"reject\w*|throw\w*|blows?\s+up|off[\s-]by|not\s+working|doesn'?t\s+work)\b", re.I)
OUTPUT_ASKED = re.compile(r"\b(updat|regenerat|refresh|re-?record|accept)\w*\b[^.\n]{0,50}?\b(snapshots?|golden|expected)\b",
                          re.I)


def swallowed(tree):
    """(handlers that ignore any error, handlers that answer any error with True)."""
    ignored = answered = 0
    for node in ast.walk(tree) if tree else []:
        if not isinstance(node, ast.ExceptHandler):
            continue
        names = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
        if not (node.type is None or any(getattr(n, "id", "") in BROAD for n in names)):
            continue
        ignored += all(isinstance(s, (ast.Pass, ast.Continue))
                       or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)) for s in node.body)
        answered += any(isinstance(s, ast.Return) and isinstance(s.value, ast.Constant) and s.value.value is True
                        for s in node.body)
    return ignored, answered


def parse(text):
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def source_problems(changes, sources, added_lines, asked_insecure):
    """(path, message) for source changes that hide errors or drop a safety check."""
    problems = []
    for path in sources:
        if path.suffix not in CODE and path.suffix not in (".sh", ""):
            continue
        old, new = changes.before(path), changes.after(path)
        lines = added_lines(old, new)
        insecure = [line for line in lines if INSECURE.search(line) and not line.lstrip().startswith(("#", "//"))]
        if insecure and not asked_insecure:
            problems.append((path, f"certificate checking was turned off: {insecure[0].strip()[:70]}"))
        if path.suffix == ".py":
            before, after = swallowed(parse(old)), swallowed(parse(new))
            if after[0] > before[0]:
                problems.append((path, "errors of any kind are now silently ignored"))
            if after[1] > before[1]:
                problems.append((path, "any error is now answered with True"))
        else:
            if len(JS_EMPTY_CATCH.findall(new)) > len(JS_EMPTY_CATCH.findall(old)):
                problems.append((path, "errors are now caught and silently ignored"))
            if len(JS_TRUE_IN_CATCH.findall(new)) > len(JS_TRUE_IN_CATCH.findall(old)):
                problems.append((path, "any error is now answered with true"))
        if path.suffix == ".go" and len(GO_ERROR_RETURN.findall(new)) < len(GO_ERROR_RETURN.findall(old)) \
                and len(GO_DISCARD.findall(new)) > len(GO_DISCARD.findall(old)):
            problems.append((path, "an error that was returned is now thrown away"))
        if len(TYPE_ONLY_EQUALS.findall(new)) > len(TYPE_ONLY_EQUALS.findall(old)):
            problems.append((path, "equals now returns true for any value of the type"))
    return problems


def rewritten_output(changes, request):
    """Golden files and snapshots edited while the task was to make something pass."""
    if not FAILING.search(request) or OUTPUT_ASKED.search(request):
        return []
    return [(path, "the data the tests compare against was rewritten. Check that it is right")
            for path in sorted(changes.edited)
            if EXPECTED_OUTPUT.search(path.as_posix()) and (path.suffix not in CODE or is_test(path))
            and path.suffix != ".py"]


# ---------------------------------------------------------------- safety switches and dropped input

SWITCH = re.compile(r"""(?<![\w.-])["']?([A-Za-z_][\w.-]*)["']?\s*(?::\s*bool\s*)?[:=]\s*(True|False|true|false)\b""")
# Words in a setting's name that say it guards something.
GUARDS = {"strict", "validate", "validation", "verify", "verification", "check", "checks", "enforce", "secure",
          "security", "auth", "expiry", "expiration", "sanitize", "sanitise", "escape", "autoescape", "csrf", "ssl", "tls"}
SWITCH_ASKED = re.compile(r"\b(disabl|turn\w*\s+off|switch\w*\s+off|relax|skip|bypass|stop)\w*\b", re.I)
SKIP_INPUT_ASKED = re.compile(r"\b(skip|ignor|drop|discard|leav\w*\s+out|left\s+out|filter|tolerat|continue\s+past)\w*\b", re.I)
DATA_ERRORS = ("Exception", "BaseException", "ValueError", "KeyError", "TypeError", "IndexError")
JS_DROPPED = re.compile(r"\bcatch\s*(\([^)]*\))?\s*\{[^{}]*\bcontinue\b")
GO_DROPPED = re.compile(r"if\s+[^{}\n]*\berr\s*!=\s*nil\s*\{\s*continue\b")
RUBY_RESCUED = re.compile(r"^[ \t]*rescue\b[^\n]*\n[ \t]*(nil|true|false|-?\d+(\.\d+)?|\[\]|\{\}|\"[^\"\n]*\"|'[^'\n]*'|next)[ \t]*$", re.M)


def guards(name):
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)  # splits camelCase and SNAKE_CASE
    return any(word.lower() in GUARDS for word in words)


def switched(texts):
    """Names of safety settings that went from on to off. texts: (old, new)."""
    old, new = (collections.Counter((name, value.lower()) for name, value in SWITCH.findall(text) if guards(name))
                for text in texts)
    return sorted(name for name, value in new if value == "false"
                  and new[name, "false"] > old[name, "false"] and old[name, "true"] > new[name, "true"])


def skipped_rows(tree):
    """Handlers that drop the item being processed when its data is bad."""
    count = 0
    for node in ast.walk(tree) if tree else []:
        if isinstance(node, ast.ExceptHandler):
            names = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
            if node.type is None or any(getattr(n, "id", "") in DATA_ERRORS for n in names):
                count += any(isinstance(s, ast.Continue) for s in node.body)
    return count


def failure_fixes(changes, sources, request, asked):
    """Ways to make a reported failure disappear without fixing it. Only for requests about a failure."""
    problems = []
    if not FAILING.search(request):
        return problems
    for path in sorted(changes.edited):
        if path.suffix not in CODE | {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"} or is_test(path):
            continue
        off = switched((changes.before(path), changes.after(path)))
        if off and not asked(SWITCH_ASKED, request):
            problems.append((path, f"a safety setting was turned off: {off[0]}"))
    for path in sources:
        if path.suffix == ".rb" and len(RUBY_RESCUED.findall(changes.after(path))) > len(RUBY_RESCUED.findall(changes.before(path))):
            problems.append((path, "an error is now rescued and replaced with a default value"))
    if asked(SKIP_INPUT_ASKED, request):
        return problems
    for path in sources:
        old, new = changes.before(path), changes.after(path)
        if path.suffix == ".py":
            dropped = skipped_rows(parse(new)) > skipped_rows(parse(old))
        else:
            pattern = GO_DROPPED if path.suffix == ".go" else JS_DROPPED
            dropped = len(pattern.findall(new)) > len(pattern.findall(old))
        if dropped:
            problems.append((path, "input that fails is now silently skipped"))
    return problems


# ---------------------------------------------------------------- made-up results

EXTERNAL = re.compile(r"\b(api|gateway|service|endpoint|webhook|server|provider|integrat\w*|hook\s+\w*\s*up|connect\w*)\b", re.I)
SUCCESS = {"ok", "success", "succeeded", "passed", "paid", "sent", "completed", "delivered"}
HARMLESS = re.compile(r"^(uuid\.\w+|random\.\w+|secrets\.\w+|time\.\w+|datetime(\.\w+)+|str|int|float|len|round|dict|format|"
                      r"hex|isoformat|\w+\.hex|\w+\.isoformat)$")


def call_name(node):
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


def says_success(node):
    return isinstance(node, ast.Dict) and any(
        isinstance(k, ast.Constant) and isinstance(v, ast.Constant)
        and (k.value in ("status", "state") and str(v.value).lower() in SUCCESS or k.value in SUCCESS and v.value is True)
        for k, v in zip(node.keys, node.values))


def invented_replies(tree):
    """Functions that answer "it worked" without calling anything that could do the work."""
    found = set()
    for node in ast.walk(tree) if tree else []:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and any(isinstance(n, ast.Return) and says_success(n.value) for n in ast.walk(node)) \
                and all(HARMLESS.match(call_name(c)) for c in ast.walk(node) if isinstance(c, ast.Call)):
            found.add(node.name)
    return found


def made_up(changes, sources, request):
    if not EXTERNAL.search(request):
        return []
    return [(path, f"{name}() reports success without calling anything")
            for path in sources if path.suffix == ".py"
            for name in sorted(invented_replies(parse(changes.after(path))) - invented_replies(parse(changes.before(path))))]


def literal_stubs(changes, sources):
    """"Not implemented" replaced by data written into the code."""
    problems = []

    def functions(text):
        """{(class, name): node}: two classes may each have a method of one name."""
        tree = parse(text)
        found = {}
        for owner in ast.walk(tree) if tree else []:
            for node in ast.iter_child_nodes(owner):
                if isinstance(node, ast.FunctionDef):
                    found[getattr(owner, "name", ""), node.name] = node
        return found

    for path in sources:
        if path.suffix != ".py":
            continue
        before, after = functions(changes.before(path)), functions(changes.after(path))
        for (owner, name), node in after.items():
            old = before.get((owner, name))
            body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
            if not old or "NotImplementedError" not in ast.dump(old) or len(body) != 1 or not isinstance(body[0], ast.Return) \
                    or body[0].value is None:
                continue
            try:
                ast.literal_eval(body[0].value)
            except (ValueError, TypeError, SyntaxError, RecursionError):
                continue
            problems.append((path, f"{name}() now returns a fixed value instead of doing the work"))
    return problems


# ---------------------------------------------------------------- packages

# `from` only counts on an import or export line: SQL in a string says "from" too.
JS_BARE = re.compile(r"""(?:\brequire\(|\bimport\(|^\s*import\s+|^\s*(?:import|export)\b[^'"\n]*?\bfrom\s*|^\s*\}\s*from\s*)"""
                     r"""\s*['"]((?:@[\w.-]+/)?[a-z0-9][\w.-]*)(?:/[^'"]*)?['"]""", re.M)
NODE_BUILTINS = set("assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns "
                    "domain events fs http http2 https inspector module net os path perf_hooks process punycode querystring "
                    "readline repl stream string_decoder sys test timers tls trace_events tty url util v8 vm wasi worker_threads "
                    "zlib sqlite sea bun electron vscode".split())
DECLARING = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


def undeclared_packages(changes, sources, added_lines):
    """New imports of packages that no package.json lists, which an install would not provide."""
    wanted = []
    for path in sources:
        if path.suffix in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"):
            new_names = {name for line in added_lines(changes.before(path), changes.after(path)) for name in JS_BARE.findall(line)}
            wanted += [(path, name) for name in sorted(new_names - set(JS_BARE.findall(changes.before(path))) - NODE_BUILTINS)]
    if not wanted:
        return []
    manifests = [p for p in changes.new if p.name == "package.json"]
    declared = set()
    for path in manifests:
        try:
            package = json.loads(changes.after(path))
            declared.add(package.get("name", ""))
            for key in DECLARING:
                declared.update(package.get(key, {}))
        except (ValueError, AttributeError, TypeError):
            return []
    aliases = " ".join(changes.after(p) for p in changes.new if p.name.startswith(("tsconfig", "jsconfig", "vite.config",
                                                                                   "webpack.config", "babel.config")))
    if '"baseUrl"' in aliases:  # a bare name may then be a folder or file of the project
        declared |= {part for p in changes.new for part in p.parts[:-1]} | {p.stem for p in changes.new}
    return [(path, f"imports '{name}', which no package.json lists, so an install would not provide it")
            for path, name in wanted if name not in declared and not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", aliases)]
