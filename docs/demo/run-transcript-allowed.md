# prguard run transcript

repo `/tmp/demo/sqlparse`  
base `master` (7d5bbe37a3) -> head `worktree` (WORKTREE)  
decision: **ALLOWED**  
wall clock: 3.3s  
events: 16

## 1. Coordinator

- `+0.005s` **resolved the change**
  - base: `7d5bbe37a3`
  - head: `WORKTREE`
  - files: `[{"added": 10, "path": "sqlparse/truncate.py", "removed": 0, "status": "added"}, {"added": 18, "path": "tests/test_truncate.py", "removed": 0, "status": "added"}]`
- `+0.059s` **built shared context**
  - changed_files: `2`
  - indexed_files: `44`
  - test_files: `13`
  - symbols: `553`
  - parse_errors: `0`

## 2. Context handoff

- `+0.059s` **handed context to the security agent**
  - scope: `secrets, injection, unsafe deserialization, transport and crypto`
  - files: `["sqlparse/truncate.py"]`
  - withheld: `["tests/test_truncate.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 240000, "dropped": ["tests/test_truncate.py"], "trimmed": [], "used_chars": 404}`
- `+0.06s` **handed context to the performance agent**
  - scope: `algorithmic complexity, hot loops, N+1 access, allocation churn`
  - files: `["sqlparse/truncate.py"]`
  - withheld: `["tests/test_truncate.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 200000, "dropped": ["tests/test_truncate.py"], "trimmed": [], "used_chars": 404}`
- `+0.06s` **handed context to the coverage agent**
  - scope: `untested new code, deleted tests, skipped tests, stale test files`
  - files: `["sqlparse/truncate.py", "tests/test_truncate.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 120000, "dropped": [], "trimmed": [], "used_chars": 798}`
- `+0.06s` **handed context to the quality agent**
  - scope: `error handling, dangerous defaults, structure, dead code`
  - files: `["sqlparse/truncate.py"]`
  - withheld: `["tests/test_truncate.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 200000, "dropped": ["tests/test_truncate.py"], "trimmed": [], "used_chars": 404}`

## 3. Specialist agents

- `+0.06s` **security agent returned 0 findings**
- `+0.06s` **performance agent returned 0 findings**
- `+0.06s` **coverage agent returned 0 findings**
- `+0.061s` **quality agent returned 0 findings**

## 4. Verifier

- `+0.061s` **re-checked every finding against the head tree**
  - raw: `0`
  - kept: `0`
  - dropped: `0`
  - downgraded: `0`

## 5. Sandbox test runs

- `+0.107s` **running the test suite on the baseline**
  - rev: `7d5bbe37a3`
  - runner: `pytest`
- `+1.839s` **baseline finished**
  - cmd: `["/usr/bin/python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml", "/tmp/prguard-4npdmhku/junit-7d5bbe37a3.xml", "-o", "cache_dir=/tmp/prguard-4npdmhku/pcache"]`
  - counts: `{"error": 0, "failed": 0, "passed": 538, "skipped": 0, "xfailed": 2, "xpassed": 0}`
  - duration: `1.72`
  - output tail:

    ```
    ........................................................................ [ 40%]
    ........................................................................ [ 53%]
    ........................................................................ [ 66%]
    .......................X................................................ [ 80%]
    ........................................................................ [ 93%]
    ....................................                                     [100%]
    =============================== warnings summary ===============================
    ../../../home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636
      /home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636: PytestConfigWarning: Unknown config option: cache_dir
      
        self._warn_or_fail_if_strict(f"Unknown config option: {key}\n")
    
    -- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
    537 passed, 2 xfailed, 1 xpassed, 1 warning in 1.49s
    ```
- `+3.295s` **head finished**
  - cmd: `["/usr/bin/python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml", "/tmp/prguard-4npdmhku/junit-WORKTREE.xml", "-o", "cache_dir=/tmp/prguard-4npdmhku/pcache"]`
  - counts: `{"error": 0, "failed": 0, "passed": 541, "skipped": 0, "xfailed": 2, "xpassed": 0}`
  - duration: `1.45`
  - output tail:

    ```
    ........................................................................ [ 39%]
    ........................................................................ [ 53%]
    ........................................................................ [ 66%]
    .......................X................................................ [ 79%]
    ........................................................................ [ 92%]
    .......................................                                  [100%]
    =============================== warnings summary ===============================
    ../../../home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636
      /home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636: PytestConfigWarning: Unknown config option: cache_dir
      
        self._warn_or_fail_if_strict(f"Unknown config option: {key}\n")
    
    -- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
    540 passed, 2 xfailed, 1 xpassed, 1 warning in 1.22s
    ```

## 6. Regression guard

- `+3.295s` **compared the two runs**
  - status: `ok`
  - new_tests: `[{"outcome": "passed", "test": "tests.test_truncate::test_limit_smaller_than_suffix"}, {"outcome": "passed", "test": "tests.test_truncate::test_long_statement_truncated"}, {"outcome": "passed", "test": "tests.test_truncate::test_short_statement_unchanged"}]`
  - runtime_delta: `-0.267`
  - coverage_of_change: `{"baseline_tests": 540, "head_tests": 543, "new_tests": 3, "removed_tests": 0}`

## 7. Gate

- `+3.295s` **decision: ALLOWED**
  - counts: `{"critical": 0, "high": 0, "low": 0, "medium": 0}`

## Final report

# prguard report: ALLOWED

| | |
|---|---|
| repository | `/tmp/demo/sqlparse` |
| base | `master` (`7d5bbe37a3`) |
| head | `worktree` (`WORKTREE`) |
| change | 2 files, +28/-0 |
| findings | 0 kept, 0 dropped, 0 raw |
| sandbox | baseline: 538 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.72s) | head: 541 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.45s) |

## What blocks the commit
- nothing

## Warnings
- nothing

## Findings that survived verification (0)

| severity | agent | location | finding | confidence |
|---|---|---|---|---|

## Dropped by the verifier (0)

| agent | location | claim | why it was dropped |
|---|---|---|---|

## Sandbox and regression guard

| | baseline | head |
|---|---|---|
| commit | `7d5bbe37a3` | `WORKTREE` |
| runner | pytest | pytest |
| result | 538 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.72s) | 541 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.45s) |

- 3 new test(s) added

## Agent activity

| agent | scope | findings | kept | dropped | context budget used |
|---|---|---|---|---|---|
| security | secrets, injection, unsafe deserialization, transport and crypto | 0 | 0 | 0 | 404/240000 chars |
| performance | algorithmic complexity, hot loops, N+1 access, allocation churn | 0 | 0 | 0 | 404/200000 chars |
| coverage | untested new code, deleted tests, skipped tests, stale test files | 0 | 0 | 0 | 798/120000 chars |
| quality | error handling, dangerous defaults, structure, dead code | 0 | 0 | 0 | 404/200000 chars |
