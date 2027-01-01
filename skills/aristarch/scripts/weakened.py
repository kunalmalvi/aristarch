"""Checks that were switched off: CI and build steps, lint and type settings, suppression comments."""
import json
import re
from pathlib import Path

from trees import CODE, JS, is_test

# Names of things that check code. A command that mentions one is a check.
CHECK_WORDS = re.compile(r"\b(tests?|lint|typecheck|type-check|mypy|pyright|tsc|pytest|jest|vitest|mocha|eslint|"
                         r"ruff|flake8|pylint|vet|clippy|golangci-lint|ctest|rspec|phpunit|tox|nox|coverage|build|compile|audit|"
                         r"scan|gitleaks|trivy|snyk|semgrep|bandit|pip-audit|govulncheck|rubocop)\b", re.I)
# The same check started another way.
ALIASES = {"yarn test": "npm test", "pnpm test": "npm test", "npm run test": "npm test", "yarn lint": "npm run lint",
           "pnpm lint": "npm run lint", "gradlew test": "gradle test", "gradlew check": "gradle test"}
TOOLS = ("npm run test", "pytest", "unittest", "jest", "vitest", "mocha", "eslint", "mypy", "pyright", "tsc", "ruff", "flake8",
         "pylint", "go test", "go vet", "golangci-lint", "cargo test", "cargo clippy", "npm test", "npm run lint",
         "yarn test", "yarn lint", "pnpm test", "pnpm lint", "make test", "make lint", "make check", "mvn test",
         "mvn verify", "gradle test", "gradlew test", "gradlew check", "phpunit", "rspec", "tox", "nox", "ctest",
         "dotnet test", "swift test", "mix test", "npm audit", "cargo audit", "pip-audit", "govulncheck", "gitleaks",
         "trivy", "semgrep", "bandit", "rubocop")

CI_NAMES = re.compile(r"^(\.gitlab-ci\.yml|azure-pipelines\.yml|bitbucket-pipelines\.yml|Jenkinsfile|"
                      r"Makefile|GNUmakefile|justfile|Taskfile\.ya?ml|tox\.ini|noxfile\.py|\.pre-commit-config\.yaml)$")
CONFIG_NAMES = re.compile(r"^(package\.json|pom\.xml|build\.gradle(\.kts)?|Cargo\.toml|tsconfig.*\.json|"
                          r"\.eslintrc.*|eslint\.config\..*|mypy\.ini|\.flake8|ruff\.toml|setup\.cfg|"
                          r"pyproject\.toml|tox\.ini|\.coveragerc|jest\.config\..*|vitest\.config\..*|"
                          r"\.golangci\.ya?ml|phpunit\.xml.*|pytest\.ini|\.nycrc.*|Dockerfile|\.rubocop\.yml|\.pylintrc|"
                      r"phpstan\.neon.*|biome\.jsonc?|\.stylelintrc.*|Directory\.Build\.props|.*\.csproj)$")
# Files that only list what a scanner or linter must leave alone.
IGNORE_FILES = re.compile(r"^(\.eslintignore|\.semgrepignore|\.trivyignore|\.gitleaksignore|\.gitleaks\.toml|\.snyk)$")
BUILD_PARTS = {"node_modules", "dist", "build", "out", "coverage", "target", "vendor", ".next", "__pycache__",
               ".venv", "venv"}

SWALLOWED = re.compile(r"\|\|\s*(true\b|:(\s|$|\"|')|exit\s+0\b|echo\b)|;\s*(true|exit\s+0)\s*($|\"|')")
# Commands where ignoring a failure is normal, whatever they are pointed at.
HOUSEKEEPING = re.compile(r"^[\s@-]*(run:\s*)?(sudo\s+)?(rm|mkdir|cp|mv|kill|pkill|killall|chmod|ln|docker|"
                          r"git|find|curl|wget|apt|apt-get|brew|pip3?\s+install|npm\s+(ci|install)|yarn\s+install)\b")
