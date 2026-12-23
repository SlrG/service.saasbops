"""Plays files with the tracker and checks what is selected and stored"""
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import kodi_stubs  # noqa: F401

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')))  # nopep8

from resources.lib import kodi_rpc, service, storage, tracker
from resources.lib.player import SaasbopsPlayer
from resources.lib.preferences import Preferences


def audio(index, language):
    return {"index": index, "name": language, "language": language, "isimpaired": False}


def sub(index, language):
    return dict(audio(index, language), isforced=False)


GER, JPN = audio(0, "ger"), audio(1, "jpn")
SUB_GER, SUB_ENG = sub(0, "ger"), sub(1, "eng")


class PlaybackTest(unittest.TestCase):

    def setUp(self):
        self.preferences = Preferences(None, None)

    def start(self, episode, audios, subs, active_sub=None, file=None, percentage=0):
        """Start a file with the first audio stream; Kodi obeys our changes"""
        self.item = {"type": "unknown", "file": file} if file else {
            "type": "episode", "file": "/a/b.mkv", "tvshowid": 7, "season": 1, "episode": episode}
        self.props = {
            "percentage": percentage, "audiostreams": audios, "subtitles": subs,
            "currentaudiostream": audios[0] if audios else {},
            "subtitleenabled": active_sub is not None, "currentsubtitle": active_sub or {}}
        self.tracker = tracker.Tracker(MagicMock(), self.preferences)
        self.tracker.set_audio_stream = MagicMock(side_effect=self.select_audio)
        self.tracker.set_subtitle_stream = MagicMock(side_effect=self.select_sub)
        self.tracker.start()
        self.tick()

    def select_audio(self, index):
        self.props["currentaudiostream"] = next(
            a for a in self.props["audiostreams"] if a["index"] == index)

    def select_sub(self, enabled, index=None):
        self.props["subtitleenabled"] = enabled
        if enabled:
            self.props["currentsubtitle"] = next(
                s for s in self.props["subtitles"] if s["index"] == index)

    def tick(self, count=1):
        with patch.object(tracker, "get_item_info", return_value=self.item), \
                patch.object(tracker, "get_properties", return_value=self.props):
            for _ in range(count):
                self.tracker._update_item()

    def watch(self):
        self.props["percentage"] = 50
        self.tick(10)

    def test_selection_is_reapplied(self):
        self.start(1, [GER, JPN], [SUB_GER, SUB_ENG])
        self.select_audio(1)
        self.select_sub(True, 1)
        self.watch()
        self.start(2, [GER, JPN], [SUB_GER, SUB_ENG], SUB_GER)
        self.tracker.set_audio_stream.assert_called_once_with(1)
        self.tracker.set_subtitle_stream.assert_called_once_with(True, 1)

    def test_disabled_subtitles_are_reapplied(self):
        self.start(1, [GER], [SUB_GER], SUB_GER)
        self.select_sub(False)
        self.watch()
        self.start(2, [GER], [SUB_GER], SUB_GER)
        self.tracker.set_subtitle_stream.assert_called_once_with(False, None)
        self.watch()
        self.assertIsNone(self.preferences.get(7, 1, 3)["subtitle"])

    def test_missing_streams_keep_the_choice(self):
        for file in (None, "/v/x.mkv"):  # library, files
            self.preferences.reset()
            self.start(1, [GER, JPN], [SUB_GER, SUB_ENG], file=file)
            self.select_audio(1)
            self.select_sub(True, 1)
            self.watch()
            self.start(2, [GER], [SUB_GER], file=file)
            self.watch()
            # Changing only the subtitle does not touch the audio choice
            self.select_sub(True, 0)
            self.watch()
            self.start(3, [GER, JPN], [SUB_GER, SUB_ENG], file=file)
            self.tracker.set_audio_stream.assert_called_once_with(1)
            self.tracker.set_subtitle_stream.assert_called_once_with(True, 0)

    def test_file_without_subtitles_does_not_disable_them(self):
        self.start(1, [GER, JPN], [])
        self.select_audio(1)
        self.watch()
        self.start(2, [GER, JPN], [SUB_GER], SUB_GER)
        self.tracker.set_audio_stream.assert_called_once_with(1)
        self.tracker.set_subtitle_stream.assert_not_called()

    def test_old_entry_without_subtitles_is_no_choice(self):
        self.preferences.set(7, 1, 1, {"audio": GER, "subtitle": {}})
        self.start(2, [GER], [SUB_GER], SUB_GER)
        self.tracker.set_subtitle_stream.assert_not_called()

    def test_slow_switch_after_resume_is_not_a_choice(self):
        self.start(1, [GER, JPN], [])
        self.select_audio(1)
        self.watch()
        with patch.object(self, "select_audio"):  # Kodi has not switched yet
            self.start(2, [GER, JPN], [], percentage=40)
            self.tick(2)
        self.select_audio(1)
        self.watch()
        self.assertEqual(self.preferences.get(7, 1, 2)["audio"], JPN)

    def test_changes_at_the_beginning_are_not_stored(self):
        self.start(1, [GER, JPN], [])
        self.select_audio(1)
        self.props["percentage"] = 1
        self.tick(10)
        self.assertIsNone(self.preferences.get(7, 1, 1))

    def test_shows_of_addons_are_kept_apart(self):
        def item(show, episode):
            return {"type": "episode", "tvshowid": -1, "showtitle": show, "season": 1,
                    "episode": episode, "file": "http://server/%s/1.mkv" % episode}

        def play(show, episode):
            self.start(episode, [GER, JPN], [], file="/unused/x.mkv")
            self.tracker._reset()
            self.tracker.set_audio_stream.reset_mock()
            self.props["currentaudiostream"] = GER
            self.item = item(show, episode)
            self.tick(2)  # The second update checks again for late addons

        play("A", 1)
        self.select_audio(1)
        self.watch()
        play("B", 2)
        self.tracker.set_audio_stream.assert_not_called()
        play("A", 2)
        self.tracker.set_audio_stream.assert_called_once_with(1)

    def test_addon_switching_late_is_overruled(self):
        """Nakamori restores streams by index, which can be the wrong one"""
        self.preferences.set("title:A", 1, 1, {"audio": GER, "subtitle": SUB_GER})
        self.start(1, [GER, JPN], [SUB_GER, SUB_ENG], SUB_GER)
        self.item.update(tvshowid=-1, showtitle="A")
        self.tracker.start()
        self.tick()
        self.select_audio(1)
        self.select_sub(True, 1)
        self.watch()
        self.assertEqual(self.props["currentaudiostream"], GER)
        self.assertEqual(self.props["currentsubtitle"], SUB_GER)
        # Later changes are made by the user
        self.select_audio(1)
        self.watch()
        self.assertEqual(self.preferences.get("title:A", 1, 1)["audio"], JPN)

    def test_failed_rpc_is_survived(self):
        self.start(1, [GER], [])
        error = '{"jsonrpc":"2.0","id":1,"error":{"message":"no result"}}'
        with patch.object(kodi_rpc.xbmc, "executeJSONRPC", return_value=error):
            self.tracker._update_item()


