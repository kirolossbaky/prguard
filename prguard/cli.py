"""Command line entry point."""
import argparse
import json
import os
import subprocess
import sys

from . import gitutil
from .orchestrator import Orchestrator
from .report import console


def _default_base(repo):
    for candidate in ("main", "master"):
        proc = gitutil.run(["git", "-C", repo, "rev-parse", "--verify", candidate], check=False)
        if proc.returncode == 0:
            return candidate
    return "HEAD~1"


def load_config(path):
    if not path:
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="prguard",
        description="Multi-agent code review with a sandbox test run and a regression guard.")
    sub = parser.add_subparsers(dest="command")

    check = sub.add_parser("check", help="review a change and decide whether it may be committed")
    check.add_argument("--repo", default=".", help="path to the git repository")
    check.add_argument("--base", default=None, help="base revision (default: main/master)")
    check.add_argument("--head", default="HEAD", help="head revision (default: HEAD)")
    check.add_argument("--out", default="prguard-out", help="directory for reports and transcript")
    check.add_argument("--config", default=None, help="JSON config file")
    check.add_argument("--timeout", type=int, default=900, help="per test-run timeout in seconds")
    check.add_argument("--json", action="store_true", help="print the run result as JSON")
    check.add_argument("--commit", action="store_true",
                       help="commit the head change if the gate allows it")
    check.add_argument("-m", "--message", default=None, help="commit message for --commit")
    check.add_argument("--keep-workdir", action="store_true", help="keep the sandbox checkout")

    args = parser.parse_args(argv)
    if args.command != "check":
        parser.print_help()
        return 1

    repo = os.path.abspath(args.repo)
    base = args.base or _default_base(repo)
    config = load_config(args.config)
    if args.keep_workdir:
        config["keep_workdir"] = True
    runner = Orchestrator(repo, base, args.head, args.out, config=config, timeout=args.timeout)
    try:
        result = runner.run()
    except gitutil.GitError as exc:
        print("prguard: git error: %s" % exc, file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({
            "blocked": result["gate"]["blocked"], "reasons": result["gate"]["reasons"],
            "findings": len(result["findings"]), "dropped": result["verifier"]["dropped"],
            "regressions": result["regression"].get("newly_failing", []),
            "artifacts": result["artifacts"],
        }, indent=2))
    else:
        print(console(result))

    if args.commit:
        if result["gate"]["blocked"]:
            print("prguard: refusing to commit, the gate is closed", file=sys.stderr)
            return 2
        message = args.message or "prguard: reviewed change"
        proc = subprocess.run(["git", "-C", repo, "commit", "-am", message],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            print("prguard: commit failed: %s" % (proc.stderr or proc.stdout), file=sys.stderr)
            return 1
        print("prguard: committed -> %s" % proc.stdout.strip().splitlines()[0])
    return 2 if result["gate"]["blocked"] else 0
