import unittest

from prguard.agents.performance import PerformanceAgent
from prguard.agents.security import SecurityAgent

SOURCES = {
    "pkg/app.py": '''import hashlib
import subprocess

API_TOKEN = "sk_live_51H8xQ2eZvKYlo2C9mQ4tR7wB"
SAFE = frozenset({"a", "b"})


def query(cursor, name):
    return cursor.execute("SELECT * FROM t WHERE n = '%s'" % name)


def run_admin(command):
    return subprocess.run(command, shell=True, capture_output=True)


def dedupe(items):
    out = []
    for i, item in enumerate(items):
        for j, other in enumerate(items):
            if i != j and item == other:
                out.append(item)
    return out


def classify(names, known):
    kept = []
    for name in names:
        if name in known:
            kept.append(name)
    return kept


def keyword(word):
    for token in [word]:
        if token in SAFE:
            return True
    return False


def describe():
    """Example of what not to do:

        password = "hunter2!"
    """
    return "never hardcode a password"
''',
}


class AgentTests(unittest.TestCase):
    def setUp(self):
        source = SOURCES["pkg/app.py"]
        self.added = {n: line for n, line in enumerate(source.splitlines(), start=1)}
        self.agents = (SecurityAgent(), PerformanceAgent())

    def run_agent(self, agent):
        return agent.regex_pass("pkg/app.py", SOURCES["pkg/app.py"].splitlines(), self.added) + \
            agent.ast_pass("pkg/app.py", SOURCES["pkg/app.py"], self.added, {})

    def test_security_agent_finds_secret_and_injection(self):
        rules = {f.rule for f in self.run_agent(SecurityAgent())}
        self.assertIn("sec-hardcoded-secret", rules)
        self.assertIn("sec-sql-interpolation", rules)

    def test_security_agent_finds_shell_true(self):
        rules = {f.rule for f in self.run_agent(SecurityAgent())}
        self.assertIn("sec-shell-true", rules)

    def test_performance_agent_finds_quadratic_loop(self):
        findings = self.run_agent(PerformanceAgent())
        rules = {f.rule for f in findings}
        self.assertIn("perf-quadratic-nested-loop", rules)
        self.assertIn("perf-membership-in-loop", rules)

    def test_performance_agent_ignores_code_outside_loops(self):
        rules = {f.rule for f in self.run_agent(PerformanceAgent())}
        self.assertNotIn("perf-open-in-loop", rules)
        self.assertNotIn("perf-string-concat-in-loop", rules)

    def test_every_finding_carries_a_location(self):
        for agent in self.agents:
            for finding in self.run_agent(agent):
                self.assertTrue(finding.path)
                self.assertGreater(finding.line, 0)
                self.assertIn(finding.severity, ("critical", "high", "medium", "low"))


if __name__ == "__main__":
    unittest.main()
