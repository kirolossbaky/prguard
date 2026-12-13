"""Security reviewer: secrets, injection, unsafe deserialization, weak crypto."""
import ast
import re

from .base import Agent, Finding, Rule, node_in, touched_lines

RULES = (
    Rule(
        id="sec-hardcoded-secret", category="security", severity="critical",
        title="Hardcoded credential in source",
        message="A credential-looking value is committed in the code. Anyone with "
                "repository access, including forks and build logs, gets the secret.",
        pattern=r"^\s*[A-Za-z0-9_]*"
                r"(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|APIKEY|API)[A-Za-z0-9_]*"
                r"\s*[:=]\s*['\"](?P<value>[^'\"]{8,})['\"]",
        flags=re.IGNORECASE,
        suggestion="Load it from the environment or a secret manager, and rotate the exposed value.",
        confidence=0.85, include_tests=True,
    ),
    Rule(
        id="sec-inline-api-key", category="security", severity="critical",
        title="Live-looking API key literal",
        message="A provider-style API key is embedded in the source.",
        pattern=r"(?:sk_live_|sk_test_|AKIA|ghp_|xoxb-)[A-Za-z0-9_\-]{8,}",
        suggestion="Revoke the key and read it from configuration at runtime.",
        confidence=0.9, include_tests=True,
    ),
    Rule(
        id="sec-eval", category="security", severity="high",
        title="Dynamic code evaluation",
        message="eval()/exec() runs whatever string reaches it. If any part of that "
                "string comes from a request, a file or a database row, it is remote code execution.",
        pattern=r"(?<![\w.])(?:eval|exec)\s*\(",
        suggestion="Use an explicit parser or a whitelist of allowed operations.",
        confidence=0.8,
    ),
    Rule(
        id="sec-pickle-load", category="security", severity="high",
        title="Unsafe deserialization",
        message="Unpickling data executes code during load. A file or payload from "
                "outside the process is enough to take it over.",
        pattern=r"pickle\.loads?\s*\(",
        suggestion="Use json, or a signed format with a fixed schema.",
        confidence=0.85,
    ),
    Rule(
        id="sec-shell-true", category="security", severity="high",
        title="Shell command built with shell=True",
        message="Passing a string to a shell interprets metacharacters, so any "
                "interpolated value becomes command injection.",
        pattern=r"shell\s*=\s*True",
        suggestion="Pass an argument list and keep shell=False.",
        confidence=0.85,
    ),
    Rule(
        id="sec-tls-verify-off", category="security", severity="high",
        title="TLS verification disabled",
        message="verify=False accepts any certificate, so the connection can be intercepted.",
        pattern=r"verify\s*=\s*False",
        suggestion="Remove verify=False and fix the trust store instead.",
        confidence=0.9,
    ),
    Rule(
        id="sec-yaml-load", category="security", severity="high",
        title="yaml.load without a safe loader",
        message="yaml.load can construct arbitrary Python objects from the document.",
        pattern=r"yaml\.load\s*\((?![^)]*Loader)",
        suggestion="Use yaml.safe_load or pass Loader=yaml.SafeLoader.",
        confidence=0.8,
    ),
    Rule(
        id="sec-os-system", category="security", severity="high",
        title="os.system call",
        message="os.system runs a string through the shell and cannot quote arguments safely.",
        pattern=r"os\.system\s*\(",
        suggestion="Use subprocess with an argument list.",
        confidence=0.85,
    ),
    Rule(
        id="sec-sql-interpolation", category="security", severity="critical",
        title="SQL built by string interpolation",
        message="The query is assembled with %/.format/f-string, so a value containing a "
                "quote becomes SQL injection.",
        pattern=r"execute\s*\(\s*(?:f['\"]|[^)]*%\s*[^)\s]|[^)]*\.format\s*\()",
        suggestion="Pass parameters separately: execute(sql, params).",
        confidence=0.8,
    ),
    Rule(
        id="sec-weak-hash", category="security", severity="medium",
        title="Weak hash function",
        message="MD5/SHA1 are broken for anything security-relevant (passwords, tokens, signatures).",
        pattern=r"hashlib\.(?:md5|sha1)\s*\(",
        suggestion="Use sha256 or better; for passwords use a KDF such as argon2/scrypt.",
        confidence=0.7,
    ),
    Rule(
        id="sec-debug-enabled", category="security", severity="low",
        title="Debug mode enabled in code",
        message="A debug flag left on can expose tracebacks, config and an interactive console.",
        pattern=r"debug\s*=\s*True",
        suggestion="Drive it from configuration that defaults to off.",
        confidence=0.6,
    ),
)


