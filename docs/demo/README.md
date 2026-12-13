# The two runs behind the screenshots

Both runs are against [sqlparse](https://github.com/andialbrecht/sqlparse) at commit `7d5bbe3` (`master`, 540 tests: 538 passing, 2 expected failures). The upstream repository is untouched. The blocked run is a local branch, the allowed run is uncommitted work in the same clone.

Environment: Python 3.10.12, pytest 9.2.0. prguard uses pytest when it is importable and falls back to `unittest`.

## Reproduce the blocked run

```bash
git clone https://github.com/andialbrecht/sqlparse.git
cd sqlparse
git checkout -b feature/query-audit
git apply /path/to/prguard/docs/demo/change-blocked.diff
git add -A
git commit -q -m "Add query audit helpers and normalise statement whitespace in split()"

python3 -m prguard check --repo . --base master --head feature/query-audit --out out-blocked
```

Expected: exit code `2`, `COMMIT BLOCKED`, 11 raw findings, 8 kept, 3 dropped, 2 critical, 2 regressions, baseline 538 passed, head 536 passed and 2 failed.

## Reproduce the allowed run

```bash
git checkout master
git apply /path/to/prguard/docs/demo/change-allowed.diff
git add -A

python3 -m prguard check --repo . --base master --head worktree \
    --commit -m "Add truncate helper for long statements" --out out-allowed
```

Expected: exit code `0`, `COMMIT ALLOWED`, 0 findings, 538 to 541 passing tests, 3 new tests, and a new commit created by `--commit`.

## What is in the blocked diff

| file | change | who should catch it |
|---|---|---|
| `sqlparse/query_audit.py` | `API_KEY = "sk_live_..."` in module scope | security, `sec-hardcoded-secret` |
| `sqlparse/query_audit.py` | `cursor.execute("... '%s'" % value)` | security, `sec-sql-ast` |
| `sqlparse/query_audit.py` | `hashlib.md5()` keying the audit cache | security, `sec-weak-hash` |
| `sqlparse/query_audit.py` | `for user in users: for peer in users:` | performance, `perf-quadratic-nested-loop` |
| `sqlparse/query_audit.py` | `eval(...)` inside the module docstring | nobody. The verifier drops it as prose, on purpose |
| `sqlparse/query_audit.py` | no test file anywhere | coverage, `cov-new-module-untested` |
| `sqlparse/__init__.py` | `split()` normalises whitespace | regression guard, 2 tests that used to pass now fail |

## Files

| file | what it is |
|---|---|
| `change-blocked.diff` | the reviewed change, as prguard captured it |
| `change-allowed.diff` | the clean change, as prguard captured it |
| `run-transcript-blocked.md` | raw `run-transcript.md` from the blocked run, unedited |
| `run-transcript-allowed.md` | raw `run-transcript.md` from the allowed run, unedited |

The screenshots in [`../images`](../images) are headless Chrome renders of the `report.html` those runs produced.
