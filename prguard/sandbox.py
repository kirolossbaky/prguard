"""Run a project's test suite in a throwaway export of a commit."""
import json
import os
import shutil
import site
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from . import gitutil


@dataclass
class RunResult:
    rev: str
    runner: str = "unknown"
    cmd: list = field(default_factory=list)
    returncode: int = None
    duration: float = 0.0
    tests: dict = field(default_factory=dict)   # test id -> passed|failed|error|skipped|xfailed|xpassed
    counts: dict = field(default_factory=dict)
    log: str = ""
    tree: str = ""
    error: str = None

    @property
    def ok(self):
        return self.error is None and self.returncode in (0, 5)

    def summary(self):
        c = self.counts
        text = "%d passed, %d failed, %d error, %d skipped" % (
            c.get("passed", 0), c.get("failed", 0), c.get("error", 0), c.get("skipped", 0))
        if c.get("xfailed") or c.get("xpassed"):
            text += ", %d xfailed, %d xpassed" % (c.get("xfailed", 0), c.get("xpassed", 0))
        return text + " (%.2fs)" % self.duration


def _env(tree):
    # The sandbox gets its own HOME so nothing in the user's dotfiles leaks in,
    # but the runner packages that are already installed for this interpreter
    # have to stay reachable or every run would silently collect zero tests.
    path_parts = [tree]
    for extra in (site.getusersitepackages(),):
        if extra and os.path.isdir(extra):
            path_parts.append(extra)
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.path.join(tree, ".prguard-home"),
        "TMPDIR": tempfile.gettempdir(),
        "PYTHONPATH": os.pathsep.join(path_parts),
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONHASHSEED": "0",
    }
    os.makedirs(env["HOME"], exist_ok=True)
    return env


def pytest_available():
    try:
        import pytest  # noqa: F401
        return True
    except ImportError:
        return False


def detect_runner(tree):
    has_tests = any(
        fn.startswith("test_") and fn.endswith(".py")
        for _, _, fns in os.walk(tree) for fn in fns
    )
    if not has_tests:
        return None
    if pytest_available():
        return "pytest"
    return "unittest"


def export(repo, rev, root):
    tree = os.path.join(root, rev[:10])
    os.makedirs(tree, exist_ok=True)
    gitutil.export_tree(repo, rev, tree)
    return tree


def run_suite(repo, rev, workdir, timeout=900, tree=None):
    tree = tree or export(repo, rev, workdir)
    runner = detect_runner(tree)
    result = RunResult(rev=rev, tree=tree, runner=runner or "none")
    if runner is None:
        result.error = "no test files found in the exported tree"
        return result
    started = time.time()
    if runner == "pytest":
        xml_path = os.path.join(workdir, "junit-%s.xml" % rev[:10])
        result.cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "--junitxml", xml_path, "-o", "cache_dir=%s" % os.path.join(workdir, "pcache")]
        try:
            proc = subprocess.run(result.cmd, cwd=tree, env=_env(tree), capture_output=True,
                                  text=True, timeout=timeout)
            result.returncode = proc.returncode
            result.log = (proc.stdout or "")[-20000:] + (proc.stderr or "")[-8000:]
        except subprocess.TimeoutExpired:
            result.error = "test suite timed out after %ss" % timeout
            result.duration = time.time() - started
            return result
        result.duration = time.time() - started
        if os.path.exists(xml_path):
            _parse_junit(xml_path, result)
        if not result.tests and not result.error:
            tail = " | ".join(result.log.strip().splitlines()[-3:])[:400]
            result.error = ("the runner produced no test results (exit %s): %s"
                            % (result.returncode, tail or "no output"))
        return result
    # unittest fallback
    result.cmd = [sys.executable, "-m", "unittest", "discover", "-v", "-t", tree]
    try:
        proc = subprocess.run(result.cmd, cwd=tree, env=_env(tree), capture_output=True,
                              text=True, timeout=timeout)
        result.returncode = proc.returncode
        result.log = (proc.stdout or "")[-20000:] + (proc.stderr or "")[-8000:]
    except subprocess.TimeoutExpired:
        result.error = "test suite timed out after %ss" % timeout
        result.duration = time.time() - started
        return result
    result.duration = time.time() - started
    _parse_unittest(result.log, result)
    if not result.tests and not result.error:
        tail = " | ".join(result.log.strip().splitlines()[-3:])[:400]
        result.error = ("unittest produced no test results (exit %s): %s"
                        % (result.returncode, tail or "no output"))
    return result


def _parse_junit(path, result):
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        result.error = "could not parse junit xml: %s" % exc
        return
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "xfailed": 0, "xpassed": 0}
    for case in tree.iter("testcase"):
        cls = case.get("classname") or ""
        name = case.get("name") or ""
        test_id = "%s::%s" % (cls, name) if cls else name
        outcome = "passed"
        for child in case:
            tag = child.tag
            if tag == "failure":
                outcome = "failed"
            elif tag == "error":
                outcome = "error"
            elif tag == "skipped":
                outcome = "xfailed" if child.get("type") == "pytest.xfail" else "skipped"
        if outcome == "passed" and name and "XPASS" in (case.get("name") or ""):
            outcome = "xpassed"
        result.tests[test_id] = outcome
        bucket = outcome if outcome in counts else "passed"
        counts[bucket] = counts.get(bucket, 0) + 1
    result.counts = counts


def _parse_unittest(log, result):
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "xfailed": 0, "xpassed": 0}
    for line in log.splitlines():
        if " ... " not in line:
            continue
        head, _, tail = line.partition(" ... ")
        tail = tail.strip()
        test_id = head.strip()
        if tail.startswith("ok"):
            outcome = "passed"
        elif tail.startswith("FAIL"):
            outcome = "failed"
        elif tail.startswith("ERROR"):
            outcome = "error"
        elif tail.startswith("skipped"):
            outcome = "skipped"
        else:
            continue
        result.tests[test_id] = outcome
        counts[outcome] += 1
    result.counts = counts


def cleanup(path):
    shutil.rmtree(path, ignore_errors=True)


def write_result(result, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({
            "rev": result.rev, "runner": result.runner, "cmd": result.cmd,
            "returncode": result.returncode, "duration": round(result.duration, 3),
            "counts": result.counts, "error": result.error, "tests": result.tests,
        }, fh, indent=2, sort_keys=True)
