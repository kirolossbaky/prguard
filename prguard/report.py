"""Render one run as Markdown, a self-contained HTML page, and console text."""
import html as htmllib

SEVERITY_ORDER = ("critical", "high", "medium", "low")
CHIP = {"critical": "#ff4d5e", "high": "#ff9f43", "medium": "#f7d060", "low": "#7fb2f0"}


def _esc(text):
    return htmllib.escape(str(text), quote=True)


# --- console -------------------------------------------------------------
def console(result):
    gate = result["gate"]
    lines = []
    banner = "COMMIT BLOCKED" if gate["blocked"] else "COMMIT ALLOWED"
    lines.append("=" * 72)
    lines.append("prguard  %s  %s..%s" % (banner, result["base"], result["head"]))
    lines.append("repo %s" % result["repo"])
    lines.append("%d files changed, +%d/-%d lines"
                 % (len(result["diff"]["files"]), result["diff"]["added"], result["diff"]["removed"]))
    lines.append("=" * 72)
    if gate["reasons"]:
        lines.append("Blocking:")
        for r in gate["reasons"]:
            lines.append("  x %s" % r)
    if gate["warnings"]:
        lines.append("Warnings:")
        for w in gate["warnings"][:10]:
            lines.append("  ! %s" % w)
    reg = result["regression"]
    lines.append("Sandbox: baseline %s | head %s"
                 % (reg.get("base_summary", "n/a"), reg.get("head_summary", "n/a")))
    for line in result.get("regression_lines", []):
        lines.append("  - %s" % line)
    lines.append("Findings kept: %d | dropped by verifier: %d | raw from agents: %d"
                 % (len(result["findings"]), result["verifier"]["dropped"], result["verifier"]["raw"]))
    lines.append("Report: %s" % result["artifacts"].get("html", ""))
    return "\n".join(lines)


# --- markdown ------------------------------------------------------------
def markdown(result):
    gate = result["gate"]
    reg = result["regression"]
    out = []
    out.append("# prguard report: %s" % ("BLOCKED" if gate["blocked"] else "ALLOWED"))
    out.append("")
    out.append("| | |")
    out.append("|---|---|")
    out.append("| repository | `%s` |" % result["repo"])
    out.append("| base | `%s` (`%s`) |" % (result["base"], result["base_sha"][:10]))
    out.append("| head | `%s` (`%s`) |" % (result["head"], result["head_sha"][:10]))
    out.append("| change | %d files, +%d/-%d |" % (len(result["diff"]["files"]), result["diff"]["added"],
                                                   result["diff"]["removed"]))
    out.append("| findings | %d kept, %d dropped, %d raw |" % (len(result["findings"]),
                                                               result["verifier"]["dropped"],
                                                               result["verifier"]["raw"]))
    out.append("| sandbox | baseline: %s | head: %s |" % (reg.get("base_summary", "n/a"),
                                                          reg.get("head_summary", "n/a")))
    out.append("")
    out.append("## What blocks the commit")
    if gate["reasons"]:
        for r in gate["reasons"]:
            out.append("- %s" % r)
    else:
        out.append("- nothing")
    out.append("")
    out.append("## Warnings")
    if gate["warnings"]:
        for w in gate["warnings"]:
            out.append("- %s" % w)
    else:
        out.append("- nothing")
    out.append("")
    out.append("## Findings that survived verification (%d)" % len(result["findings"]))
    out.append("")
    out.append("| severity | agent | location | finding | confidence |")
    out.append("|---|---|---|---|---|")
    for f in result["findings"]:
        out.append("| %s | %s | `%s:%d` | %s | %.2f |"
                   % (f["severity"], f["agent"], f["path"], f["line"], f["title"], f["confidence"]))
    out.append("")
    out.append("## Dropped by the verifier (%d)" % result["verifier"]["dropped"])
    out.append("")
    out.append("| agent | location | claim | why it was dropped |")
    out.append("|---|---|---|---|")
    for v in result["verdicts"]:
        if v["decision"] == "drop":
            out.append("| %s | `%s:%d` | %s | %s |" % (v["agent"], v["path"], v["line"],
                                                       v["title"], v["reason"]))
    out.append("")
    out.append("## Sandbox and regression guard")
    out.append("")
    out.append("| | baseline | head |")
    out.append("|---|---|---|")
    out.append("| commit | `%s` | `%s` |" % (result["base_sha"][:10], result["head_sha"][:10]))
    out.append("| runner | %s | %s |" % (result["sandbox"]["baseline"].get("runner"),
                                         result["sandbox"]["head"].get("runner")))
    out.append("| result | %s | %s |" % (reg.get("base_summary"), reg.get("head_summary")))
    out.append("")
    for line in result.get("regression_lines", []):
        out.append("- %s" % line)
    out.append("")
    out.append("## Agent activity")
    out.append("")
    out.append("| agent | scope | findings | kept | dropped | context budget used |")
    out.append("|---|---|---|---|---|---|")
    for a in result["agents"]:
        out.append("| %s | %s | %d | %d | %d | %d/%d chars%s |"
                   % (a["name"], a["description"], a["findings"], a["kept"], a["dropped"],
                      a["used_chars"], a["budget_chars"],
                      ", trimmed to hunks" if a.get("trimmed") else ""))
    out.append("")
    return "\n".join(out)


