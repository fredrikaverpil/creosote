import json
from pathlib import Path

import pytest
from loguru import logger

from creosote.imports import parse_file
from creosote.models import ImportInfo
from creosote.notebooks import is_cell_magic
from tests.fixtures.notebook import code_cell, write_notebook


def test_notebook_imports(tmp_path: Path) -> None:
    """Only code cells are scanned; source is a list of lines or a string.

    A form feed in a string literal is not a line break.
    """
    # arrange
    path = tmp_path / "example.ipynb"
    write_notebook(
        path,
        [
            code_cell(["import mod_a\n", "from mod_b import thing"]),
            {"cell_type": "markdown", "metadata": {}, "source": ["import not_code"]},
            code_cell("import mod_c\nimport mod_d"),
            code_cell("s = 'a\x0cb'\nimport mod_e"),
        ],
    )

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=("mod_a",), alias=None),
        ImportInfo(module=("mod_b",), name=("thing",), alias=None),
        ImportInfo(module=(), name=("mod_c",), alias=None),
        ImportInfo(module=(), name=("mod_d",), alias=None),
        ImportInfo(module=(), name=("mod_e",), alias=None),
    ]


def test_notebook_v3_imports(tmp_path: Path) -> None:
    """nbformat 3 nests cells in worksheets and keeps code in `input`."""
    # arrange
    notebook: dict[str, object] = {
        "metadata": {"name": ""},
        "nbformat": 3,
        "nbformat_minor": 0,
        "worksheets": [
            {
                "cells": [
                    {
                        "cell_type": "markdown",
                        "metadata": {},
                        "source": "import not_code",
                    },
                    {
                        "cell_type": "code",
                        "collapsed": False,
                        "input": ["import mod_a\n", "from mod_b import thing"],
                        "language": "python",
                        "metadata": {},
                        "outputs": [],
                    },
                ],
                "metadata": {},
            }
        ],
    }
    path = tmp_path / "example.ipynb"
    _ = path.write_text(json.dumps(notebook), encoding="utf-8")

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=("mod_a",), alias=None),
        ImportInfo(module=("mod_b",), name=("thing",), alias=None),
    ]


def test_notebook_ipython_syntax(tmp_path: Path) -> None:
    """IPython syntax does not hide a notebook's imports."""
    # arrange
    path = tmp_path / "example.ipynb"
    write_notebook(
        path,
        [
            code_cell("%%time\nimport mod_a"),
            code_cell("!pip install mod_b\n! pip install mod_b\nimport mod_b"),
            code_cell("if True:\n    !pip install mod_c\nimport mod_c"),
            code_cell("%timeit f()\n%cd somewhere\nimport mod_d"),
            code_cell("x = (1\n     % 2)\ny = (1\n     != 2)\nimport mod_e"),
            code_cell("  import mod_f\n  x = 1"),
            code_cell("!pip install \\\n    mod_g \\\n    other\nimport mod_g"),
            code_cell("out = !ls\nres = %pwd\nimport mod_h"),
            code_cell("foo?\n?foo\nfoo.bar??\nimport mod_i"),
            code_cell("%%time\n  import mod_j"),
        ],
    )

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=(f"mod_{letter}",), alias=None)
        for letter in "abcdefghij"
    ]


def test_notebook_syntax_error_cell(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A cell that is not Python does not hide the other cells' imports."""
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    path = tmp_path / "example.ipynb"
    write_notebook(
        path,
        [
            code_cell("import mod_a"),
            code_cell("%%bash\necho hi"),
            code_cell("import mod_b"),
        ],
    )

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [
        ImportInfo(module=(), name=("mod_a",), alias=None),
        ImportInfo(module=(), name=("mod_b",), alias=None),
    ]
    assert caplog.messages == [
        f"Syntax error, cannot AST-parse {path} (cell 2): "
        + "invalid syntax (example.ipynb, line 2)"
    ]


@pytest.mark.parametrize(
    ("source", "want"),
    [
        pytest.param("%%bash\necho hi", True, id="cell magic"),
        pytest.param("  %%bash\r\necho hi", True, id="indented, CRLF"),
        pytest.param("\f%%bash\necho hi", True, id="leading form feed"),
        pytest.param("\r%%bash\necho hi", False, id="on the second line"),
        pytest.param("%time x = 1", False, id="line magic"),
        pytest.param("", False, id="empty"),
    ],
)
def test_is_cell_magic(source: str, want: bool) -> None:
    """The first line is split as cell_as_python splits it."""
    # act
    got = is_cell_magic(source)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ("cells", "encoding"),
    [
        pytest.param([code_cell("import mod_a")], "utf-8-sig", id="utf8_bom"),
        pytest.param(
            [code_cell([123, "import mod_a"])], "utf-8", id="non_string_source_line"
        ),
    ],
)
def test_notebook_quirks(
    tmp_path: Path, cells: list[dict[str, object]], encoding: str
) -> None:
    # arrange
    path = tmp_path / "example.ipynb"
    write_notebook(path, cells, encoding)

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == [ImportInfo(module=(), name=("mod_a",), alias=None)]


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        pytest.param("foo", "Expecting value: line 1 column 1 (char 0)", id="not_json"),
        pytest.param("[]", "not a JSON object", id="not_a_notebook"),
    ],
)
def test_notebook_unreadable(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, content: str, reason: str
) -> None:
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    path = tmp_path / "example.ipynb"
    _ = path.write_text(content, encoding="utf-8")

    # act
    imports = parse_file(str(path)).imports

    # assert
    assert imports == []
    assert caplog.messages == [f"Cannot read notebook {path}: {reason}"]
