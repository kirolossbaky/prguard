"""Test-coverage reviewer: is the change actually exercised by tests?"""
import ast
import re

from ..context import is_test_path
from .base import Agent, Finding

TEST_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+(test_\w+)")
SKIP_HINTS = ("pytest.mark.skip", "unittest.skip", "mark.skipIf", "pytest.skip(", "skipTest(")


class CoverageAgent(Agent):
    name = "coverage"
    category = "coverage"
    description = "untested new code, deleted tests, skipped tests, stale test files"
    include_tests = True
    budget_chars = 120_000

    def wants(self, path):
        return path.endswith(".py")

    def review(self, ctx):
        out = []
        index = ctx.index
        by_path = ctx.diff.by_path()
        changed_tests = [p for p in by_path if is_test_path(p)]
        for path, fd in sorted(by_path.items()):
            if is_test_path(path):
                out.extend(self._test_file_checks(path, fd))
                continue
            source = ctx.files.get(path)
            if source is None:
                continue
            if fd.status == "added":
                out.extend(self._new_module_checks(path, source, index))
                continue
            out.extend(self._changed_source_checks(path, source, fd, index, changed_tests))
        return out

    def _new_module_checks(self, path, source, index):
        out = []
        module = _parse(source)
        if module is None:
            return out
        symbols = [(n.name, n.lineno) for n in module.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        referenced = [s for s, _ in symbols if index.referenced_in_tests(s)]
        if not referenced:
            out.append(Finding(
                agent=self.name, rule="cov-new-module-untested", category="coverage",
                severity="high", path=path, line=1,
                title="New module has no tests",
                message="%d new top-level symbol(s) in %s are referenced by no test in the repository."
                        % (len(symbols), path),
                evidence="new file, %d symbols, 0 referenced from %d test files"
                         % (len(symbols), len(index.test_files)),
                suggestion="Add a test module that imports and exercises the new code.",
                confidence=0.85, data={"symbols": [s for s, _ in symbols][:20]},
            ))
            return out
        for name, lineno in symbols:
            if name not in referenced:
                out.append(self._untested(path, lineno, name, "new file"))
        return out

    def _changed_source_checks(self, path, source, fd, index, changed_tests):
        out = []
        module = _parse(source)
        if module is None:
            return out
        added = set(fd.added_lines)
        for node in module.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            span = set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
            if not (added & span):
                continue
            if node.lineno in added and not index.referenced_in_tests(node.name):
                out.append(self._untested(path, node.lineno, node.name, "new symbol in changed file"))
        if changed_tests:
            return out
        touched = [n.name for n in module.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   and added & set(range(n.lineno, (n.end_lineno or n.lineno) + 1))]
        if touched:
            line = min(added) if added else 1
            out.append(Finding(
                agent=self.name, rule="cov-changed-symbol-tests-untouched", category="coverage",
                severity="low", path=path, line=line,
                title="Behaviour changed with no test change",
                message="%s changed but no test file changed in this change set."
                        % ", ".join(touched[:5]),
                evidence="changed symbols: %s; test files in diff: none" % ", ".join(touched[:5]),
                suggestion="Add or update a test that pins the new behaviour.",
                confidence=0.55, data={"symbols": touched[:10]},
            ))
        return out

    def _test_file_checks(self, path, fd):
        out = []
        for lineno, text in sorted(fd.removed_lines.items()):
            m = TEST_DEF_RE.match(text)
            if m:
                out.append(Finding(
                    agent=self.name, rule="cov-test-deleted", category="coverage",
                    severity="high", path=path, line=lineno,
                    title="Test removed",
                    message="Test %s is deleted in this change, which removes the only guard on that behaviour."
                            % m.group(1),
                    evidence=text.strip()[:200],
                    suggestion="Restore the test or state why the behaviour no longer exists.",
                    confidence=0.8,
                ))
        for lineno, text in sorted(fd.added_lines.items()):
            if any(h in text for h in SKIP_HINTS):
                out.append(Finding(
                    agent=self.name, rule="cov-test-skipped", category="coverage",
                    severity="medium", path=path, line=lineno,
                    title="Test skipped",
                    message="A skipped test still reports green while checking nothing.",
                    evidence=text.strip()[:200],
                    suggestion="Fix or delete the test instead of skipping it.",
                    confidence=0.75,
                ))
        return out

    def _untested(self, path, lineno, name, why):
        return Finding(
            agent=self.name, rule="cov-symbol-untested", category="coverage",
            severity="medium", path=path, line=lineno,
            title="New symbol is not exercised by any test",
            message="%s (%s) appears in no test file." % (name, why),
            evidence="symbol: %s" % name,
            suggestion="Add a test that calls %s, including the failure path." % name,
            confidence=0.7, data={"symbol": name},
        )


def _parse(source):
    try:
        return ast.parse(source)
    except SyntaxError:
        return None
