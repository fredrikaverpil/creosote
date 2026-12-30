import sys
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from creosote import dependencies, excludes, formatters, models, resolvers
from creosote.__about__ import __version__
from creosote.config import Config, Features, parse_args
from creosote.imports import drop_first_party_imports, parse_code
from creosote.result import Result
from creosote.venv import (
    find_dist_infos,
    get_marked_deps_which_are_not_installed,
    warn_newer_venvs,
)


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


def run(args: Config) -> Result:
    """Find the unused dependencies, logging what is found along the way."""
    if args.features:
        logger.info(f"Feature(s) enabled: {', '.join(args.features)}")
    fail_not_installed = Features.FAIL_EXCLUDED_AND_NOT_INSTALLED in args.features
    fail_redundant = Features.FAIL_REDUNDANT_EXCLUDES in args.features

    paths = [Path(p) for p in args.paths]
    deps_file = Path(args.deps_file)
    venvs = [Path(v) for v in args.venvs]
    django_settings = Path(args.django_settings) if bool(args.django_settings) else None

    # Get imports from source code and the Django settings file
    parsed = parse_code(paths, django_settings)

    # Unparsable code may need a newer Python
    if parsed.unparsable:
        warn_newer_venvs(venvs)

    # Drop imports of the project's own modules, next to the deps file
    imports = drop_first_party_imports(parsed.imports, deps_file.parent)

    # Read dependencies from pyproject.toml or requirements.txt
    exclude_deps = [
        d for d in map(models.DepName, args.exclude_deps) if d != dependencies.PYTHON
    ]
    excluded = set(exclude_deps)
    declared_deps = dependencies.read_dependencies(
        deps_file=deps_file, sections=args.sections
    )
    found = ", ".join(d.name.given for d in declared_deps if d.name not in excluded)
    logger.info(f"Found dependencies in {deps_file}: {found}")

    # dist-info folders per venv
    dist_infos = {venv: find_dist_infos(venv) for venv in venvs}

    # Skip dependencies whose environment marker likely doesn't hold, also in
    # exclude checks: their excludes may be needed elsewhere
    skipped = get_marked_deps_which_are_not_installed(
        declared_deps=declared_deps, dist_infos=dist_infos
    )
    skipped_names = set(skipped)  # fast lookups
    checked_dep_names = [d.name for d in declared_deps if d.name not in skipped_names]
    checked_exclude_deps = [d for d in exclude_deps if d not in skipped_names]

    # Find excluded dependencies that are not installed
    excluded_deps_and_not_installed = (
        excludes.get_excluded_deps_which_are_not_installed(
            excluded_deps=checked_exclude_deps,
            dist_infos=dist_infos,
            warn=not args.suppress_exclude_warnings or fail_not_installed,
        )
    )

    # Resolve, excluded dependencies too: an imported one has a redundant exclude
    deps_resolver = resolvers.DepsResolver(
        imports=imports,
        dependency_names=checked_dep_names,
        dist_infos=[d for infos in dist_infos.values() for d in infos],
    )
    unused_dep_names = [d.name for d in deps_resolver.resolve_unused_dependencies()]
    reported_dep_names = [d for d in unused_dep_names if d not in excluded]

    # Check for redundant excludes (experimental feature)
    redundant_excludes = (
        excludes.get_redundant_excludes(
            all_dep_names={d.name for d in declared_deps},
            unused_dep_names=set(unused_dep_names),
            exclude_deps=checked_exclude_deps,
            deps_file=deps_file,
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
        marked_deps_not_installed=[d.given for d in skipped],
        excluded_deps_not_installed=excluded_deps_and_not_installed,
        redundant_excludes=redundant_excludes,
        unused_deps=[d.given for d in reported_dep_names],
        failed_features=failed_features,
    )


def main(args_: Sequence[str] | None = None) -> int:
    args = parse_args(args_)
    formatters.configure_logger(verbose=args.verbose, format_=args.format)

    logger.debug(f"Creosote version: {__version__}")
    logger.debug(f"Command: creosote {' '.join(sys.argv[1:])}")
    logger.debug(f"Arguments: {args}")

    result = run(args)

    formatters.print_results(result)

    return 1 if result.unused_deps or result.failed_features else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
