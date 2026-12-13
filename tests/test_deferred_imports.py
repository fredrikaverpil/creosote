from pathlib import Path

import pytest

from creosote.models import ImportInfo
from creosote.parsers import get_module_info_from_python_file


@pytest.fixture()
def python_file(tmp_path: Path) -> Path:
    """Create a Python file with both top-level and deferred imports."""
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


def test_deferred_imports(python_file: Path) -> None:
    """All imports are detected."""
    imports = list(get_module_info_from_python_file(str(python_file)))

    import_names = [i.name[0] for i in imports]
    assert sorted(import_names) == ["mod_a", "mod_b", "something"]


def test_deferred_from_import(tmp_path: Path) -> None:
    """Deferred 'from X import Y' imports are detected."""
    content = "def foo():\n    from os.path import join\n"
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    imports = list(get_module_info_from_python_file(str(path)))
    assert len(imports) == 1
    assert imports[0].module == ("os", "path")
    assert imports[0].name == ("join",)


def test_nested_function_import(tmp_path: Path) -> None:
    """Imports nested multiple levels deep are detected."""
    content = "def outer():\n    def inner():\n        import deeply_nested\n"
    path = tmp_path / "example.py"
    _ = path.write_text(content)

    imports = list(get_module_info_from_python_file(str(path)))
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
    imports = list(get_module_info_from_python_file(str(path)))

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
    imports = list(get_module_info_from_python_file(str(path)))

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
