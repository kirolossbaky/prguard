"""Shared context and per-agent context budgets.

The coordinator builds one bundle of facts about the change (diff, head
sources, a symbol index of the repository, the test map) and then hands each
specialist agent a scoped slice: only the files its rules apply to, trimmed to
the changed regions, under a hard character budget. What got trimmed is logged
so a reviewer can see what an agent did not see.
"""
import ast
import fnmatch
import os

from . import diffparse

MAX_INDEX_FILE_BYTES = 400_000
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "build",
             "dist", ".tox", ".mypy_cache", ".pytest_cache", "site-packages"}
TEST_HINTS = ("test_", "_test", "/tests/", "/testing/")


def is_test_path(path):
    p = "/" + path.replace(os.sep, "/")
    name = os.path.basename(path)
    return name.startswith("test_") or name.endswith("_test.py") or "/tests/" in p or "/test/" in p


def iter_py_files(root, limit=3000):
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            yield rel, full
            count += 1
            if count >= limit:
                return


class RepoIndex:
    """Symbols and tests across the head tree, built once and shared."""

    def __init__(self):
        self.files = []
        self.test_files = []
        self.symbols = {}        # symbol name -> [paths]
        self.test_identifiers = set()
        self.parse_errors = []

    def build(self, tree):
        for rel, full in iter_py_files(tree):
            self.files.append(rel)
            if is_test_path(rel):
                self.test_files.append(rel)
            try:
                if os.path.getsize(full) > MAX_INDEX_FILE_BYTES:
                    continue
                with open(full, "r", encoding="utf-8", errors="replace") as fh:
                    source = fh.read()
                module = ast.parse(source, filename=rel)
            except (SyntaxError, OSError, ValueError) as exc:
                self.parse_errors.append((rel, str(exc)))
                continue
            for node in ast.walk(module):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self.symbols.setdefault(node.name, []).append(rel)
                if isinstance(node, ast.Name):
                    if is_test_path(rel):
                        self.test_identifiers.add(node.id)
                if isinstance(node, ast.Attribute):
                    if is_test_path(rel):
                        self.test_identifiers.add(node.attr)
            for node in module.body:
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        if is_test_path(rel):
                            self.test_identifiers.add(alias.name)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if is_test_path(rel):
                            self.test_identifiers.add(alias.name.split(".")[-1])
        return self

    def referenced_in_tests(self, symbol):
        return symbol in self.test_identifiers

    def test_files_for(self, path):
        """Best-effort mapping from a source file to the tests that cover it."""
        module = path[:-3].replace("/", ".") if path.endswith(".py") else path
        stem = os.path.basename(path)[:-3] if path.endswith(".py") else path
        hits = []
        for t in self.test_files:
            tname = os.path.basename(t)
            if stem and (stem in tname or tname.endswith("test_%s.py" % stem)):
                hits.append(t)
                continue
            try:
                with open(os.path.join(self.tree, t), "r", encoding="utf-8", errors="replace") as fh:
                    head = fh.read(4000)
            except OSError:
                continue
            if module and module in head:
                hits.append(t)
        return hits


class ContextBundle:
    def __init__(self, repo, base_sha, head_sha, diff, tree, sources, index, config=None):
        self.repo = repo
        self.base_sha = base_sha
        self.head_sha = head_sha
        self.diff = diff
        self.tree = tree
        self.sources = sources          # path -> head source for changed files
        self.index = index
        self.config = config or {}

    def changed_paths(self):
        return [f.path for f in self.diff.files]

    def source_of(self, path):
        return self.sources.get(path, "")

    def exists_at_head(self, path):
        return os.path.exists(os.path.join(self.tree, path))


class ContextSlice:
    """What one agent is allowed to look at, plus what was withheld."""

    def __init__(self, agent, files, diff, index, budget_chars):
        self.agent = agent
        self.files = files              # path -> source (possibly trimmed)
        self.diff = diff
        self.index = index
        self.budget_chars = budget_chars
        self.trimmed = []
        self.dropped = []

    @property
    def used_chars(self):
        return sum(len(s) for s in self.files.values())

    @property
    def budget_note(self):
        return {
            "budget_chars": self.budget_chars,
            "used_chars": self.used_chars,
            "trimmed": list(self.trimmed),
            "dropped": list(self.dropped),
        }


def build_slice(bundle, agent, budget_chars=240_000, hunk_pad=25):
    files = {}
    trimmed = []
    dropped = []
    candidates = []
    for fd in bundle.diff.files:
        if fd.status == "deleted":
            continue
        if not agent.wants(fd.path):
            dropped.append(fd.path)
            continue
        src = bundle.source_of(fd.path)
        if src is None:
            dropped.append(fd.path)
            continue
        candidates.append((fd, src))
    total = sum(len(src) for _, src in candidates)
    mode = "full"
    if total > budget_chars:
        mode = "hunks"
    for fd, src in candidates:
        if mode == "full":
            files[fd.path] = src
            continue
        lines = src.splitlines(keepends=True)
        keep = set()
        for start, end in fd.hunk_ranges():
            lo, hi = max(1, start - hunk_pad), min(len(lines), end + hunk_pad)
            keep.update(range(lo, hi + 1))
        if not keep:
            keep = set(range(1, min(len(lines), 200) + 1))
        out = []
        prev = None
        for n in sorted(keep):
            if prev is not None and n != prev + 1:
                out.append("... [%d lines elided by context budget] ...\n" % (n - prev - 1))
            out.append(lines[n - 1])
            prev = n
        files[fd.path] = "".join(out)
        trimmed.append(fd.path)
    # hard cap: drop the largest files that are not in the diff hunk set last
    while sum(len(s) for s in files.values()) > budget_chars * 2 and len(files) > 1:
        victim = max(files, key=lambda p: len(files[p]))
        files.pop(victim)
        dropped.append(victim)
    sl = ContextSlice(agent.name, files, bundle.diff, bundle.index, budget_chars)
    sl.trimmed = trimmed
    sl.dropped = dropped
    sl.mode = mode
    return sl
