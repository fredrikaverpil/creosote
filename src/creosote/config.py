import argparse
import dataclasses
import os
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Literal, get_args

from loguru import logger

from creosote.__about__ import __version__


@dataclass(slots=True)
class Config:
    """Structured configuration data.

    It is important that these attributes exactly match
    the ``dest`` specified in ``add_argument``.
    """

    verbose: bool = False
    format: Literal["default", "no-color", "porcelain"] = "default"
    paths: list[str] = field(default_factory=lambda: ["src"])
    sections: list[str] = field(default_factory=lambda: ["project.dependencies"])
    exclude_deps: list[str] = field(default_factory=list)
    deps_file: str = "pyproject.toml"
    venvs: list[str] = field(
        default_factory=lambda: [os.environ.get("VIRTUAL_ENV", ".venv")]
    )
    features: list[str] = field(default_factory=list)
    django_settings: str | None = None
    include_deferred: bool = False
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

    def __init__(  # type: ignore[no-untyped-def]
        self,
        option_strings: list[str],
        dest: str,
        nargs: list[str] | None = None,
        **kwargs,  # pyright: ignore[reportUnknownParameterType, reportMissingParameterType]
    ):
        """Initialize the action."""
        self.called_times: int = 0
        super().__init__(option_strings, dest, **kwargs)  # pyright: ignore[reportUnknownArgumentType]

    def __call__(self, parser, namespace, values, option_string=None):  # type: ignore[no-untyped-def]  # pyright: ignore[reportMissingParameterType, reportImplicitOverride]
        """When the argument is specified on the commandline."""
        current_values = getattr(namespace, self.dest)  # pyright: ignore[reportAny]

        if self.called_times == 0:
            current_values = []

        _ = current_values.append(values)  # pyright: ignore[reportUnknownMemberType]
        setattr(namespace, self.dest, current_values)
        self.called_times += 1


def show_migration_message() -> None:
    """Show warning if you are using v2.x args with v3.x code."""

    args = sys.argv[1:]
    outdated_args = ["--exclude-deps", "--paths", "--sections"]
    for outdated_arg in outdated_args:
        if outdated_arg in args:
            logger.error(
                "Creosote was updated to v3.x with breaking changes. "
                + "You need to update your CLI arguments. "
                + "See the migration guide at https://github.com/fredrikaverpil/creosote"
            )
            sys.exit(1)


class UnknownConfigKeysError(Exception):
    """[tool.creosote] has keys that are not Config fields."""


def parse_args(args: Sequence[str] | None) -> Config:
    show_migration_message()

    config_error = None
    try:
        defaults = load_defaults()
    except UnknownConfigKeysError as e:
        defaults, config_error = Config(), str(e)

    parser = argparse.ArgumentParser(
        description=(
            "Prevent bloated virtual environments by identifing installed, "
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
        help="output format",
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
        action="append",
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
        action="append",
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
        "--include-deferred",
        dest="include_deferred",
        action="store_true",
        default=defaults.include_deferred,
        help="detect deferred imports inside functions and methods",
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
    return Config(**vars(parsed_args))  # pyright: ignore[reportAny]


def load_defaults(src: str | Path = "pyproject.toml") -> Config:
    """Load pyproject.toml defaults from user config.

    Expects user configuration at ``[tool.creosote]``.
    """

    try:
        with open(src, "rb") as f:
            project_config = tomllib.load(f)
    except FileNotFoundError:
        project_config = {}
    creosote_config = project_config.get("tool", {}).get("creosote", {})  # pyright: ignore[reportAny]
    fields = {f.name for f in dataclasses.fields(Config)}
    unknown = [k for k in creosote_config if k.replace("-", "_") not in fields]  # pyright: ignore[reportAny]
    if unknown:
        raise UnknownConfigKeysError(
            f"unrecognized keys in [tool.creosote] in {src}: {', '.join(unknown)}"
        )
    # Convert all hyphens to underscores
    creosote_config = {k.replace("-", "_"): v for k, v in creosote_config.items()}  # pyright: ignore[reportAny]
    return Config(**creosote_config)  # pyright: ignore[reportAny]


def fail_fast(args: Config) -> bool:
    """Check if we should fail fast."""
    if is_missing_file(args.deps_file):
        logger.error(f"File not found: {args.deps_file}")
        return True
    return False


def is_missing_file(file_path: str) -> bool:
    return not Path(file_path).is_file()
