"""web/js/markdown.js (formatted answers): the checks it runs on every line of an answer must take time in proportion to the line, never more. A
pattern that tries the same spaces many ways ("catastrophic backtracking") lets one long line freeze the page; these lines can come from a model
or from a pasted document."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import json
import shutil
import subprocess
import unittest

JS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "web", "js", "markdown.js"))


def run(body):
    """Load markdown.js (it only defines names when it loads) and run `body`, which prints a JSON answer."""
    code = f"const vm = require('vm'), fs = require('fs'); vm.runInThisContext(fs.readFileSync({json.dumps(JS)}, 'utf8')); {body}"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class TableRule(unittest.TestCase):
    def test_it_knows_a_table_rule(self):
        got = run("console.log(JSON.stringify(['|---|---|', '| :-- | --: |', '---|---', ' |-----| ', 'a|b', '--', '| text |'].map(mdIsTableRule)))")
        self.assertEqual(got, [True, True, True, True, False, True, False])

    def test_a_long_line_of_spaces_takes_no_time(self):
        # 60,000 spaces then a dash and a letter: the old pattern tried the spaces every way it could (seconds); now it is milliseconds.
        ms = run("const s = ' '.repeat(60000) + '-x'; const t = Date.now(); for (let i = 0; i < 5; i++) mdIsTableRule(s); console.log(Date.now() - t)")
        self.assertLess(ms, 150)


if __name__ == "__main__":
    unittest.main()