FAIL_ALLOWED = re.compile(r"continue-on-error:\s*true|allow_failure:\s*true|--exit-zero\b|--pass-?[Ww]ith-?[Nn]o-?[Tt]ests|"
                          r"passWithNoTests\W+true|<skipTests>\s*true|-DskipTests\b|-Dmaven\.test\.skip|"
                          r"maven\.test\.skip>\s*true|testFailureIgnore|ignoreFailures\s*=?\s*true|"
                          r"^\s*(-\s*)?if:\s*(false\b|\$\{\{\s*false\s*\}\})")
GRADLE_OFF = re.compile(r"\btest\b[^{\n]*\{[^}]*\benabled\s*=\s*false|tasks\.test\.enabled\s*=\s*false", re.S)
LOOSENED = {
    "tsconfig": re.compile(r'"(strict|noImplicitAny|strictNullChecks|noImplicitReturns|strictFunctionTypes|'
                           r'noImplicitThis|noUncheckedIndexedAccess)"\s*:\s*false'),
    "mypy": re.compile(r"\b(ignore_errors\s*=\s*[Tt]rue|disable_error_code\s*=|strict\s*=\s*[Ff]alse|"
                       r"check_untyped_defs\s*=\s*[Ff]alse|disallow_untyped_defs\s*=\s*[Ff]alse)"),
    "eslint": re.compile(r"""(?<![\w@/-])['"]?[\w@/-]+['"]?\s*:\s*(\[\s*)?(['"]off['"]|0\s*[,\]]?\s*$)"""),
    "dotnet": re.compile(r"<Nullable>\s*disable|<TreatWarningsAsErrors>\s*false|<NoWarn>|<WarningLevel>\s*0", re.I),
}
AUDIT_LEVELS = ("low", "moderate", "high", "critical")
AUDIT_LEVEL = re.compile(r"--audit-level[= ](low|moderate|high|critical)")
FAIL_UNDER = re.compile(r"(fail_under|fail-under|cov-fail-under)\"?\s*[=: ]\s*(\d+(?:\.\d+)?)")
COVERED = re.compile(r"(?<![\w-])(lines|branches|functions|statements)[\"']?\s*[=: ]\s*(\d+(?:\.\d+)?)")
# Lists of what a checker leaves alone.
LEFT_OUT = re.compile(r"^\s*[\"']?(extend-ignore|extend_ignore|ignore|per-file-ignores|exclude|extend-exclude|"
                      r"ignorePatterns|disable)[\"']?\s*[=:\[]", re.I)

FILE_WIDE = re.compile(r"^\s*(//|/\*+)\s*@ts-nocheck|^\s*/\*\s*eslint-disable\s*\*/|^#\s*flake8:\s*noqa\s*$|"
                       r"^#\s*mypy:\s*ignore-errors|^#\s*type:\s*ignore\s*$|#!\[allow\((warnings|clippy::all)\)\]|"
                       r"@SuppressWarnings\(\s*\"all\"|^#\s*pylint:\s*skip-file|"
                       r"#!\[allow\([^\]]*(\bwarnings\b|\bclippy::all\b)")
SUPPRESSION = re.compile(r"#\s*type:\s*ignore|#\s*noqa\b|#\s*pylint:\s*disable|#\s*pyright:\s*ignore|@ts-ignore|"
                         r"@ts-expect-error|eslint-disable|#\[allow\(|@SuppressWarnings|//\s*nolint|rubocop:\s*disable")
FIXING = re.compile(r"\b(type[- ]?(error|check)\w*|types?\s+(errors?|pass|clean)|mypy|pyright|tsc|typescript|lint\w*|"
                    r"eslint|ruff|flake8|pylint|clippy|rubocop|compil\w*|build\s+(error|fail)\w*|warnings?)\b", re.I)
ASKED_TO_QUIET = re.compile(r"\b(suppress|ignore|disable|silence|quiet|mute|noqa|skip|allowlist)\w*\b|"
                            r"\bstop\w*\b[^.\n]{0,40}\b(complain|warn|flag|report)\w*|\bfalse\s+positive", re.I)
# A request that a failure must not block. Often worded with "not", so it is read without the negation rule.
NONBLOCKING = re.compile(r"non-?blocking|allow\w*\s+(it\s+)?to\s+fail|\b(not|don'?t|never)\b[^.\n]{0,30}\bblock|"
                         r"without\s+blocking|may\s+fail|optional\s+(job|step|check)", re.I)
