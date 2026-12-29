from pathlib import Path

from loguru import logger

from creosote.models import DepName


def get_excluded_deps_which_are_not_installed(
    excluded_deps: list[DepName],
    dist_infos: dict[Path, list[tuple[DepName, Path]]],
    *,
    warn: bool = True,
) -> list[str]:
    if not excluded_deps:
        return []

    venvs = list(dist_infos)
    installed_per_venv = [{name for name, _ in infos} for infos in dist_infos.values()]
    # name as given -> venvs lacking it
    lacking_venvs: dict[str, list[str]] = {}
    for excluded_dep in excluded_deps:
        lacking = [
            str(venv)
            for venv, installed in zip(venvs, installed_per_venv, strict=True)
            if excluded_dep not in installed
        ]
        if lacking:
            lacking_venvs[excluded_dep.given] = lacking

    if lacking_venvs:
        log = logger.warning if warn else logger.debug
        if len(venvs) == 1:
            log(
                f"Excluded dependencies not found in virtual environment '{venvs[0]}': "
                + ", ".join(lacking_venvs)
            )
        else:
            log(
                "Excluded dependencies not found in virtual environment:"
                + "".join(
                    f"\n  {name} ({', '.join(lacking)})"
                    for name, lacking in lacking_venvs.items()
                )
            )
    return list(lacking_venvs)


def get_redundant_excludes(
    all_dep_names: set[DepName],
    unused_dep_names: set[DepName],
    exclude_deps: list[DepName],
    deps_file: Path,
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
