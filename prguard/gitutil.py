"""Thin git wrapper. Every fact about the change comes from git itself."""
import io
import shutil
import subprocess
import tarfile


class GitError(RuntimeError):
    pass


def run(args, cwd=None, check=True, text=True, timeout=600):
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=text, timeout=timeout)
    if check and proc.returncode != 0:
        err = proc.stderr or ""
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        raise GitError("%s failed (%s): %s" % (" ".join(args), proc.returncode, err[-800:]))
    return proc


def rev_parse(repo, rev):
    return run(["git", "-C", repo, "rev-parse", "--verify", rev]).stdout.strip()


def symbolic_head(repo):
    proc = run(["git", "-C", repo, "symbolic-ref", "--short", "HEAD"], check=False)
    return proc.stdout.strip() or "HEAD"


def diff(repo, base, head, context=3):
    """Unified diff between two commits, no external diff drivers."""
    return run([
        "git", "-C", repo, "diff", "--no-color", "--no-ext-diff",
        "--unified=%d" % context, base, head, "--",
    ]).stdout


def patch(repo, base, head):
    return run([
        "git", "-C", repo, "format-patch", "--stdout", "--no-signature",
        "%s..%s" % (base, head), "--",
    ]).stdout


def name_status(repo, base, head):
    out = run(["git", "-C", repo, "diff", "--name-status", "--no-renames", base, head, "--"]).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            rows.append((parts[0].strip(), parts[1].strip()))
    return rows


def export_tree(repo, rev, dest):
    """Export a commit as a clean tree, exactly what a sandbox would check out."""
    proc = subprocess.run(["git", "-C", repo, "archive", "--format=tar", rev],
                          capture_output=True, timeout=600)
    if proc.returncode != 0:
        raise GitError("git archive %s failed: %s" % (rev, proc.stderr.decode("utf-8", "replace")[-500:]))
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
        tar.extractall(dest)
    return dest


def worktree_diff(repo, base):
    """The uncommitted change (staged plus unstaged) against a commit."""
    return run(["git", "-C", repo, "diff", "--no-color", "--no-ext-diff",
                "--unified=3", base, "--"]).stdout


def export_worktree(repo, dest):
    """Copy the working directory as the sandbox tree, without history."""
    shutil.copytree(repo, dest, ignore=shutil.ignore_patterns(".git"), dirs_exist_ok=True)
    return dest


def commit(repo, message, allow_empty=False):
    args = ["git", "-C", repo, "commit", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    return run(args)


def working_tree_clean(repo):
    return run(["git", "-C", repo, "status", "--porcelain"]).stdout.strip() == ""