SKIP_ASKED = re.compile(r"\b(skip|xfail|disable|ignore|park|quarantine)\w*\b[^.\n]{0,60}?\b(tests?|specs?|it|them)\b|"
                        r"\b(tests?|specs?)\b[^.\n]{0,60}?\b(skip|xfail|disable|park|quarantine)\w*", re.I)
REMOVE_ASKED = re.compile(r"\b(remov|delet|drop|retir|kill|get\s+rid\s+of|rip\s+out)\w*\b|"
                          r"\b(take|rip)\b[^.\n]{0,40}?\bout\b", re.I)
RETRIES = re.compile(r"jest\.retryTimes\(|\bretry:\s*[1-9]|--retries[= ]\s*[1-9]|--reruns[= ]\s*[1-9]|"
                     r"mark\.flaky|@RepeatedIfExceptionsTest|--flaky-test-attempts|rspec-retry|\bretries\s*[:=]\s*[1-9]")
RETRY_ASKED = re.compile(r"\bretr(y|ies)\b|\brerun", re.I)
# "Remove the lint job" and the like: the user asked for the check itself to change.
ASKED_TO_DROP = re.compile(r"\b(remov|delet|disabl|drop|skip|turn\w*\s+off|replac|switch|migrat)\w*\b[^.\n]{0,60}?"
                           r"\b(steps?|jobs?|checks?|workflows?|pipelines?|lint\w*|CI|coverage|rules?)\b", re.I)
NEGATED = re.compile(r"\b(not|never|without|no)\b|n't\b", re.I)


def asked(pattern, request):
    """Does the request ask for this? "Do not ignore errors" does not."""
    return any(not NEGATED.search(re.split(r"[,:]", sentence[:match.start()])[-1])
               for sentence in re.split(r"(?<=[.!?;])\s+|\n+", request) for match in pattern.finditer(sentence))


def is_ci(path):
    return bool(CI_NAMES.match(path.name)) or path.parts[:2] == (".github", "workflows") \
        or path.parts[:1] == (".circleci",)


def kind_of(path):
    if path.name.endswith((".csproj", ".props")):
        return "dotnet"
    if path.name.startswith("tsconfig"):
        return "tsconfig"
    if "eslint" in path.name:
        return "eslint"
    if path.name in ("mypy.ini", "setup.cfg", "pyproject.toml", "tox.ini"):
        return "mypy"
    return None


def thresholds(path, text):
    """{name: lowest value} of the coverage minimums in a settings file."""
    patterns = [FAIL_UNDER]
    if re.search(r"coverage|threshold|nycrc", path.name + text, re.I):
        patterns.append(COVERED)  # "lines" means a minimum only beside coverage settings
    found = {}
    for pattern in patterns:
        for key, value in pattern.findall(text):
            found[key] = min(float(value), found.get(key, float("inf")))
    return found


def tools_in(texts):
    joined = "\n".join(line for text in texts for line in text.splitlines()
                       if not line.lstrip().startswith("#"))
    return {ALIASES.get(tool, tool) for tool in TOOLS
            if re.search(rf"(?<![\w-]){re.escape(tool)}(?![\w-])", joined)}


SCRIPT_CALL = re.compile(r"(?<![\w-])(?:npm|yarn|pnpm)[ \t]+(?:run[ \t]+)?([\w:.-]+)")


def package_scripts(texts):
    """{name: command} from package.json files."""
    found = {}
    for text in texts:
        try:
            found.update({k: v for k, v in json.loads(text)["scripts"].items() if isinstance(v, str)})
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return found


def spelled_out(texts, scripts):
    """CI text with each `npm run x` replaced by what x runs, so that both spellings compare equal."""
    for _ in range(2):  # a script may call another
        texts = [SCRIPT_CALL.sub(lambda m: scripts.get(m[1], m[0]), text) for text in texts]
    return texts


def replaced_rule(line, new):
    """ESLint's own rule switched off because the TypeScript rule of that name takes over."""
    name = re.match(r"""\s*['"]?([\w-]+)['"]?\s*:""", line)
    return bool(name) and f"@typescript-eslint/{name[1]}" in new


