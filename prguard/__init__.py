"""prguard - multi-agent code review with a regression guard.

A coordinator takes a diff, hands it to specialist reviewer agents
(security, performance, test coverage, code quality), a verifier re-checks
every finding against the real source and drops the false positives, a
sandbox runs the project's test suite against the change, and a regression
guard compares that run with the baseline before anything is committed.
"""

__version__ = "1.0.0"
