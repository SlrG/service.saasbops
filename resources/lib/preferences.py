import logging
from typing import Any, Dict, Optional

import xbmcaddon

ADDON = xbmcaddon.Addon()
addon_id = ADDON.getAddonInfo('id')
logger = logging.getLogger(addon_id)


class Preferences():
    def __init__(self, load, save) -> None:
        self._storage = {}
        self._load = load
        self._save = save

        if self._load:
            self._storage = self._load()

    def reset(self, ) -> None:
        self._storage = {}

    def get(self, show: str, season: int, episode: int) -> Optional[Dict]:
        # Strings to allow for storing as JSON (easier debugging than binary formats)
        seasons = self._storage.get(str(show), {})

        # The latest episode up to this one, in an earlier season any episode
        found = [(int(s), int(e)) for s in seasons for e in seasons[s]
                 if int(s) >= 0 and (int(s), int(e)) <= (season, episode)]
        if not found:
            return None
        s, e = max(found)
        return seasons[str(s)][str(e)]

    def set(self, show: str, season: int, episode: int, info: Any) -> None:
        # Strings to allow for storing as JSON (easier debugging than binary formats)
        show = str(show)
        season = str(season)
        episode = str(episode)

        if show not in self._storage.keys():
            self._storage[show] = {}
        if season not in self._storage[show].keys():
            self._storage[show][season] = {}

        self._storage[show][season][episode] = info
        logger.debug("Stored show: %s, season:%s, episode:%s, info:%s",
                     show, season, episode, str(info))
        if self._save:
            self._save(self._storage)
