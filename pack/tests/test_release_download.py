"""Run with the launcher's PyQt6 environment."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "TvLauncher-1.5"))
from modules.channelroom_release import ASSET, REPOSITORY, download


class InstallerDownload(unittest.TestCase):
    def test_verified_replacement_only(self):
        payload = b"release fixture"
        asset = dict(name=ASSET, size=len(payload),
                     browser_download_url=f"https://github.com/{REPOSITORY}/releases/download/v1.2.0/{ASSET}",
                     digest="sha256:" + hashlib.sha256(payload).hexdigest())
        release = dict(tag_name="v1.2.0", assets=[asset])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch("urllib.request.urlopen", return_value=io.BytesIO(payload)):
                self.assertEqual(download(release, root).read_bytes(), payload)
            for bad in (payload[:-1], b"x" * len(payload), payload + b"x"):
                with patch("urllib.request.urlopen", return_value=io.BytesIO(bad)), self.assertRaises(ValueError):
                    download(release, root)
                self.assertEqual(list(root.iterdir()), [root / ASSET])
                self.assertEqual((root / ASSET).read_bytes(), payload)
            asset["browser_download_url"] = "https://example.org/installer.exe"
            with self.assertRaises(ValueError):
                download(release, root)


if __name__ == "__main__":
    unittest.main()
