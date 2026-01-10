"""
Centralized Logging Configuration for AttendingAI
Replaces print() statements with proper logging framework
"""

import logging
import sys
from pathlib import Path

# Logger names for different modules
LOGGER_GRADER = "AttendingAI.Grader"
LOGGER_TUTOR = "AttendingAI.TutorMode"
LOGGER_ANALYTICS = "AttendingAI.Analytics"
LOGGER_MATERIALS = "AttendingAI.Materials"
LOGGER_REVISION = "AttendingAI.GradeRevision"
LOGGER_MEMORY = "AttendingAI.TutorMemory"
LOGGER_CONTEXT = "AttendingAI.TutorContext"
LOGGER_UI = "AttendingAI.UI"
LOGGER_CONFIG = "AttendingAI.Config"
LOGGER_MAIN = "AttendingAI"

# Global log level (can be changed via settings)
_log_level = logging.INFO
_developer_mode = False


def init_logging(level=logging.INFO, developer_mode=False):
    """
    Initialize logging system for AttendingAI

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        developer_mode: If True, enables DEBUG level and more verbose output
    """
    global _log_level, _developer_mode
    _log_level = logging.DEBUG if developer_mode else level
    _developer_mode = developer_mode

    # Get root AttendingAI logger
    logger = logging.getLogger("AttendingAI")
    logger.setLevel(_log_level)

    # Remove any existing handlers
    logger.handlers.clear()

    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(_log_level)

    # Create formatter
    if developer_mode:
        # Verbose format for developers
        formatter = logging.Formatter(
            fmt='[%(asctime)s] [%(levelname)-8s] [%(name)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    else:
        # Simple format for users
        formatter = logging.Formatter(
            fmt='[%(name)s] %(message)s'
        )

    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Prevent propagation to root logger
    logger.propagate = False

    logger.info("AttendingAI logging initialized (Level: %s, Developer Mode: %s)",
                logging.getLevelName(_log_level), developer_mode)


def get_logger(name):
    """
    Get a logger for a specific module

    Args:
        name: Logger name (use LOGGER_* constants)

    Returns:
        logging.Logger instance
    """
    logger = logging.getLogger(name)

    # Ensure logger inherits from AttendingAI parent
    if not logger.handlers and not name.startswith("AttendingAI"):
        logger = logging.getLogger(f"AttendingAI.{name}")

    return logger


def set_log_level(level):
    """
    Change log level dynamically

    Args:
        level: logging.DEBUG, logging.INFO, etc.
    """
    global _log_level
    _log_level = level

    logger = logging.getLogger("AttendingAI")
    logger.setLevel(level)

    for handler in logger.handlers:
        handler.setLevel(level)

    logger.info(f"Log level changed to: {logging.getLevelName(level)}")


def enable_developer_mode():
    """Enable developer mode (DEBUG level + verbose output)"""
    init_logging(level=logging.DEBUG, developer_mode=True)


def disable_developer_mode():
    """Disable developer mode (INFO level + simple output)"""
    init_logging(level=logging.INFO, developer_mode=False)


def is_developer_mode():
    """Check if developer mode is enabled"""
    return _developer_mode


# Initialize logging on import (default: INFO level, user mode)
init_logging()
