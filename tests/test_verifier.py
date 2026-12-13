import re
import unittest

from prguard import diffparse
from prguard.agents.base import Finding
from prguard.agents.security import RULES as SECURITY_RULES
from prguard.context import ContextBundle, RepoIndex
from prguard.regression import compare
from prguard.sandbox import RunResult
from prguard.verifier import Verifier, gate_decision

SOURCE = '''"""Audit helpers.

Example of what not to do:

    password = "hunter2!"
"""

API_TOKEN = "sk_live_51H8xQ2eZvKYlo2C9mQ4tR7wB"
SAFE = frozenset({"a"})
UNSAFE = ["a"]
IGNORED = ["b"]  # prguard: ignore


def keyword(word):
    for token in [word]:
        if token in SAFE:
            return True
        if token in UNSAFE:
            return True
        if token in IGNORED:
            return True
    return False
'''


def _line_of(fragment):
    for number, line in enumerate(SOURCE.splitlines(), start=1):
        if fragment in line:
            return number
    raise AssertionError("fragment not found: %r" % fragment)


def _bundle(source=SOURCE):
    lines = source.splitlines()
    body = "\n".join("+" + line for line in lines)
    text = ("diff --git a/m.py b/m.py\nnew file mode 100644\n--- /dev/null\n"
            "+++ b/m.py\n@@ -0,0 +1,%d @@\n%s\n" % (len(lines), body))
    index = RepoIndex()
    return ContextBundle("/tmp/repo", "a" * 40, "b" * 40, diffparse.parse(text),
                         "/tmp/repo", {"m.py": source}, index, {})


def _pattern(rule_id):
    for rule in SECURITY_RULES:
        if rule.id == rule_id:
            return rule.pattern
    raise AssertionError(rule_id)


def _finding(rule, line, category="security", severity="critical", pattern="", data=None,
             title="claim"):
    return Finding(agent="security", rule=rule, category=category, severity=severity,
                   path="m.py", line=line, title=title, message="message",
                   pattern=pattern, data=data or {})


class VerifierTests(unittest.TestCase):
    def verify(self, findings, source=SOURCE):
        verifier = Verifier(_bundle(source))
        return verifier.verify(findings)

    def test_docstring_example_is_dropped(self):
        line = _line_of("hunter2")
        col = SOURCE.splitlines()[line - 1].index("password")
        kept, verdicts = self.verify([_finding(
            "sec-hardcoded-secret", line, pattern=_pattern("sec-hardcoded-secret"),
            data={"col": col, "value": "hunter2!", "flags": re.IGNORECASE})])
        self.assertEqual(kept, [])
        self.assertEqual(verdicts[0]["decision"], "drop")
        self.assertIn("comment or string literal", verdicts[0]["reason"])

    def test_real_secret_survives(self):
        line = _line_of("sk_live_")
        kept, _ = self.verify([_finding(
            "sec-hardcoded-secret", line, pattern=_pattern("sec-hardcoded-secret"),
            data={"col": 0, "value": "sk_live_51H8xQ2eZvKYlo2C9mQ4tR7wB",
                  "flags": re.IGNORECASE})])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].severity, "critical")

    def test_placeholder_secret_is_dropped(self):
        source = SOURCE.replace("sk_live_51H8xQ2eZvKYlo2C9mQ4tR7wB", "changeme-example-token")
        line = _line_of("API_TOKEN")
        kept, verdicts = self.verify([_finding(
            "sec-hardcoded-secret", line, pattern=_pattern("sec-hardcoded-secret"),
            data={"col": 0, "value": "changeme-example-token", "flags": re.IGNORECASE})],
            source=source)
        self.assertEqual(kept, [])
        self.assertIn("placeholder", verdicts[0]["reason"])

    def test_membership_against_frozenset_is_dropped(self):
        kept, verdicts = self.verify([_finding(
            "perf-membership-in-loop", _line_of("in SAFE"), category="performance",
            severity="medium", data={"collection": "SAFE"})])
        self.assertEqual(kept, [])
        self.assertIn("frozenset", verdicts[0]["reason"])

    def test_membership_against_list_is_kept(self):
        kept, _ = self.verify([_finding(
            "perf-membership-in-loop", _line_of("in UNSAFE"), category="performance",
            severity="medium", data={"collection": "UNSAFE"})])
        self.assertEqual(len(kept), 1)

    def test_suppressed_line_is_dropped(self):
        kept, verdicts = self.verify([_finding(
            "perf-membership-in-loop", _line_of("IGNORED = "), category="performance",
            severity="medium", data={"collection": "IGNORED"})])
        self.assertEqual(kept, [])
        self.assertIn("prguard: ignore", verdicts[0]["reason"])

    def test_duplicates_collapse(self):
        line = _line_of("in UNSAFE")
        kept, verdicts = self.verify([
            _finding("perf-membership-in-loop", line, category="performance", severity="medium",
                     data={"collection": "UNSAFE"}),
            _finding("perf-membership-in-loop", line, category="performance", severity="medium",
                     data={"collection": "UNSAFE"}),
        ])
        self.assertEqual(len(kept), 1)
        self.assertEqual(sum(1 for v in verdicts if v["decision"] == "drop"), 1)

    def test_line_outside_the_change_is_dropped(self):
        kept, verdicts = self.verify([_finding(
            "perf-membership-in-loop", 999, category="performance", severity="medium",
            data={"collection": "UNSAFE"})])
        self.assertEqual(kept, [])
        self.assertIn("outside the file", verdicts[0]["reason"])


class GateTests(unittest.TestCase):
    def test_critical_finding_blocks(self):
        kept = [_finding("sec-x", 1, severity="critical")]
        gate = gate_decision(kept, {"status": "ok", "newly_failing": []}, {})
        self.assertTrue(gate["blocked"])

    def test_clean_change_is_allowed(self):
        gate = gate_decision([], {"status": "ok", "newly_failing": [], "removed_tests": []}, {})
        self.assertFalse(gate["blocked"])

    def test_regression_blocks(self):
        gate = gate_decision([], {"status": "ok", "newly_failing": [{"test": "m::a"}],
                                  "removed_tests": []}, {})
        self.assertTrue(gate["blocked"])

    def test_failed_agent_blocks(self):
        gate = gate_decision([], {"status": "ok", "newly_failing": [], "removed_tests": []}, {},
                             agent_errors=[{"name": "quality", "error": "boom"}])
        self.assertTrue(gate["blocked"])


if __name__ == "__main__":
    unittest.main()
