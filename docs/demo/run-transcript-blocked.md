# prguard run transcript

repo `/tmp/demo/sqlparse`  
base `master` (7d5bbe37a3) -> head `feature/query-audit` (01fe07b65c)  
decision: **BLOCKED**  
wall clock: 3.44s  
events: 16

## 1. Coordinator

- `+0.006s` **resolved the change**
  - base: `7d5bbe37a3`
  - head: `01fe07b65c`
  - files: `[{"added": 2, "path": "sqlparse/__init__.py", "removed": 1, "status": "modified"}, {"added": 40, "path": "sqlparse/query_audit.py", "removed": 0, "status": "added"}]`
- `+0.067s` **built shared context**
  - changed_files: `2`
  - indexed_files: `43`
  - test_files: `12`
  - symbols: `553`
  - parse_errors: `0`

## 2. Context handoff

- `+0.067s` **handed context to the security agent**
  - scope: `secrets, injection, unsafe deserialization, transport and crypto`
  - files: `["sqlparse/__init__.py", "sqlparse/query_audit.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 240000, "dropped": [], "trimmed": [], "used_chars": 3725}`
- `+0.069s` **handed context to the performance agent**
  - scope: `algorithmic complexity, hot loops, N+1 access, allocation churn`
  - files: `["sqlparse/__init__.py", "sqlparse/query_audit.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 200000, "dropped": [], "trimmed": [], "used_chars": 3725}`
- `+0.07s` **handed context to the coverage agent**
  - scope: `untested new code, deleted tests, skipped tests, stale test files`
  - files: `["sqlparse/__init__.py", "sqlparse/query_audit.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 120000, "dropped": [], "trimmed": [], "used_chars": 3725}`
- `+0.07s` **handed context to the quality agent**
  - scope: `error handling, dangerous defaults, structure, dead code`
  - files: `["sqlparse/__init__.py", "sqlparse/query_audit.py"]`
  - mode: `full`
  - budget: `{"budget_chars": 200000, "dropped": [], "trimmed": [], "used_chars": 3725}`

## 3. Specialist agents

- `+0.069s` **security agent returned 6 findings**
  - rules: `["sec-eval", "sec-hardcoded-secret", "sec-inline-api-key", "sec-sql-ast", "sec-weak-hash", "sec-weak-hash-ast"]`
  - findings (6):
    - `sec-hardcoded-secret` sqlparse/query_audit.py:11 critical Hardcoded credential in source
    - `sec-inline-api-key` sqlparse/query_audit.py:11 critical Live-looking API key literal
    - `sec-eval` sqlparse/query_audit.py:6 high Dynamic code evaluation
    - `sec-weak-hash` sqlparse/query_audit.py:17 medium Weak hash function
    - `sec-sql-ast` sqlparse/query_audit.py:22 critical SQL built by string interpolation
    - `sec-weak-hash-ast` sqlparse/query_audit.py:17 medium Weak hash function
- `+0.07s` **performance agent returned 2 findings**
  - rules: `["perf-quadratic-nested-loop", "perf-string-concat-in-loop"]`
  - findings (2):
    - `perf-quadratic-nested-loop` sqlparse/query_audit.py:30 high Quadratic nested loop over the same collection
    - `perf-string-concat-in-loop` sqlparse/query_audit.py:39 low String built by += inside a loop
- `+0.07s` **coverage agent returned 2 findings**
  - rules: `["cov-changed-symbol-tests-untouched", "cov-new-module-untested"]`
  - findings (2):
    - `cov-changed-symbol-tests-untouched` sqlparse/__init__.py:75 low Behaviour changed with no test change
    - `cov-new-module-untested` sqlparse/query_audit.py:1 high New module has no tests
- `+0.071s` **quality agent returned 1 findings**
  - rules: `["qual-unused-import"]`
  - findings (1):
    - `qual-unused-import` sqlparse/query_audit.py:9 low Unused import

## 4. Verifier

