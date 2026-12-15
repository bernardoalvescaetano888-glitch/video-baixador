import unittest

from app.downloader import build_format_selector
from app.utils import human_bytes, human_eta


class FormatSelectorTests(unittest.TestCase):
    def test_audio_uses_best_audio(self) -> None:
        self.assertEqual(build_format_selector(True, None), "ba/b")

    def test_video_best_prefers_mp4(self) -> None:
        selector = build_format_selector(False, None)
        self.assertIn("ext=mp4", selector)
        self.assertIn("ext=m4a", selector)

    def test_video_height_limit(self) -> None:
        selector = build_format_selector(False, 720)
        self.assertIn("height<=720", selector)

    def test_video_height_ignored_for_audio(self) -> None:
        self.assertEqual(build_format_selector(True, 1080), "ba/b")


class UtilsTests(unittest.TestCase):
    def test_human_bytes(self) -> None:
        self.assertEqual(human_bytes(0), "0 B")
        self.assertEqual(human_bytes(1024), "1.0 KB")
        self.assertEqual(human_bytes(1024 * 1024 * 3), "3.0 MB")

    def test_human_eta(self) -> None:
        self.assertEqual(human_eta(None), "--:--")
        self.assertEqual(human_eta(65), "01:05")
        self.assertEqual(human_eta(3665), "1:01:05")


if __name__ == "__main__":
    unittest.main()
