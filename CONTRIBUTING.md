# Contributing

Thanks for looking. prguard is small on purpose: standard library only, no network calls, no build step.

## Run the tests

```bash
python3 -m unittest discover -s tests
```

25 tests, well under a second. Add a test with every change; a pull request that only adds a rule without a test for it will be asked for one.

## Ground rules

- **Python 3.9 or newer, standard library only.** No new dependencies. If you need something that is not in the standard library, it probably belongs in a different tool.
- **Findings are data.** Agents return `Finding` objects. Nothing downstream should parse prose.
- **Every drop needs a reason.** If you add a verifier check, write the reason string it records. The transcript is the product as much as the verdict is.
- **No network, ever.** The whole point is that the same change gives the same answer on a plane.

## Adding a rule

1. Add it to the rule table in `prguard/agents/<agent>.py`, with an id, severity, title, message, suggestion and confidence.
2. Prefer the syntax tree over a regex when the shape matters. A regex that fires on a comment is a false positive waiting to be written.
3. Add a unit test in `tests/test_agents.py` for a hit and for a near miss.
4. If the rule can fire on something that is not really a problem, add a probe to `prguard/verifier.py` so the verifier can settle it.

## Adding an agent

Subclass `Agent` from `prguard/agents/base.py`, set `name`, `category`, `description`, `rules`, and implement `review()`. The coordinator, the context budget, the verifier and the report pick it up without changes.

## Adding a model-backed reviewer

Implement `Agent.review()` so it returns the same `Finding` objects from whatever backend you like. Keep the confidence field honest: the verifier and the gate both read it.

## Pull requests

- One change per pull request, with the reason in the description.
- Run prguard on its own change before you open it:

  ```bash
  python3 -m prguard check --repo . --base main --head worktree
  ```

- Keep the reports out of the diff. `review-out/` is already in `.gitignore`.
