import sys
from pathlib import Path

import pytest
from loguru import logger

from creosote.models import DeclaredDep, DepName
from creosote.venv import (
    find_dist_infos,
    get_marked_deps_which_are_not_installed,
    get_venv_python_version,
    import_names_from_record_lines,
    pth_dirs_from_record_lines,
    warn_newer_venvs,
)

OWN_PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"


@pytest.mark.parametrize(
    ["pyvenv_cfg", "lib_dirs", "want"],
    [
        pytest.param(
            "home = /usr/bin\nversion = 3.11.17\n", [], (3, 11), id="venv module"
        ),
        pytest.param("version_info = 3.14.10\n", [], (3, 14), id="uv"),
        pytest.param("version_info = 3.11\n", [], (3, 11), id="uv minor only"),
        pytest.param("version_info = 3.12.1.final.0\n", [], (3, 12), id="virtualenv"),
        pytest.param(
            "version_info = 3.13.2\n",
            ["python3.12"],
            (3, 13),
            id="pyvenv.cfg wins over lib",
        ),
        pytest.param(None, ["python3.12"], (3, 12), id="lib folder"),
        pytest.param(None, ["python3.14t"], (3, 14), id="free-threaded lib folder"),
        pytest.param(
            None, ["python3.9", "python3.12"], (3, 12), id="newest lib folder"
        ),
        pytest.param("home = /usr/bin\n", ["python3.12"], (3, 12), id="no version key"),
        pytest.param("version = unknown\n", [], None, id="invalid version"),
        pytest.param(None, ["site-packages"], None, id="no version"),
        pytest.param("", ["python3.12"], (3, 12), id="pyvenv.cfg unreadable"),
    ],
)
def test_get_venv_python_version(
    tmp_path: Path,
    pyvenv_cfg: str | None,
    lib_dirs: list[str],
    want: tuple[int, int] | None,
) -> None:
    # arrange
    if pyvenv_cfg == "":
        (tmp_path / "pyvenv.cfg").mkdir()  # reading it raises OSError
    elif pyvenv_cfg is not None:
        _ = (tmp_path / "pyvenv.cfg").write_text(pyvenv_cfg)
    for lib_dir in lib_dirs:
        (tmp_path / "lib" / lib_dir).mkdir(parents=True)

    # act
    got = get_venv_python_version(str(tmp_path))

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["venv_pythons", "want"],
    [
        pytest.param(["3.99"], [("venv0", "3.99")], id="newer"),
        pytest.param(
            ["3.1", "3.99", None, "3.98"],
            [("venv1", "3.99"), ("venv3", "3.98")],
            id="several venvs",
        ),
        pytest.param([OWN_PYTHON, "3.1", None], [], id="none newer"),
    ],
)
def test_warn_newer_venvs(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    venv_pythons: list[str | None],
    want: list[tuple[str, str]],
) -> None:
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    venvs: list[str] = []
    for i, venv_python in enumerate(venv_pythons):
        venv = tmp_path / f"venv{i}"
        venv.mkdir()
        if venv_python is not None:
            _ = (venv / "pyvenv.cfg").write_text(f"version_info = {venv_python}\n")
        venvs.append(str(venv))

    # act
    warn_newer_venvs(venvs)

    # assert
    assert caplog.messages == [
        f"Creosote runs on Python {OWN_PYTHON}, the venv {tmp_path / venv} on "
        + f"{version}: try running Creosote on Python {version} or newer"
        for venv, version in want
    ]


@pytest.mark.parametrize(
    ["dirs", "files", "want"],
    [
        pytest.param(
            ["foo-1.0.dist-info", "typing_extensions-4.0.dist-info"],
            [],
            [
                ("foo", "foo-1.0.dist-info"),
                ("typing_extensions", "typing_extensions-4.0.dist-info"),
            ],
            id="dist-info folders",
        ),
        pytest.param(
            ["foo.dist-info", "foo-bar.dist-info"],
            [],
            [],
            id="no version",
        ),
        pytest.param(
            ["bleach-6.4.0.dist-info/licenses/bleach/_vendor/html5lib-1.1.dist-info"],
            [],
            [("bleach", "bleach-6.4.0.dist-info")],
            id="dist-info folder inside another one",
        ),
        pytest.param(
            ["bleach-6.4.0.dist-info", "bleach/_vendor/html5lib-1.1.dist-info"],
            ["bleach/__init__.py", "bleach/_vendor/__init__.py"],
            [("bleach", "bleach-6.4.0.dist-info")],
            id="dist-info folder inside a package",
        ),
        pytest.param(
            ["foo-1.0.dist-info"],
            ["__init__.py"],
            [("foo", "foo-1.0.dist-info")],
            id="stray __init__.py in site-packages",
        ),
        pytest.param(
            ["foo-1.0.dist-info", "pkg/bar-1.0.dist-info"],
            ["pkg/__init__.py"],
            [("foo", "foo-1.0.dist-info")],
            id="dist-info folder directly inside a package",
        ),
        pytest.param(
            ["foo-1.0.dist-info", "ns/_vendor/bar-1.0.dist-info"],
            ["ns/_vendor/__init__.py"],
            [("foo", "foo-1.0.dist-info")],
            id="dist-info folder inside a namespace package next to installed ones",
        ),
        pytest.param(
            ["google/foo-1.0.dist-info"],
            [],
            [("foo", "google/foo-1.0.dist-info")],
            id="dist-info folder inside a namespace package",
        ),
        pytest.param(
            [],
            ["foo-1.0.dist-info"],
            [],
            id="file named like a dist-info folder",
        ),
    ],
)
def test_find_dist_infos(
    tmp_path: Path,
    dirs: list[str],
    files: list[str],
    want: list[tuple[str, str]],
) -> None:
    # arrange
    site_packages = tmp_path / "lib" / "site-packages"
    site_packages.mkdir(parents=True)
    for d in dirs:
        (site_packages / d).mkdir(parents=True)
    for f in files:
        _ = (site_packages / f).write_text("")

    # act
    got = find_dist_infos(str(tmp_path))

    # assert
    assert got == [(DepName(name), site_packages / path) for name, path in want]


