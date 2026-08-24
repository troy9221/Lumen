import unittest

from lumen.pipdeps import (
    import_name_of,
    is_importable,
    missing_specs,
    parse_requires,
    pip_for_import_error,
)


class PipDepsTests(unittest.TestCase):
    def test_parse_requires_and_skip_system(self):
        source = """
# requires: aiohttp yt-dlp wikipedia numpy
# requires: openai==1.3.8 ffmpeg
#requires: Pillow>=10
"""
        specs = parse_requires(source)
        self.assertIn("aiohttp", specs)
        self.assertIn("yt-dlp", specs)
        self.assertIn("wikipedia", specs)
        self.assertIn("numpy", specs)
        self.assertIn("openai==1.3.8", specs)
        self.assertIn("Pillow>=10", specs)
        self.assertIn("ffmpeg", specs)

    def test_rejects_flags_and_urls(self):
        source = "# requires: --index-url http://evil git+https://x aiohttp"
        self.assertEqual(parse_requires(source), ["aiohttp"])

    def test_import_mapping(self):
        self.assertEqual(import_name_of("yt-dlp"), "yt_dlp")
        self.assertEqual(import_name_of("Pillow>=10"), "PIL")
        self.assertIsNone(import_name_of("ffmpeg"))
        self.assertIsNone(import_name_of("hikkatl"))
        self.assertEqual(import_name_of("aiohttp"), "aiohttp")

    def test_missing_skips_present_and_system(self):
        missing = missing_specs(["ffmpeg", "definitely_not_a_real_pkg_xyz"])
        self.assertNotIn("ffmpeg", missing)
        self.assertEqual(missing, ["definitely_not_a_real_pkg_xyz"])
        if is_importable("aiohttp"):
            self.assertEqual(missing_specs(["aiohttp"]), [])

    def test_import_error_mapping(self):
        err = ImportError("No module named 'yt_dlp'")
        err.name = "yt_dlp"
        self.assertEqual(pip_for_import_error(err), "yt-dlp")
        skip = ImportError("No module named 'hikkatl'")
        skip.name = "hikkatl"
        self.assertIsNone(pip_for_import_error(skip))


if __name__ == "__main__":
    unittest.main()
