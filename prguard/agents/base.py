"""Finding model, rule model and the shared agent loop."""
import ast
import fnmatch
import hashlib
import re
from dataclasses import dataclass, field

from ..context import is_test_path

SEVERITY_WEIGHT = {"critical": 100, "high": 60, "medium": 25, "low": 8}


@dataclass
class Finding:
    agent: str
    rule: str
    category: str
    severity: str
    path: str
    line: int
    title: str
    message: str
    evidence: str = ""
    suggestion: str = ""
    confidence: float = 0.8
    pattern: str = ""
    data: dict = field(default_factory=dict)
    id: str = ""

    def __post_init__(self):
        if not self.id:
            raw = "%s|%s|%s|%s" % (self.agent, self.rule, self.path, self.line)
            self.id = "f-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]

    def to_dict(self):
        return {
            "id": self.id, "agent": self.agent, "rule": self.rule,
            "category": self.category, "severity": self.severity,
            "path": self.path, "line": self.line, "title": self.title,
            "message": self.message, "evidence": self.evidence,
            "suggestion": self.suggestion, "confidence": round(self.confidence, 2),
            "data": self.data,
        }


@dataclass
class Rule:
    id: str
    category: str
    severity: str
    title: str
    message: str
    pattern: str
    suggestion: str = ""
    flags: int = 0
    confidence: float = 0.75
    include_tests: bool = False
    max_per_file: int = 10


def _mk(agent, rule, path, line, evidence):
    return Finding(
        agent=agent.name, rule=rule.id, category=rule.category,
        severity=rule.severity, path=path, line=line, title=rule.title,
        message=rule.message, evidence=evidence.strip(), suggestion=rule.suggestion,
        confidence=rule.confidence, pattern=rule.pattern,
    )


class Agent:
    name = "agent"
    category = "general"
    description = ""
    globs = ("*.py",)
    exclude_globs = ("tests/*", "*/tests/*", "test_*.py", "*_test.py")
    include_tests = False
    budget_chars = 240_000
    rules = ()

    def __init__(self, config=None):
        self.config = config or {}

    def wants(self, path):
        p = path.replace("\\", "/")
        base = p.rsplit("/", 1)[-1]
        if not self.include_tests and is_test_path(p):
            return False
        for g in self.exclude_globs:
            if fnmatch.fnmatch(p, g) or fnmatch.fnmatch(base, g):
                return False
        return any(fnmatch.fnmatch(p, g) or fnmatch.fnmatch(base, g) for g in self.globs)

    # --- shared scanning -------------------------------------------------
    def review(self, ctx):
        findings = []
        by_path = ctx.diff.by_path()
        for path, source in ctx.files.items():
            fd = by_path.get(path)
            if fd is None:
                continue
            added = dict(fd.added_lines)
            context = dict(fd.context_lines)
            lines = source.splitlines()
            findings.extend(self.regex_pass(path, lines, added))
            findings.extend(self.ast_pass(path, source, added, context))
        return findings

    def regex_pass(self, path, lines, added):
        out = []
        for rule in self.rules:
            if is_test_path(path) and not rule.include_tests:
                continue
            rx = re.compile(rule.pattern, rule.flags)
            hits = 0
            for lineno in sorted(added):
                if lineno < 1 or lineno > len(lines):
                    continue
                text = lines[lineno - 1]
                m = rx.search(text)
                if not m:
                    continue
                finding = _mk(self, rule, path, lineno, text)
                finding.data["col"] = m.start()
                finding.data["flags"] = rule.flags
                if "value" in (m.groupdict() or {}):
                    finding.data["value"] = m.group("value")
                out.append(finding)
                hits += 1
                if hits >= rule.max_per_file:
                    break
        return out

    def ast_pass(self, path, source, added, context):
        return []

    # --- ast helpers -----------------------------------------------------
    def parse(self, path, source):
        try:
            return ast.parse(source, filename=path)
        except SyntaxError:
            return None

    def loops(self, node):
        for child in ast.walk(node):
            if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                yield child

    def enclosing_functions(self, module):
        for node in ast.walk(module):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield node


def touched_lines(fd):
    return set(fd.added_lines) | set(fd.context_lines)


def node_in(node, lines, extra=0):
    start = getattr(node, "lineno", 0)
    end = getattr(node, "end_lineno", start) or start
    return any(l in lines for l in range(start, end + 1 + extra))


def iter_names(node):
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            yield child.id
        elif isinstance(child, ast.Attribute):
            yield child.attr
