import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "TvLauncher-1.5"))

from modules.channelroom_release import preferences
from modules.watchlists import Watchlists, catalog_poster


class WatchlistPlayback(unittest.TestCase):
    def test_link_removes_playback_time_and_keeps_episode(self):
        clean = Watchlists.without_timestamp("https://example.org/tv/9?season=1&t=37&episode=3#t=37")
        self.assertEqual(clean.toString(), "https://example.org/tv/9?season=1&episode=3")

    def test_poster_requires_a_matching_title_year_and_medium(self):
        pages = [
            {"title": "The Gift (2000 film)", "terms": {"description": ["2000 film"]}},
            {"title": "The Gift (2015 film)", "terms": {"description": ["2015 film"]},
             "thumbnail": {"source": "https://upload.wikimedia.org/poster.png", "width": 200, "height": 300}},
            {"title": "The Gift (TV series)", "terms": {"description": ["2015 television series"]}},
        ]
        with patch("modules.watchlists.fetch", return_value=(json.dumps({"query": {"pages": pages}}).encode(), "")):
            self.assertEqual(catalog_poster("The Gift (2015)", "https://example.org/movie/77"),
                             "https://upload.wikimedia.org/poster.png")
            self.assertEqual(catalog_poster("The Gift", "https://example.org/movie/77"), "")
            self.assertEqual(catalog_poster("The Gift (1990)", "https://example.org/movie/77"), "")

    def test_existing_default_favorites_size_changes_without_overwriting_custom_values(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "channelroom.ini"
            path.write_text("[Tuning]\n# Range 75 to 200\nfavorites_scale_percent = 128\n"
                            "# Range 25 to 75\nfavorites_home_share_percent = 46\n", encoding="utf-8")
            preferences(root)
            text = path.read_text(encoding="utf-8")
            self.assertIn("favorites_scale_percent = 100", text)
            self.assertIn("favorites_home_share_percent = 46", text)
            path.write_text(text.replace("favorites_scale_percent = 100", "favorites_scale_percent = 128"), encoding="utf-8")
            preferences(root)
            self.assertIn("favorites_scale_percent = 128", path.read_text(encoding="utf-8"))