# --- html ----------------------------------------------------------------
CSS = """
:root{--bg:#0d1117;--panel:#161b22;--line:#242c38;--text:#e6edf3;--dim:#8b949e;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
 font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1280px;margin:0 auto;padding:28px 26px 44px}
.top{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:18px}
.brand{font-weight:700;letter-spacing:.4px;font-size:15px;color:var(--dim)}
.brand b{color:var(--text)}
.verdict{border-radius:12px;padding:20px 24px;margin-bottom:18px;border:1px solid #3d1418;
 background:linear-gradient(180deg,#2a1114,#1a0d10)}
.verdict.ok{border-color:#14432a;background:linear-gradient(180deg,#0f2a1c,#0c1a14)}
.verdict h1{margin:0;font-size:30px;letter-spacing:-.4px}
.verdict .sub{color:var(--dim);margin-top:6px;font-size:14px}
.pill{display:inline-block;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600;
 letter-spacing:.3px;text-transform:uppercase}
.stats{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:18px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card .n{font-size:24px;font-weight:700;line-height:1.1}
.card .l{color:var(--dim);font-size:12px;text-transform:uppercase;letter-spacing:.5px;margin-top:4px}
h2{font-size:16px;text-transform:uppercase;letter-spacing:.7px;color:var(--dim);
 margin:30px 0 10px;font-weight:700}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);
 border-radius:12px;overflow:hidden}
th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--dim);
 padding:10px 12px;border-bottom:1px solid var(--line);background:#12171f}
td{padding:10px 12px;border-bottom:1px solid #1c222c;vertical-align:top;font-size:14px}
tr:last-child td{border-bottom:none}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px;color:#a5d6ff}
.muted{color:var(--dim)}
.reason{color:#ffb4b4}
.okline{color:#7ee2a8}
ul.reasons{margin:6px 0 0;padding-left:18px}
ul.reasons li{margin:4px 0}
.footer{margin-top:26px;color:var(--dim);font-size:12px}
.sev{font-weight:700;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
"""


