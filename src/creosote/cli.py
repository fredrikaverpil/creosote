import dataclasses
import sys
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from creosote import formatters, models, parsers, resolvers
from creosote.__about__ import __version__
from creosote.config import Features, parse_args


def get_redundant_excludes(
    all_dep_names: set[models.DepName],
    unused_dep_names: set[models.DepName],
    exclude_deps: list[models.DepName],
    deps_file: str,
    *,
    warn: bool = True,
) -> list[str]:
    """Return excluded deps that are redundant, and log why each is redundant."""
    log = logger.warning if warn else logger.debug
    redundant: list[str] = []
    for d in exclude_deps:
        if d not in all_dep_names:
            redundant.append(d.given)
            log(
                f"Redundant exclusion '{d.given}': not found in {deps_file} "
                "(transitive dependency or typo)"
            )
        elif d not in unused_dep_names:
            redundant.append(d.given)
            log(f"Redundant exclusion '{d.given}': import detected in source code")
    return redundant


def warn_newer_venvs(venvs: list[str]) -> None:
    """Warn about each venv whose Python is newer than Creosote's."""
    own = sys.version_info[:2]
    for venv in venvs:
        version = resolvers.get_venv_python_version(venv)
        if version is not None and own < version:
            newer = f"{version[0]}.{version[1]}"
            logger.warning(
                f"Creosote runs on Python {own[0]}.{own[1]}, the venv {venv} on "
                + f"{newer}: try running Creosote on Python {newer} or newer"
            )


def main(args_: Sequence[str] | None = None) -> int:  # noqa: PLR0915
    args = parse_args(args_)
    formatters.configure_logger(verbose=args.verbose, format_=args.format)

    logger.debug(f"Creosote version: {__version__}")
    logger.debug(f"Command: creosote {' '.join(sys.argv[1:])}")
    logger.debug(f"Arguments: {args}")

    if args.features:
        logger.info(f"Feature(s) enabled: {', '.join(args.features)}")
    fail_not_installed = Features.FAIL_EXCLUDED_AND_NOT_INSTALLED in args.features
    fail_redundant = Features.FAIL_REDUNDANT_EXCLUDES in args.features

    # Get imports from source code and the Django settings file
    parsed = parsers.get_module_names_from_code(args.paths)
    if args.django_settings:
        parsed.extend(parsers.get_modules_from_django_settings(args.django_settings))

    # Unparsable code may need a newer Python
    if parsed.unparsable:
        warn_newer_venvs(args.venvs)

    # Imports of the project's own modules, next to the deps file
    root = Path(args.deps_file).parent
    local_names = parsers.get_local_module_names(root)
    local_imports = [
        i for i in parsed.imports if (i.module or i.name)[0] in local_names
    ]
    if local_imports:
        logger.debug(f"Imports of local modules in {root}, matching no dependency:")
        for imp in local_imports:
            logger.debug(f"- {imp}")
    imports = [i for i in parsed.imports if (i.module or i.name)[0] not in local_names]

    # Read dependencies from pyproject.toml or requirements.txt
    exclude_deps = [models.DepName(d) for d in args.exclude_deps]
    deps_reader = parsers.DependencyReader(
        deps_file=args.deps_file,
        sections=args.sections,
        exclude_deps=exclude_deps,
    )
    dependency_names = deps_reader.read()

    # dist-info folders per venv
    dist_infos = {venv: resolvers.find_dist_infos(venv) for venv in args.venvs}

    # Skip dependencies whose marker likely doesn't hold, also in exclude checks:
    # their excludes may be needed elsewhere
    skipped_dep_names = parsers.get_marked_deps_which_are_not_installed(
        marked_deps=deps_reader.read_marked(), dist_infos=dist_infos
    )
    skipped = {models.DepName(d) for d in skipped_dep_names}
    dependency_names = [d for d in dependency_names if models.DepName(d) not in skipped]
    checked_exclude_deps = [d for d in exclude_deps if d not in skipped]

    # Find excluded dependencies that are not installed
    excluded_deps_and_not_installed = parsers.get_excluded_deps_which_are_not_installed(
        excluded_deps=checked_exclude_deps,
        dist_infos=dist_infos,
        warn=not args.suppress_exclude_warnings or fail_not_installed,
    )

    # Resolve
    all_dep_names = deps_reader.read_all() if args.exclude_deps else dependency_names
    declared = [models.DepName(d) for d in all_dep_names]
    excluded = set(exclude_deps)
    excluded_direct_deps = [d.given for d in declared if d in excluded]
    scanned = {*dependency_names, *excluded_direct_deps}
    deps_to_scan_for = [d for d in all_dep_names if d in scanned]
    deps_resolver = resolvers.DepsResolver(
        imports=imports,
        dependency_names=deps_to_scan_for,
        dist_infos=[d for infos in dist_infos.values() for d in infos],
    )
    all_unused = deps_resolver.resolve_unused_dependency_names()
    unused = [models.DepName(d) for d in all_unused]
    unused_dependency_names = [d.given for d in unused if d not in excluded]

    # Check for redundant excludes (experimental feature)
    redundant_excludes = (
        get_redundant_excludes(
            all_dep_names=set(declared),
            unused_dep_names=set(unused),
            exclude_deps=checked_exclude_deps,
            deps_file=args.deps_file,
            warn=not args.suppress_exclude_warnings or fail_redundant,
        )
        if args.exclude_deps
        else []
    )

    # Print final results
    formatters.print_results(
        unused_dependency_names=unused_dependency_names, format_=args.format
    )

    # Name the features that fail the run
    failed_features: list[str] = []
    if excluded_deps_and_not_installed and fail_not_installed:
        failed_features.append(
            f"{Features.FAIL_EXCLUDED_AND_NOT_INSTALLED}: "
            + "excluded dependencies not installed"
        )
    if redundant_excludes and fail_redundant:
        failed_features.append(
            f"{Features.FAIL_REDUNDANT_EXCLUDES}: redundant exclusions found"
        )
    for failed_feature in failed_features:
        logger.error(f"Failing due to {failed_feature}")

    exit_code = 1 if unused_dependency_names or failed_features else 0

    if args.format == "json":
        formatters.print_json(
            {
                "config": dataclasses.asdict(args),
                "dependencies": [
                    dataclasses.asdict(d) for d in deps_resolver.dependencies
                ],
                "unparsable_sources": [
                    dataclasses.asdict(u) for u in parsed.unparsable
                ],
                "skipped": skipped_dep_names,
                "excluded_and_not_installed": excluded_deps_and_not_installed,
                "redundant_excludes": redundant_excludes,
                "unused": unused_dependency_names,
                "failed_features": failed_features,
                "exit_code": exit_code,
            }
        )

    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
