import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "TvLauncher-1.5"))
from modules.streaming import categories, parse_feed, tiles
from modules.provider_backup import search_title, waves_search_url


class StreamingCatalog(unittest.TestCase):
    def test_named_links_http_mirrors_and_shared_categories(self):
        rows = parse_feed("""
# ► Specialty Streaming
## ▷ Anime Streaming
* [Unrelated](https://outside.example)
# ► Streaming Sites
## ▷ Multi-Server
* ⭐ **[Main](http://watch.example/)**, [2](https://mirror.example) or [Alternate](https://alt.example) (Sign-Up), [Another](https://another.example) - [Status](https://status.example)
## ▷ Dedicated-Server
* [Main HTTPS](https://watch.example)
# ► Specialty Streaming
## ▷ TV Streaming
* [TV](https://tv.example)
## ▷ Film Archives
* [Archive](https://film.example)
# ► Live TV / Sports
## ▷ Live Sports
* [Sports](https://sports.example)
# ► Download Sites
## ▷ Multi-Server
* [Download](https://downloads.example)
""")
        self.assertEqual([row["Name"] for row in rows],
                         ["Main", "Main (Mirror 2)", "Alternate", "Another", "TV", "Archive", "Sports"])
        self.assertEqual(rows[0]["URL"], "https://watch.example")
        self.assertEqual(rows[0]["Stars"], 1)
        self.assertEqual(categories(tiles(rows, [])[0]),
                         {"Movies & TV", "Multi-Server", "Dedicated-Server"})

    def test_provider_query_strips_release_and_episode_metadata(self):
        for value in ("Fangs of Fortune (2024)", "Fangs of Fortune 2024", "Fangs of Fortune (2024)S1•",
                      "Fangs of Fortune Season.1Ep.3 · 2024"):
            self.assertEqual(search_title(value), "Fangs of Fortune")
        self.assertEqual(search_title("1917"), "1917")
        self.assertEqual(search_title("Blade Runner 2049"), "Blade Runner 2049")
        self.assertEqual(waves_search_url("http://1waves.gd/", "Fangs of Fortune (2024)", "https://other.test/drama/fangs"),
                         "https://1waves.gd/tv/search?query=Fangs+of+Fortune")
        self.assertEqual(waves_search_url("http://1waves.gd/", "Twisters (2024)"),
                         "https://1waves.gd/search?query=Twisters")