- `+0.073s` **re-checked every finding against the head tree**
  - raw: `11`
  - kept: `8`
  - dropped: `3`
  - downgraded: `0`
  - decisions (11):
    - `sec-hardcoded-secret` sqlparse/query_audit.py:11 keep -> None (confirmed against head source and inside the change)
    - `sec-inline-api-key` sqlparse/query_audit.py:11 drop -> None (duplicate: the security agent already reported this line in the same category)
    - `sec-eval` sqlparse/query_audit.py:6 drop -> None (match sits inside a comment or string literal (documentation or an example), not executable code)
    - `sec-weak-hash` sqlparse/query_audit.py:17 keep -> None (confirmed against head source and inside the change)
    - `sec-sql-ast` sqlparse/query_audit.py:22 keep -> None (confirmed against head source and inside the change)
    - `sec-weak-hash-ast` sqlparse/query_audit.py:17 drop -> None (duplicate: the security agent already reported this line in the same category)
    - `perf-quadratic-nested-loop` sqlparse/query_audit.py:30 keep -> None (confirmed against head source and inside the change)
    - `perf-string-concat-in-loop` sqlparse/query_audit.py:39 keep -> None (confirmed against head source and inside the change)
    - `cov-changed-symbol-tests-untouched` sqlparse/__init__.py:75 keep -> None (confirmed against head source and inside the change)
    - `cov-new-module-untested` sqlparse/query_audit.py:1 keep -> None (confirmed against head source and inside the change)
    - `qual-unused-import` sqlparse/query_audit.py:9 keep -> None (confirmed against head source and inside the change)

## 5. Sandbox test runs

- `+0.117s` **running the test suite on the baseline**
  - rev: `7d5bbe37a3`
  - runner: `pytest`
