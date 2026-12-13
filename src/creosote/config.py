import argparse
import dataclasses
import os
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Literal, get_args, get_origin, get_type_hints

from typing_extensions import override

from creosote import parsers
from creosote.__about__ import __version__


@dataclass(slots=True)
class Config:
    """Structured configuration data.

    It is important that these attributes exactly match
    the ``dest`` specified in ``add_argument``.
    """

    verbose: bool = False
    format: Literal["default", "no-color", "porcelain", "json"] = "default"
    paths: list[str] = field(default_factory=lambda: ["src"])
    sections: list[str] = field(default_factory=lambda: ["project.dependencies"])
    exclude_deps: list[str] = field(default_factory=list)
    deps_file: str = "pyproject.toml"
    venvs: list[str] = field(
        default_factory=lambda: [os.environ.get("VIRTUAL_ENV", ".venv")]
    )
    features: list[str] = field(default_factory=list)
    django_settings: str | None = None
    suppress_exclude_warnings: bool = False


class Features(StrEnum):
    """Features that can be enabled via the --use-feature flag."""

    FAIL_EXCLUDED_AND_NOT_INSTALLED = "fail-excluded-and-not-installed"
    FAIL_REDUNDANT_EXCLUDES = "fail-redundant-excludes"


class CustomAppendAction(argparse.Action):
    """Custom action to append values to a list.

    When using the `append` action, the default value is not removed
    from the list. This problem is described in
    https://github.com/python/cpython/issues/60603

    This custom action aims to fix this problem by removing the default
    value when the argument is specified for the first time.
    """

    called_times: int = 0

    @override
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        """When the argument is specified on the commandline."""
        current_values: list[object] = (
            getattr(namespace, self.dest) if self.called_times else []
        )
        current_values.append(values)
        setattr(namespace, self.dest, current_values)
        self.called_times += 1


class ConfigError(Exception):
    """[tool.creosote] in pyproject.toml cannot be used."""


