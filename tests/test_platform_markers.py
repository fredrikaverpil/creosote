"""Run creosote against a real venv, with platform-specific dependencies.

Each dependency but python-dateutil has a sys_platform marker and is imported
under a matching sys.platform check, so only the host platform's dependencies
get installed. python-dateutil is installed on every platform but imported on
Windows only.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from _pytest.capture import CaptureFixture

from creosote import cli

UV = os.environ.get("UV") or shutil.which("uv")

PYPROJECT = """\
[project]
name = "platform-markers"
version = "0"
dependencies = [
  "python-dateutil==4.0.0",
  "colorama==0.4.6; sys_platform == 'win32'",
  "pywin32-ctypes==0.2.3; sys_platform == 'win32'",
  "appnope==1.0.0; sys_platform == 'darwin'",
  "pyobjc-core==13.1; sys_platform == 'darwin'",
  "inotify-simple==2.0.1; sys_platform == 'linux'",
  "python-xlib==0.33; sys_platform == 'linux'",
]
"""

# colorama, appnope and inotify-simple are imported by their dependency name;
# python-dateutil, pywin32-ctypes, pyobjc-core and python-xlib are not.
SOURCE = """\
import sys

if sys.platform == "win32":
    import colorama
    import dateutil
    import win32ctypes
elif sys.platform == "darwin":
    import appnope
    import objc
else:
    import inotify_simple
    import Xlib
"""

# (exit code, unused dependencies) per platform.
#
# BUG: every platform should give (0, []): no venv is bloated, as each
# dependency installed on a platform is imported there. Each gives (1, ...)
# instead, reporting the other platforms' dependencies whose import name
# differs from their name. They aren't installed, so their import name is
# guessed from their name, and the guess misses:
#
#   win32:  pyobjc-core (objc), python-xlib (Xlib)
#   darwin: python-xlib (Xlib), pywin32-ctypes (win32ctypes)
#   linux:  pyobjc-core (objc), pywin32-ctypes (win32ctypes)
#
# python-dateutil counts as used on every platform, as the `if` isn't
# evaluated, though only win32 imports it.
WANT = {
    "win32": (1, ["pyobjc-core", "python-xlib"]),
    "darwin": (1, ["python-xlib", "pywin32-ctypes"]),
    "linux": (1, ["pyobjc-core", "pywin32-ctypes"]),
}


@pytest.mark.skipif(UV is None, reason="needs uv")
@pytest.mark.skipif(sys.platform not in WANT, reason="unsupported platform")
def test_platform_specific_dependencies(
    tmp_path: Path,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    # arrange

    assert UV is not None
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(PYPROJECT, encoding="utf-8")
    source_file = tmp_path / "src" / "app.py"
    source_file.parent.mkdir()
    _ = source_file.write_text(SOURCE, encoding="utf-8")
    venv = tmp_path / ".venv"
    for uv_args in (
        ["venv", "--python", sys.executable, str(venv)],
        ["pip", "install", "--python", str(venv), "-r", str(deps_file)],
    ):
        _ = subprocess.run(  # noqa: S603
            [UV, "--no-config", *uv_args], cwd=tmp_path, check=True
        )

    args = [
        "--venv",
        str(venv),
        "--path",
        str(source_file.parent),
        "--deps-file",
        str(deps_file),
        "--format",
        "porcelain",
    ]

    # act

    exit_code = cli.main(args)
    unused = capsys.readouterr().out.splitlines()

    # assert

    assert (exit_code, unused) == WANT[sys.platform]
