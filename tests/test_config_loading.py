import dataclasses
import os
from pathlib import Path

import pytest

from creosote import config


def test_load_defaults_no_file(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    configuration = config.load_defaults(pyproject)
    assert configuration == config.Config()  # Should return a default config


def test_load_defaults_no_tool_section(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text("[foo]")
    configuration = config.load_defaults(pyproject)
    assert configuration == config.Config()  # Should return a default config


def test_load_defaults_no_tool_creosote_section(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text("[tool.foo]")
    configuration = config.load_defaults(pyproject)
    assert configuration == config.Config()  # Should return a default config


def test_load_defaults_tool_creosote_section_simple(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text('[tool.creosote]\nvenvs=["foo"]')
    configuration = config.load_defaults(pyproject)
    assert configuration == config.Config(venvs=["foo"])


def test_load_defaults_tool_creosote_section_complex(tmp_path: Path) -> None:
    """More close to a real configuration."""
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text(
        """
        [tool.creosote]
        venvs=[".virtual_environment"]
        paths=["src"]
        deps-file="requirements.txt"
        suppress-exclude-warnings=true
        exclude-deps=[
            "importlib_resources",
            "pydantic",
        ]
    """
    )
    configuration = config.load_defaults(pyproject)
    assert configuration == config.Config(
        venvs=[".virtual_environment"],
        paths=["src"],
        deps_file="requirements.txt",
        suppress_exclude_warnings=True,
        exclude_deps=[
            "importlib_resources",
            "pydantic",
        ],  # Tests hyphen -> underscore logic.
    )


def test_load_defaults_no_venv() -> None:
    # Unset VIRTUAL_ENV environment variable
    _ = os.environ.pop("VIRTUAL_ENV", None)
    configuration = config.Config()
    assert configuration.venvs == [".venv"]


def test_load_defaults_set_venv() -> None:
    os.environ["VIRTUAL_ENV"] = "foo"
    configuration = config.Config()
    assert configuration.venvs == ["foo"]


def test_parse_args_unknown_config_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text("[tool.creosote]\nnot-a-key = true\n")
    monkeypatch.chdir(tmp_path)

    # act
    with pytest.raises(SystemExit) as exc_info:
        _ = config.parse_args([])

    # assert
    # "<prog>: error: <message>"; prog depends on how Python was started
    message = capsys.readouterr().err.splitlines()[-1].split(": error: ", 1)[1]
    actual = (exc_info.value.code, message)
    assert actual == (
        2,
        "unrecognized keys in [tool.creosote] in pyproject.toml: not-a-key",
    )


@pytest.mark.parametrize(
    ["tool_config", "want"],
    [
        pytest.param(
            (
                '[tool.creosote]\nformat = "porcelain"\n'
                'features = ["fail-redundant-excludes"]'
            ),
            (0, ""),
            id="valid",
        ),
        pytest.param(
            "[tool.creosote]\n[[[",
            (
                2,
                (
                    "invalid TOML in pyproject.toml: "
                    "Invalid initial character for a key part (at line 2, column 3)"
                ),
            ),
            id="invalid toml",
        ),
        pytest.param(
            '[[tool.creosote]]\nformat = "default"',
            (
                2,
                "invalid [tool.creosote] in pyproject.toml: expected a table",
            ),
            id="array of tables",
        ),
        pytest.param(
            "[tool]\ncreosote = true",
            (
                2,
                "invalid [tool.creosote] in pyproject.toml: expected a table",
            ),
            id="bool instead of table",
        ),
        pytest.param(
            '[tool]\ncreosote = "src"',
            (
                2,
                "invalid [tool.creosote] in pyproject.toml: expected a table",
            ),
            id="string instead of table",
        ),
        pytest.param(
            'tool = "foo"',
            (
                2,
                "invalid [tool] in pyproject.toml: expected a table",
            ),
            id="string instead of tool table",
        ),
        pytest.param(
            '[tool.creosote]\nformat = "foo"',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "format = 'foo' (expected one of: default, no-color, porcelain)"
                ),
            ),
            id="unknown format",
        ),
        pytest.param(
            '[tool.creosote]\nfeatures = ["nope"]',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "features = ['nope'] (expected a list of: "
                    "fail-excluded-and-not-installed, fail-redundant-excludes)"
                ),
            ),
            id="unknown feature",
        ),
        pytest.param(
            '[tool.creosote]\npaths = "src"',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "paths = 'src' (expected a list of strings)"
                ),
            ),
            id="string instead of list",
        ),
        pytest.param(
            '[tool.creosote]\nexclude-deps = "x"',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "exclude-deps = 'x' (expected a list of strings)"
                ),
            ),
            id="string instead of list, hyphenated key",
        ),
        pytest.param(
            "[tool.creosote]\nvenvs = [1]",
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "venvs = [1] (expected a list of strings)"
                ),
            ),
            id="integer in list",
        ),
        pytest.param(
            '[tool.creosote]\nverbose = "yes"',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "verbose = 'yes' (expected a boolean)"
                ),
            ),
            id="string instead of bool",
        ),
        pytest.param(
            '[tool.creosote]\ndeps-file = ["pyproject.toml"]',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "deps-file = ['pyproject.toml'] (expected a string)"
                ),
            ),
            id="list instead of string",
        ),
        pytest.param(
            "[tool.creosote]\ndjango-settings = 1",
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "django-settings = 1 (expected a string)"
                ),
            ),
            id="integer instead of string",
        ),
        pytest.param(
            '[tool.creosote]\nfeatures = "fail-redundant-excludes"',
            (
                2,
                (
                    "invalid value in [tool.creosote] in pyproject.toml: "
                    "features = 'fail-redundant-excludes' (expected a list of: "
                    "fail-excluded-and-not-installed, fail-redundant-excludes)"
                ),
            ),
            id="string instead of list of features",
        ),
    ],
)
def test_parse_args_invalid_config_value(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tool_config: str,
    want: tuple[int | str | None, str],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        f"{tool_config}\n\n[project]\ndependencies = []\n"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.chdir(tmp_path)

    # act
    actual: tuple[int | str | None, str]
    try:
        _ = config.parse_args([])
        actual = (0, "")
    except SystemExit as e:
        # "<prog>: error: <message>"; prog depends on how Python was started
        message = capsys.readouterr().err.splitlines()[-1].split(": error: ", 1)[1]
        actual = (e.code, message)

    # assert
    assert actual == want


def test_find_expected_value_checks_every_field() -> None:
    # arrange
    names = [f.name for f in dataclasses.fields(config.Config)]

    # act
    actual = {
        name: isinstance(config.find_expected_value(name, object()), str)
        for name in names
    }

    # assert
    assert actual == dict.fromkeys(names, True)


@pytest.mark.parametrize(
    ["args", "want_exclude_deps", "want_features"],
    [
        pytest.param(
            [],
            ["a"],
            ["fail-redundant-excludes"],
            id="from config",
        ),
        pytest.param(
            ["--exclude-dep", "b", "--exclude-dep", "c"],
            ["b", "c"],
            ["fail-redundant-excludes"],
            id="exclude deps from cli",
        ),
        pytest.param(
            ["--use-feature", "fail-excluded-and-not-installed"],
            ["a"],
            ["fail-excluded-and-not-installed"],
            id="features from cli",
        ),
    ],
)
def test_parse_args_cli_lists_and_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    want_exclude_deps: list[str],
    want_features: list[str],
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        """\
[project]
dependencies = []

[tool.creosote]
exclude-deps = ["a"]
features = ["fail-redundant-excludes"]
"""
    )
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.chdir(tmp_path)

    # act
    actual = config.parse_args(args)

    # assert
    assert actual == config.Config(
        exclude_deps=want_exclude_deps, features=want_features
    )


@pytest.mark.parametrize(
    ("config_value", "args", "want"),
    [
        pytest.param("false", [], False, id="config false"),
        pytest.param("true", [], True, id="config true"),
        pytest.param("false", ["--{flag}"], True, id="flag overrides false"),
        pytest.param("true", ["--no-{flag}"], False, id="negated flag overrides true"),
    ],
)
@pytest.mark.parametrize("flag", ["verbose", "suppress-exclude-warnings"])
def test_parse_args_boolean_flags_and_config(  # noqa: PLR0913
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    flag: str,
    config_value: str,
    args: list[str],
    want: bool,
) -> None:
    # arrange
    _ = (tmp_path / "pyproject.toml").write_text(
        f"""\
[project]
dependencies = []

[tool.creosote]
{flag} = {config_value}
"""
    )
    (tmp_path / "src").mkdir()
    (tmp_path / ".venv").mkdir()
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.chdir(tmp_path)

    # act
    actual = config.parse_args([a.format(flag=flag) for a in args])

    # assert
    want_config = {
        "verbose": config.Config(verbose=want),
        "suppress-exclude-warnings": config.Config(suppress_exclude_warnings=want),
    }[flag]
    assert actual == want_config
