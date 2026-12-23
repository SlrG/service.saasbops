import logging
from typing import Optional, Tuple

import xbmcaddon
import os

from .folders import folder_key
from .kodi_rpc import get_item_info, get_properties
from .periodic_updater import PeriodicUpdater
from .preferences import Preferences

ADDON = xbmcaddon.Addon()
logger = logging.getLogger(ADDON.getAddonInfo('id'))


def same_audio(audio1, audio2) -> bool:
    """Check if same audio, needed because other attributes can differ"""
    if (audio1['name'] == audio2['name'] and
        audio1['language'] == audio2['language'] and
            audio1['isimpaired'] == audio2['isimpaired']):
        return True
    return False


def same_subtitle(subtitle1, subtitle2) -> bool:
    """Check if same subtitle, needed because other attributes can be differ"""

    if subtitle1 == subtitle2:
        return True

    if subtitle1 is None or subtitle2 is None:
        return False

    if (subtitle1['name'] == subtitle2['name'] and
        subtitle1['language'] == subtitle2['language'] and
        subtitle1['isforced'] == subtitle2['isforced'] and
            subtitle1['isimpaired'] == subtitle2['isimpaired']):
        return True
    return False


def find_audio_stream(requested_audio, audio_streams) -> Optional[int]:
    for audio_stream in audio_streams:
        if same_audio(requested_audio, audio_stream):
            return audio_stream["index"]
    return None


def find_subtitle_stream(requested_subtitle, subtitles) -> Optional[int]:
    for subtitle in subtitles:
        if same_subtitle(requested_subtitle, subtitle):
            return subtitle["index"]
    return None


# Prefix for shows which are only known by their title
ADDON_SHOW = "title:"


def preference_key(item_info) -> Tuple:
    """Show, season and episode under which the selection is stored"""
    if item_info["type"] == "episode":
        show = item_info["tvshowid"]
        if show <= 0:
            # Played by an addon like Nakamori. The ID is -1 for all shows, only
            # the title tells them apart.
            title = item_info.get("showtitle")
            show = ADDON_SHOW + title if title else None
        if show:
            return show, item_info["season"], item_info["episode"]
    # Not in the library: one preference per folder
    return folder_key(os.path.dirname(item_info["file"])), 1, 1


# Number of updates to wait for Kodi to switch to the streams we selected.
# Otherwise the old ones could be mistaken for a choice of the user.
SETTLE_UPDATES = 5


class Tracker():

    def __init__(self, periodic_updater: PeriodicUpdater, preferences: Preferences):
        logger.debug("--> Tracker Init")
        self.preferences = preferences

        self.periodic_updater = periodic_updater
        periodic_updater._callback = self._update_item  # Hmmm

        self.set_audio_stream = None
        self.set_subtitle_stream = None

        self._reset()

    def _reset(self):
        self.first_update = True
        self.check_again = False
        self.settle = 0
        # What is expected to be active, anything else was selected by the user
        self.audio = None
        self.subtitle = None
        # The choices of the user. A part is missing as long as it is unknown
        self.wanted = {}

    def _get_subtitle(self, properties):
        """Current subtitle or None if disabled or if there are none"""
        if not properties["subtitleenabled"]:
            return None
        return properties["currentsubtitle"] or None

    def _update_item(self):
        logger.debug("--> Update item")
        try:
            item_info = get_item_info()
            item_props = get_properties()
            if not item_info or not item_props:
                logger.debug("No information about the current item")
                return

            item_type = item_info["type"]
            if item_type not in ("episode", "unknown"):
                logger.debug("Not an episode: %s", item_type)
                return

            if not item_props["currentaudiostream"]:
                logger.debug("No audio stream (yet)")
                return

            key = preference_key(item_info)

            logger.debug("file: %s, show/season/episode: %s, percentage: %.1f",
                         item_info["file"], key, item_props["percentage"])

            if self.first_update:
                # Only one attempt, repeating it would seek again and again
                self.first_update = False
                self._apply_stored(key, item_props)
                self.check_again = str(key[0]).startswith(ADDON_SHOW)
            elif self.check_again:
                # The addon may have selected its own streams in the meantime
                self.check_again = False
                self._apply_stored(key, item_props)
            elif self.settle > 0:
                self.settle -= 1
            elif item_props["percentage"] > 2:
                self._store_changes(key, item_props)
        except Exception as e:
            logger.exception(e)

    def _apply_stored(self, key, item_props):
        """Select the stored streams, as far as this file has them"""
        self.audio = item_props["currentaudiostream"]
        self.subtitle = self._get_subtitle(item_props)
        self.wanted = dict(self.preferences.get(*key) or {})
        if self.wanted.get("subtitle") == {}:
            # Stored by older versions for files without subtitles, no choice
            del self.wanted["subtitle"]
        logger.debug("Initial stored info: %s", self.wanted)

        if "audio" in self.wanted:
            audio = self.wanted["audio"]
            stream = find_audio_stream(audio, item_props["audiostreams"])
            if stream is None:
                logger.info("Stored audio not available in this file")
            else:
                if not same_audio(audio, self.audio):
                    logger.info("Setting audiostream: %s", stream)
                    self.set_audio_stream(stream)
                    self.settle = SETTLE_UPDATES
                self.audio = audio

        if "subtitle" in self.wanted:
            subtitle = self.wanted["subtitle"]
            stream = None
            if subtitle:
                stream = find_subtitle_stream(subtitle, item_props["subtitles"])
            if subtitle and stream is None:
                logger.info("Stored subtitle not available in this file")
            else:
                if not same_subtitle(subtitle, self.subtitle):
                    logger.info("Setting subtitlestream: %s", stream)
                    self.set_subtitle_stream(subtitle is not None, stream)
                    self.settle = SETTLE_UPDATES
                self.subtitle = subtitle

    def _store_changes(self, key, item_props):
        """Differences to the expected streams are what the user selected"""
        audio = item_props["currentaudiostream"]
        subtitle = self._get_subtitle(item_props)
        audio_changed = not same_audio(self.audio, audio)
        subtitle_changed = not same_subtitle(self.subtitle, subtitle)
        if not audio_changed and not subtitle_changed:
            return

        # Keep the stored choice for a part the user did not touch, this file
        # may just not have the stream.
        if audio_changed or "audio" not in self.wanted:
            self.wanted["audio"] = audio
        # Without any subtitles "disabled" is not a choice
        if item_props["subtitles"] and (
                subtitle_changed or "subtitle" not in self.wanted):
            self.wanted["subtitle"] = subtitle

        self.preferences.set(*key, dict(self.wanted))
        self.audio = audio
        self.subtitle = subtitle

    def start(self):
        logger.debug("--> Start")
        self._reset()
        # First update will be done at first periodic update
        # which is a bit later, but Kodi sometimes seems to need some time?
        self.periodic_updater.start()

    def stop(self):
        logger.debug("--> Stop")
        self.periodic_updater.stop()
