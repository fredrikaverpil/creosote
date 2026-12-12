import sys
from collections.abc import Sequence

from loguru import logger

from creosote import formatters, models, parsers, resolvers
from creosote.__about__ import __version__
from creosote.config import Features, fail_fast, parse_args


def get_redundant_excludes(
    all_dep_names: list[str],
    unused_dep_names: set[str],
    exclude_deps: list[str],
    deps_file: str,
    *,
    warn: bool = True,
) -> list[str]:
    """Return excluded deps that are redundant, and log why each is redundant."""
    log = logger.warning if warn else logger.debug
    redundant: list[str] = []
    for d in exclude_deps:
        if d not in all_dep_names:
            redundant.append(d)
            log(
                f"Redundant exclusion '{d}': not found in {deps_file} "
                "(transitive dependency or typo)"
            )
        elif d not in unused_dep_names:
            redundant.append(d)
            log(f"Redundant exclusion '{d}': import detected in source code")
    return redundant


def main(args_: Sequence[str] | None = None) -> int:
    args = parse_args(args_)
    if fail_fast(args):
        return 1
    formatters.configure_logger(verbose=args.verbose, format_=args.format)

    logger.debug(f"Creosote version: {__version__}")
    logger.debug(f"Command: creosote {' '.join(sys.argv[1:])}")
    logger.debug(f"Arguments: {args}")

    if args.features:
        logger.info(f"Feature(s) enabled: {', '.join(args.features)}")

    # Get imports from source code
    imports = parsers.get_module_names_from_code(
        args.paths, include_deferred=args.include_deferred
    )

    # Get imports from Django settings file
    if args.django_settings:
        django_imports = parsers.get_modules_from_django_settings(args.django_settings)
        imports.extend(
            [
                models.ImportInfo.from_module_name(django_import)
                for django_import in django_imports
            ]
        )

    # Read dependencies from pyproject.toml or requirements.txt
    deps_reader = parsers.DependencyReader(
        deps_file=args.deps_file,
        sections=args.sections,
        exclude_deps=args.exclude_deps,
    )
    dependency_names = deps_reader.read()

    # Warn if excluded dependencies are not installed
    excluded_deps_and_not_installed = parsers.get_excluded_deps_which_are_not_installed(
        excluded_deps=args.exclude_deps,
        venvs=args.venvs,
        warn=not args.suppress_exclude_warnings
        or Features.FAIL_EXCLUDED_AND_NOT_INSTALLED.value in args.features,
    )

    # Resolve
    all_dep_names = deps_reader.read_all() if args.exclude_deps else dependency_names
    excluded_direct_deps = [d for d in args.exclude_deps if d in all_dep_names]
    deps_to_scan_for = list(set(dependency_names) | set(excluded_direct_deps))
    deps_resolver = resolvers.DepsResolver(
        imports=imports,
        dependency_names=deps_to_scan_for,
        venvs=args.venvs,
    )
    all_unused = deps_resolver.resolve_unused_dependency_names()
    unused_dependency_names = [d for d in all_unused if d not in args.exclude_deps]

    # Check for redundant excludes (experimental feature)
    redundant_excludes = (
        get_redundant_excludes(
            all_dep_names=all_dep_names,
            unused_dep_names=set(all_unused),
            exclude_deps=args.exclude_deps,
            deps_file=args.deps_file,
            warn=not args.suppress_exclude_warnings
            or Features.FAIL_REDUNDANT_EXCLUDES.value in args.features,
        )
        if args.exclude_deps
        else []
    )

    # Print final results
    formatters.print_results(
        unused_dependency_names=unused_dependency_names, format_=args.format
    )

    # Return with exit code
    if unused_dependency_names:
        return 1
    if (
        excluded_deps_and_not_installed
        and Features.FAIL_EXCLUDED_AND_NOT_INSTALLED.value in args.features
    ):
        return 1
    if redundant_excludes and Features.FAIL_REDUNDANT_EXCLUDES.value in args.features:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
