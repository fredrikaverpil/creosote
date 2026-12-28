from pathlib import Path

import pytest
from loguru import logger

from creosote.models import DepName, ImportInfo, ParsedCode, UnparsableSource
from creosote.parsers import (
    get_excluded_deps_which_are_not_installed,
    get_local_module_names,
    get_marked_deps_which_are_not_installed,
    parse_code,
    parse_file,
)
from creosote.resolvers import find_dist_infos
from tests.fixtures.notebook import code_cell, write_notebook


def test_parse_code_scans_directory_in_sorted_order(
    tmp_path: Path,
) -> None:
    for relative_path in ["z.py", "m.py", "a/b.py"]:
        path = tmp_path / relative_path
        path.parent.mkdir(exist_ok=True)
        _ = path.write_text(f"import {path.stem}\n")

    result = parse_code([str(tmp_path)]).imports

    assert result == [
        ImportInfo(module=(), name=("b",)),
        ImportInfo(module=(), name=("m",)),
        ImportInfo(module=(), name=("z",)),
    ]


def test_get_local_module_names(tmp_path: Path) -> None:
    for relative_path in [
        "yaml.py",
        "Click.py",
        "tests/__init__.py",
        "tests/conftest.py",
        "google/genai/__init__.py",  # namespace portion: merged with installed ones
        "celery/app.py",  # no __init__.py: an installed regular package wins
        "typings.pyi",  # stubs are never imported
        "src/mypkg/__init__.py",  # src/ is not on sys.path
        "data.py/x.json",  # directory named like a module
    ]:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text("")

    result = get_local_module_names(tmp_path)

    assert result == {"Click", "tests", "yaml"}


def test_parse_code_scans_stub_files(tmp_path: Path) -> None:
    _ = (tmp_path / "module.py").write_text("import a\n")
    (tmp_path / "sub").mkdir()
    _ = (tmp_path / "sub" / "module.pyi").write_text("import b\nfrom c import d\n")

    result = parse_code([str(tmp_path)]).imports

    assert result == [
        ImportInfo(module=(), name=("a",)),
        ImportInfo(module=(), name=("b",)),
        ImportInfo(module=("c",), name=("d",)),
    ]


def test_parse_code_skips_directories_named_like_sources(
    tmp_path: Path,
) -> None:
    for relative_path in [
        "fixture.py/data.json",
        "fixture.pyi/data.json",
        "fixture.ipynb/data.json",
    ]:
        path = tmp_path / relative_path
        path.parent.mkdir()
        _ = path.write_text("{}\n")
    _ = (tmp_path / "fixture.py" / "nested.py").write_text("import nested\n")
    _ = (tmp_path / "real.py").write_text("import real\n")

    result = parse_code([str(tmp_path)]).imports

    assert result == [
        ImportInfo(module=(), name=("nested",)),
        ImportInfo(module=(), name=("real",)),
    ]


def test_parse_code_dedupes_in_first_seen_order(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.py"
    first.write_text("import os\nfrom pathlib import Path\nimport os as o\nimport os\n")
    second = tmp_path / "second.py"
    second.write_text("import sys\nfrom pathlib import Path\nimport os as o\n")

    result = parse_code([str(first), str(second)]).imports

    assert [(i.module, i.name, i.alias) for i in result] == [
        ((), ("os",), None),
        (("pathlib",), ("Path",), None),
        ((), ("os",), "o"),
        ((), ("sys",), None),
    ]


def test_parse_code_with_django_settings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    code = tmp_path / "code.py"
    _ = code.write_text("import django\nimport rest_framework\n")
    settings = tmp_path / "settings.py"
    _ = settings.write_text("INSTALLED_APPS = ['rest_framework']\n")
    broken = tmp_path / "broken.py"
    _ = broken.write_text("x = (\n")

    # act
    parsed = parse_code([str(code), str(broken)], django_settings=settings)

    # assert
    assert parsed == ParsedCode(
        imports=[
            ImportInfo(module=(), name=("django",)),
            ImportInfo(module=(), name=("rest_framework",)),
        ],
        unparsable=[UnparsableSource(str(broken.resolve()), "'(' was never closed", 1)],
    )


@pytest.fixture()
def python_file(tmp_path: Path) -> Path:
    """Create a Python file with imports at module level and in functions."""
    content = (
        "import mod_a\n"
        "\n"
        "def foo():\n"
        "    import mod_b\n"
        "\n"
        "class Bar:\n"
        "    def baz(self):\n"
        "        from mod_c import something\n"
    )
    path = tmp_path / "example.py"
    _ = path.write_text(content)
    return path


def test_function_and_method_imports(python_file: Path) -> None:
    """All imports are detected."""
    imports = parse_file(str(python_file)).imports

    import_names = [i.name[0] for i in imports]
    assert sorted(import_names) == ["mod_a", "mod_b", "something"]


def test_function_from_import(tmp_path: Path) -> None:
    """'from X import Y' imports in functions are detected."""
    content = "def foo():\n    from os.path import join\n"
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    imports = parse_file(str(path)).imports
    assert len(imports) == 1
    assert imports[0].module == ("os", "path")
    assert imports[0].name == ("join",)


def test_nested_function_import(tmp_path: Path) -> None:
    """Imports nested multiple levels deep are detected."""
    content = "def outer():\n    def inner():\n        import deeply_nested\n"
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    imports = parse_file(str(path)).imports
    assert len(imports) == 1
    assert imports[0].name == ("deeply_nested",)


def test_conditional_imports(tmp_path: Path) -> None:
    """Imports under if and try at module level are detected."""
    # arrange
    content = (
        "from typing import TYPE_CHECKING\n"
        "\n"
        "if TYPE_CHECKING:\n"
        "    import mod_a\n"
        "\n"
        "try:\n"
        "    import mod_b\n"
        "except ImportError:\n"
        "    mod_b = None\n"
    )
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=("typing",), name=("TYPE_CHECKING",), alias=None),
        ImportInfo(module=(), name=("mod_a",), alias=None),
        ImportInfo(module=(), name=("mod_b",), alias=None),
    ]


