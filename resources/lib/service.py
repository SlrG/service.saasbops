import logging
import os
from resources.lib.periodic_updater import PeriodicUpdater

import xbmc
import xbmcaddon

from . import storage
from .folders import convert_paths
from .player import SaasbopsPlayer
from .preferences import Preferences
from .tracker import Tracker
from .common import get_storage_path, get_preferences_filename

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo("id")

logger = logging.getLogger(ADDON_ID)


def run():
    storage_path = get_storage_path()
    data_filename = get_preferences_filename()

    logger.debug("Data filename: %s", data_filename)
    os.makedirs(storage_path, exist_ok=True)

    preferences = Preferences(
        lambda: convert_paths(storage.load(data_filename)),
        lambda data: storage.save(data_filename, data))
    periodic_updater = PeriodicUpdater(1, None)
    tracker = Tracker(periodic_updater, preferences)
    player = SaasbopsPlayer(tracker)

    # 2 way dependency between tracker and player :(
    def set_audio_stream(stream):
        player.setAudioStream(stream)

    def set_subtitle_stream(enabled, stream):
        if not enabled:
            player.showSubtitles(False)
            return
        player.setSubtitleStream(stream)
        player.showSubtitles(True)
        # For some reason subtitle changes take a while to start working,
        # after a seek they work "instantly". Go back to the beginning, but
        # keep the position when playback was resumed somewhere later.
        position = player.getTime()
        player.seekTime(position if position > 10 else 0)

    tracker.set_audio_stream = set_audio_stream
    tracker.set_subtitle_stream = set_subtitle_stream

    monitor = xbmc.Monitor()
    did_exist = os.path.exists(data_filename)

    while not monitor.abortRequested():
        if monitor.waitForAbort(1):
            # Abort was requested while waiting. We should exit
            break
        periodic_updater.tick()

        # Bit if a hack to clear the prefences when the datafile
        # is deleted by the script command
        exists = os.path.exists(data_filename)
        if did_exist and not exists:
            preferences.reset()
        did_exist = exists
