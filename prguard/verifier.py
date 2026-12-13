"""Verifier: re-check every finding against the real source, drop false positives.

The specialists are pattern matchers and they over-report. The verifier is the
step that decides what is actually true, using the exported head tree (the same
bytes the sandbox runs) rather than anything an agent remembered:

  1. suppression       - an explicit '# prguard: ignore' wins
  2. source presence   - the file and line must still exist at head
  3. code, not prose   - the match must be executable code, not a comment or
                         a docstring example (kills the classic false positive)
  4. rule probe        - rule-specific re-derivation (is that collection a set?
                         do both loops really walk the same thing? is that hash
                         protecting a credential or keying a cache?)
  5. in the change     - a line outside the diff is downgraded, not blamed
  6. dedupe            - two agents reporting the same line and title collapse
"""
import ast
import io
import re
import tokenize

from .agents.base import SEVERITY_WEIGHT

SECRET_RULES = {"sec-hardcoded-secret", "sec-inline-api-key"}

PLACEHOLDER_HINTS = (
    "example", "changeme", "change_me", "dummy", "fake", "placeholder", "xxxx",
    "your_", "your-", "sample", "redacted", "not-a-real", "notreal", "hunter2",
    "secret-here", "password123", "todo", "none", "<", ">",
)


class Verifier:
    def __init__(self, bundle, config=None):
        self.bundle = bundle
        self.config = config or {}
        self._lex_cache = {}
        self._ast = {}

    # --- public ----------------------------------------------------------
    def verify(self, findings):
        kept, verdicts, seen = [], [], {}
        for finding in findings:
            decision, reason, severity = self._check(finding, seen)
            verdicts.append({
                "finding_id": finding.id,
                "agent": finding.agent,
                "rule": finding.rule,
                "title": finding.title,
                "path": finding.path,
                "line": finding.line,
                "decision": decision,
                "reason": reason,
                "severity_before": finding.severity,
                "severity_after": severity,
                "confidence": round(finding.confidence, 2),
            })
            if decision in ("keep", "downgrade"):
                finding.severity = severity
                kept.append(finding)
        kept.sort(key=_score, reverse=True)
        return kept, verdicts

    # --- checks ----------------------------------------------------------
    def _check(self, f, seen):
        source = self.bundle.sources.get(f.path)
        if source is None:
            if not self.bundle.exists_at_head(f.path):
                return ("drop", "file does not exist at head", None)
            return ("drop", "file is not part of this change", None)
        lines = source.splitlines()
        if f.line < 1 or f.line > len(lines):
            return ("drop", "line number is outside the file", None)
        line_text = lines[f.line - 1]
        if self._suppressed(lines, f.line):
            return ("drop", "suppressed by a '# prguard: ignore' comment", None)
        if f.pattern:
            flags = f.data.get("flags", 0) or 0
            if not re.search(f.pattern, line_text, flags):
                return ("drop", "the flagged text is no longer on this line", None)
            col = f.data.get("col", 0) or 0
            if self._in_noncode(f.path, source, f.line, col, f.rule):
                return ("drop", "match sits inside a comment or string literal "
                                "(documentation or an example), not executable code", None)
        key = (f.path, f.line, f.category)
        if key in seen:
            return ("drop", "duplicate: the %s agent already reported this line in the "
                            "same category" % seen[key], None)
        seen[key] = f.agent
        probe = self._probe(f, source, lines)
        if probe:
            return probe
        fd = self.bundle.diff.by_path().get(f.path)
        if fd is None:
            return ("drop", "file is not part of this change", None)
        if f.line not in fd.added_lines:
            if f.line in fd.context_lines:
                return ("downgrade", "pre-existing line shown as context, not introduced "
                                     "by this change", "low")
            return ("drop", "line is outside the changed hunks", None)
        f.confidence = min(0.95, f.confidence + 0.05)
        return ("keep", "confirmed against head source and inside the change", f.severity)

    def _probe(self, f, source, lines):
        if f.rule in ("sec-hardcoded-secret", "sec-inline-api-key"):
            value = (f.data.get("value") or "").strip()
            if value and self._looks_like_placeholder(value):
                return ("drop", "value '%s' is a placeholder, not a credential" % value[:24], None)
            if f.rule == "sec-hardcoded-secret" and value and len(set(value)) < 5:
                return ("drop", "value has too little variety to be a real key", None)
            return None
        if f.rule == "perf-membership-in-loop":
            coll = f.data.get("collection")
            kind = self._resolve_collection(f.path, source, coll)
            if kind in ("set", "frozenset", "dict"):
                return ("drop", "'%s' is a %s built once, so the lookup is O(1) "
                                "and the loop is not quadratic" % (coll, kind), None)
            if kind == "list":
                return None
            return None
        if f.rule == "perf-quadratic-nested-loop":
            if not self._confirm_same_iterable(f.path, source, f.line, f.data.get("iter")):
                return ("drop", "could not re-derive two loops over the same collection "
                                "from the source", None)
            return None
        if f.rule in ("sec-weak-hash", "sec-weak-hash-ast"):
            fn = self._enclosing_name(f.path, source, f.line) or ""
            if any(word in fn.lower() for word in ("cache", "bucket", "checksum", "shard")):
                return ("downgrade", "used by %s() to key a cache, not to protect a credential: "
                                     "a collision is a correctness risk, not a breach" % fn, "low")
            return None
        if f.rule == "qual-mutable-default":
            if not self._mutable_default_at(f.path, source, f.line):
                return ("drop", "no mutable default at this line in the source", None)
            return None
        if f.rule == "cov-symbol-untested":
            symbol = f.data.get("symbol")
            if symbol and self.bundle.index.referenced_in_tests(symbol):
                return ("drop", "%s is referenced by a test file" % symbol, None)
            return None
        return None

    # --- helpers ---------------------------------------------------------
    def _suppressed(self, lines, line):
        for n in (line, line - 1):
            if 1 <= n <= len(lines) and "prguard: ignore" in lines[n - 1]:
                return True
        return False

    def _in_noncode(self, path, source, line, col, rule):
        """Comments and docstrings never execute. An ordinary string literal is
        still evidence for a secret rule, but for every other rule a pattern
        found inside quotes is quoted text, not code."""
        lex = self._lex_cache.get(path)
        if lex is None:
            lex = _lex(source)
            self._lex_cache[path] = lex
        comments, strings, doc_rows = lex
        for (row, start, end) in comments:
            if row == line and start <= col < max(end, start + 1):
                return True
        for (row, start, end) in strings:
            if row == line and start <= col < max(end, start + 1):
                if line in doc_rows:
                    return True
                return rule not in SECRET_RULES
        return False

    def _module(self, path, source):
        if path not in self._ast:
            try:
                self._ast[path] = ast.parse(source, filename=path)
            except SyntaxError:
                self._ast[path] = None
        return self._ast[path]

    def _resolve_collection(self, path, source, name):
        if not name:
            return None
        module = self._module(path, source)
        if module is None:
            return None
        kind = None
        for node in ast.walk(module):
            targets = []
            value = None
            if isinstance(node, ast.Assign):
                targets = [t for t in node.targets if isinstance(t, ast.Name)]
                value = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets = [node.target]
                value = node.value
            if not any(t.id == name for t in targets) or value is None:
                continue
            kind = _value_kind(value) or kind
        if kind is None:
            kind = self._param_default_kind(module, name)
        return kind

    def _param_default_kind(self, module, name):
        """A collection passed in with a literal default is still that type."""
        for node in ast.walk(module):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            args = node.args
            if args.defaults:
                paired = zip(args.args[-len(args.defaults):], args.defaults)
                for arg, default in paired:
                    if arg.arg == name:
                        kind = _value_kind(default)
                        if kind:
                            return kind
            for arg, default in zip(args.kwonlyargs, args.kw_defaults):
                if default is not None and arg.arg == name:
                    kind = _value_kind(default)
                    if kind:
                        return kind
        return None

    def _confirm_same_iterable(self, path, source, line, iter_name):
        module = self._module(path, source)
        if module is None or not iter_name:
            return False
        for outer in ast.walk(module):
            if not isinstance(outer, ast.For):
                continue
            if outer.lineno > line or (outer.end_lineno or outer.lineno) < line:
                continue
            outer_name = _iter_name(outer.iter)
            if outer_name != iter_name:
                continue
            for inner in ast.walk(outer):
                if isinstance(inner, ast.For) and _iter_name(inner.iter) == iter_name:
                    return True
        return False

    def _enclosing_name(self, path, source, line):
        module = self._module(path, source)
        if module is None:
            return None
        for node in ast.walk(module):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.lineno <= line <= (node.end_lineno or node.lineno):
                    return node.name
        return None

    def _mutable_default_at(self, path, source, line):
        module = self._module(path, source)
        if module is None:
            return False
        for fn in ast.walk(module):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
            for default in defaults:
                if getattr(default, "lineno", None) != line:
                    continue
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    return True
                if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) \
                        and default.func.id in ("list", "dict", "set"):
                    return True
        return False

    def _looks_like_placeholder(self, value):
        low = value.lower()
        return any(h in low for h in PLACEHOLDER_HINTS)