def parse_args(args: Sequence[str] | None) -> Config:
    config_error = None
    try:
        defaults = load_defaults()
    except ConfigError as e:
        defaults, config_error = Config(), str(e)

    parser = argparse.ArgumentParser(
        description=(
            "Prevent bloated virtual environments by identifying installed, "
            "but unused, dependencies"
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    _ = parser.add_argument(
        "--verbose",
        dest="verbose",
        action="store_true",
        default=defaults.verbose,
        help="increase output verbosity",
    )
    _ = parser.add_argument(
        "-f",
        "--format",
        dest="format",
        choices=get_args(Config.__annotations__["format"]),
        default=defaults.format,
        help="output format (json is unstable)",
    )
    _ = parser.add_argument(
        "-V",
        "--version",
        dest="version",
        action="version",
        version=__version__,
        help="show version and exit",
    )
    _ = parser.add_argument(
        "-p",
        "--path",
        dest="paths",
        metavar="PATH",
        action=CustomAppendAction,
        default=defaults.paths,
        help="path(s) to Python source code to scan for imports",
    )
    _ = parser.add_argument(
        "-s",
        "--section",
        dest="sections",
        metavar="TOML_SECTION",
        action=CustomAppendAction,
        default=defaults.sections,
        help="pyproject.toml section(s) to scan for dependencies",
    )
    _ = parser.add_argument(
        "--exclude-dep",
        dest="exclude_deps",
        metavar="DEPENDENCY",
        action=CustomAppendAction,
        default=defaults.exclude_deps,
        help="dependency(ies) to exclude from the scan",
    )
    _ = parser.add_argument(
        "-d",
        "--deps-file",
        dest="deps_file",
        metavar="PATH",
        default=defaults.deps_file,
        help="path to the pyproject.toml or requirements[.txt|.in] file",
    )
    _ = parser.add_argument(
        "-v",
        "--venv",
        dest="venvs",
        metavar="PATH",
        action=CustomAppendAction,
        default=defaults.venvs,
        help="path(s) to the virtual environment (or site-packages)",
    )
    _ = parser.add_argument(
        "--use-feature",
        dest="features",
        metavar="FEATURE",
        action=CustomAppendAction,
        choices=[v.value for v in Features.__members__.values()],
        default=defaults.features,
        help=(
            "enable new/experimental functionality, that may be backward incompatible"
        ),
    )
    _ = parser.add_argument(
        "--django-settings",
        dest="django_settings",
        metavar="PATH",
        default=defaults.django_settings,
        help="path to the Django settings file",
    )
    _ = parser.add_argument(
        "--suppress-exclude-warnings",
        dest="suppress_exclude_warnings",
        action="store_true",
        default=defaults.suppress_exclude_warnings,
        help=(
            "log redundant or not installed exclusions at debug level "
            "instead of as warnings"
        ),
    )

    parsed_args = parser.parse_args(args)
    if config_error:
        parser.error(config_error)
    config = Config(**vars(parsed_args))  # pyright: ignore[reportAny]
    if error := find_config_error(config):
        parser.error(error)
    return config


def load_defaults(src: str | Path = "pyproject.toml") -> Config:
    """Load pyproject.toml defaults from user config.

    Expects user configuration at ``[tool.creosote]``.
    """

    try:
        with open(src, "rb") as f:
            project_config = tomllib.load(f)
    except FileNotFoundError:
        project_config = {}
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"invalid TOML in {src}: {e}") from e
    tool = project_config.get("tool", {})  # pyright: ignore[reportAny]
    if not is_table(tool):  # pyright: ignore[reportAny]
        raise ConfigError(f"invalid [tool] in {src}: expected a table")
    creosote_config = tool.get("creosote", {})  # pyright: ignore[reportAny]
    if not is_table(creosote_config):  # pyright: ignore[reportAny]
        raise ConfigError(f"invalid [tool.creosote] in {src}: expected a table")
    fields = {f.name for f in dataclasses.fields(Config)}
    unknown = [k for k in creosote_config if k.replace("-", "_") not in fields]  # pyright: ignore[reportAny]
    if unknown:
        raise ConfigError(
            f"unrecognized keys in [tool.creosote] in {src}: {', '.join(unknown)}"
        )
    for key, value in creosote_config.items():  # pyright: ignore[reportAny]
        if expected := find_expected_value(key.replace("-", "_"), value):  # pyright: ignore[reportAny]
            message = f"{key} = {value!r} ({expected})"
            raise ConfigError(f"invalid value in [tool.creosote] in {src}: {message}")
    # Convert all hyphens to underscores
    creosote_config = {k.replace("-", "_"): v for k, v in creosote_config.items()}  # pyright: ignore[reportAny]
    return Config(**creosote_config)  # pyright: ignore[reportAny]


def is_table(value: object) -> bool:
    """Return whether value is a TOML table."""
    return isinstance(value, dict)


def find_expected_value(name: str, value: object) -> str | None:
    """Return what the Config field expects, if value does not fit it."""
    hint: object = get_type_hints(Config)[name]  # pyright: ignore[reportAny]
    if name == "features":
        features = [feature.value for feature in Features]
        valid = isinstance(value, list) and all(v in features for v in value)  # pyright: ignore[reportUnknownVariableType]
        expected = f"a list of: {', '.join(features)}"
    elif hint is bool:
        valid, expected = isinstance(value, bool), "a boolean"
    elif hint in (str, str | None):
        valid, expected = isinstance(value, str), "a string"
    elif hint == list[str]:
        valid = isinstance(value, list) and all(isinstance(v, str) for v in value)  # pyright: ignore[reportUnknownVariableType]
        expected = "a list of strings"
    elif get_origin(hint) is Literal:
        choices = get_args(hint)
        valid, expected = value in choices, f"one of: {', '.join(choices)}"
    else:
        raise TypeError(f"no check for Config.{name}: {hint}")
    return None if valid else f"expected {expected}"


def find_deps_file_error(config: Config) -> str | None:
    """Return why the deps file or a section in config cannot be used."""
    if not Path(config.deps_file).is_file():
        return f"deps file not found: {config.deps_file}"
    if parsers.is_toml_deps_file(config.deps_file):
        for section in config.sections:
            if not parsers.is_supported_section(section):
                return f"unsupported section: {section}"
        return find_section_error(config.deps_file, config.sections)
    elif not parsers.is_requirements_deps_file(config.deps_file):
        return f"unsupported deps file: {config.deps_file}"
    return None


def find_section_error(deps_file: str, sections: list[str]) -> str | None:
    """Return the first section not found in the TOML deps file."""
    with open(deps_file, "rb") as f:
        contents = tomllib.load(f)
    for section in sections:
        try:
            _ = parsers.get_dotted(contents, section)
        except KeyError:
            return f"section not found in {deps_file}: {section}"
    return None


def find_config_error(config: Config) -> str | None:
    """Return the first file, path or section in config that cannot be used."""
    if error := find_deps_file_error(config):
        return error
    for path in config.paths:
        if not Path(path).exists():
            return f"path not found: {path}"
    for venv in config.venvs:
        if not Path(venv).is_dir():
            return f"virtual environment not found: {venv}"
    if config.django_settings and not Path(config.django_settings).is_file():
        return f"django settings not found: {config.django_settings}"
    return None
