"""Performance reviewer: quadratic work, hot-loop allocations, N+1 access.

Every rule here is derived from the syntax tree inside an actual loop, so a
comment or a one-off call never looks like a hot path.
"""
import ast

from .base import Agent, Finding, node_in


class PerformanceAgent(Agent):
    name = "performance"
    category = "performance"
    description = "algorithmic complexity, hot loops, N+1 access, allocation churn"
    rules = ()
    include_tests = False
    budget_chars = 200_000

    def ast_pass(self, path, source, added, context):
        module = self.parse(path, source)
        if module is None:
            return []
        changed = set(added) | set(context)
        string_names = _string_names(module)
        out = []
        for loop in self.loops(module):
            if not node_in(loop, changed):
                continue
            out.extend(self._loop_checks(path, loop, string_names))
        return out

    def _loop_checks(self, path, loop, string_names):
        out = []
        iter_name = _iter_name(loop.iter) if hasattr(loop, "iter") else None
        for child in _walk_body(loop):
            if isinstance(child, (ast.For, ast.AsyncFor)) and iter_name:
                if _iter_name(child.iter) == iter_name:
                    out.append(Finding(
                        agent=self.name, rule="perf-quadratic-nested-loop",
                        category="performance", severity="high", path=path,
                        line=getattr(child, "lineno", loop.lineno),
                        title="Quadratic nested loop over the same collection",
                        message="Both loops walk '%s', so the work grows with the square "
                                "of its size." % iter_name,
                        evidence="for ... in %s: ... for ... in %s:" % (iter_name, iter_name),
                        suggestion="Build a dict/set index once, or use itertools.combinations.",
                        confidence=0.8, data={"iter": iter_name},
                    ))
            if isinstance(child, ast.Compare) and any(isinstance(op, ast.In) for op in child.ops):
                right = child.comparators[-1]
                coll = _iter_name(right)
                if coll and isinstance(right, (ast.Name, ast.Attribute)):
                    out.append(Finding(
                        agent=self.name, rule="perf-membership-in-loop",
                        category="performance", severity="medium", path=path,
                        line=getattr(child, "lineno", loop.lineno),
                        title="Membership test against a sequence inside a loop",
                        message="'x in %s' inside a loop is O(n) per test unless %s is a set or dict."
                                % (coll, coll),
                        evidence=ast.unparse(child)[:200],
                        suggestion="Convert to a set once before the loop.",
                        confidence=0.6, data={"collection": coll},
                    ))
            if isinstance(child, ast.Call):
                name = _call_name(child)
                is_sort = name == "sorted" or (isinstance(child.func, ast.Attribute)
                                               and child.func.attr == "sort")
                if is_sort:
                    out.append(self._loop_finding(
                        path, child, loop, "perf-sort-in-loop", "medium",
                        "Sort inside a loop",
                        "Sorting on every iteration is O(n log n) per pass.",
                        "Sort once before the loop, or use a heap.", 0.65))
                elif name == "re.compile":
                    out.append(self._loop_finding(
                        path, child, loop, "perf-compile-in-loop", "medium",
                        "Regex compiled inside a loop",
                        "re.compile is re-run on every iteration instead of once.",
                        "Hoist the compiled pattern to module or function scope.", 0.7))
                elif name == "time.sleep":
                    out.append(self._loop_finding(
                        path, child, loop, "perf-sleep-in-loop", "medium",
                        "Blocking sleep inside a loop",
                        "A fixed sleep in a loop turns a slow path into a stall.",
                        "Poll with a deadline and backoff, or use an event.", 0.6))
                elif name == "open":
                    out.append(self._loop_finding(
                        path, child, loop, "perf-open-in-loop", "medium",
                        "File opened inside a loop",
                        "Opening per iteration adds syscalls and can leak descriptors on error paths.",
                        "Open once outside the loop, or batch the reads.", 0.6))
                elif isinstance(child.func, ast.Attribute) and child.func.attr in ("filter", "all", "get", "first"):
                    out.append(self._loop_finding(
                        path, child, loop, "perf-n-plus-one", "medium",
                        "Possible N+1 access inside a loop",
                        "A query-shaped call inside a loop usually becomes one round trip per item.",
                        "Fetch the whole set before the loop, or use a join/prefetch.", 0.5))
            if isinstance(child, ast.AugAssign) and isinstance(child.op, ast.Add) \
                    and isinstance(child.target, ast.Name) and child.target.id in string_names:
                out.append(self._loop_finding(
                    path, child, loop, "perf-string-concat-in-loop", "low",
                    "String built by += inside a loop",
                    "The target holds a string, so each pass rebuilds and copies it.",
                    "Collect the pieces in a list and ''.join once at the end.", 0.6))
        return out

    def _loop_finding(self, path, child, loop, rule, severity, title, message, suggestion, confidence):
        return Finding(
            agent=self.name, rule=rule, category="performance", severity=severity,
            path=path, line=getattr(child, "lineno", loop.lineno), title=title,
            message=message, evidence=ast.unparse(child)[:200], suggestion=suggestion,
            confidence=confidence,
        )


def _walk_body(loop):
    for stmt in loop.body:
        for node in ast.walk(stmt):
            yield node


def _string_names(module):
    names = set()
    for node in ast.walk(module):
        value = None
        targets = []
        if isinstance(node, ast.Assign):
            value, targets = node.value, node.targets
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            value, targets = node.value, [node.target]
        if value is None:
            continue
        is_str = isinstance(value, ast.JoinedStr) or (
            isinstance(value, ast.Constant) and isinstance(value.value, str)) or (
            isinstance(value, ast.Call) and (
                (isinstance(value.func, ast.Name) and value.func.id == "str") or
                (isinstance(value.func, ast.Attribute) and value.func.attr in ("format", "join"))))
        if is_str:
            for target in targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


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


def _call_name(node):
    parts = []
    cur = node.func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))