def test_compound_statement_imports(tmp_path: Path) -> None:
    """Imports in every kind of statement body are detected, in ast.walk order."""
    # arrange
    content = (
        "for x in y:\n"
        "    import in_for\n"
        "else:\n"
        "    import in_for_else\n"
        "while x:\n"
        "    import in_while\n"
        "with x:\n"
        "    import in_with\n"
        "try:\n"
        "    import in_try\n"
        "except ImportError:\n"
        "    import in_except\n"
        "else:\n"
        "    import in_try_else\n"
        "finally:\n"
        "    import in_finally\n"
        "match x:\n"
        "    case 1:\n"
        "        import in_case\n"
        "async def f():\n"
        "    import in_async_def\n"
        "    async with x:\n"
        "        import in_async_with\n"
        "    async for x in y:\n"
        "        import in_async_for\n"
        "class C:\n"
        "    import in_class\n"
        "try:\n"
        "    pass\n"
        "except* ValueError:\n"
        "    import in_except_star\n"
    )
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=(name,), alias=None)
        for name in [
            "in_for",
            "in_for_else",
            "in_while",
            "in_with",
            "in_try",
            "in_try_else",
            "in_finally",
            "in_async_def",
            "in_class",
            "in_except",
            "in_case",
            "in_async_with",
            "in_async_for",
            "in_except_star",
        ]
    ]


def test_relative_imports(tmp_path: Path) -> None:
    """Relative imports refer to local modules, not to dependencies."""
    # arrange
    content = (
        "from . import sibling\n"
        "from .local import thing\n"
        "from .. import parent\n"
        "from ..pkg.sub import other\n"
        "import absolute\n"
        "from absolute_pkg import name\n"
    )
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=("absolute",), alias=None),
        ImportInfo(module=("absolute_pkg",), name=("name",), alias=None),
    ]


def test_utf8_bom_imports(tmp_path: Path) -> None:
    """A UTF-8 BOM, as Windows editors write it, is not part of the source."""
    # arrange
    path = tmp_path / "example.py"
    _ = path.write_text("import mod_a\n", encoding="utf-8-sig")

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [ImportInfo(module=(), name=("mod_a",), alias=None)]


@pytest.mark.parametrize(
    ("suffix", "cells", "want_imports", "want_unparsable", "want_warning"),
    [
        pytest.param(
            ".py",
            ["import mod_a\ndef f(:\n"],
            [],
            [("{path}", 2)],
            "{path}: invalid syntax (example.py, line 2)",
            id="python file",
        ),
        pytest.param(
            ".ipynb",
            ["import mod_a", "def f(:"],
            ["mod_a"],
            [("{path} (cell 2)", 1)],
            "{path} (cell 2): invalid syntax (example.ipynb, line 1)",
            id="notebook cell",
        ),
        pytest.param(
            ".ipynb",
            ["import mod_a", "%%bash\necho hi"],
            ["mod_a"],
            [],
            "{path} (cell 2): invalid syntax (example.ipynb, line 2)",
            id="notebook cell with cell magic",
        ),
    ],
)
def test_syntax_error_unparsable(  # noqa: PLR0913
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    suffix: str,
    cells: list[str],
    want_imports: list[str],
    want_unparsable: list[tuple[str, int]],
    want_warning: str,
) -> None:
    """A source that cannot be parsed is unparsable, unless a cell magic's body."""
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    path = tmp_path / f"example{suffix}"
    if suffix == ".ipynb":
        write_notebook(path, [code_cell(cell) for cell in cells])
    else:
        _ = path.write_text(cells[0])

    # act
    parsed = parse_file(str(path))

    # assert
    assert (parsed, caplog.messages) == (
        ParsedCode(
            imports=[ImportInfo(module=(), name=(name,)) for name in want_imports],
            unparsable=[
                UnparsableSource(name.format(path=path), "invalid syntax", line)
                for name, line in want_unparsable
            ],
        ),
        ["Syntax error, cannot AST-parse " + want_warning.format(path=path)],
    )


