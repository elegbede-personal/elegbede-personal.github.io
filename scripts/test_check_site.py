import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path(__file__).with_name("check_site.py")


class CheckSiteTest(unittest.TestCase):
    def run_checker(self, markup, files=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text(markup, encoding="utf-8")
            for name, contents in (files or {}).items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(CHECKER), str(root)],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_valid_site(self):
        result = self.run_checker(
            '<title>Home</title><main id="main"></main><a href="#main">Main</a>'
            '<a href="/posts/story?ref=test#section%202">Story</a>'
            '<a href="/posts/">Posts</a>'
            '<a href="https://elegbede-personal.github.io/posts/story">Same site</a>'
            '<a href="//outside.invalid/missing#nowhere">Outside</a>'
            '<a href="mailto:test@example.invalid">Email</a>'
            '<picture><source srcset="dark.svg 1x, image.svg 2x">'
            '<img alt="" src="image.svg" srcset="data:image/png;base64,AA== 1x, image.svg 2x">'
            '</picture><link rel="stylesheet" href="site.css"><script src="site.js"></script>',
            {
                "posts/story.html": '<title>Story</title><h1 id="section 2">Story</h1>',
                "posts/index.html": '<title>Posts</title><a href="../#main">Home</a>',
                "dark.svg": "<svg/>",
                "image.svg": "<svg/>",
                "site.css": "",
                "site.js": "",
            },
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_each_fault_fails(self):
        cases = [
            ('<a href="/missing">Link</a>', "missing file"),
            ('<img alt="" src="missing.png">', "missing file"),
            ('<source srcset="valid.png 1x, missing.png 2x">', "missing file"),
            ('<link rel="stylesheet" href="missing.css">', "missing file"),
            ('<script src="missing.js"></script>', "missing file"),
            ('<meta property="og:image" content="/missing.png">', "missing file"),
            ('<meta http-equiv="refresh" content="0; url=/missing">', "missing file"),
            ('<a href="#missing">Jump</a>', "missing fragment"),
            ('<a href="/story#missing">Story</a>', "missing fragment"),
            ('<img src="valid.png">', "missing alt"),
            ('<p>No title</p><svg><title>Graphic</title></svg>', "missing <title>"),
            ('<p id="same"></p><p id="same"></p>', "duplicate id"),
        ]
        for markup, error in cases:
            with self.subTest(markup=markup):
                if error != "missing <title>":
                    markup = "<title>Home</title>" + markup
                result = self.run_checker(markup, {
                    "valid.png": "",
                    "story.html": "<title>Story</title>",
                })
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f"index.html:1: ", result.stdout)
                self.assertIn(error, result.stdout)


if __name__ == "__main__":
    unittest.main()
