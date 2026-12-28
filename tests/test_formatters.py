from typing import Any

import pytest
from _pytest.capture import CaptureFixture
from loguru import logger

from creosote.formatters import configure_logger


@pytest.mark.parametrize("format_", ["porcelain", "json"])
@pytest.mark.parametrize("verbose", [False, True])
def test_configure_logger_script_formats(
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    format_: str,
    verbose: bool,
) -> None:
    """Log only warnings and errors, to stderr, also if verbose."""

    # arrange
    configure_logger(verbose=verbose, format_=format_)

    # act
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    captured = capsys.readouterr()

    # assert
    assert (captured.out, captured.err) == ("", "warning\nerror\n")
