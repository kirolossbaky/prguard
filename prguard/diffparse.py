"""Parse a unified diff into per-file hunks with real line numbers."""
import re
from dataclasses import dataclass, field

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    header: str = ""
    added: dict = field(default_factory=dict)     # new line number -> text
    removed: dict = field(default_factory=dict)   # old line number -> text
    context: dict = field(default_factory=dict)   # new line number -> text

    def window(self, first, last, pad=3):
        return max(1, first - pad), last + pad


@dataclass
class FileDiff:
    path: str
    old_path: str
    status: str = "modified"
    hunks: list = field(default_factory=list)

    @property
    def added_lines(self):
        out = {}
        for h in self.hunks:
            out.update(h.added)
        return out

    @property
    def removed_lines(self):
        out = {}
        for h in self.hunks:
            out.update(h.removed)
        return out

    @property
    def context_lines(self):
        out = {}
        for h in self.hunks:
            out.update(h.context)
        return out

    def touched_lines(self):
        lines = set(self.added_lines) | set(self.context_lines)
        return sorted(lines)

    def hunk_ranges(self):
        return [(h.new_start, h.new_start + max(h.new_len, 1)) for h in self.hunks]


@dataclass
class Diff:
    files: list = field(default_factory=list)

    def by_path(self):
        return {f.path: f for f in self.files}

    @property
    def added_line_count(self):
        return sum(len(f.added_lines) for f in self.files)

    @property
    def removed_line_count(self):
        return sum(len(f.removed_lines) for f in self.files)


def parse(text):
    diff = Diff()
    current = None
    hunk = None
    old_no = new_no = 0
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            current = FileDiff(path="", old_path="")
            diff.files.append(current)
            hunk = None
            continue
        if current is None:
            continue
        if raw.startswith("new file mode"):
            current.status = "added"
            continue
        if raw.startswith("deleted file mode"):
            current.status = "deleted"
            continue
        if raw.startswith("rename from "):
            current.old_path = raw[len("rename from "):].strip()
            current.status = "renamed"
            continue
        if raw.startswith("rename to "):
            current.path = raw[len("rename to "):].strip()
            continue
        if raw.startswith("--- "):
            p = raw[4:].strip()
            if p == "/dev/null":
                current.status = "added"
            elif not current.old_path:
                current.old_path = p[2:] if p.startswith(("a/", "b/")) else p
            continue
        if raw.startswith("+++ "):
            p = raw[4:].strip()
            if p == "/dev/null":
                current.status = "deleted"
            else:
                current.path = p[2:] if p.startswith(("a/", "b/")) else p
                if not current.old_path:
                    current.old_path = current.path
            continue
        m = HUNK_RE.match(raw)
        if m:
            old_no = int(m.group(1))
            new_no = int(m.group(3))
            hunk = Hunk(
                old_start=old_no, old_len=int(m.group(2) or 1),
                new_start=new_no, new_len=int(m.group(4) or 1),
                header=m.group(5) or "",
            )
            current.hunks.append(hunk)
            continue
        if hunk is None:
            continue
        if raw.startswith("+"):
            hunk.added[new_no] = raw[1:]
            new_no += 1
        elif raw.startswith("-"):
            hunk.removed[old_no] = raw[1:]
            old_no += 1
        elif raw.startswith(" ") or raw == "":
            hunk.context[new_no] = raw[1:] if raw else ""
            old_no += 1
            new_no += 1
        elif raw.startswith("\\"):
            continue
    for f in diff.files:
        if not f.path:
            f.path = f.old_path
    return diff
