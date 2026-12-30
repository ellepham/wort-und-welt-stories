import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from build import build

TODAY = date(2026, 12, 31)


def commons(licence="CC BY-SA 4.0", **changes):
    """Stands in for Wikimedia Commons."""
    info = {"mime": "image/jpeg", "width": 4000, "height": 3000, "thumburl": "https://thumb.wikimedia.org/a/1280px-A.jpg?x=1",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:A.jpg",
            "extmetadata": {"LicenseShortName": {"value": licence}, "Artist": {"value": '<a href="//x">Ann &amp; Bo</a>'}}, **changes}
    return lambda title: {"imageinfo": [info]}


EXAMPLE = json.loads((Path(__file__).parent / "example.json").read_text(encoding="utf-8"))


class BuildTests(unittest.TestCase):
    def run_build(self, files, **options):
        with tempfile.TemporaryDirectory() as folder:
            for name, content in files.items():
                Path(folder, name).write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
            return build(Path(folder), TODAY, **options)

    def assert_left_out(self, change, message):
        edition = copy.deepcopy(EXAMPLE)
        change(edition)
        latest, problems = self.run_build({"2026-12-31.json": edition, "2026-12-30.json": EXAMPLE})
        self.assertEqual(len(problems), 1)
        self.assertIn(message, problems[0])
        self.assertEqual(list(latest["words"]), ["2026-12-30"])

    def test_good_editions_are_built_newest_first(self):
        latest, problems = self.run_build({"2026-12-30.json": EXAMPLE, "2026-12-31.json": EXAMPLE})
        self.assertEqual(problems, [])
        self.assertEqual([s["id"] for s in latest["stories"]], ["2026-12-31-1", "2026-12-30-1"])
        ids = [s["id"] for story in latest["stories"] for p in story["body"] + story["whyItMatters"] for s in p]
        self.assertEqual(len(ids), len(set(ids)))

    def test_old_editions_drop_out(self):
        latest, problems = self.run_build({"2026-12-01.json": EXAMPLE, "2026-12-02.json": EXAMPLE})
        self.assertEqual((list(latest["words"]), problems), (["2026-12-02"], []))

    def test_bad_editions_are_left_out(self):
        def story(edition): return edition["stories"][0]
        self.assert_left_out(lambda e: e.update(stories=[]), "stories")
        self.assert_left_out(lambda e: e.update(note="x"), "unknown fields")
        self.assert_left_out(lambda e: e.update(word="der Hund"), "word")
        self.assert_left_out(lambda e: story(e).pop("titleDe"), "missing")
        self.assert_left_out(lambda e: story(e).update(links=[]), "links")
        self.assert_left_out(lambda e: story(e)["links"][0].update(url="http://a.de"), "https")
        self.assert_left_out(lambda e: story(e).update(summary="<b>x</b>"), "markup")
        self.assert_left_out(lambda e: story(e)["body"][0][0].update(en=""), "empty")
        self.assert_left_out(lambda e: story(e)["glossary"][0].update(forms=["Quatsch"]), "not in the German text")
        self.assert_left_out(lambda e: story(e)["glossary"].append(story(e)["glossary"][0]), "twice")

    def test_broken_json_and_future_days_are_left_out(self):
        latest, problems = self.run_build({"2026-12-31.json": "{", "2027-01-01.json": EXAMPLE, "notes.txt": "x"})
        self.assertEqual((latest["stories"], len(problems)), ([], 3))

    def test_photo_gets_its_credit_and_is_looked_up_once(self):
        edition = copy.deepcopy(EXAMPLE)
        edition["stories"][0]["photo"] = "File:A.jpg"
        files = {"2026-12-31.json": edition}
        latest, problems = self.run_build(files, ask=commons())
        photo = latest["stories"][0]["photo"]
        self.assertEqual((photo["url"], photo["credit"], problems),
                         ("https://thumb.wikimedia.org/a/1280px-A.jpg", "Ann & Bo, CC BY-SA 4.0, via Wikimedia Commons", []))
        again, problems = self.run_build(files, known={"2026-12-31-1": photo}, ask=None)
        self.assertEqual((again, problems), (latest, []))

    def test_unusable_photo_is_left_out_but_the_story_stays(self):
        edition = copy.deepcopy(EXAMPLE)
        edition["stories"][0]["photo"] = "File:A.jpg"
        def offline(title): raise OSError("offline")
        for ask in [commons("CC BY-NC 4.0"), commons("Fair use"), commons("CC BY-ND 4.0"), commons(mime="image/png"),
                    commons(width=900), commons(height=5000), lambda title: {"missing": True}, offline]:
            latest, problems = self.run_build({"2026-12-31.json": edition}, ask=ask)
            self.assertEqual((len(latest["stories"]), len(problems)), (1, 1))
            self.assertNotIn("photo", latest["stories"][0])


if __name__ == "__main__":
    unittest.main()
