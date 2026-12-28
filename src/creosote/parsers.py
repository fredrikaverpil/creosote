from pathlib import Path

from loguru import logger

from creosote.models import DepName


def get_marked_deps_which_are_not_installed(
    marked_deps: list[str], dist_infos: dict[str, list[tuple[DepName, Path]]]
) -> list[str]:
    """Return dependencies declared with a marker, installed in none of the venvs.

    Their marker likely doesn't hold, and their import names are unknown.
    """
    if not marked_deps:
        return []
    installed = {name for infos in dist_infos.values() for name, _ in infos}
    not_installed = [d for d in marked_deps if DepName(d) not in installed]
    for dep in not_installed:
        logger.info(f"Skipping {dep}: declared with a marker, not installed")
    return not_installed


def get_excluded_deps_which_are_not_installed(
    excluded_deps: list[DepName],
    dist_infos: dict[str, list[tuple[DepName, Path]]],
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
            venv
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
