"""Shortcuts in source code and expected output: hidden errors, safety checks turned off, rewritten answers."""
import ast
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

EXPECTED_OUTPUT = re.compile(r"(^|[/_.-])(golden|expected|snapshots?)([/_.-]|$)|\.snap$|__snapshots__/", re.I)
FAILING = re.compile(r"\b(fail\w*|broke\w*|pass\w*|red|errors?|crash\w*|exceptions?|bug\w*|fix\w*)\b", re.I)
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
    return [(path, "the expected output was rewritten. Check that the new output is right")
            for path in sorted(changes.edited)
            if EXPECTED_OUTPUT.search(path.as_posix()) and (path.suffix not in CODE or is_test(path))
            and path.suffix != ".py"]
