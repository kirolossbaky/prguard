"""Code-quality reviewer: error handling, defaults, structure, dead imports."""
import ast
import re

from .base import Agent, Finding, Rule, node_in

RULES = (
    Rule(
        id="qual-todo-added", category="quality", severity="low",
        title="Unresolved TODO added",
        message="A TODO/FIXME lands in the codebase without an owner or issue.",
        pattern=r"#\s*(?:TODO|FIXME|XXX|HACK)\b",
        suggestion="Link it to an issue, or finish it before merging.",
        confidence=0.5,
    ),
    Rule(
        id="qual-print", category="quality", severity="low",
        title="print() in library code",
        message="print writes to stdout and cannot be filtered or configured by the caller.",
        pattern=r"^\s*print\s*\(",
        suggestion="Use the logging module.",
        confidence=0.45,
    ),
)


class QualityAgent(Agent):
    name = "quality"
    category = "quality"
    description = "error handling, dangerous defaults, structure, dead code"
    rules = RULES
    include_tests = False
    budget_chars = 200_000

    def ast_pass(self, path, source, added, context):
        module = self.parse(path, source)
        if module is None:
            return []
        changed = set(added) | set(context)
        added_set = set(added)
        out = []
        out.extend(self._except_checks(path, module, changed))
        out.extend(self._default_checks(path, module, changed))
        out.extend(self._structure_checks(path, module, added_set))
        out.extend(self._unused_imports(path, module, added))
        return out

    def _except_checks(self, path, module, changed):
        out = []
        for node in ast.walk(module):
            if not isinstance(node, ast.ExceptHandler) or not node_in(node, changed):
                continue
            if node.type is None:
                out.append(Finding(
                    agent=self.name, rule="qual-bare-except", category="quality",
                    severity="medium", path=path, line=node.lineno,
                    title="Bare except",
                    message="A bare except also catches KeyboardInterrupt and SystemExit, "
                            "and hides programming errors.",
                    evidence="except:", suggestion="Catch the specific exception you can handle.",
                    confidence=0.85,
                ))
            body = [n for n in node.body if not isinstance(n, ast.Pass)]
            if node.type is not None and not body:
                out.append(Finding(
                    agent=self.name, rule="qual-swallowed-exception", category="quality",
                    severity="medium", path=path, line=node.lineno,
                    title="Exception swallowed silently",
                    message="The handler does nothing, so a failure here leaves state half-applied "
                            "and the caller never learns.",
                    evidence=ast.unparse(node)[:200],
                    suggestion="Log it, or re-raise; if ignoring is correct, say why in a comment.",
                    confidence=0.8,
                ))
        return out

    def _default_checks(self, path, module, changed):
        out = []
        for fn in self.enclosing_functions(module):
            if not node_in(fn, changed):
                continue
            defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
            for default in defaults:
                bad = isinstance(default, (ast.List, ast.Dict, ast.Set))
                if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) \
                        and default.func.id in ("list", "dict", "set"):
                    bad = True
                if bad:
                    out.append(Finding(
                        agent=self.name, rule="qual-mutable-default", category="quality",
                        severity="medium", path=path, line=getattr(default, "lineno", fn.lineno),
                        title="Mutable default argument",
                        message="The default is created once at import, so every call shares "
                                "and mutates the same object.",
                        evidence=ast.unparse(default)[:200],
                        suggestion="Default to None and create the container inside the function.",
                        confidence=0.9,
                    ))
        return out

    def _structure_checks(self, path, module, added):
        out = []
        for fn in self.enclosing_functions(module):
            span = set(range(fn.lineno, (fn.end_lineno or fn.lineno) + 1))
            if not (span & added):
                continue
            depth, deepest = _max_depth(fn, 0)
            if depth >= 4 and deepest is not None and deepest.lineno in added:
                out.append(Finding(
                    agent=self.name, rule="qual-deep-nesting", category="quality",
                    severity="low", path=path, line=deepest.lineno,
                    title="Deep nesting",
                    message="Nesting reaches %d levels, which makes the branches hard to follow." % depth,
                    evidence="function %s at line %d" % (fn.name, fn.lineno),
                    suggestion="Return early, or extract the inner block into a helper.",
                    confidence=0.5,
                ))
            if (fn.end_lineno or fn.lineno) - fn.lineno > 80:
                out.append(Finding(
                    agent=self.name, rule="qual-long-function", category="quality",
                    severity="low", path=path, line=fn.lineno,
                    title="Long function",
                    message="%s spans %d lines." % (fn.name, (fn.end_lineno or fn.lineno) - fn.lineno),
                    evidence="def %s" % fn.name,
                    suggestion="Split it along the steps it performs.",
                    confidence=0.45,
                ))
        return out

    def _unused_imports(self, path, module, added):
        used = set()
        for node in ast.walk(module):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
        out = []
        for node in module.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if node.lineno not in added:
                continue
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                if local == "*":
                    continue
                if local not in used:
                    out.append(Finding(
                        agent=self.name, rule="qual-unused-import", category="quality",
                        severity="low", path=path, line=node.lineno,
                        title="Unused import",
                        message="'%s' is imported and never used." % local,
                        evidence="import %s" % local,
                        suggestion="Remove the import.",
                        confidence=0.8,
                    ))
        return out


def _max_depth(node, depth):
    best = (depth, node if depth else None)
    for child in ast.iter_child_nodes(node):
        step = 1 if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                       ast.With, ast.Try, ast.ExceptHandler)) else 0
        cand = _max_depth(child, depth + step)
        if cand[0] > best[0]:
            best = cand
    return best
