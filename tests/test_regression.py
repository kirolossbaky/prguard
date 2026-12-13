import unittest

from prguard import regression
from prguard.sandbox import RunResult


def run(tests, duration=1.0, error=None):
    r = RunResult(rev="abc")
    r.tests = dict(tests)
    r.duration = duration
    r.error = error
    r.counts = {}
    return r


class RegressionTests(unittest.TestCase):
    def test_newly_failing_test_is_a_regression(self):
        base = run({"m::a": "passed", "m::b": "passed", "m::c": "failed"})
        head = run({"m::a": "failed", "m::b": "passed", "m::c": "failed"})
        result = regression.compare(base, head)
        self.assertTrue(result["regressed"])
        self.assertEqual([x["test"] for x in result["newly_failing"]], ["m::a"])
        self.assertEqual([x["test"] for x in result["still_failing"]], ["m::c"])

    def test_fixed_and_new_tests_do_not_block(self):
        base = run({"m::a": "failed"})
        head = run({"m::a": "passed", "m::b": "passed"})
        result = regression.compare(base, head)
        self.assertFalse(result["regressed"])
        self.assertEqual(result["newly_passing"][0]["test"], "m::a")
        self.assertEqual(result["new_tests"][0]["test"], "m::b")

    def test_removed_tests_are_reported(self):
        result = regression.compare(run({"m::a": "passed"}), run({}))
        self.assertEqual(result["removed_tests"][0]["test"], "m::a")

    def test_suite_error_is_not_a_pass(self):
        result = regression.compare(run({}, error="no runner"), run({}))
        self.assertEqual(result["status"], "error")
        self.assertIn("no runner", result["error"])


if __name__ == "__main__":
    unittest.main()
