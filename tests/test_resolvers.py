from pathlib import Path

import pytest

from creosote.models import DependencyInfo, DepName, ImportInfo
from creosote.resolvers import DepsResolver, find_dist_infos, get_venv_python_version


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
    got = DepsResolver.import_names_from_record_lines(lines)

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
    got = DepsResolver.import_names_from_record_lines(lines, pth_dirs=pth_dirs)

    # assert
    assert got == want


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
    got = DepsResolver.pth_dirs_from_record_lines(lines, tmp_path)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["imp", "import_name", "want_match"],
    [
        pytest.param(
            ImportInfo(module=(), name=("requests",)),
            "requests",
            True,
            id="import module",
        ),
        pytest.param(
            ImportInfo(module=("requests", "auth"), name=("HTTPBasicAuth",)),
            "auth",
            False,
            id="trailing segment of from-import module does not match",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud"), name=("storage",)),
            "google.cloud.storage",
            True,
            id="from namespace import package",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud"), name=("storage",)),
            "google.cloud.bigquery",
            False,
            id="from namespace import other package",
        ),
        pytest.param(
            ImportInfo(module=(), name=("google", "cloud", "storage")),
            "google.cloud.storage",
            True,
            id="import dotted package",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud", "storage"), name=("Client",)),
            "google.cloud.storage",
            True,
            id="from package import symbol",
        ),
        pytest.param(
            ImportInfo(module=(), name=("google", "cloud")),
            "google.cloud.storage",
            True,
            id="ambiguous bare namespace import",
        ),
        pytest.param(
            ImportInfo(module=("google",), name=("cloud",)),
            "google.cloud.storage",
            True,
            id="ambiguous from root import namespace",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud"), name=("storage",)),
            "cloud",
            False,
            id="single-segment name does not match middle segment",
        ),
        pytest.param(
            ImportInfo(module=(), name=("google", "cloud", "storage")),
            "storage",
            False,
            id="single-segment name does not match trailing segment",
        ),
        pytest.param(
            ImportInfo(module=(), name=("requests", "api")),
            "requests",
            True,
            id="single-segment name matches leading segment",
        ),
        pytest.param(
            ImportInfo(module=("requests",), name=("Session",)),
            "requests",
            True,
            id="single-segment name matches from-import module",
        ),
        pytest.param(
            ImportInfo(module=("requests",), name=("Session",)),
            "Session",
            False,
            id="single-segment name does not match imported symbol",
        ),
        pytest.param(
            ImportInfo(module=("requests", "auth"), name=("HTTPBasicAuth",)),
            "requests",
            True,
            id="single-segment name matches from-import root",
        ),
        pytest.param(
            ImportInfo(
                module=("opentelemetry", "propagators", "textmap"),
                name=("TextMapPropagator",),
            ),
            "opentelemetry.propagators.textmap",
            True,
            id="module directly inside namespace package",
        ),
        pytest.param(
            ImportInfo(module=("opentelemetry", "sdk"), name=("trace",)),
            "opentelemetry.trace",
            False,
            id="other portion of namespace package",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud"), name=("*",)),
            "google.cloud.storage",
            True,
            id="ambiguous star import from namespace",
        ),
        pytest.param(
            ImportInfo(module=("google", "cloud", "storage"), name=("*",)),
            "google.cloud.storage",
            True,
            id="star import from package",
        ),
        pytest.param(
            ImportInfo(module=("requests",), name=("*",)),
            "requests",
            True,
            id="single-segment star import",
        ),
        pytest.param(
            ImportInfo(module=(), name=("*",)),
            "google.cloud.storage",
            False,
            id="bare star import does not match",
        ),
        pytest.param(
            ImportInfo(module=(), name=()),
            "google.cloud.storage",
            False,
            id="empty import info does not match",
        ),
    ],
)
def test_associate_dep_with_import(
    imp: ImportInfo, import_name: str, want_match: bool
) -> None:
    # arrange
    resolver = DepsResolver(imports=[imp], dependency_names=[], dist_infos=[])
    dep_info = DependencyInfo(name=DepName("dep"))

    # act
    resolver.associate_dep_with_import(dep_info, import_name)

    # assert
    assert dep_info.associated_imports == ([imp] if want_match else [])


def test_resolve_skips_namespace_parent_in_import_name_guess() -> None:
    # arrange: distribution name equals the PEP 420 namespace root
    resolver = DepsResolver(
        imports=[ImportInfo(module=("acme",), name=("auth",))],
        dependency_names=[],
        dist_infos=[],
    )
    acme = DependencyInfo(
        name=DepName("acme"),
        record_import_names=["acme.core"],
    )
    acme_auth = DependencyInfo(
        name=DepName("acme-auth"),
        record_import_names=["acme.auth"],
    )
    resolver.dependencies = [acme, acme_auth]

    # act
    resolver.resolve()
    resolver.get_unused_dependencies()

    # assert
    assert [d.name.given for d in resolver.unused_deps] == ["acme"]


