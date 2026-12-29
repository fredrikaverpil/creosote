from pathlib import Path

import pytest

from creosote import cli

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
            ["--section", "tool.poetry"],
            (2, ["unsupported section: tool.poetry"]),
            id="parent of dependency sections",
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
        + '[tool.poetry]\nname = "foo"\n'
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


def test_main_python_is_not_a_dependency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        '[tool.poetry.dependencies]\npython = "^3.11"\n'
    )
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.chdir(tmp_path)
    args = [
        *["--venv", ".venv", "--path", "src", "--format", "no-color"],
        *["--section", "tool.poetry.dependencies", "--exclude-dep", "python"],
        *["--use-feature", "fail-excluded-and-not-installed"],
        *["--use-feature", "fail-redundant-excludes"],
    ]

    # act
    exit_code = cli.main(args)

    # assert
    assert (exit_code, capsys.readouterr().err.splitlines()) == (
        0,
        [
            "Feature(s) enabled: fail-excluded-and-not-installed, "
            + "fail-redundant-excludes",
            "Found dependencies in pyproject.toml: ",
            "No unused dependencies found! ✨",
        ],
    )


def test_main_empty_django_settings_ignored(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n")
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.chdir(tmp_path)
    args = [
        *["--venv", ".venv", "--path", "src", "--format", "no-color"],
        *["--django-settings", ""],
    ]

    # act
    exit_code = cli.main(args)

    # assert
    assert (exit_code, capsys.readouterr().err.splitlines()) == (
        0,
        [
            "No dependencies found in section project.dependencies",
            "Found dependencies in pyproject.toml: ",
            "No unused dependencies found! ✨",
        ],
    )
