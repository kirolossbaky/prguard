"""Compare a sandbox run against the baseline and decide what counts as a regression."""
BLOCKING = ("failed", "error")


def compare(base, head):
    out = {
        "status": "ok",
        "newly_failing": [],
        "newly_passing": [],
        "still_failing": [],
        "new_tests": [],
        "removed_tests": [],
        "runtime_delta": round(head.duration - base.duration, 3),
        "base_duration": round(base.duration, 2),
        "head_duration": round(head.duration, 2),
        "runtime_ratio": round(head.duration / base.duration, 2) if base.duration else None,
        "base_summary": base.summary(),
        "head_summary": head.summary(),
    }
    if base.error or head.error:
        out["status"] = "error"
        out["error"] = "; ".join(x for x in [
            "baseline: %s" % base.error if base.error else "",
            "head: %s" % head.error if head.error else "",
        ] if x)
        return out
    base_tests = base.tests
    head_tests = head.tests
    for test_id, outcome in sorted(head_tests.items()):
        was = base_tests.get(test_id)
        if was is None:
            out["new_tests"].append({"test": test_id, "outcome": outcome})
            continue
        if outcome in BLOCKING and was == "passed":
            out["newly_failing"].append({"test": test_id, "was": was, "now": outcome})
        elif outcome == "passed" and was in BLOCKING:
            out["newly_passing"].append({"test": test_id, "was": was, "now": outcome})
        elif outcome in BLOCKING and was in BLOCKING:
            out["still_failing"].append({"test": test_id, "was": was, "now": outcome})
    for test_id in sorted(base_tests):
        if test_id not in head_tests:
            out["removed_tests"].append({"test": test_id, "was": base_tests[test_id]})
    out["regressed"] = bool(out["newly_failing"])
    out["coverage_of_change"] = {
        "baseline_tests": len(base_tests),
        "head_tests": len(head_tests),
        "new_tests": len(out["new_tests"]),
        "removed_tests": len(out["removed_tests"]),
    }
    return out


def verdict_lines(reg):
    lines = []
    if reg["status"] == "error":
        lines.append("Sandbox could not compare runs: %s" % reg.get("error"))
        return lines
    if reg["newly_failing"]:
        lines.append("%d test(s) that passed on the baseline now fail:" % len(reg["newly_failing"]))
        for item in reg["newly_failing"][:20]:
            lines.append("  - %s (%s -> %s)" % (item["test"], item["was"], item["now"]))
    if reg["still_failing"]:
        lines.append("%d test(s) were already failing on the baseline (not caused by this change)"
                     % len(reg["still_failing"]))
    if reg["newly_passing"]:
        lines.append("%d test(s) newly pass" % len(reg["newly_passing"]))
    if reg["new_tests"]:
        lines.append("%d new test(s) added" % len(reg["new_tests"]))
    if reg["removed_tests"]:
        lines.append("%d test(s) no longer run (removed or renamed)" % len(reg["removed_tests"]))
    if reg.get("runtime_ratio") and reg["runtime_ratio"] > 1.3:
        lines.append("suite runtime up %d%% (%.2fs -> %.2fs)"
                     % (round((reg["runtime_ratio"] - 1) * 100),
                        reg.get("base_duration") or 0, reg.get("head_duration") or 0))
    if not any((reg["newly_failing"], reg["still_failing"], reg["new_tests"])):
        lines.append("no test outcome changed")
    return lines
