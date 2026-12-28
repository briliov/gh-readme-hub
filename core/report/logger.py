"Centralized logging configuration and verbosity-aware event helpers."

from __future__ import annotations

import logging
from enum import StrEnum

logger = logging.getLogger('gh_readme_hub')


class Verbosity(StrEnum):
    "Supported console output verbosity modes."

    QUIET = 'quiet'
    NORMAL = 'normal'
    VERBOSE = 'verbose'


_CURRENT_VERBOSITY: Verbosity = Verbosity.NORMAL
_JSON_MODE: bool = False


def configure_report(
    *,
    verbosity: Verbosity | str = Verbosity.NORMAL,
    json_mode: bool = False,
) -> None:
    "Initialize logging format, level, and active output routing."
    global _CURRENT_VERBOSITY, _JSON_MODE

    _CURRENT_VERBOSITY = Verbosity(verbosity)
    _JSON_MODE = json_mode

    if json_mode:
        level = logging.CRITICAL + 10
    elif _CURRENT_VERBOSITY == Verbosity.QUIET:
        level = logging.WARNING
    elif _CURRENT_VERBOSITY == Verbosity.VERBOSE:
        level = logging.DEBUG
    else:
        level = logging.INFO

    logging.basicConfig(
        level=level,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S',
        force=True,
    )
    logger.setLevel(level)


def is_verbose() -> bool:
    "Return True when detailed diagnostic logs and tables should render."
    return not _JSON_MODE and _CURRENT_VERBOSITY == Verbosity.VERBOSE


def is_quiet() -> bool:
    "Return True when only warnings, errors, and final summary should render."
    return _JSON_MODE or _CURRENT_VERBOSITY == Verbosity.QUIET


def log_stage(msg: str, *args: object) -> None:
    "Emit a high-level stage progress message (visible in normal & verbose)."
    logger.info(msg, *args)


def log_detail(msg: str, *args: object) -> None:
    "Emit granular per-item diagnostic message (visible only in verbose)."
    logger.debug(msg, *args)


def log_warn(msg: str, *args: object) -> None:
    "Emit a warning message (visible in normal & verbose, suppressed in JSON)."
    logger.warning(msg, *args)


def log_error(msg: str, *args: object) -> None:
    "Emit an error message."
    logger.error(msg, *args)
