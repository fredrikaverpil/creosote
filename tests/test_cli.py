from pathlib import Path

import pytest

from creosote import cli
from creosote.models import DepName


@pytest.mark.parametrize(
    ["all_dep_names", "dependency_names", "exclude_deps", "want"],
    [
        pytest.param(
            ["requests", "loguru"],
            ["requests", "loguru"],
            [],
            ["requests", "loguru"],
            id="no excludes",
        ),
        pytest.param(
            ["requests", "pywin32"],
            ["requests"],
            [],
            ["requests"],
            id="skipped dep is not scanned",
        ),
        pytest.param(
            ["loguru", "requests", "yolo"],
            ["loguru", "requests"],
            ["yolo"],
            ["loguru", "requests", "yolo"],
            id="excluded declared dep is scanned, in declared order",
        ),
        pytest.param(
            ["yolo", "requests"],
            ["requests"],
            ["yolo"],
            ["yolo", "requests"],
            id="excluded dep first in declared order",
        ),
        pytest.param(
            ["requests"],
            ["requests"],
            ["toml"],
            ["requests"],
            id="excluded undeclared dep is not scanned",
        ),
        pytest.param(
            ["PyYAML", "requests"],
            ["requests"],
            ["pyyaml"],
            ["PyYAML", "requests"],
            id="excluded dep with different case, as declared",
        ),
        pytest.param(
            ["requests", "pywin32"],
            ["requests"],
            ["pywin32"],
            ["requests", "pywin32"],
            id="excluded skipped dep is scanned",
        ),
    ],
)
def test_get_deps_to_scan(
    all_dep_names: list[str],
    dependency_names: list[str],
    exclude_deps: list[str],
    want: list[str],
) -> None:
    # act
    got = cli.get_deps_to_scan(
        all_dep_names, dependency_names, [DepName(n) for n in exclude_deps]
    )

    # assert
    assert got == want


NOT_INSTALLED = "fail-excluded-and-not-installed: excluded dependencies not installed"
REDUNDANT = "fail-redundant-excludes: redundant exclusions found"


@pytest.mark.parametrize(
    ["features", "not_installed", "redundant", "want"],
    [
        pytest.param([], ["yolo"], ["toml"], [], id="no features"),
        pytest.param(
            ["fail-excluded-and-not-installed", "fail-redundant-excludes"],
            [],
            [],
            [],
            id="features, nothing found",
        ),
        pytest.param(
            ["fail-excluded-and-not-installed"],
            ["yolo"],
            ["toml"],
            [NOT_INSTALLED],
            id="excluded and not installed",
        ),
        pytest.param(
            ["fail-redundant-excludes"],
            ["yolo"],
            ["toml"],
            [REDUNDANT],
            id="redundant excludes",
        ),
        pytest.param(
            ["fail-redundant-excludes", "fail-excluded-and-not-installed"],
            ["yolo"],
            ["toml"],
            [NOT_INSTALLED, REDUNDANT],
            id="both, in fixed order",
        ),
    ],
)
def test_get_failed_features(
    features: list[str],
    not_installed: list[str],
    redundant: list[str],
    want: list[str],
) -> None:
    # act
    got = cli.get_failed_features(features, not_installed, redundant)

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
