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
        pytest.param([], (0, []), id="valid"),
        pytest.param(
            ["--deps-file", "missing.toml"],
            (2, ["deps file not found: missing.toml"]),
            id="missing deps file",
        ),
        pytest.param(
            ["--deps-file", "deps.cfg"],
            (2, ["unsupported deps file: deps.cfg"]),
            id="unsupported deps file",
        ),
        pytest.param(
            ["--section", "tool.foo"],
            (2, ["unsupported section: tool.foo"]),
            id="unsupported section",
        ),
        pytest.param(
            ["--section", "dependency-groups.missing-include"],
            (
                2,
                [
                    "invalid include in dependency-groups.missing-include: "
                    + "Dependency group 'missing' not found"
                ],
            ),
            id="include of missing dependency group",
        ),
        pytest.param(
            ["--section", "dependency-groups.cyclic-include"],
            (
                2,
                [
                    "invalid include in dependency-groups.cyclic-include: "
                    + "Cyclic dependency group include while resolving "
                    + "cyclic-include: cyclic-include includes itself"
                ],
            ),
            id="cyclic dependency group include",
        ),
        pytest.param(
            ["--path", "missing"],
            (2, ["path not found: missing"]),
            id="missing path",
        ),
        pytest.param(
            ["--venv", "missing"],
            (2, ["virtual environment not found: missing"]),
            id="missing venv",
        ),
        pytest.param(
            ["--django-settings", "missing.py"],
            (2, ["django settings not found: missing.py"]),
            id="missing django settings",
        ),
    ],
)
def test_main_invalid_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    want: tuple[int, list[str]],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        "[project]\ndependencies = []\n\n[tool.foo]\nx = 1\n\n"
        + "[dependency-groups]\n"
        + "missing-include = [{include-group = 'missing'}]\n"
        + "cyclic-include = [{include-group = 'cyclic-include'}]\n"
    )
    _ = (tmp_path / "deps.cfg").write_text("")
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.chdir(tmp_path)

    # act
    code: int | str | None
    try:
        code = cli.main(["--venv", ".venv", "--path", "src", *args])
    except SystemExit as e:
        code = e.code
    # "<prog>: error: <message>"; prog depends on how Python was started
    errors = [
        line.split(": error: ", 1)[1]
        for line in capsys.readouterr().err.splitlines()
        if ": error: " in line
    ]

    # assert
    assert (code, errors) == want
