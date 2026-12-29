"""fastmcp loads on the first /mcp request, never at startup: a deploy gives the
Box only seconds to open its port."""

import subprocess
import sys


def test_starting_the_app_does_not_import_fastmcp():
    code = (
        "import sys, amicus.app; print('fastmcp' in sys.modules, 'mcp' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
        env={"ENVIRONMENT": "test", "PATH": ""},
    ).stdout
    assert out.strip() == "False False"