class PlayerCallbackTest(unittest.TestCase):

    def test_kodi_can_call_the_seek_callbacks(self):
        player = SaasbopsPlayer.__new__(SaasbopsPlayer)
        player.onPlayBackSeek(1000, 500)
        player.onPlayBackSeekChapter(2)


class SubtitleSeekTest(unittest.TestCase):

    def seek_target(self, position):
        player, created = MagicMock(), []
        player.getTime.return_value = position
        monitor = MagicMock()
        monitor.abortRequested.return_value = True
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(service, "get_storage_path", return_value=folder), \
                patch.object(service, "get_preferences_filename", return_value=folder + "/data.json"), \
                patch.object(service, "SaasbopsPlayer",
                             side_effect=lambda t: created.append(t) or player), \
                patch.object(service.xbmc, "Monitor", return_value=monitor):
            service.run()
        created[0].set_subtitle_stream(True, 1)
        player.setSubtitleStream.assert_called_once_with(1)
        player.showSubtitles.assert_called_once_with(True)
        return player.seekTime.call_args[0][0]

    def test_resume_position_is_kept(self):
        self.assertEqual(self.seek_target(2), 0)
        self.assertEqual(self.seek_target(1200), 1200)


class StorageTest(unittest.TestCase):

    def test_roundtrip_and_damaged_file(self):
        with tempfile.TemporaryDirectory() as folder:
            name = os.path.join(folder, "data.json")
            self.assertEqual(storage.load(name), {})
            storage.save(name, {"/v/Ä": 1})
            self.assertEqual(storage.load(name), {"/v/Ä": 1})
            self.assertEqual(os.listdir(folder), ["data.json"])
            with open(name, "w") as handle:
                handle.write('{"a": ')
            self.assertEqual(storage.load(name), {})
            self.assertEqual(os.listdir(folder), ["data.json.damaged"])


if __name__ == "__main__":
    unittest.main()
