import dataclasses
import sys
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from creosote import dependencies, excludes, formatters, models, resolvers
from creosote.__about__ import __version__
from creosote.config import Config, Features, parse_args
from creosote.imports import drop_local_imports, parse_code
from creosote.venv import (
    find_dist_infos,
    get_marked_deps_which_are_not_installed,
    warn_newer_venvs,
)


def get_deps_to_scan(
    all_dep_names: list[str],
    dependency_names: list[str],
    exclude_deps: list[models.DepName],
) -> list[str]:
    """Return the deps to scan for imports, in declared order.

    These are dependency_names, and the excluded deps among all_dep_names:
    whether an excluded dep is imported tells if its exclude is redundant.
    """
    excluded = set(exclude_deps)
    excluded_direct_deps = [d for d in all_dep_names if models.DepName(d) in excluded]
    scanned = {*dependency_names, *excluded_direct_deps}
    return [d for d in all_dep_names if d in scanned]


def get_failed_features(
    features: list[str],
    excluded_deps_and_not_installed: list[str],
    redundant_excludes: list[str],
) -> list[str]:
    """Return the enabled features that fail the run, each with why."""
    failed_features: list[str] = []
    if (
        excluded_deps_and_not_installed
        and Features.FAIL_EXCLUDED_AND_NOT_INSTALLED in features
    ):
        failed_features.append(
            f"{Features.FAIL_EXCLUDED_AND_NOT_INSTALLED}: "
            + "excluded dependencies not installed"
        )
    if redundant_excludes and Features.FAIL_REDUNDANT_EXCLUDES in features:
        failed_features.append(
            f"{Features.FAIL_REDUNDANT_EXCLUDES}: redundant exclusions found"
        )
    return failed_features


@dataclasses.dataclass
class Result:
    """What a run found: the keys of --format json, in order."""

    config: Config
    dependencies: list[models.DependencyInfo]
    unparsable_sources: list[models.UnparsableSource]
    skipped: list[str]
    excluded_and_not_installed: list[str]
    redundant_excludes: list[str]
    unused: list[str]
    failed_features: list[str]
    exit_code: int


def run(args: Config) -> Result:
    """Find the unused dependencies, logging what is found along the way."""
    if args.features:
        logger.info(f"Feature(s) enabled: {', '.join(args.features)}")
    fail_not_installed = Features.FAIL_EXCLUDED_AND_NOT_INSTALLED in args.features
    fail_redundant = Features.FAIL_REDUNDANT_EXCLUDES in args.features

    # Get imports from source code and the Django settings file
    parsed = parse_code(args.paths, args.django_settings)

    # Unparsable code may need a newer Python
    if parsed.unparsable:
        warn_newer_venvs(args.venvs)

    # Drop imports of the project's own modules, next to the deps file
    imports = drop_local_imports(parsed.imports, Path(args.deps_file).parent)

    # Read dependencies from pyproject.toml or requirements.txt
    exclude_deps = [models.DepName(d) for d in args.exclude_deps]
    deps_reader = dependencies.DependencyReader(
        deps_file=args.deps_file,
        sections=args.sections,
        exclude_deps=exclude_deps,
    )
    dependency_names = deps_reader.read()

    # dist-info folders per venv
    dist_infos = {venv: find_dist_infos(venv) for venv in args.venvs}

    # Skip dependencies whose marker likely doesn't hold, also in exclude checks:
    # their excludes may be needed elsewhere
    skipped_dep_names = get_marked_deps_which_are_not_installed(
        marked_deps=deps_reader.read_marked(), dist_infos=dist_infos
    )
    skipped = {models.DepName(d) for d in skipped_dep_names}
    dependency_names = [d for d in dependency_names if models.DepName(d) not in skipped]
    checked_exclude_deps = [d for d in exclude_deps if d not in skipped]

    # Find excluded dependencies that are not installed
    excluded_deps_and_not_installed = (
        excludes.get_excluded_deps_which_are_not_installed(
            excluded_deps=checked_exclude_deps,
            dist_infos=dist_infos,
            warn=not args.suppress_exclude_warnings or fail_not_installed,
        )
    )

    # Resolve
    all_dep_names = deps_reader.read_all()
    declared = [models.DepName(d) for d in all_dep_names]
    excluded = set(exclude_deps)
    deps_resolver = resolvers.DepsResolver(
        imports=imports,
        dependency_names=get_deps_to_scan(
            all_dep_names, dependency_names, exclude_deps
        ),
        dist_infos=[d for infos in dist_infos.values() for d in infos],
    )
    all_unused = deps_resolver.resolve_unused_dependency_names()
    unused = [models.DepName(d) for d in all_unused]
    unused_dependency_names = [d.given for d in unused if d not in excluded]

    # Check for redundant excludes (experimental feature)
    redundant_excludes = (
        excludes.get_redundant_excludes(
            all_dep_names=set(declared),
            unused_dep_names=set(unused),
            exclude_deps=checked_exclude_deps,
            deps_file=args.deps_file,
            warn=not args.suppress_exclude_warnings or fail_redundant,
        )
        if args.exclude_deps
        else []
    )

    # Name the features that fail the run
    failed_features = get_failed_features(
        args.features, excluded_deps_and_not_installed, redundant_excludes
    )

    return Result(
        config=args,
        dependencies=deps_resolver.dependencies,
        unparsable_sources=parsed.unparsable,
        skipped=skipped_dep_names,
        excluded_and_not_installed=excluded_deps_and_not_installed,
        redundant_excludes=redundant_excludes,
        unused=unused_dependency_names,
        failed_features=failed_features,
        exit_code=1 if unused_dependency_names or failed_features else 0,
    )


def main(args_: Sequence[str] | None = None) -> int:
    args = parse_args(args_)
    formatters.configure_logger(verbose=args.verbose, format_=args.format)

    logger.debug(f"Creosote version: {__version__}")
    logger.debug(f"Command: creosote {' '.join(sys.argv[1:])}")
    logger.debug(f"Arguments: {args}")

    result = run(args)

    # Print final results
    formatters.print_results(unused_dependency_names=result.unused, format_=args.format)
    for failed_feature in result.failed_features:
        logger.error(f"Failing due to {failed_feature}")
    if args.format == "json":
        formatters.print_json(dataclasses.asdict(result))

    return result.exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
