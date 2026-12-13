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
            # BUG: exit 2, invalid TOML
            (
                "TOMLDecodeError",
                "Invalid initial character for a key part (at line 2, column 3)",
            ),
            id="invalid toml",
        ),
        pytest.param(
            '[[tool.creosote]]\nformat = "default"',
            # BUG: exit 2, expected a table
            ("AttributeError", "'dict' object has no attribute 'replace'"),
            id="array of tables",
        ),
        pytest.param(
            "[tool]\ncreosote = true",
            # BUG: exit 2, expected a table
            ("TypeError", "'bool' object is not iterable"),
            id="bool instead of table",
        ),
        pytest.param(
            '[tool]\ncreosote = "src"',
            # BUG: exit 2, expected a table
            (2, "unrecognized keys in [tool.creosote] in pyproject.toml: s, r, c"),
            id="string instead of table",
        ),
        pytest.param(
            'tool = "foo"',
            # BUG: exit 2, expected a table
            ("AttributeError", "'str' object has no attribute 'get'"),
            id="string instead of tool table",
        ),
        pytest.param(
            '[tool.creosote]\nformat = "foo"',
            # BUG: exit 2, expected one of the formats
            (0, ""),
            id="unknown format",
        ),
        pytest.param(
            '[tool.creosote]\nfeatures = ["nope"]',
            # BUG: exit 2, expected a list of features
            (0, ""),
            id="unknown feature",
        ),
        pytest.param(
            '[tool.creosote]\npaths = "src"',
            # BUG: exit 2, expected a list of strings
            (2, "path not found: s"),
            id="string instead of list",
        ),
        pytest.param(
            '[tool.creosote]\nexclude-deps = "x"',
            # BUG: exit 2, expected a list of strings
            (0, ""),
            id="string instead of list, hyphenated key",
        ),
        pytest.param(
            "[tool.creosote]\nvenvs = [1]",
            # BUG: exit 2, expected a list of strings
            ("TypeError", "expected str, bytes or os.PathLike object, not int"),
            id="integer in list",
        ),
        pytest.param(
            '[tool.creosote]\nverbose = "yes"',
            # BUG: exit 2, expected a boolean
            (0, ""),
            id="string instead of bool",
        ),
        pytest.param(
            '[tool.creosote]\ndeps-file = ["pyproject.toml"]',
            # BUG: exit 2, expected a string
            ("TypeError", "expected str, bytes or os.PathLike object, not list"),
            id="list instead of string",
        ),
        pytest.param(
            "[tool.creosote]\ndjango-settings = 1",
            # BUG: exit 2, expected a string
            ("TypeError", "expected str, bytes or os.PathLike object, not int"),
            id="integer instead of string",
        ),
        pytest.param(
            '[tool.creosote]\nfeatures = "fail-redundant-excludes"',
            # BUG: exit 2, expected a list of features
            (0, ""),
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
    except Exception as e:  # noqa: BLE001
        actual = (type(e).__name__, str(e))

    # assert
    assert actual == want