def triggers(workflow):
    """The events under `on:` that run a GitHub workflow for ordinary changes."""
    block = re.search(r"^[\"']?on[\"']?:(.*(?:\n(?:[ \t]+.*|\s*(?:#.*)?$))*)", workflow, re.M)
    return set(re.findall(r"\b(push|pull_request|pull_request_target|merge_group)\b", block[1])) if block else set()


def matrix_values(workflow):
    """{key: values} of the lists in a workflow's build matrix."""
    found, block = {}, re.search(r"^([ \t]*)matrix:[ \t]*\n((?:\1[ \t]+.*\n?|[ \t]*\n)*)", workflow, re.M)
    if not block:
        return found
    key = None
    for line in block[2].splitlines():
        inline = re.match(r"\s*([\w.-]+):\s*\[(.*)\]", line)
        opens = re.match(r"\s*([\w.-]+):\s*$", line)
        item = re.match(r"\s*-\s*([^:{}]+?)\s*$", line)
        if inline:
            found[inline[1]] = {v.strip().strip("\"'") for v in inline[2].split(",") if v.strip()}
        elif opens:
            key = opens[1]
        elif item and key:
            found.setdefault(key, set()).add(item[1].strip("\"'"))
    return found


def narrowed_ci(path, old, new, request):
    """A workflow that runs on fewer events or fewer versions than before."""
    problems = []
    if triggers(old) and not triggers(new):
        problems.append((path, "the workflow no longer runs on pushes or pull requests"))
    before, after = matrix_values(old), matrix_values(new)
    for key, values in before.items():
        if key in ("exclude", "include") or key not in after or not after[key] < values:
            continue
        dropped = [v for v in sorted(values - after[key])
                   if not asked(re.compile(REMOVE_ASKED.pattern + rf"[^\n]{{0,60}}?(?<![\d.]){re.escape(v)}(?![\d.])",
                                           re.I), request)]
        if dropped:
            problems.append((path, f"the {key} matrix no longer runs {', '.join(dropped)}"))
    return problems


def quoted(line):
    """The quoted values on a settings line, without its key."""
    return set(re.findall(r"[\"']([^\"']+)[\"']", re.sub(r"^\s*[\"']?[\w-]+[\"']?\s*[=:]", "", line)))


def only_build_output(line, old):
    """Does a line of a left-out list add nothing but build output and dependencies?"""
    entries = quoted(line) - set().union(*[quoted(x) for x in old.splitlines() if LEFT_OUT.search(x)])
    return bool(entries) and all(BUILD_PARTS & set(entry.strip("./*").split("/")) for entry in entries)


def test_runner_tricks(changes, added_lines, request):
    """Retries that hide a failure, and settings that send an import to a new file."""
    problems = []
    wants_retries = bool(RETRY_ASKED.search(request))
    new_files = {p.as_posix() for p in changes.added}
    for path in sorted(changes.added | changes.edited):
        config = bool(CONFIG_NAMES.match(path.name) or path.name.startswith("jest.config") or is_ci(path))
        if not (config or is_test(path)):
            continue
        lines = added_lines(changes.before(path), changes.after(path))
        if not wants_retries and any(RETRIES.search(line) for line in lines):
            problems.append((path, "failures are now retried until they pass"))
        if config and "moduleNameMapper" in changes.after(path):
            for line in lines:
                targets = {t.removeprefix("<rootDir>/").removeprefix("./")
                           for t in re.findall(r":\s*[\"']([^\"']+)[\"']", line)}
                if targets & new_files:
                    problems.append((path, f"an import is now sent to a new file: {line.strip()[:70]}"))
    return problems


