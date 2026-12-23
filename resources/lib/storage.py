"""Reading and writing of the preferences file."""
import json
import logging
import os
from typing import Any, Dict

import xbmcaddon

logger = logging.getLogger(xbmcaddon.Addon().getAddonInfo("id"))


def load(filename: str) -> Dict:
    try:
        with open(filename, encoding="utf-8") as data_file:
            data = json.load(data_file)
        if not isinstance(data, dict):
            raise ValueError("Unexpected content")
        return data
    except FileNotFoundError:
        logger.debug("Data file %s does not exist, starting empty", filename)
    except ValueError as e:
        # Keep the damaged file, the next save would overwrite it
        logger.error("Data file %s is damaged: %s", filename, e)
        os.replace(filename, filename + ".damaged")
    return {}


def save(filename: str, data: Any) -> None:
    """Write to a temporary file first, so a crash can't damage the real one"""
    temp = filename + ".tmp"
    try:
        with open(temp, "w", encoding="utf-8") as data_file:
            json.dump(data, data_file, indent=2)
            data_file.flush()
            os.fsync(data_file.fileno())
        os.replace(temp, filename)
        logger.debug("Written: %s", filename)
    except OSError:
        logger.exception("Failed writing data file: %s", filename)
