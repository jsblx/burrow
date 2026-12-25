"""Stand-in command-line tools. Put their directory first on PATH."""
import sys
from pathlib import Path

TEMPLATE = """\
#!{python}
import json
import sys

args = sys.argv[1:]
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")

matches = [rule for rule in {rules!r} if args[:len(rule[0])] == rule[0]]
if not matches:
    sys.exit("fake tool: no rule for " + json.dumps(args))
_, out, code = max(matches, key=lambda rule: len(rule[0]))
sys.stdout.buffer.write(out.encode("utf-8"))
sys.exit(code)
"""


def make_tool(dir, name, script):
    """Write the executable fake `name` into `dir` and return its path.

    `script` is the rule table: {(arg, ...): (stdout, exit_code)}. The longest
    key that begins the arguments wins; () matches any call. A call that no
    rule matches exits 1 with a message on stderr. Each call, matched or not,
    is logged to `<dir>/<name>.log` as one JSON list of its arguments.
    """
    directory = Path(dir).resolve()
    rules = [(list(prefix), out, code)
             for prefix, (out, code) in script.items()]
    tool = directory / name
    tool.write_text(TEMPLATE.format(
        python=sys.executable, log=str(directory / f"{name}.log"),
        rules=rules), encoding="utf-8")
    tool.chmod(0o755)
    return tool
