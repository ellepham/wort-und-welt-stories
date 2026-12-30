import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from build import build

TODAY = date(2026, 12, 31)
EXAMPLE = json.loads((Path(__file__).parent / "example.json").read_text(encoding="utf-8"))


class BuildTests(unittest.TestCase):
    def run_build(self, files):
        with tempfile.TemporaryDirectory() as folder:
            for name, content in files.items():
                Path(folder, name).write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
            return build(Path(folder), TODAY)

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


if __name__ == "__main__":
    unittest.main()
