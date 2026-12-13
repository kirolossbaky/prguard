# prguard

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](#requirements)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](#requirements)
[![Tests](https://img.shields.io/badge/tests-25%20passing-brightgreen)](#tests)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Network](https://img.shields.io/badge/network-none-lightgrey)](#requirements)

**A code review that has to prove its findings, and a test run that has to prove the change.**

prguard reviews a git change before it lands. A coordinator splits the diff across four specialist reviewers (security, performance, test coverage, code quality). A verifier then re-checks every single finding against the real source and throws out the ones that do not hold. The project's own test suite runs in a throwaway export of both the baseline and the change, and a regression guard compares the two runs test by test. If something that used to pass now fails, or a verified critical is left standing, the commit does not happen.

```console
$ python3 -m prguard check --repo ~/code/myproject --base main --head feature/query-audit

prguard  COMMIT BLOCKED  main..feature/query-audit
2 files changed, +42/-1 lines
Blocking:
  x critical Hardcoded credential in source at sqlparse/query_audit.py:11
  x critical SQL built by string interpolation at sqlparse/query_audit.py:22
  x 2 test(s) that passed on the baseline now fail
Warnings:
  ! high New module has no tests at sqlparse/query_audit.py:1
  ! high Quadratic nested loop over the same collection at sqlparse/query_audit.py:30
Findings kept: 8 | dropped by verifier: 3 | raw from agents: 11
```

## Why it is built this way

A linter prints warnings and hopes you read them. prguard does three things a linter does not:

1. **Every finding is re-derived before you see it.** The verifier goes back to the head source and checks the claim itself: is the match inside a comment or a docstring, is that collection really a set built once, is that MD5 protecting a credential or keying a cache, did this change actually introduce it. What fails the check is dropped with a written reason, so you can see what was thrown away and why.
2. **The change is tested, not just read.** Both revisions are exported to clean trees and the project's own suite runs on each. The comparison is per test, so "2 tests that used to pass now fail" is a fact, not an estimate.
3. **The verdict is a decision, not a score.** The gate either opens or stays shut, and it prints exactly which findings and which regressions shut it.

## How it works

```mermaid
flowchart TD
    A["git diff base..head"] --> B["1. Coordinator<br/>hunks with real line numbers"]
    B --> C["2. Context handoff<br/>one shared bundle, scoped slices per agent"]
    C --> D1["security"]
    C --> D2["performance"]
    C --> D3["coverage"]
    C --> D4["quality"]
    D1 --> E["4. Verifier<br/>six checks, drops what does not hold"]
    D2 --> E
    D3 --> E
    D4 --> E
    E --> F["5. Sandbox<br/>run the suite on baseline and on head"]
    F --> G["6. Regression guard<br/>per-test diff of the two runs"]
    G --> H{"7. Gate"}
    E --> H
    H -->|blocked| I["report.html<br/>report.md<br/>run.json<br/>run-transcript.md"]
    H -->|allowed| J["commit"]
```

| stage | what it does |
|---|---|
| 1. Coordinator | resolves both revisions, parses `git diff` into per-file hunks with real line numbers, exports the head commit as a clean tree. That export is the only source of truth for everything after it. |
| 2. Context handoff | builds one shared bundle (diff, head sources, a symbol index, the test map) and gives each agent a scoped slice: only its files, trimmed to the changed hunks under a hard character budget. What was withheld is recorded in the transcript. |
| 3. Specialists | four agents, each returning structured findings (rule, file, line, severity, evidence, confidence), never prose. |
| 4. Verifier | re-derives every finding from head source. Drops what does not hold, downgrades what the change did not introduce, collapses duplicates. |
| 5. Sandbox | exports both revisions separately and runs the project's own suite: `pytest` with junit parsing, or `unittest` as a fallback. Scrubbed environment, its own HOME, `PYTHONPATH` pinned to the tree. |
| 6. Regression guard | compares per-test outcomes. Newly failing tests are regressions and block. Still failing tests are pre-existing. Removed tests block. New and newly passing tests are reported. |
| 7. Gate | blocks on a verified critical finding, a regression, a removed test, a sandbox that could not run, or an agent that failed to finish. |

## Requirements

Python 3.9 or newer. That is the whole list.

No API key, no network calls, no accounts, no dependencies to install. The reviewer agents are deterministic rule engines with their own scopes and budgets, so the same change gives the same findings twice.

## Quickstart

```bash
git clone https://github.com/kirolossbaky/prguard.git
cd prguard

# review a branch, write the reports to ./review-out
python3 -m prguard check --repo ~/code/myproject --base main --head feature/thing --out review-out

# review uncommitted work, then commit it only if the gate opens
python3 -m prguard check --repo ~/code/myproject --base main --head worktree \
    --commit -m "Add audit helpers"
```

Exit codes: `0` the change may be committed, `2` the gate is closed, `1` the tool itself failed.

## Screenshots

Real runs, not mockups. Both are on the same repository: [sqlparse](https://github.com/andialbrecht/sqlparse) at `master`, 540 tests (538 passing, 2 expected failures).

**Blocked.** A branch that adds a query-audit module and "tidies" whitespace in `split()`. Two criticals, two regressions, three findings thrown out by the verifier.

![prguard report: commit blocked](docs/images/report-blocked.png)

**Allowed.** A small helper plus three tests. Nothing to report, the suite goes from 538 to 541 passing, and the commit is created.

![prguard report: commit allowed](docs/images/report-allowed.png)

## A real blocked review, line by line

The branch is in [`docs/demo/change-blocked.diff`](docs/demo/change-blocked.diff) and the full stage-by-stage log is in [`docs/demo/run-transcript-blocked.md`](docs/demo/run-transcript-blocked.md).

| what was planted | who caught it | outcome |
|---|---|---|
| a live-looking API key in source | security | `critical`, blocked |
| SQL assembled with `%` and passed to `execute()` | security | `critical`, blocked |
| MD5 used to key the audit cache | security | `medium` warning, kept |
| nested loop over the same list | performance | `high` warning, kept |
| new module with no tests | coverage | `high` warning, kept |
| `split()` normalising whitespace, breaking 2 tests | regression guard | 2 regressions, blocked |

What the verifier threw away in the same run, with its reasons:

- `eval(...)` on line 6, which sits inside the module docstring as an example. Code, not prose.
- two duplicates, the same line reported by both a regex rule and a syntax-tree rule.

The run: 11 findings from the agents, 8 kept, 3 dropped, baseline 538 passed, head 536 passed and 2 failed, verdict `BLOCKED`.

## A real clean review

[`docs/demo/change-allowed.diff`](docs/demo/change-allowed.diff) adds a `truncate()` helper and three tests for it. Zero findings, 538 to 541 passing tests, verdict `ALLOWED`, and the commit is created by `--commit`. The log is in [`docs/demo/run-transcript-allowed.md`](docs/demo/run-transcript-allowed.md).

## The agents

| agent | looks for |
|---|---|
| `security` | hardcoded credentials, SQL built by interpolation, `eval`/`exec`, `pickle.loads`, `shell=True`, `verify=False`, `yaml.load`, `os.system`, MD5/SHA1, debug flags |
| `performance` | nested loops over the same collection, membership tests against sequences in loops, sorting, regex compiling, opening files or sleeping inside loops, N+1-shaped calls, strings built with `+=` |
| `coverage` | new modules and symbols no test references, tests deleted, tests skipped, changed behaviour with no test change |
| `quality` | bare `except`, swallowed exceptions, mutable default arguments, deep nesting, long functions, unused imports, new TODOs, `print` in library code |

Regex rules run on added lines only. Everything structural is derived from the syntax tree inside an actual loop or function, so a comment or a one-off call never looks like a hot path.

## What the verifier actually checks

1. **Suppression.** A `# prguard: ignore` on the line, or on the line above it, wins.
2. **Source presence.** The file and line must still exist at head.
3. **Code, not prose.** The match must be executable. A match inside a comment or a docstring is documentation, not a bug.
4. **Rule probe.** Rule-specific re-derivation: is that collection really a set or dict built once, so the lookup is O(1)? Do both loops really walk the same iterable? Is that MD5 protecting a credential, or just keying a cache? Is the mutable default still there in the syntax tree?
5. **Inside the change.** A finding on a context line is downgraded to pre-existing instead of blamed on this diff.
6. **Duplicates.** Two agents claiming the same line and category collapse into one finding.

Every decision, including every drop, is written to the transcript with its reason.

## Outputs

| file | what it is |
|---|---|
| `report.html` | self-contained page: verdict, blocking reasons, findings, drops, sandbox table, agent activity |
| `report.md` | the same report as Markdown, for a PR comment |
| `run.json` | the full machine readable result |
| `run-transcript.md` | stage by stage: context handoff, every agent dispatch, every finding, every verifier decision, both sandbox commands with log tails |
| `run-transcript.jsonl` | the same events, one JSON object per line |
| `change.patch`, `change.diff` | the reviewed change |

## Design decisions

**Rule engines instead of a language model.** It runs offline, it is free, it gives the same answer twice, and it can explain every finding with a rule id and a line. The cost is that it cannot judge what a rule cannot express. The extension point is one method: `Agent.review()` returning the same `Finding` objects. Everything downstream, including verification, keeps working unchanged.

**A verifier in front of the developer.** Raw agent output is noisy. Re-deriving each claim from the head source is cheap, and it is the difference between a report people trust and a report people scroll past.

**An export, not a container.** The sandbox is a fresh `git archive` tree with its own HOME and `PYTHONPATH` pinned to the tree. That is enough isolation to be honest about test results without pretending to be a VM.

**Per-test comparison instead of counts.** "538 passed, 0 failed" before and "536 passed, 2 failed" after is a regression. Two runs with the same total but different failures is not, and only a per-test diff can tell the difference.

**Structured findings all the way down.** Agents return data, the verifier mutates data, the report renders data. Nothing parses prose, so nothing is lost between stages.

## What is real, and what is not

Real and exercised in the runs above:

- git diff parsing, per-file hunks, added and removed line maps
- all four agents, including their syntax-tree checks
- the verifier's six checks and its ranking
- sandbox export, test execution, junit parsing, baseline vs head comparison
- the gate, the reports, the transcript, and `--commit`
- 25 unit tests for the pieces above

Deliberately not built:

- **There is no language model in this.** The agents are deterministic rule engines with separate scopes, budgets and output schemas. If you want judgement a rule cannot express ("this refactor quietly changes semantics"), that is the `Agent.review()` extension point.
- **The coverage agent is static.** It maps changed symbols to test files by parsing both. It does not instrument line coverage. It answers "is this exercised?", not "is every branch exercised?".
- **The sandbox is an export, not a container.** No VM, no network namespace, and it does not install dependencies, so a project whose tests need packages that are not already importable reports "the runner produced no test results" rather than a fake green.
- **Python only.** The indexer, the agents and the AST checks all assume `.py`.
- **Heuristics have a ceiling.** The performance rules flag shapes, not measured slowness. The secret rules know common placeholder patterns, not every vendor's key format.
- **Large repositories are capped.** Indexing stops at roughly 3000 Python files.

## Config

`--config prguard.json`, all keys optional:

```json
{
  "block_on": ["critical"],
  "block_on_removed_tests": true,
  "keep_workdir": false
}
```

`block_on` lists the severities that close the gate. `["critical"]` is the default; add `"high"` for a stricter gate. A copy ships as [`prguard.example.json`](prguard.example.json).

## Tests

```bash
python3 -m unittest discover -s tests
```

25 tests, no dependencies, under a tenth of a second.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Issues and pull requests are welcome.

## License

MIT. See [LICENSE](LICENSE).
