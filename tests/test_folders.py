"""Folders are remembered by name, not by path"""
import os
import sys
import unittest

import kodi_stubs  # noqa: F401

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')))  # nopep8

from resources.lib.folders import convert_paths, folder_key
from resources.lib.tracker import preference_key


class FoldersTest(unittest.TestCase):

    def test_moved_folder_keeps_its_key(self):
        for folder in ("smb://u:p@nas:445/a/b/[X] Show (Season 01) [1080p]",
                       "/storage/videos/[X] Show (Season 01) [1080p]",
                       "D:\\tv\\[X] Show (Season 01) [1080p]"):
            self.assertEqual(folder_key(folder), "folder:[X] Show (Season 01) [1080p]")

    def test_generic_names_include_the_show(self):
        for name in ("Season 1", "Staffel 02", "S01", "season.3", "1", "Specials", "Disc 2"):
            self.assertEqual(folder_key("smb://nas/tv/Show/" + name), "folder:Show/" + name)
        self.assertEqual(folder_key("/tv/Show/Season 1/CD1"), "folder:Show/Season 1/CD1")

    def test_other_names_are_used_alone(self):
        for name in ("Show S2", "86", "Vinland Saga", "Seasoned", "Extras Show"):
            expected = "folder:tv/86" if name == "86" else "folder:" + name
            self.assertEqual(folder_key("smb://nas/tv/" + name), expected)

    def test_server_and_password_are_never_stored(self):
        self.assertEqual(folder_key("smb://user:secret@nas"), "folder:")
        self.assertEqual(folder_key("smb://user:secret@nas/1"), "folder:1")

    def test_urls_are_no_folders(self):
        for url in ("plugin://plugin.video.youtube/play", "http://127.0.0.1:1/a/manifest"):
            self.assertEqual(folder_key(url), url)

    def test_old_entries_are_converted(self):
        old = {"7": 1, "title:A/B": 2, "smb://old/x/Show": 3, "smb://new/y/Show": 4,
               "plugin://p/play": 5}
        new = {"7": 1, "title:A/B": 2, "folder:Show": 4, "plugin://p/play": 5}
        self.assertEqual(convert_paths(old), new)
        self.assertEqual(convert_paths(new), new)

    def test_file_uses_the_folder(self):
        item = {"type": "unknown", "file": "smb://nas/tv/Show/a.mkv"}
        self.assertEqual(preference_key(item), ("folder:Show", 1, 1))


if __name__ == "__main__":
    unittest.main()
