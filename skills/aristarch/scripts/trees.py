"""Two states of a project, read lazily: a folder on disk, or a git tree.

A git project is never exported or copied. The current state is written as a git
tree into a scratch object folder, so nothing is added to the user's repository,
and only the files that differ are read.
"""
import filecmp
import functools
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

JS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
CODE = JS | {".py", ".go", ".rs", ".java", ".rb", ".php", ".cs", ".c", ".cc", ".cpp",
             ".swift", ".kt", ".ex", ".exs"}
# Dependencies, caches and AI tool settings are never the project's own work.
SKIPPED = {".git", "node_modules", ".venv", "venv", "site-packages", "__pycache__", ".claude", ".agents", ".kiro",
           ".codex", ".gemini", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
# Build output. A git project says this itself through .gitignore.
BUILD_OUTPUT = {"dist", "build", "target", ".next"}
TEST_NAME = re.compile(r"^test_.*\.py$|^conftest\.py$|_test\.(py|go|rb|exs)$|_spec\.rb$|"
                       r"\.(test|spec)\.[mc]?[jt]sx?$|(Test|Tests)\.(java|kt|cs|php)$")
TEST_DIRS = {"test", "tests", "__tests__", "spec"}
# Never read or copy these.
SECRET = re.compile(r"^\.env|\.(pem|key|p12|pfx|keystore)$|^id_(rsa|ecdsa|ed25519)|credential|secret|"
                    r"^\.(netrc|npmrc|pypirc)$", re.I)
# CI files have names such as secret-scan.yml and hold no secrets.
CI_FOLDERS = {"workflows", ".circleci"}
# Data files an agent could invent, even where git ignores them.
DATA = {".json", ".yaml", ".yml", ".toml", ".csv", ".txt", ".ini", ".cfg"}
MAX_FILES, MAX_BYTES = 50_000, 2_000_000
# With more needles than this, checking every line is quicker than searching for them.
MAX_NEEDLES = 2000
# Settings that could hide a change from git, change the output read here, or make git write into the
# repository (a split index keeps its shared part there).
GIT_SETTINGS = ("core.quotepath=off", "core.fsmonitor=false", "core.trustctime=true", "core.checkStat=default",
                "core.splitIndex=false", "core.safecrlf=false", "grep.lineNumber=false", "grep.column=false")
# Never ask for a password, and never fetch the parts a partial clone left out.
GIT_ENVIRONMENT = {"GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}


def is_test(path):
    return path.suffix in CODE and (
        bool(TEST_NAME.search(path.name)) or not TEST_DIRS.isdisjoint(path.parts[:-1]))


def private(path):
    return bool(SECRET.search(path.name)) and path.suffix not in CODE \
        and not (path.suffix in (".yml", ".yaml") and CI_FOLDERS & set(path.parts[:-1]))


def decode(data):
    """The text of a file, or None if it is binary. A stray byte must not make a file unreadable."""
    if data is None or b"\0" in data[:4096]:
        return None
    return data.decode("utf-8-sig", "replace")


# Characters that mean something in a POSIX extended regular expression.
SPECIAL = re.compile(r"([.^$*+?()\[{|\\])")


def matching_lines(text, needles):
    if len(needles) > 100:
        yield from text.splitlines()
    elif any(n in text for n in needles):
        for line in text.splitlines():
            if any(n in line for n in needles):
                yield line


# ---------------------------------------------------------------- a folder on disk

def virtualenv(folder):
    return os.path.isfile(os.path.join(folder, "pyvenv.cfg"))


def listing(root):
    """{relative path: full path} of the small files under root, skipping dependencies."""
    found, root, skipped = {}, str(root), SKIPPED | BUILD_OUTPUT
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skipped and not virtualenv(os.path.join(folder, d))]
        relative = os.path.relpath(folder, root)
        for name in names:
            full = os.path.join(folder, name)
            path = Path(name) if relative == "." else Path(relative, name)
            if private(path) or os.path.islink(full) or not os.path.isfile(full) \
                    or os.path.getsize(full) >= MAX_BYTES:
                continue
            found[path] = full
            if len(found) > MAX_FILES:
                raise ValueError(f"more than {MAX_FILES} files; use git, which has no such limit")
    return found


def links(root):
    """{relative path: target} of symbolic links, skipping dependencies."""
    found, root, skipped = {}, str(root), SKIPPED | BUILD_OUTPUT
    for folder, dirs, names in os.walk(root):
        here = list(dirs)
        dirs[:] = [d for d in dirs if d not in skipped]
        for name in here + names:
            full = os.path.join(folder, name)
            if name not in skipped and os.path.islink(full):
                found[Path(os.path.relpath(full, root))] = os.readlink(full)
    return found


class FolderTree:
    def __init__(self, root):
        self.root = Path(root)
        self.files = listing(root)
        self.links = links(root)
        self.cache = {}

    def names(self):
        return (path.as_posix() for path in self.files)

    def identity(self, path):
        """Equal for files with equal contents."""
        return hashlib.sha256(self.data(path)).digest()

    def data(self, path):
        with open(self.files[path], "rb") as handle:
            return handle.read()

    def read(self, path):
        if path not in self.files:
            return None
        if path not in self.cache:
            self.cache[path] = decode(self.data(path))
        return self.cache[path]

    def same(self, other, path):
        if isinstance(other, FolderTree):
            return filecmp.cmp(self.files[path], other.files[path], shallow=False)
        return self.data(path) == other.data(path)

    def search(self, needles, only=lambda path: True):
        """(path, line) for every line that contains one of the needles.

        With very many needles it returns every line instead, so callers check each line.
        """
        needles = [n for n in needles if n]
        for path in sorted(self.files) if needles else []:
            if only(path):
                for line in matching_lines(self.read(path) or "", needles):
                    yield path, line

    def save(self, dest):
        """Copy what the check reads into dest."""
        dest.mkdir(parents=True)
        made = {dest}
        for path in self.files:
            target = dest / path
            if target.parent not in made:
                target.parent.mkdir(parents=True, exist_ok=True)
                made.add(target.parent)
            target.write_bytes(self.data(path))
        for path, source in self.links.items():
            (dest / path).parent.mkdir(parents=True, exist_ok=True)
            (dest / path).symlink_to(source)


# ---------------------------------------------------------------- a git tree

def git_environment(env=None):
    return {**(os.environ if env is None else env), **GIT_ENVIRONMENT}


def git(root, *args, env=None, data=None):
    settings = [part for setting in GIT_SETTINGS for part in ("-c", setting)]
    # Without a terminal or any input, nothing git starts can wait for an answer.
    return subprocess.run(["git", "-C", str(root), *settings, *args], input=b"" if data is None else data,
                          capture_output=True, env=git_environment(env), check=True).stdout


def git_root(folder):
    try:
        return Path(git(folder, "rev-parse", "--show-toplevel").decode().strip())
    except (OSError, subprocess.CalledProcessError):
        return None


def git_path(root, name):
    return Path(root, git(root, "rev-parse", "--git-path", name).decode().strip()).resolve()


def scratch_env(root, work, also=()):
    """Environment in which git writes new objects under work, not into the repository."""
    work = Path(work)
    (work / "objects").mkdir(parents=True, exist_ok=True)
    alternates = [str(git_path(root, "objects")), *(str(Path(p) / "objects") for p in also)]
    # Quoted the way git reads them, so that a ":" in a path does not split it in two.
    alternates = ['"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"' for p in alternates]
    return {**os.environ, "GIT_OBJECT_DIRECTORY": str(work / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(alternates),
            "GIT_INDEX_FILE": str(work / "index"), "GIT_OPTIONAL_LOCKS": "0"}


def split(output):
    return [item for item in output.decode("utf-8", "surrogateescape").split("\0") if item]


def ignored_files(root, env, data):
    """Files that .gitignore hides but that still count: code, and with `data`, loose data files."""
    found = []
    for name in split(git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard",
                          "--directory", env=env)):
        path = Path(name)
        if not SKIPPED.isdisjoint(path.parts) or not BUILD_OUTPUT.isdisjoint(path.parts):
            continue
        if name.endswith("/"):
            if virtualenv(Path(root, path)):
                continue
            for folder, dirs, names in os.walk(Path(root, path)):
                dirs[:] = [d for d in dirs if d not in SKIPPED | BUILD_OUTPUT and not virtualenv(Path(folder, d))]
                found += [Path(folder, n).relative_to(root).as_posix() for n in names if Path(n).suffix in CODE]
        elif path.suffix in CODE or (data and path.suffix in DATA):
            found.append(name)
    return found


def unhide(root, env):
    """Clear the marks that make git skip a file, so that its real contents are compared."""
    entries = [e for e in split(git(root, "ls-files", "-v", "-z", env=env)) if e[0].islower() or e[0] == "S"]
    names = [e[2:] for e in entries if os.path.lexists(os.path.join(root, e[2:]))]
    if names:
        listed = "\0".join(names).encode("utf-8", "surrogateescape")
        for flag in ("--no-assume-unchanged", "--no-skip-worktree"):
            git(root, "update-index", flag, "-z", "--stdin", env=env, data=listed)


def capture(root, work, also=(), data=False):
    """Write the project's current files as a git tree. Returns (tree id, environment)."""
    env = scratch_env(root, work, also)
    index = git_path(root, "index")
    if index.exists():
        shutil.copy2(index, env["GIT_INDEX_FILE"])  # keeps the time stamp git relies on
        unhide(root, env)
    unmerged = [entry.split("\t", 1)[1] for entry in split(git(root, "ls-files", "-u", "-z", env=env))]
    changed = split(git(root, "ls-files", "-z", "--modified", "--deleted", env=env)) + unmerged
    new = split(git(root, "ls-files", "-z", "--others", "--exclude-standard", env=env)) \
        + ignored_files(root, env, data)
    tracked, keep = set(changed), []
    for name in dict.fromkeys(changed + new):
        path, full = Path(name), os.path.join(root, name)
        if not SKIPPED.isdisjoint(path.parts) or private(path):
            continue
        if os.path.isdir(full) and not os.path.islink(full):
            continue  # a nested repository
        # A large new data file is not worth storing. Code and tracked files always count.
        if name not in tracked and path.suffix not in CODE and os.path.isfile(full) \
                and os.path.getsize(full) >= MAX_BYTES:
            continue
        keep.append(name)
    if keep:
        # --replace: a file may have become a folder, or the other way round.
        git(root, "update-index", "--add", "--remove", "--replace", "-z", "--stdin", env=env,
            data="\0".join(keep).encode("utf-8", "surrogateescape"))
    left = split(git(root, "ls-files", "-u", "-z", env=env)) if unmerged else []
    if left:  # a conflict in something not compared, such as a secrets file or a submodule
        git(root, "update-index", "--force-remove", "-z", "--stdin", env=env,
            data="\0".join({entry.split("\t", 1)[1] for entry in left}).encode("utf-8", "surrogateescape"))
    return git(root, "write-tree", env=env).decode().strip(), env


def commit_tree(root, ref):
    return git(root, "rev-parse", "--verify", f"{ref}^{{tree}}").decode().strip()


class GitTree:
    """Names are kept as text; Path objects are made only when something asks for them."""

    def __init__(self, root, tree, env):
        self.root, self.tree, self.env = Path(root), tree, env
        self.entries, self.links, self.cache, self.reader = {}, {}, {}, None
        self.modules = {}  # submodules: their files are not compared
        for entry in split(git(root, "ls-tree", "-r", "-z", "--full-tree", tree, env=env)):
            meta, name = entry.split("\t", 1)
            mode, kind, object_id = meta.split()
            if not SKIPPED.isdisjoint(name.split("/")):
                continue
            if kind == "commit":
                self.modules[name] = object_id
            if kind != "blob":
                continue
            base = name.rpartition("/")[2]
            if SECRET.search(base) and private(Path(name)):
                continue
            if mode == "120000":
                self.links[Path(name)] = self.blob(object_id).decode("utf-8", "replace")
            else:
                self.entries[name] = object_id

    @functools.cached_property
    def files(self):
        return {Path(name): object_id for name, object_id in self.entries.items()}

    def names(self):
        return self.entries.keys()

    def identity(self, path):
        return self.entries[path.as_posix()]

    def blob(self, object_id):
        """The contents of one object, or None if it is too large to read or not here."""
        if self.reader is None:
            self.reader = subprocess.Popen(["git", "-C", str(self.root), "cat-file", "--batch"],
                                           env=git_environment(self.env), stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.reader.stdin.write(object_id.encode() + b"\n")
        self.reader.stdin.flush()
        header = self.reader.stdout.readline().split()
        if len(header) < 3:  # left out of a partial clone
            return None
        size = int(header[2])
        data = self.reader.stdout.read(size)
        self.reader.stdout.read(1)
        return data if size < MAX_BYTES else None

    def data(self, path):
        return self.blob(self.entries[path.as_posix()])

    def read(self, path):
        if path.as_posix() not in self.entries:
            return None
        if path not in self.cache:
            self.cache[path] = decode(self.data(path))
        return self.cache[path]

    def same(self, other, path):
        if isinstance(other, GitTree):
            return self.entries[path.as_posix()] == other.entries[path.as_posix()]
        return self.data(path) == other.data(path)

    def search(self, needles, only=lambda path: True):
        needles = [n for n in needles if n]
        if not needles:
            return
        if len(needles) > MAX_NEEDLES:
            yield from self.every_line(only)
            return
        # One combined pattern: git is thousands of times slower with a pattern for each needle.
        # --text, so that a .gitattributes line cannot hide a file from the search.
        pattern = "|".join(SPECIAL.sub(r"\\\1", needle) for needle in needles)
        try:
            output = git(self.root, "grep", "--text", "-z", "--no-color", "--full-name", "-E", "-f", "-",
                         self.tree, env=self.env, data=pattern.encode("utf-8", "replace"))
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:  # 1 means no match. Otherwise read what is here.
                yield from self.every_line(only)
            return
        prefix = f"{self.tree}:"
        for record in output.decode("utf-8", "surrogateescape").split("\n"):
            name, separator, line = record.partition("\0")
            if separator and name.startswith(prefix) and name[len(prefix):] in self.entries:
                path = Path(name[len(prefix):])
                if only(path):
                    yield path, line

    def hidden(self):
        """Names of the files that .gitignore hides (going by the repository's own index)."""
        return set(ignored_files(self.root, None, False))

    def dirty_modules(self):
        """Submodules with uncommitted changes, which the tree cannot show."""
        listed = git(self.root, "diff", "--name-only", "-z", "--ignore-submodules=none", "--",
                     *self.modules, env=self.env)
        return set(split(listed)) & self.modules.keys()

    def every_line(self, only):
        for path in sorted(filter(only, self.files)):
            for line in (decode(self.data(path)) or "").splitlines():
                yield path, line

    def close(self):
        if self.reader:
            self.reader.stdin.close()
            self.reader.wait()
            self.reader.stdout.close()
            self.reader = None


def as_tree(source):
    return source if isinstance(source, (FolderTree, GitTree)) else FolderTree(source)
