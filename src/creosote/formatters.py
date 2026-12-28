import dataclasses
import json
import sys

from loguru import logger

from creosote.result import Result


def configure_logger(verbose: bool, format_: str) -> None:
    logger.remove()

    if format_ in {"porcelain", "json"}:
        # stdout is for the results, stderr for what may affect them
        _ = logger.add(sys.stderr, level="WARNING", colorize=False, format="{message}")
        return
    if format_ == "no-color":
        _ = logger.add(
            sys.stderr,
            level="DEBUG" if verbose else "INFO",
            colorize=False,
            format="<level>{message}</level>",
        )
    else:
        # default
        _ = logger.add(
            sys.stderr,
            level="DEBUG" if verbose else "INFO",
            colorize=True,
            format="<level>{message}</level>",
        )


def print_results(result: Result) -> None:
    """Print what the run found, in the format of its config."""
    if result.config.format == "json":
        print(json.dumps(dataclasses.asdict(result), indent=2))
        return
    if result.unused_deps:
        if result.config.format == "porcelain":
            print("\n".join(result.unused_deps))
        else:
            logger.error(
                "Oh no, bloated venv! 🤢 🪣\n"
                + f"Unused dependencies found: {', '.join(result.unused_deps)}"
            )
    else:
        logger.info("No unused dependencies found! ✨")
    for failed_feature in result.failed_features:
        logger.error(f"Failing due to {failed_feature}")
