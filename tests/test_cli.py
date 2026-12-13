from pathlib import Path

import pytest

from creosote import cli
from creosote.models import DepName


@pytest.mark.parametrize(
    ["all_dep_names", "unused_dep_names", "exclude_deps", "want"],
    [
        pytest.param(
            ["requests", "yolo"],
            {"yolo"},
            ["yolo"],
            [],
            id="excluded dep is unused",
        ),
        pytest.param(
            ["requests", "yolo"],
            set(),
            ["yolo"],
            ["yolo"],
            id="excluded dep is imported",
        ),
        pytest.param(
            ["requests"],
            set(),
            ["yolo"],
            ["yolo"],
            id="excluded dep is not in dep spec",
        ),
        pytest.param(
            ["requests", "used", "unused"],
            {"unused"},
            ["used", "unused", "missing"],
            ["used", "missing"],
            id="mixed excludes",
        ),
        pytest.param(
            ["requests"],
            set(),
            [],
            [],
            id="no excludes",
        ),
        pytest.param(
            ["PyYAML", "typing-extensions"],
            {"PyYAML", "typing-extensions"},
            ["pyyaml", "typing_extensions"],
            [],
            id="excluded unused deps with different case and separators",
        ),
        pytest.param(
            ["PyYAML"],
            set(),
            ["pyyaml"],
            ["pyyaml"],
            id="excluded imported dep with different case",
        ),
    ],
)
def test_get_redundant_excludes(
    all_dep_names: list[str],
    unused_dep_names: set[str],
    exclude_deps: list[str],
    want: list[str],
) -> None:
    # act
    got = cli.get_redundant_excludes(
        all_dep_names={DepName(n) for n in all_dep_names},
        unused_dep_names={DepName(n) for n in unused_dep_names},
        exclude_deps=[DepName(n) for n in exclude_deps],
        deps_file="pyproject.toml",
    )

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["args", "want"],
    [
        pytest.param([], 0, id="valid"),
        pytest.param(
            ["--deps-file", "missing.toml"],
            1,  # BUG: want 2
            id="missing deps file",
        ),
        pytest.param(
            ["--deps-file", "deps.cfg"],
            "NotImplementedError",  # BUG: want 2
            id="unsupported deps file",
        ),
        pytest.param(
            ["--section", "tool.foo"],
            "TypeError",  # BUG: want 2
            id="unsupported section",
        ),
        pytest.param(
            ["--path", "missing"],
            "FileNotFoundError",  # BUG: want 2
            id="missing path",
        ),
        pytest.param(
            ["--venv", "missing"],
            0,  # BUG: want 2
            id="missing venv",
        ),
        pytest.param(
            ["--django-settings", "missing.py"],
            0,  # BUG: want 2
            id="missing django settings",
        ),
    ],
)
def test_main_invalid_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    want: int | str,
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        "[project]\ndependencies = []\n\n[tool.foo]\nx = 1\n"
    )
    _ = (tmp_path / "deps.cfg").write_text("")
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.chdir(tmp_path)

    # act
    got: int | str | None
    try:
        got = cli.main(["--venv", ".venv", "--path", "src", *args])
    except SystemExit as e:
        got = e.code
    except (NotImplementedError, TypeError, FileNotFoundError) as e:
        got = type(e).__name__

    # assert
    assert got == want
