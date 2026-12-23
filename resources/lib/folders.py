"""Names for folders which do not depend on where the folder is stored"""
import re
from typing import Dict

# Prefix for shows which are only known by the name of their folder
FOLDER_SHOW = "folder:"

# Names used by many shows, these need the name of the parent folder as well
GENERIC_NAME = re.compile(
    r"(seasons?|staffeln?|series|serie|s|book|part|teil|vol|volume|cd|dvd|bd|dis[ck])?"
    r"[ ._-]*\d*"
    r"|specials?|extras?|ovas?|bonus|videos?|episodes?|video_ts|bdmv|stream",
    re.IGNORECASE)

# These are no folders, e.g. "plugin://plugin.video.youtube/play"
NO_FOLDER = ("plugin://", "http://", "https://")


def folder_key(folder: str) -> str:
    """Name of the folder, so it is still found after it was moved"""
    if folder.lower().startswith(NO_FOLDER):
        return folder
    # Without protocol and server, these could contain a password
    path = re.sub(r"^.*://[^/]*", "", folder)
    parts = [part for part in re.split(r"[/\\]", path) if part]
    name = ""
    while parts:
        part = parts.pop()
        name = part + "/" + name if name else part
        if not GENERIC_NAME.fullmatch(part):
            break
    return FOLDER_SHOW + name


def convert_paths(data: Dict) -> Dict:
    """Older versions stored the whole path of a folder"""
    converted = {}
    for show, seasons in data.items():
        if not show.startswith(("title:", FOLDER_SHOW)) and re.search(r"[/\\]", show):
            show = folder_key(show)
        # Entries are in the order they were created, keep the latest
        converted[show] = seasons
    return converted