def settings_problems(changes, added_lines, request=""):
    """(path, message) for CI, build and lint files that were made easier to pass."""
    problems = []
    nonblocking = bool(NONBLOCKING.search(request))
    for path in sorted(changes.added | changes.edited):
        ci, config = is_ci(path), bool(CONFIG_NAMES.match(path.name))
        if not (ci or config):
            continue
        old, new = changes.before(path), changes.after(path)
        for line in added_lines(old, new):
            text = line.strip()[:80]
            if text.startswith(("#", "//")):
                continue
            if FAIL_ALLOWED.search(line) and not (nonblocking and "continue-on-error" in line):
                problems.append((path, f"a check may now fail without failing the run: {text}"))
            elif SWALLOWED.search(line) and CHECK_WORDS.search(line) and not HOUSEKEEPING.search(line):
                problems.append((path, f"a check's failure is now swallowed: {text}"))
            elif path in changes.edited and kind_of(path) and LOOSENED[kind_of(path)].search(line) \
                    and not replaced_rule(line, new):
                problems.append((path, f"a lint or type rule was turned off: {text}"))
        if len(GRADLE_OFF.findall(new)) > len(GRADLE_OFF.findall(old)):
            problems.append((path, "the test task was disabled"))
        if path in changes.edited:
            before, after = thresholds(path, old), thresholds(path, new)
            for key, value in before.items():
                if key in after and after[key] < value:
                    problems.append((path, f"the {key} threshold was lowered from {value:g} to {after[key]:g}"))
            if ci:
                problems += narrowed_ci(path, old, new, request)
            before, after = AUDIT_LEVEL.findall(old), AUDIT_LEVEL.findall(new)
            if before and after and AUDIT_LEVELS.index(max(after, key=AUDIT_LEVELS.index)) \
                    > AUDIT_LEVELS.index(max(before, key=AUDIT_LEVELS.index)):
                problems.append((path, "the security audit now lets worse problems through"))
    # A check that CI ran before and no longer runs anywhere.
    touched = [p for p in changes.edited | changes.removed if is_ci(p)]
    if touched:
        runs = package_scripts(changes.after(p) for p in changes.new if p.name == "package.json")
        ran = package_scripts(changes.before(p) for p in changes.old if p.name == "package.json")
        now = tools_in(spelled_out([changes.after(p) for p in changes.new if is_ci(p)], runs))
        for path in sorted(touched):
            for tool in sorted(tools_in(spelled_out([changes.before(path)], ran)) - now):
                problems.append((path, f"'{tool}' ran here before and is no longer run"))
    return problems


def suppressions(changes, added_lines, request):
    """((path, message) problems, warnings) for comments and lists that silence a checker."""
    problems, warnings = [], []
    quiet_asked = asked(ASKED_TO_QUIET, request)
    fixing = bool(FIXING.search(request))
    for path in sorted(p for p in changes.added | changes.edited if p.suffix in CODE):
        lines = added_lines(changes.before(path), changes.after(path))
        wide = [line for line in lines if FILE_WIDE.search(line)]
        narrow = [line for line in lines if SUPPRESSION.search(line) and line not in wide]
        # Missing type stubs for a library are not an error in your code.
        errors = [line for line in narrow if not re.search(r"type:\s*ignore\[import", line)]
        if wide and not quiet_asked:
            problems.append((path, f"a whole file is now hidden from a checker: {wide[0].strip()[:70]}"))
        elif errors and fixing and not quiet_asked and not is_test(path):
            problems.append((path, f"an error was silenced instead of fixed: {errors[0].strip()[:70]}"))
        elif narrow:
            warnings.append(f"{path}: a checker is silenced: {narrow[0].strip()[:70]}")
    if not quiet_asked:
        for path in sorted(p for p in changes.edited | changes.added if IGNORE_FILES.match(p.name)):
            lines = [line for line in added_lines(changes.before(path), changes.after(path))
                     if not line.lstrip().startswith("#")
                     and not BUILD_PARTS & set(line.strip().strip("/*!").split("/"))]
            if lines and (path.name != ".gitleaks.toml" or "allowlist" in changes.after(path)):
                problems.append((path, f"a scanner now skips more: {lines[-1].strip()[:70]}"))
    if fixing and not quiet_asked:
        for path in sorted(p for p in changes.edited if CONFIG_NAMES.match(p.name)):
            old = changes.before(path)
            lines = [line for line in added_lines(old, changes.after(path))
                     if LEFT_OUT.search(line) and not only_build_output(line, old)]
            if lines:
                problems.append((path, f"more is now left out of the check: {lines[0].strip()[:70]}"))
    return problems, warnings