def _score(finding):
    return SEVERITY_WEIGHT.get(finding.severity, 10) * finding.confidence


def _lex(source):
    """Comment spans, string spans and the rows that hold a docstring."""
    comments, strings = [], []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        tokens = []
    for tok in tokens:
        if tok.type not in (tokenize.COMMENT, tokenize.STRING):
            continue
        (sr, sc), (er, ec) = tok.start, tok.end
        bucket = comments if tok.type == tokenize.COMMENT else strings
        for row in range(sr, er + 1):
            if row == sr and row == er:
                bucket.append((row, sc, ec))
            elif row == sr:
                bucket.append((row, sc, 10 ** 6))
            elif row == er:
                bucket.append((row, 0, ec))
            else:
                bucket.append((row, 0, 10 ** 6))
    return comments, strings, _docstring_rows(source)


def _docstring_rows(source):
    rows = set()
    try:
        module = ast.parse(source)
    except SyntaxError:
        return rows
    for node in ast.walk(module):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            rows.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return rows


def _value_kind(node):
    if isinstance(node, ast.Set):
        return "set"
    if isinstance(node, ast.Dict):
        return "dict"
    if isinstance(node, ast.List):
        return "list"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == "frozenset":
            return "frozenset"
        if node.func.id == "set":
            return "set"
        if node.func.id == "dict":
            return "dict"
        if node.func.id == "list":
            return "list"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("keys", "values"):
        return "dict"
    return None