def html(result):
    gate = result["gate"]
    reg = result["regression"]
    counts = gate["counts"]
    cls = "" if gate["blocked"] else " ok"
    title = "BLOCKED" if gate["blocked"] else "ALLOWED"
    sub = ("%s &rarr; %s &middot; %d files &middot; +%d/-%d lines &middot; %d agents &middot; %d findings kept, %d dropped"
           % (_esc(result["base"]), _esc(result["head"]), len(result["diff"]["files"]),
              result["diff"]["added"], result["diff"]["removed"], len(result["agents"]),
              len(result["findings"]), result["verifier"]["dropped"]))
    parts = []
    parts.append("<!doctype html><html lang='en'><head><meta charset='utf-8'>")
    parts.append("<title>prguard report</title><style>%s</style></head><body><div class='wrap'>" % CSS)
    parts.append("<div class='top'><div class='brand'><b>prguard</b> &middot; multi-agent code review</div>"
                 "<div class='brand mono'>%s</div></div>" % _esc(result["repo"]))
    parts.append("<div class='verdict%s'><span class='pill' style='background:%s;color:#160b0d'>%s</span>"
                 "<h1>Commit %s</h1><div class='sub'>%s</div></div>"
                 % (cls, "#ff4d5e" if gate["blocked"] else "#3fb950", title, title, sub))
    parts.append("<div class='stats'>")
    for label, value, color in (
            ("files changed", len(result["diff"]["files"]), "#e6edf3"),
            ("tests run", reg.get("coverage_of_change", {}).get("head_tests", 0), "#e6edf3"),
            ("regressions", len(reg.get("newly_failing", [])), "#ff4d5e" if reg.get("newly_failing") else "#7ee2a8"),
            ("critical", counts["critical"], "#ff4d5e" if counts["critical"] else "#7ee2a8"),
            ("high", counts["high"], "#ff9f43"),
            ("dropped false positives", result["verifier"]["dropped"], "#7fb2f0")):
        parts.append("<div class='card'><div class='n' style='color:%s'>%s</div><div class='l'>%s</div></div>"
                     % (color, value, _esc(label)))
    parts.append("</div>")

    parts.append("<h2>What blocks the commit</h2>")
    if gate["reasons"]:
        parts.append("<ul class='reasons'>" + "".join(
            "<li class='reason'>%s</li>" % _esc(r) for r in gate["reasons"]) + "</ul>")
    else:
        parts.append("<p class='okline'>Nothing. All checks passed.</p>")

    parts.append("<h2>Sandbox test run and regression guard</h2><table><tr><th></th><th>baseline %s</th>"
                 "<th>head %s</th></tr>" % (_esc(result["base_sha"][:10]), _esc(result["head_sha"][:10])))
    for label, key in (("runner", "runner"), ("result", None)):
        b = result["sandbox"]["baseline"]
        h = result["sandbox"]["head"]
        if key:
            parts.append("<tr><td class='muted'>%s</td><td class='mono'>%s</td><td class='mono'>%s</td></tr>"
                         % (label, _esc(b.get("runner")), _esc(h.get("runner"))))
        else:
            parts.append("<tr><td class='muted'>%s</td><td class='mono'>%s</td><td class='mono %s'>%s</td></tr>"
                         % (label, _esc(reg.get("base_summary")),
                            "reason" if reg.get("newly_failing") else "okline",
                            _esc(reg.get("head_summary"))))
    parts.append("</table>")
    if reg.get("newly_failing"):
        parts.append("<table style='margin-top:12px'><tr><th>test that used to pass</th><th>baseline</th><th>head</th></tr>")
        for item in reg["newly_failing"]:
            parts.append("<tr><td class='mono'>%s</td><td class='okline'>%s</td><td class='reason'>%s</td></tr>"
                         % (_esc(item["test"]), _esc(item["was"]), _esc(item["now"])))
        parts.append("</table>")

    parts.append("<h2>Findings that survived verification (%d)</h2>" % len(result["findings"]))
    parts.append("<table><tr><th>severity</th><th>agent</th><th>location</th><th>finding</th>"
                 "<th>confidence</th></tr>")
    for f in result["findings"]:
        parts.append("<tr><td><span class='sev' style='color:%s'>%s</span></td><td class='mono'>%s</td>"
                     "<td class='mono'>%s:%d</td><td>%s</td><td class='mono'>%.2f</td></tr>"
                     % (CHIP.get(f["severity"], "#fff"), _esc(f["severity"]), _esc(f["agent"]),
                        _esc(f["path"]), f["line"], _esc(f["title"]), f["confidence"]))
    parts.append("</table>")

    dropped = [v for v in result["verdicts"] if v["decision"] == "drop"]
    parts.append("<h2>Thrown away by the verifier (%d)</h2>" % len(dropped))
    parts.append("<table><tr><th>agent</th><th>location</th><th>claim</th><th>why it was dropped</th></tr>")
    for v in dropped:
        parts.append("<tr><td class='mono'>%s</td><td class='mono'>%s:%d</td><td class='muted'>%s</td>"
                     "<td class='reason'>%s</td></tr>"
                     % (_esc(v["agent"]), _esc(v["path"]), v["line"], _esc(v["title"]), _esc(v["reason"])))
    parts.append("</table>")

    parts.append("<h2>Agent activity</h2><table><tr><th>agent</th><th>scope</th><th>raw findings</th>"
                 "<th>kept</th><th>dropped</th><th>context</th></tr>")
    for a in result["agents"]:
        ctx = "%d/%d chars" % (a["used_chars"], a["budget_chars"])
        if a.get("trimmed"):
            ctx += " (trimmed to hunks)"
        parts.append("<tr><td class='mono'>%s</td><td class='muted'>%s</td><td class='mono'>%d</td>"
                     "<td class='mono'>%d</td><td class='mono'>%d</td><td class='mono muted'>%s</td></tr>"
                     % (_esc(a["name"]), _esc(a["description"]), a["findings"], a["kept"],
                        a["dropped"], _esc(ctx)))
    parts.append("</table>")
    parts.append("<div class='footer'>Generated by prguard in %.1fs. Verification ran against the exported "
                 "head tree; the sandbox ran the project's own test suite in a throwaway checkout.</div>"
                 % result.get("duration", 0.0))
    parts.append("</div></body></html>")
    return "".join(parts)
