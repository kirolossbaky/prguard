"""The coordinator: one change in, one gated decision and a report out."""
import json
import os
import shutil
import tempfile
import time

from . import diffparse, gitutil, regression, report, sandbox
from .agents import default_agents
from .context import ContextBundle, RepoIndex, build_slice
from .verifier import Verifier, gate_decision


class Orchestrator:
    def __init__(self, repo, base, head, outdir, config=None, timeout=900):
        self.repo = os.path.abspath(repo)
        self.base = base
        self.head = head
        self.outdir = os.path.abspath(outdir)
        self.config = config or {}
        self.timeout = timeout
        self.events = []
        self.started = time.time()

    # --- transcript ------------------------------------------------------
    def log(self, stage, message, **data):
        self.events.append({
            "t": round(time.time() - self.started, 3),
            "stage": stage, "message": message, "data": data,
        })

    def run(self):
        os.makedirs(self.outdir, exist_ok=True)
        base_sha = gitutil.rev_parse(self.repo, self.base)
        worktree = self.head.lower() in ("worktree", "working-tree", "wt")
        if worktree:
            # review what is not committed yet, which is the case a gate exists for
            head_sha = "WORKTREE"
            diff_text = gitutil.worktree_diff(self.repo, base_sha)
        else:
            head_sha = gitutil.rev_parse(self.repo, self.head)
            diff_text = gitutil.diff(self.repo, base_sha, head_sha)
        diff = diffparse.parse(diff_text)
        self.log("coordinator", "resolved the change",
                 base=base_sha[:10], head=head_sha[:10],
                 files=[{"path": f.path, "status": f.status,
                         "added": len(f.added_lines), "removed": len(f.removed_lines)}
                        for f in diff.files])
        if not diff.files:
            raise SystemExit("prguard: %s..%s has no changes" % (self.base, self.head))

        workdir = tempfile.mkdtemp(prefix="prguard-")
        try:
            return self._run(base_sha, head_sha, diff, diff_text, workdir)
        finally:
            if not self.config.get("keep_workdir"):
                shutil.rmtree(workdir, ignore_errors=True)

    def _run(self, base_sha, head_sha, diff, diff_text, workdir):
        # 1. the head tree is the single source of truth for every later check
        if head_sha == "WORKTREE":
            head_tree = os.path.join(workdir, "worktree")
            os.makedirs(head_tree, exist_ok=True)
            gitutil.export_worktree(self.repo, head_tree)
        else:
            head_tree = sandbox.export(self.repo, head_sha, workdir)
        sources = {}
        for fd in diff.files:
            if fd.status == "deleted":
                continue
            full = os.path.join(head_tree, fd.path)
            if os.path.exists(full):
                with open(full, "r", encoding="utf-8", errors="replace") as fh:
                    sources[fd.path] = fh.read()
        index = RepoIndex()
        index.tree = head_tree
        index.build(head_tree)
        self.log("coordinator", "built shared context",
                 changed_files=len(sources), indexed_files=len(index.files),
                 test_files=len(index.test_files), symbols=len(index.symbols),
                 parse_errors=len(index.parse_errors))
        bundle = ContextBundle(self.repo, base_sha, head_sha, diff, head_tree,
                               sources, index, self.config)

        # 2. fan the change out to the specialists
        agent_rows = []
        all_findings = []
        for agent in default_agents(self.config):
            started = time.time()
            ctx = build_slice(bundle, agent, agent.budget_chars)
            self.log("dispatch", "handed context to the %s agent" % agent.name,
                     scope=agent.description, files=sorted(ctx.files),
                     withheld=ctx.dropped, mode=getattr(ctx, "mode", "full"),
                     budget=ctx.budget_note)
            try:
                findings = agent.review(ctx)
                error = None
            except Exception as exc:  # one agent must not take down the review
                findings, error = [], "%s: %s" % (type(exc).__name__, exc)
                self.log("agent", "%s agent failed" % agent.name, error=error)
            all_findings.extend(findings)
            agent_rows.append({
                "name": agent.name, "description": agent.description,
                "findings": len(findings), "kept": 0, "dropped": 0,
                "budget_chars": agent.budget_chars, "used_chars": ctx.used_chars,
                "trimmed": bool(ctx.trimmed), "error": error,
                "duration": round(time.time() - started, 3),
            })
            self.log("agent", "%s agent returned %d findings" % (agent.name, len(findings)),
                     rules=sorted({f.rule for f in findings}),
                     findings=[{"rule": f.rule, "path": f.path, "line": f.line,
                                "severity": f.severity, "title": f.title} for f in findings])

        # 3. verification: keep what is real, drop the rest
        verifier = Verifier(bundle, self.config)
        kept, verdicts = verifier.verify(all_findings)
        kept_ids = {f.id for f in kept}
        for row in agent_rows:
            row["kept"] = sum(1 for f in kept if f.agent == row["name"])
            row["dropped"] = sum(1 for v in verdicts if v["agent"] == row["name"]
                                 and v["decision"] == "drop")
        self.log("verifier", "re-checked every finding against the head tree",
                 raw=len(all_findings), kept=len(kept),
                 dropped=sum(1 for v in verdicts if v["decision"] == "drop"),
                 downgraded=sum(1 for v in verdicts if v["decision"] == "downgrade"),
                 decisions=[{"rule": v["rule"], "path": v["path"], "line": v["line"],
                             "decision": v["decision"], "reason": v["reason"]} for v in verdicts])

        # 4. sandbox: run the project's own suite on the baseline and on the change
        self.log("sandbox", "running the test suite on the baseline",
                 rev=base_sha[:10], runner=sandbox.detect_runner(head_tree))
        baseline = sandbox.run_suite(self.repo, base_sha, workdir, timeout=self.timeout)
        self.log("sandbox", "baseline finished", cmd=baseline.cmd, counts=baseline.counts,
                 duration=round(baseline.duration, 2), error=baseline.error,
                 log_tail=baseline.log[-1200:])
        head_run = sandbox.run_suite(self.repo, head_sha, workdir, timeout=self.timeout, tree=head_tree)
        self.log("sandbox", "head finished", cmd=head_run.cmd, counts=head_run.counts,
                 duration=round(head_run.duration, 2), error=head_run.error,
                 log_tail=head_run.log[-1600:])

        # 5. regression guard
        reg = regression.compare(baseline, head_run)
        reg_lines = regression.verdict_lines(reg)
        self.log("regression", "compared the two runs", **{k: v for k, v in reg.items()
                                                           if k in ("status", "runtime_delta",
                                                                    "newly_failing", "still_failing",
                                                                    "new_tests", "removed_tests",
                                                                    "coverage_of_change")})

        # 6. gate
        agent_errors = [a for a in agent_rows if a.get("error")]
        gate = gate_decision(kept, reg, self.config, agent_errors)
        self.log("gate", "decision: %s" % ("BLOCKED" if gate["blocked"] else "ALLOWED"),
                 reasons=gate["reasons"], warnings=gate["warnings"][:10], counts=gate["counts"])

        result = {
            "repo": self.repo, "base": self.base, "head": self.head,
            "base_sha": base_sha, "head_sha": head_sha,
            "diff": {
                "added": diff.added_line_count, "removed": diff.removed_line_count,
                "files": [{"path": f.path, "status": f.status,
                           "added": len(f.added_lines), "removed": len(f.removed_lines)}
                          for f in diff.files],
            },
            "agents": agent_rows,
            "findings": [f.to_dict() for f in kept],
            "agent_errors": [{"name": a["name"], "error": a["error"]} for a in agent_errors],
            "verifier": {"raw": len(all_findings), "kept": len(kept),
                         "dropped": sum(1 for v in verdicts if v["decision"] == "drop"),
                         "downgraded": sum(1 for v in verdicts if v["decision"] == "downgrade")},
            "verdicts": verdicts,
            "sandbox": {"baseline": _run_dict(baseline), "head": _run_dict(head_run)},
            "regression": reg,
            "regression_lines": reg_lines,
            "gate": gate,
            "duration": round(time.time() - self.started, 2),
            "artifacts": {},
        }

        # 7. artifacts
        paths = {
            "markdown": os.path.join(self.outdir, "report.md"),
            "html": os.path.join(self.outdir, "report.html"),
            "json": os.path.join(self.outdir, "run.json"),
            "transcript_md": os.path.join(self.outdir, "run-transcript.md"),
            "transcript_jsonl": os.path.join(self.outdir, "run-transcript.jsonl"),
            "patch": os.path.join(self.outdir, "change.patch"),
            "diff": os.path.join(self.outdir, "change.diff"),
        }
        with open(paths["diff"], "w", encoding="utf-8") as fh:
            fh.write(diff_text)
        try:
            with open(paths["patch"], "w", encoding="utf-8") as fh:
                if head_sha == "WORKTREE":
                    fh.write(diff_text)
                else:
                    fh.write(gitutil.patch(self.repo, base_sha, head_sha))
        except gitutil.GitError:
            paths.pop("patch")
        result["artifacts"] = paths
        with open(paths["json"], "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, sort_keys=True)
        with open(paths["markdown"], "w", encoding="utf-8") as fh:
            fh.write(report.markdown(result))
        with open(paths["html"], "w", encoding="utf-8") as fh:
            fh.write(report.html(result))
        with open(paths["transcript_jsonl"], "w", encoding="utf-8") as fh:
            for event in self.events:
                fh.write(json.dumps(event, sort_keys=True) + "\n")
        with open(paths["transcript_md"], "w", encoding="utf-8") as fh:
            fh.write(self.transcript(result))
        return result

    # --- transcript rendering -------------------------------------------
    STAGES = (
        ("coordinator", "1. Coordinator"),
        ("dispatch", "2. Context handoff"),
        ("agent", "3. Specialist agents"),
        ("verifier", "4. Verifier"),
        ("sandbox", "5. Sandbox test runs"),
        ("regression", "6. Regression guard"),
        ("gate", "7. Gate"),
    )

    def transcript(self, result):
        out = ["# prguard run transcript", ""]
        out.append("repo `%s`  " % result["repo"])
        out.append("base `%s` (%s) -> head `%s` (%s)  "
                   % (result["base"], result["base_sha"][:10], result["head"], result["head_sha"][:10]))
        out.append("decision: **%s**  " % ("BLOCKED" if result["gate"]["blocked"] else "ALLOWED"))
        out.append("wall clock: %ss  " % result["duration"])
        out.append("events: %d" % len(self.events))
        for stage, title in self.STAGES:
            events = [e for e in self.events if e["stage"] == stage]
            if not events:
                continue
            out.append("")
            out.append("## %s" % title)
            out.append("")
            for event in events:
                out.append("- `+%ss` **%s**" % (event["t"], event["message"]))
                for key, value in (event.get("data") or {}).items():
                    if value in (None, [], {}, ""):
                        continue
                    out.extend(_render_field(key, value))
        out.append("")
        out.append("## Final report")
        out.append("")
        out.append(report.markdown(result))
        return "\n".join(out)


def _render_field(key, value):
    lines = []
    if key in ("findings", "decisions") and isinstance(value, list):
        lines.append("  - %s (%d):" % (key, len(value)))
        for item in value[:40]:
            if not isinstance(item, dict):
                lines.append("    - %s" % item)
                continue
            if "decision" in item:
                lines.append("    - `%s` %s:%s %s -> %s (%s)"
                             % (item.get("rule"), item.get("path"), item.get("line"),
                                item.get("decision"), item.get("title"), item.get("reason")))
            else:
                lines.append("    - `%s` %s:%s %s %s"
                             % (item.get("rule"), item.get("path"), item.get("line"),
                                item.get("severity", ""), item.get("title", "")))
        if len(value) > 40:
            lines.append("    - ... %d more" % (len(value) - 40))
        return lines
    if key == "log_tail":
        lines.append("  - output tail:")
        lines.append("")
        lines.append("    ```")
        for line in str(value).strip().splitlines()[-14:]:
            lines.append("    " + line)
        lines.append("    ```")
        return lines
    if isinstance(value, (list, dict)):
        rendered = json.dumps(value, sort_keys=True)
        if len(rendered) > 600:
            rendered = rendered[:600] + " ...(truncated in transcript)"
        lines.append("  - %s: `%s`" % (key, rendered))
        return lines
    lines.append("  - %s: `%s`" % (key, value))
    return lines


def _run_dict(run):
    return {
        "rev": run.rev[:10], "runner": run.runner, "cmd": run.cmd,
        "returncode": run.returncode, "duration": round(run.duration, 2),
        "counts": run.counts, "error": run.error,
        "tests": len(run.tests),
    }
