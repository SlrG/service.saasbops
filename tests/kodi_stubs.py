"""Replaces the Kodi modules, import before anything from resources.lib"""
import sys
from unittest.mock import MagicMock


class Player:
    """A real class, SaasbopsPlayer inherits from it"""


for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs"):
    sys.modules.setdefault(name, MagicMock())
sys.modules["xbmc"].Player = Player
sys.modules["xbmcaddon"].Addon().getAddonInfo.return_value = "service.saasbops"
