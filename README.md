# prguard

Multi-agent code review with a sandbox test run and a regression guard.

You point it at a git change. A coordinator splits the diff across four
specialist reviewers, a verifier re-checks every finding against the real
source and throws away the false positives, the project's own test suite runs
in a throwaway export of both the baseline and the change, and a regression
guard compares the two runs. Nothing gets committed unless the gate opens.

Python 3.8+, standard library only. No API key, no network calls, no accounts.

## Run it

```bash
# review uncommitted work, then commit it if the gate allows
python3 -m prguard check --repo ~/code/myproject --base main --head worktree --commit -m "Add audit helpers"

# review a branch
python3 -m prguard check --repo ~/code/myproject --base main --head feature/query-audit --out review-out
```

Exit codes: `0` allowed, `2` blocked, `1` the tool itself failed.

## The seven stages

1. **Coordinator.** Resolves both revisions, takes `git diff`, parses it into
   per-file hunks with real line numbers, exports the head commit as a clean
   tree (that export is the only source of truth for everything after).
2. **Context handoff.** Builds one shared bundle (diff, head sources, a symbol
   index of the repository, the test map) and gives each agent a scoped slice:
   only the files its rules apply to, trimmed to the changed hunks under a hard
   character budget. What was withheld is recorded in the transcript.
3. **Specialists.** Each returns structured findings (rule, file, line,
   severity, evidence, confidence), never prose.
4. **Verifier.** Re-derives every finding from the head source. Drops what does
   not hold, downgrades what the change did not introduce, collapses duplicates.
5. **Sandbox.** Runs the project's suite (`pytest` with junit parsing, or
   `unittest` as a fallback) on the baseline and on the change, in separate
   exports with a scrubbed environment.
6. **Regression guard.** Compares per-test outcomes: newly failing tests are
   regressions and block; still failing tests are pre-existing; removed tests
   block; new tests and newly passing tests are reported.
7. **Gate.** Blocks on a verified critical finding, a regression, a removed
   test, a sandbox that could not run, or an agent that failed to finish.

## The agents

| agent | looks for |
|---|---|
| `security` | hardcoded credentials, SQL built by interpolation, `eval`/`exec`, `pickle.loads`, `shell=True`, `verify=False`, `yaml.load`, `os.system`, MD5/SHA1 |
| `performance` | nested loops over the same collection, membership tests against sequences in loops, sorting/regex-compiling/opening/sleeping inside loops, N+1-shaped calls, `+=` string building |
| `coverage` | new modules and symbols no test references, tests deleted, tests skipped, changed behaviour with no test change |
| `quality` | bare `except`, swallowed exceptions, mutable default arguments, deep nesting, long functions, unused imports, new TODOs, `print` in library code |

Regex rules run line by line on added lines; everything structural is derived
from the syntax tree inside an actual loop or function, so a comment or a
one-off call never looks like a hot path.

## What the verifier actually checks

1. **Suppression.** `# prguard: ignore` on the line or the line above wins.
2. **Source presence.** The file and line must still exist at head.
3. **Code, not prose.** The match must be executable code. A match inside a
   comment or a docstring is documentation, not a bug. (An ordinary string
   literal is still evidence for a secret rule, but for every other rule a
   pattern inside quotes is quoted text.)
4. **Rule probe.** Rule-specific re-derivation: is that collection really a
   set/dict built once, so the lookup is O(1)? Do both loops really walk the
   same iterable? Is that MD5 protecting a credential, or just keying a cache?
   Is the mutable default still there in the syntax tree?
5. **Inside the change.** A finding on a context line is downgraded to
   pre-existing rather than blamed on this diff.
6. **Duplicates.** Two agents claiming the same line and category collapse to
   one finding.

Every decision, including every drop, is written to the transcript with its
reason.

## Outputs

| file | what it is |
|---|---|
| `report.html` | self-contained page: verdict, blocking reasons, findings, drops, sandbox table, agent activity |
| `report.md` | the same report as Markdown |
| `run.json` | the full machine-readable result |
| `run-transcript.md` | stage-by-stage transcript: context handoff, every agent dispatch, every finding, every verifier decision, both sandbox commands with log tails |
| `run-transcript.jsonl` | the same events, one JSON object per line |
| `change.patch`, `change.diff` | the reviewed change |

## Config

`--config prguard.json` (all keys optional):

```json
{
  "block_on": ["critical"],
  "block_on_removed_tests": true,
  "keep_workdir": false
}
```

`block_on` lists the severities that close the gate. `["critical"]` is the
default; add `"high"` for a stricter gate.

## What is real, and what is not

Real, working, exercised in the demo:

- git diff parsing, per-file hunks, added/removed line maps
- all four agents, including their syntax-tree checks
- the verifier's six checks and its ranking
- sandbox export, test execution, junit parsing, baseline vs head comparison
- the gate, the reports, the transcript, and `--commit`
- 25 unit tests for the pieces above (`python3 -m unittest discover -s tests`)

Deliberately not built:

- **There is no language model in this.** The "agents" are deterministic rule
  engines with separate scopes, budgets and output schemas. That is why it runs
  free, offline, and gives the same answer twice. If you want judgement a rule
  cannot express ("this refactor quietly changes semantics"), the extension
  point is one method: `Agent.review()` returning the same `Finding` objects.
  Everything downstream, including verification, keeps working.
- **The coverage agent is static.** It maps changed symbols to test files by
  parsing both; it does not instrument line coverage. It answers "is this
  exercised?" not "is every branch of it exercised?".
- **The sandbox is an export, not a container.** Fresh `git archive` tree, its
  own HOME, `PYTHONPATH` pinned to the tree, bytecode writing off. It is not a
  VM, there is no network namespace, and it does not install dependencies, so a
  project whose tests need packages that are not already importable will report
  "the runner produced no test results" rather than a fake green.
- **Python only.** The indexer, agents and AST checks all assume `.py`.
- **Heuristics have a ceiling.** The performance rules flag shapes, not
  measured slowness; the secret rules know placeholder patterns, not every
  vendor's key format.
- Repositories over ~3000 Python files are indexed only up to that cap.

## Worked example (sqlparse, 540 tests)

Two runs against the real `sqlparse` repository:

- `feature/query-audit` adds a query-audit module and "optimises" newline
  splitting. Result: **blocked**. Two critical security findings (a live-looking
  API key in source, SQL built by `%` interpolation), five high findings, three
  real test regressions (`test_split_unquoted_newlines` and two format tests
  that passed on the baseline), 13 findings kept out of 24 raw, 11 dropped by
  the verifier with reasons, 5 of those duplicates and 3 genuine false positives
  (two docstring examples, a `frozenset` membership test).
- `feature/truncate-helper` adds a small helper with a test, uncommitted.
  Result: **allowed**, 538 -> 541 passing tests, 3 new tests, and the commit was
  created by `--commit`.