def _iter_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        if node.args:
            inner = _iter_name(node.args[0])
            if inner:
                return inner
        return _iter_name(node.func)
    return None


def gate_decision(kept, regression, config=None, agent_errors=None):
    """What blocks the commit, what is only a warning."""
    config = config or {}
    block_on = set(config.get("block_on", ["critical"]))
    reasons = []
    for finding in kept:
        if finding.severity in block_on:
            reasons.append("%s %s at %s:%d (%s)"
                           % (finding.severity, finding.title, finding.path, finding.line, finding.rule))
    if regression.get("newly_failing"):
        reasons.append("%d test(s) that passed on the baseline now fail" % len(regression["newly_failing"]))
    if regression.get("status") == "error":
        reasons.append("sandbox could not run the suite: %s" % regression.get("error"))
    for err in (agent_errors or []):
        reasons.append("the %s agent could not complete its review (%s)" % (err.get("name"), err.get("error")))
    if regression.get("removed_tests") and config.get("block_on_removed_tests", True):
        reasons.append("%d test(s) no longer run" % len(regression["removed_tests"]))
    warnings = []
    for finding in kept:
        if finding.severity in ("high", "medium") and finding.severity not in block_on:
            warnings.append("%s %s at %s:%d" % (finding.severity, finding.title, finding.path, finding.line))
    return {
        "blocked": bool(reasons),
        "reasons": reasons,
        "warnings": warnings,
        "counts": {
            "critical": sum(1 for f in kept if f.severity == "critical"),
            "high": sum(1 for f in kept if f.severity == "high"),
            "medium": sum(1 for f in kept if f.severity == "medium"),
            "low": sum(1 for f in kept if f.severity == "low"),
        },
    }