- `+1.795s` **baseline finished**
  - cmd: `["/usr/bin/python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml", "/tmp/prguard-ia1q_4ea/junit-7d5bbe37a3.xml", "-o", "cache_dir=/tmp/prguard-ia1q_4ea/pcache"]`
  - counts: `{"error": 0, "failed": 0, "passed": 538, "skipped": 0, "xfailed": 2, "xpassed": 0}`
  - duration: `1.67`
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
    537 passed, 2 xfailed, 1 xpassed, 1 warning in 1.45s
    ```
- `+3.44s` **head finished**
  - cmd: `["/usr/bin/python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml", "/tmp/prguard-ia1q_4ea/junit-01fe07b65c.xml", "-o", "cache_dir=/tmp/prguard-ia1q_4ea/pcache"]`
  - counts: `{"error": 0, "failed": 2, "passed": 536, "skipped": 0, "xfailed": 2, "xpassed": 0}`
  - duration: `1.64`
  - output tail:

    ```
    E         ? ++++++
    
    tests/test_split.py:283: AssertionError
    =============================== warnings summary ===============================
    ../../../home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636
      /home/sandbox/.local/lib/python3.10/site-packages/_pytest/config/__init__.py:1636: PytestConfigWarning: Unknown config option: cache_dir
      
        self._warn_or_fail_if_strict(f"Unknown config option: {key}\n")
    
    -- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
    =========================== short test summary info ============================
    FAILED tests/test_split.py::test_split_quotes_with_new_line - assert 'select ...
    FAILED tests/test_split.py::test_split_begin_transaction_formatted - Assertio...
    2 failed, 535 passed, 2 xfailed, 1 xpassed, 1 warning in 1.42s
    ```

## 6. Regression guard

- `+3.44s` **compared the two runs**
  - status: `ok`
  - newly_failing: `[{"now": "failed", "test": "tests.test_split::test_split_begin_transaction_formatted", "was": "passed"}, {"now": "failed", "test": "tests.test_split::test_split_quotes_with_new_line", "was": "passed"}]`
  - runtime_delta: `-0.025`
  - coverage_of_change: `{"baseline_tests": 540, "head_tests": 540, "new_tests": 0, "removed_tests": 0}`

## 7. Gate

- `+3.44s` **decision: BLOCKED**
  - reasons: `["critical Hardcoded credential in source at sqlparse/query_audit.py:11 (sec-hardcoded-secret)", "critical SQL built by string interpolation at sqlparse/query_audit.py:22 (sec-sql-ast)", "2 test(s) that passed on the baseline now fail"]`
  - warnings: `["high New module has no tests at sqlparse/query_audit.py:1", "high Quadratic nested loop over the same collection at sqlparse/query_audit.py:30", "medium Weak hash function at sqlparse/query_audit.py:17"]`
  - counts: `{"critical": 2, "high": 2, "low": 3, "medium": 1}`

## Final report

# prguard report: BLOCKED

| | |
|---|---|
| repository | `/tmp/demo/sqlparse` |
| base | `master` (`7d5bbe37a3`) |
| head | `feature/query-audit` (`01fe07b65c`) |
| change | 2 files, +42/-1 |
| findings | 8 kept, 3 dropped, 11 raw |
| sandbox | baseline: 538 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.67s) | head: 536 passed, 2 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.64s) |

## What blocks the commit
- critical Hardcoded credential in source at sqlparse/query_audit.py:11 (sec-hardcoded-secret)
- critical SQL built by string interpolation at sqlparse/query_audit.py:22 (sec-sql-ast)
- 2 test(s) that passed on the baseline now fail

## Warnings
- high New module has no tests at sqlparse/query_audit.py:1
- high Quadratic nested loop over the same collection at sqlparse/query_audit.py:30
- medium Weak hash function at sqlparse/query_audit.py:17

## Findings that survived verification (8)

| severity | agent | location | finding | confidence |
|---|---|---|---|---|
| critical | security | `sqlparse/query_audit.py:11` | Hardcoded credential in source | 0.90 |
| critical | security | `sqlparse/query_audit.py:22` | SQL built by string interpolation | 0.90 |
| high | coverage | `sqlparse/query_audit.py:1` | New module has no tests | 0.90 |
| high | performance | `sqlparse/query_audit.py:30` | Quadratic nested loop over the same collection | 0.85 |
| medium | security | `sqlparse/query_audit.py:17` | Weak hash function | 0.75 |
| low | quality | `sqlparse/query_audit.py:9` | Unused import | 0.85 |
| low | performance | `sqlparse/query_audit.py:39` | String built by += inside a loop | 0.65 |
| low | coverage | `sqlparse/__init__.py:75` | Behaviour changed with no test change | 0.60 |

## Dropped by the verifier (3)

| agent | location | claim | why it was dropped |
|---|---|---|---|
| security | `sqlparse/query_audit.py:11` | Live-looking API key literal | duplicate: the security agent already reported this line in the same category |
| security | `sqlparse/query_audit.py:6` | Dynamic code evaluation | match sits inside a comment or string literal (documentation or an example), not executable code |
| security | `sqlparse/query_audit.py:17` | Weak hash function | duplicate: the security agent already reported this line in the same category |

## Sandbox and regression guard

| | baseline | head |
|---|---|---|
| commit | `7d5bbe37a3` | `01fe07b65c` |
| runner | pytest | pytest |
| result | 538 passed, 0 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.67s) | 536 passed, 2 failed, 0 error, 0 skipped, 2 xfailed, 0 xpassed (1.64s) |

- 2 test(s) that passed on the baseline now fail:
-   - tests.test_split::test_split_begin_transaction_formatted (passed -> failed)
-   - tests.test_split::test_split_quotes_with_new_line (passed -> failed)

## Agent activity

| agent | scope | findings | kept | dropped | context budget used |
|---|---|---|---|---|---|
| security | secrets, injection, unsafe deserialization, transport and crypto | 6 | 3 | 3 | 3725/240000 chars |
| performance | algorithmic complexity, hot loops, N+1 access, allocation churn | 2 | 2 | 0 | 3725/200000 chars |
| coverage | untested new code, deleted tests, skipped tests, stale test files | 2 | 2 | 0 | 3725/120000 chars |
| quality | error handling, dangerous defaults, structure, dead code | 1 | 1 | 0 | 3725/200000 chars |