def test_resolve_prefers_record_names_and_dedupes_candidates() -> None:
    # arrange
    standalone_imp = ImportInfo(module=(), name=("standalone",))
    requests_imp = ImportInfo(module=(), name=("requests",))
    resolver = DepsResolver(
        imports=[standalone_imp, requests_imp],
        dependency_names=[],
        dist_infos=[],
    )
    mixed = DependencyInfo(
        name=DepName("mixed-pkg"),
        top_level_import_names=["ns", "standalone"],
        record_import_names=["ns.sub"],
    )
    requests = DependencyInfo(
        name=DepName("requests"),
        record_import_names=["requests"],
    )
    resolver.dependencies = [mixed, requests]

    # act
    resolver.resolve()
    resolver.get_unused_dependencies()

    # assert
    assert resolver.unused_deps == [mixed]
    assert requests.associated_imports == [requests_imp]


@pytest.mark.parametrize(
    ["imports", "want_unused"],
    [
        pytest.param(
            [
                ImportInfo(
                    module=("opentelemetry", "propagators", "textmap"),
                    name=("TextMapPropagator",),
                )
            ],
            [],
            id="module in namespace package",
        ),
        pytest.param(
            [ImportInfo(module=("opentelemetry", "trace"), name=("Span",))],
            [],
            id="regular package in namespace package",
        ),
        pytest.param(
            [ImportInfo(module=("opentelemetry", "sdk"), name=("trace",))],
            ["opentelemetry-api"],
            id="other portion of namespace package",
        ),
    ],
)
def test_resolve_modules_in_namespace_package(
    imports: list[ImportInfo], want_unused: list[str]
) -> None:
    # arrange
    resolver = DepsResolver(imports=imports, dependency_names=[], dist_infos=[])
    resolver.dependencies = [
        DependencyInfo(
            name=DepName("opentelemetry-api"),
            record_import_names=[
                "opentelemetry.trace",
                "opentelemetry.propagators.textmap",
            ],
        )
    ]

    # act
    resolver.resolve()
    resolver.get_unused_dependencies()

    # assert
    assert [d.name.given for d in resolver.unused_deps] == want_unused


@pytest.mark.parametrize(
    ["metadata_file", "contents_format"],
    [
        pytest.param("RECORD", "{}/__init__.py,,", id="RECORD"),
        pytest.param("top_level.txt", "{}", id="top_level.txt"),
    ],
)
def test_resolve_unused_dependency_names_across_venvs(
    tmp_path: Path,
    metadata_file: str,
    contents_format: str,
) -> None:
    # arrange
    installs = [
        ("venv1", "PyYAML-6.0.dist-info", "yaml"),
        ("venv2", "fake_dist-1.0.dist-info", "fake_mod"),
    ]
    for venv, dist_info_name, import_name in installs:
        dist_info = tmp_path / venv / "site-packages" / dist_info_name
        dist_info.mkdir(parents=True)
        _ = (dist_info / metadata_file).write_text(contents_format.format(import_name))
    resolver = DepsResolver(
        imports=[ImportInfo.from_module_name(name) for _, _, name in installs],
        dependency_names=["PyYAML", "fake-dist"],
        dist_infos=[
            d for venv, _, _ in installs for d in find_dist_infos(str(tmp_path / venv))
        ],
    )

    # act
    got = resolver.resolve_unused_dependency_names()

    # assert
    assert got == []


@pytest.mark.parametrize(
    ["record", "top_level", "want_unused"],
    [
        pytest.param(
            ["foo/__init__.py,,"],
            ["bar"],
            ["foo"],
            id="RECORD names over top_level.txt names",
        ),
        pytest.param(
            [
                "__editable__.foo-1.0.pth,,",
                "__editable___foo_1_0_finder.py,,",
            ],
            ["bar"],
            [],
            id="top_level.txt names when RECORD has none",
        ),
    ],
)
def test_resolve_unused_dependency_names_record_and_top_level(
    tmp_path: Path,
    record: list[str],
    top_level: list[str],
    want_unused: list[str],
) -> None:
    # arrange
    dist_info = tmp_path / "site-packages" / "foo-1.0.dist-info"
    dist_info.mkdir(parents=True)
    _ = (dist_info / "RECORD").write_text("\n".join(record))
    _ = (dist_info / "top_level.txt").write_text("\n".join(top_level))
    resolver = DepsResolver(
        imports=[ImportInfo.from_module_name("bar")],
        dependency_names=["foo"],
        dist_infos=find_dist_infos(str(tmp_path)),
    )

    # act
    got = resolver.resolve_unused_dependency_names()

    # assert
    assert got == want_unused


@pytest.mark.parametrize(
    ["cwd", "venv", "want_unused"],
    [
        pytest.param(".", "site-packages", [], id="site-packages below cwd"),
        pytest.param("site-packages", ".", [], id="site-packages as cwd"),
    ],
)
def test_resolve_unused_dependency_names_relative_venv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cwd: str,
    venv: str,
    want_unused: list[str],
) -> None:
    # arrange
    dist_info = tmp_path / "site-packages" / "foo-1.0.dist-info"
    dist_info.mkdir(parents=True)
    _ = (dist_info / "RECORD").write_text("bar/__init__.py,,")
    monkeypatch.chdir(tmp_path / cwd)
    resolver = DepsResolver(
        imports=[ImportInfo.from_module_name("bar")],
        dependency_names=["foo"],
        dist_infos=find_dist_infos(venv),
    )

    # act
    got = resolver.resolve_unused_dependency_names()

    # assert
    assert got == want_unused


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