@pytest.mark.parametrize(
    ["installed", "excluded_deps", "want"],
    [
        pytest.param(
            {"venv1": ["loguru"]},
            ["loguru"],
            [],
            id="installed",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["yolo"],
            ["yolo"],
            id="not installed",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": ["loguru"]},
            ["loguru"],
            [],
            id="installed in all of several venvs",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": []},
            ["loguru"],
            ["loguru"],
            id="not installed in one of several venvs",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": []},
            ["yolo"],
            ["yolo"],
            id="not installed in any of several venvs",
        ),
        pytest.param(
            {"venv1": ["PyYAML"]},
            ["pyyaml"],
            [],
            id="installed with different case",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["typing-extensions"],
            ["typing-extensions"],
            id="not installed, reported as given",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["yolo", "abc"],
            ["yolo", "abc"],
            id="several not installed",
        ),
        pytest.param(
            {"venv1": ["typing_extensions"]},
            ["typing-extensions"],
            [],
            id="installed with underscored folder name",
        ),
    ],
)
def test_get_excluded_deps_which_are_not_installed(
    tmp_path: Path,
    installed: dict[str, list[str]],
    excluded_deps: list[str],
    want: list[str],
) -> None:
    # arrange
    venvs: list[str] = []
    for venv, dep_names in installed.items():
        site_packages = tmp_path / venv / "site-packages"
        site_packages.mkdir(parents=True)
        for dep_name in dep_names:
            (site_packages / f"{dep_name}-1.2.3.dist-info").mkdir()
        venvs.append(str(tmp_path / venv))

    # act
    got = get_excluded_deps_which_are_not_installed(
        excluded_deps=[DepName(d) for d in excluded_deps],
        dist_infos={venv: find_dist_infos(venv) for venv in venvs},
    )

    # assert
    assert got == want


def test_get_excluded_deps_which_are_not_installed_names_venvs(
    tmp_path: Path,
) -> None:
    # arrange
    venv1 = tmp_path / "venv1"
    (venv1 / "site-packages" / "loguru-1.2.3.dist-info").mkdir(parents=True)
    venv2 = tmp_path / "venv2"
    (venv2 / "site-packages").mkdir(parents=True)
    warnings: list[str] = []
    sink_id = logger.add(
        lambda message: warnings.append(message.record["message"]), level="WARNING"
    )

    # act
    try:
        got = get_excluded_deps_which_are_not_installed(
            excluded_deps=[DepName("loguru"), DepName("yolo")],
            dist_infos={str(v): find_dist_infos(str(v)) for v in [venv1, venv2]},
        )
    finally:
        logger.remove(sink_id)

    # assert
    assert (got, warnings) == (
        ["loguru", "yolo"],
        [
            "Excluded dependencies not found in virtual environment:\n"
            + f"  loguru ({venv2})\n"
            + f"  yolo ({venv1}, {venv2})"
        ],
    )


@pytest.mark.parametrize(
    ["installed", "marked_deps", "want"],
    [
        pytest.param([], [], [], id="no marked deps"),
        pytest.param(
            ["pywin32"], ["pywin32", "pyobjc"], ["pyobjc"], id="one not installed"
        ),
        pytest.param(
            ["typing_extensions"],
            ["typing-extensions"],
            [],
            id="installed with underscored folder name",
        ),
    ],
)
def test_get_marked_deps_which_are_not_installed(
    tmp_path: Path,
    installed: list[str],
    marked_deps: list[str],
    want: list[str],
) -> None:
    # arrange
    site_packages = tmp_path / "venv" / "site-packages"
    site_packages.mkdir(parents=True)
    for dep_name in installed:
        (site_packages / f"{dep_name}-1.2.3.dist-info").mkdir()

    # act
    got = get_marked_deps_which_are_not_installed(
        marked_deps=marked_deps,
        dist_infos={"venv": find_dist_infos(str(tmp_path / "venv"))},
    )

    # assert
    assert got == want