class SecurityAgent(Agent):
    name = "security"
    category = "security"
    description = "secrets, injection, unsafe deserialization, transport and crypto"
    rules = RULES
    include_tests = True
    budget_chars = 240_000

    def ast_pass(self, path, source, added, context):
        module = self.parse(path, source)
        if module is None:
            return []
        changed = set(added) | set(context)
        out = []
        for node in ast.walk(module):
            if not isinstance(node, ast.Call):
                continue
            if not node_in(node, changed):
                continue
            name = _call_name(node)
            if name in ("eval", "exec") and node.args:
                out.append(_ast(self, path, node, "sec-eval-ast", "high",
                                "Dynamic code evaluation",
                                "%s() is called with an expression built at runtime." % name,
                                "Replace it with an explicit dispatch table."))
            elif name in ("pickle.load", "pickle.loads"):
                out.append(_ast(self, path, node, "sec-pickle-ast", "high",
                                "Unsafe deserialization",
                                "pickle is used to decode data; a crafted payload executes on load.",
                                "Use json or a schema-validated format."))
            elif name in ("subprocess.run", "subprocess.call", "subprocess.Popen",
                          "subprocess.check_output", "subprocess.check_call"):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        out.append(_ast(self, path, node, "sec-shell-ast", "high",
                                        "Subprocess with shell=True",
                                        "A shell interprets the command string, so interpolated input is executable.",
                                        "Pass a list of arguments and keep shell=False."))
            elif name in ("hashlib.md5", "hashlib.sha1"):
                out.append(_ast(self, path, node, "sec-weak-hash-ast", "medium",
                                "Weak hash function",
                                "%s is used to hash data." % name,
                                "Use sha256, or a password KDF for credentials."))
            elif name in ("yaml.load",):
                kwargs = {k.arg for k in node.keywords}
                if "Loader" not in kwargs:
                    out.append(_ast(self, path, node, "sec-yaml-ast", "high",
                                    "yaml.load without a safe loader",
                                    "yaml.load can build arbitrary objects from the document.",
                                    "Use yaml.safe_load."))
            elif name in ("os.system",):
                out.append(_ast(self, path, node, "sec-os-system-ast", "high",
                                "os.system call",
                                "os.system passes the string to a shell.",
                                "Use subprocess with a list of arguments."))
            elif name in ("cursor.execute", "execute", "session.execute") and node.args:
                first = node.args[0]
                if isinstance(first, ast.JoinedStr) or (
                        isinstance(first, ast.BinOp) and isinstance(first.op, ast.Mod)) or (
                        isinstance(first, ast.Call) and isinstance(first.func, ast.Attribute)
                        and first.func.attr == "format"):
                    out.append(_ast(self, path, node, "sec-sql-ast", "critical",
                                    "SQL built by string interpolation",
                                    "The query string is assembled from values instead of bound as parameters.",
                                    "execute(sql, params) with placeholders."))
        return out


def _call_name(node):
    parts = []
    cur = node.func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _ast(agent, path, node, rule_id, severity, title, message, suggestion):
    return Finding(
        agent=agent.name, rule=rule_id, category="security", severity=severity,
        path=path, line=getattr(node, "lineno", 0), title=title, message=message,
        evidence=_snippet(node), suggestion=suggestion, confidence=0.85,
    )


def _snippet(node):
    try:
        return ast.unparse(node)[:300]
    except Exception:
        return ""