@pytest.mark.parametrize(
    ["lines", "files", "want"],
    [
        pytest.param(
            ["pywin32.pth,sha256=x,1"],
            {
                "pywin32.pth": [
                    "# comment",
                    "win32",
                    "win32\\lib",
                    "Pythonwin",
                    "",
                    "import pywin32_bootstrap",
                ]
            },
            ["win32", "win32/lib", "Pythonwin"],
            id="pywin32",
        ),
        pytest.param(
            ["foo.pth,sha256=x,1"],
            {"foo.pth": ["./foo", "foo//bar/", "foo/./baz", "foo/qux/.."]},
            ["foo", "foo/bar", "foo/baz", "foo"],
            id="dirs normalized",
        ),
        pytest.param(
            ["foo.pth,sha256=x,1"],
            {
                "foo.pth": [
                    "   ",
                    "import\tfoo",
                    "/abs/foo",
                    "\\rooted\\foo",
                    "C:\\foo",
                    "C:foo",
                    "\\\\server\\share\\foo",
                    ".",
                    "..",
                    "../foo",
                    "foo/../..",
                ]
            },
            [],
            id="lines skipped",
        ),
        pytest.param(
            [
                ".hidden.pth,sha256=x,1",
                "missing.pth,sha256=x,1",
                "pkg/nested.pth,sha256=x,1",
                "pkg\\nested.pth,sha256=x,1",
                "foo.txt,sha256=x,1",
            ],
            {
                ".hidden.pth": ["hidden"],
                "pkg/nested.pth": ["nested"],
                "foo.txt": ["txt"],
                "other.pth": ["other"],
            },
            [],
            id="only top-level, not hidden .pth files in RECORD read",
        ),
    ],
)
def test_pth_dirs_from_record_lines(
    tmp_path: Path, lines: list[str], files: dict[str, list[str]], want: list[str]
) -> None:
    # arrange
    for name, contents in files.items():
        filepath = tmp_path / name
        filepath.parent.mkdir(parents=True, exist_ok=True)
        _ = filepath.write_text("\n".join(contents))

    # act
    got = pth_dirs_from_record_lines(lines, tmp_path)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["lines", "want"],
    [
        pytest.param(
            [
                "requests/__init__.py,sha256=x,1",
                "requests/api.py,sha256=x,1",
                "requests-2.32.3.dist-info/RECORD,,",
            ],
            ["requests"],
            id="regular package",
        ),
        pytest.param(
            [
                "google/cloud/storage/__init__.py,sha256=x,1",
                "google/cloud/storage/_media/__init__.py,sha256=x,1",
                "google/cloud/storage/blob.py,sha256=x,1",
            ],
            ["google.cloud.storage"],
            id="pep 420 namespace package",
        ),
        pytest.param(
            [
                "google_cloud_storage-1.44.0-py3.10-nspkg.pth,sha256=x,1",
                "google/cloud/storage/__init__.py,sha256=x,1",
                "google/cloud/storage/blob.py,sha256=x,1",
                "google_cloud_storage-1.44.0.dist-info/namespace_packages.txt,sha256=x,1",
                "google_cloud_storage-1.44.0.dist-info/top_level.txt,sha256=x,1",
            ],
            ["google.cloud.storage"],
            id="setuptools namespace_packages wheel",
        ),
        pytest.param(
            [
                "ruamel\\yaml\\__init__.py,sha256=x,1",
                "ruamel\\yaml\\anchor.py,sha256=x,1",
            ],
            ["ruamel.yaml"],
            id="windows path separators",
        ),
        pytest.param(
            [
                "setuptools/__init__.py,sha256=x,1",
                "pkg_resources/__init__.py,sha256=x,1",
            ],
            ["setuptools", "pkg_resources"],
            id="multiple top-level packages",
        ),
        pytest.param(
            [
                "opentelemetry/trace/__init__.py,sha256=x,1",
                "opentelemetry/trace/span.py,sha256=x,1",
                "opentelemetry/propagators/composite.py,sha256=x,1",
                "opentelemetry/propagators/textmap.py,sha256=x,1",
                "opentelemetry/propagators/py.typed,sha256=x,0",
            ],
            [
                "opentelemetry.trace",
                "opentelemetry.propagators.composite",
                "opentelemetry.propagators.textmap",
            ],
            id="modules in pep 420 namespace package",
        ),
        pytest.param(
            [
                "google/protobuf/__init__.py,sha256=x,1",
                "google/_upb/_message.abi3.so,sha256=x,1",
            ],
            ["google.protobuf", "google._upb._message"],
            id="extension module in pep 420 namespace package",
        ),
        pytest.param(
            [
                "foo/__init__.cpython-312-x86_64-linux-gnu.so,sha256=x,1",
                "foo/core.cpython-312-x86_64-linux-gnu.so,sha256=x,1",
            ],
            ["foo"],
            id="compiled regular package",
        ),
        pytest.param(
            [
                "six.py,sha256=x,1",
                "__init__.py,sha256=x,1",
                "../../bin/tool.py,sha256=x,1",
                "/usr/local/bin/tool.py,sha256=x,1",
                "six-1.17.0.dist-info/hook.py,sha256=x,1",
                "six-1.17.0.data/scripts/tool.py,sha256=x,1",
                "six-1.17.0.dist-info/RECORD,,",
            ],
            ["six"],
            id="top-level modules and non-package paths",
        ),
        pytest.param(
            [
                "brotli.py,sha256=x,1",
                "_brotli.cpython-312-x86_64-linux-gnu.so,sha256=x,1",
                "_brotli.cp312-win_amd64.pyd,sha256=x,1",
                "brotli-1.2.1.dist-info/RECORD,,",
            ],
            ["brotli", "_brotli"],
            id="top-level extension modules",
        ),
        pytest.param(
            [
                "__editable__.my_dist-1.0.pth,sha256=x,1",
                "__editable___my_dist_1_0_finder.py,sha256=x,1",
                "my_dist-1.0.dist-info/RECORD,,",
            ],
            [],
            id="setuptools editable install",
        ),
        pytest.param(
            [
                "google/cloud/.hidden.py,sha256=x,1",
                "google/cloud/my-script.py,sha256=x,1",
                "google/cloud/foo.bak.py,sha256=x,1",
                "google/libs/libfoo-1.2.so,sha256=x,1",
                "google/cloud/storage/__init__.py,sha256=x,1",
            ],
            ["google.cloud.storage"],
            id="non-identifier and multi-dot py stems ignored",
        ),
    ],
)
def test_import_names_from_record_lines(lines: list[str], want: list[str]) -> None:
    # act
    got = import_names_from_record_lines(lines)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["lines", "pth_dirs", "want"],
    [
        pytest.param(
            [
                "pythoncom.py,sha256=x,1",
                "pythonwin/pywin/__init__.py,sha256=x,1",
                "pythonwin/pywin/framework/app.py,sha256=x,1",
                "pythonwin/win32ui.pyd,sha256=x,1",
                "pywin32.pth,sha256=x,1",
                "win32/lib/pywintypes.py,sha256=x,1",
                "win32/win32api.pyd,sha256=x,1",
                "pywin32-311.dist-info/RECORD,,",
            ],
            ["win32", "win32/lib", "Pythonwin"],
            ["pythoncom", "pywin", "win32ui", "pywintypes", "win32api"],
            id="pywin32",
        ),
        pytest.param(
            ["win32/win32api.pyd,sha256=x,1"],
            ["win"],
            ["win32.win32api"],
            id="dir name prefix not matched",
        ),
    ],
)
def test_import_names_from_record_lines_pth_dirs(
    lines: list[str], pth_dirs: list[str], want: list[str]
) -> None:
    # act
    got = import_names_from_record_lines(lines, pth_dirs=pth_dirs)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["installed", "declared_deps", "want"],
    [
        pytest.param(
            [],
            [DeclaredDep(DepName("requests"), marked=False)],
            [],
            id="no marked deps",
        ),
        pytest.param(
            ["pywin32"],
            [
                DeclaredDep(DepName("pywin32"), marked=True),
                DeclaredDep(DepName("pyobjc"), marked=True),
            ],
            [DepName("pyobjc")],
            id="one not installed",
        ),
        pytest.param(
            ["typing_extensions"],
            [DeclaredDep(DepName("typing-extensions"), marked=True)],
            [],
            id="installed with underscored folder name",
        ),
    ],
)
def test_get_marked_deps_which_are_not_installed(
    tmp_path: Path,
    installed: list[str],
    declared_deps: list[DeclaredDep],
    want: list[DepName],
) -> None:
    # arrange
    site_packages = tmp_path / "venv" / "site-packages"
    site_packages.mkdir(parents=True)
    for dep_name in installed:
        (site_packages / f"{dep_name}-1.2.3.dist-info").mkdir()

    # act
    got = get_marked_deps_which_are_not_installed(
        declared_deps=declared_deps,
        dist_infos={"venv": find_dist_infos(str(tmp_path / "venv"))},
    )

    # assert
    assert got == want
