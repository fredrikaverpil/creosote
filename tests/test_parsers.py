import json
import logging
from pathlib import Path

import pytest
from loguru import logger

from creosote.models import DepName, ImportInfo, ParsedCode, UnparsableSource
from creosote.parsers import (
    get_excluded_deps_which_are_not_installed,
    get_local_module_names,
    get_marked_deps_which_are_not_installed,
    is_cell_magic,
    parse_code,
    parse_django_settings,
    parse_file,
)
from creosote.resolvers import find_dist_infos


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


def write_notebook(
    path: Path, cells: list[dict[str, object]], encoding: str = "utf-8"
) -> None:
    notebook = {
        "cells": cells,
        "metadata": {"language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 2,
    }
    _ = path.write_text(json.dumps(notebook), encoding=encoding)


def code_cell(source: list[object] | str) -> dict[str, object]:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source,
    }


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


@pytest.mark.parametrize(
    ("content", "expected_modules"),
    [
        pytest.param(
            'INSTALLED_APPS = ["django.contrib.admin", "debug_toolbar", "myapp"]',
            ["django", "debug_toolbar", "myapp"],
            id="simple_list",
        ),
        pytest.param(
            'INSTALLED_APPS = ("django.contrib.admin", "debug_toolbar", "myapp",)',
            ["django", "debug_toolbar", "myapp"],
            id="simple_tuple",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = [\n"
                "    'django.contrib.admin',\n"
                "    'django.contrib.auth',\n"
                "    'debug_toolbar.apps.DebugToolbarConfig',\n"
                "]"
            ),
            ["django", "debug_toolbar"],
            id="dotted_paths",
        ),
        pytest.param(
            "INSTALLED_APPS = []",
            [],
            id="empty_list",
        ),
        pytest.param(
            "INSTALLED_APPS = get_apps()",
            [],
            id="dynamic_apps_in_func_call",
        ),
        pytest.param(
            "SECRET_KEY = '123'",
            [],
            id="no_installed_apps",
        ),
        pytest.param(
            "",
            [],
            id="empty_file",
        ),
        pytest.param(
            (
                "if True:\n"
                '    INSTALLED_APPS = ["a"]\n'
                "else:\n"
                '    INSTALLED_APPS = ["b"]\n'
            ),
            ["a", "b"],
            id="multiple_definitions",
        ),
        pytest.param(
            (
                "PREREQ_APPS = ['django.contrib.auth', 'impersonate']\n"
                "PROJECT_APPS = ['ebbs', 'events']\n"
                "INSTALLED_APPS = PREREQ_APPS + PROJECT_APPS"
            ),
            ["django", "impersonate", "ebbs", "events"],
            id="concatenated_lists",
        ),
        pytest.param(
            (
                "MIDDLEWARE = [\n"
                "    'django.middleware.security.SecurityMiddleware',\n"
                "    'whitenoise.middleware.WhiteNoiseMiddleware',\n"
                "]"
            ),
            ["django", "whitenoise"],
            id="middleware_only",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['rest_framework']\n"
                "MIDDLEWARE = [\n"
                "    'django.middleware.security.SecurityMiddleware',\n"
                "    'whitenoise.middleware.WhiteNoiseMiddleware',\n"
                "]"
            ),
            ["rest_framework", "django", "whitenoise"],
            id="installed_apps_and_middleware",
        ),
        pytest.param(
            ('A = B\nB = A\nINSTALLED_APPS = ["real_app"] + A'),
            ["real_app"],
            id="circular_reference_with_concat",
        ),
        pytest.param(
            ('A = ["real_app"] + A\nINSTALLED_APPS = A'),
            [],
            id="circular_self_reference",
        ),
        pytest.param(
            "A = B\nB = A\nINSTALLED_APPS = A",
            [],
            id="circular_reference_no_deps",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS += ['b']",
            ["a", "b"],
            id="augmented_assignment",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS.append('b')",
            ["a", "b"],
            id="append_method",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS.extend(['b'])",
            ["a", "b"],
            id="extend_method",
        ),
        pytest.param(
            ("A=['a']\nB=['b']\nC=['c']\nD=['d']\nINSTALLED_APPS=A+B+C+D"),
            ["a", "b", "c", "d"],
            id="deep_concatenation",
        ),
        pytest.param(
            (
                "PREREQ = ['prereq']\n"
                "MORE_APPS = ['more']\n"
                "INSTALLED_APPS = PREREQ + ['inline'] + MORE_APPS"
            ),
            ["prereq", "inline", "more"],
            id="mixed_concatenation",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['django']\n"
                "INSTALLED_APPS = INSTALLED_APPS + ['debug_toolbar']"
            ),
            ["django", "debug_toolbar"],
            id="reassignment_no_duplicates",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['django', 'rest_framework']\n"
                "INSTALLED_APPS = INSTALLED_APPS + ['debug_toolbar']\n"
                "INSTALLED_APPS += ['silk']"
            ),
            ["django", "rest_framework", "debug_toolbar", "silk"],
            id="multiple_reassignments_no_duplicates",
        ),
        # Order-independence tests: variables can be defined before or after use
        pytest.param(
            ("PREREQ_APPS = ['django']\nINSTALLED_APPS = PREREQ_APPS"),
            ["django"],
            id="variable_defined_before_use",
        ),
        pytest.param(
            ("INSTALLED_APPS = PREREQ_APPS\nPREREQ_APPS = ['django']"),
            ["django"],  # Two-pass resolution handles forward references
            id="variable_defined_after_use",
        ),
        pytest.param(
            ("INSTALLED_APPS = PREREQ_APPS + ['extra']\nPREREQ_APPS = ['django']"),
            ["django", "extra"],  # Two-pass resolution handles forward references
            id="forward_reference_with_concatenation",
        ),
        # Test augmented assignment with variable reference
        pytest.param(
            ("APPS = ['a']\nAPPS += ['b']\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="augmented_assignment_then_reference",
        ),
        # Test method calls with variable reference
        pytest.param(
            ("APPS = ['a']\nAPPS.append('b')\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="append_method_then_reference",
        ),
        pytest.param(
            ("APPS = ['a']\nAPPS.extend(['b'])\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="extend_method_then_reference",
        ),
        pytest.param(
            "\ufeffINSTALLED_APPS = ['a']",
            ["a"],
            id="utf8_bom",
        ),
    ],
)
def test_parse_django_settings(
    tmp_path: Path,
    content: str,
    expected_modules: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test parsing of a Django settings file for INSTALLED_APPS."""
    # Add caplog handler to logger to fix "I/O operation on closed file"
    # See: https://loguru.readthedocs.io/en/stable/resources/migration.html#replacing-caplog-fixture-from-pytest-for-testing-logs
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    caplog.set_level(logging.INFO)

    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text(content, encoding="utf-8")

    parsed = parse_django_settings(settings_file)

    assert (sorted(imp.name for imp in parsed.imports), parsed.unparsable) == (
        sorted((module,) for module in expected_modules),
        [],
    )


def test_parse_django_settings_file_not_found(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test parsing a non-existent Django settings file."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    non_existent_file = Path("non_existent_settings.py")

    parsed = parse_django_settings(non_existent_file)

    assert parsed == ParsedCode()
    assert f"Django settings file not found: {non_existent_file}" in caplog.text


def test_parse_django_settings_syntax_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A Django settings file that cannot be parsed is unparsable."""
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("INSTALLED_APPS = [")

    # act
    parsed = parse_django_settings(settings_file)

    # assert
    assert (parsed, caplog.messages) == (
        ParsedCode(
            unparsable=[UnparsableSource(str(settings_file), "'[' was never closed", 1)]
        ),
        [
            f"Parsing Django settings file: {settings_file}",
            f"Syntax error, cannot AST-parse {settings_file}: "
            + "'[' was never closed (settings.py, line 1)",
        ],
    )


def test_parse_django_settings_no_apps_found_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not found."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("SECRET_KEY = '123'", encoding="utf-8")

    _ = parse_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
    )


def test_parse_django_settings_not_a_list_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not a list/tuple."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("INSTALLED_APPS = 'not-a-list'", encoding="utf-8")

    _ = parse_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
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
