#!/usr/bin/env python3
"""Checks every file in editions/ and builds latest.json, the only file the app reads.

A file that fails a check is left out, so a bad edition never reaches the app.
A photo that fails its check is left out alone, and its story stays.
Exits with 1 when anything was left out.
"""
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEEP_DAYS = 30
KINDS = {"News", "Explainer"}
COMMONS = "https://commons.wikimedia.org/w/api.php"
# Free licences that allow use with a credit, such as "CC BY-SA 4.0", "CC BY 3.0 de", "CC0" and "Public domain".
FREE = re.compile(r"CC0( 1\.0)?|Public domain|CC BY(-SA)? \d\.\d( [a-z]{2,3})?")


class Problem(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Problem(message)


def fields(value, required, where, optional=()):
    need(isinstance(value, dict), f"{where}: must be an object")
    missing, extra = set(required) - set(value), set(value) - set(required) - set(optional)
    need(not missing, f"{where}: missing {sorted(missing)}")
    need(not extra, f"{where}: unknown fields {sorted(extra)}")


def text(value, longest, where):
    need(isinstance(value, str) and value.strip() == value and value, f"{where}: empty, not text, or has outer spaces")
    need(len(value) <= longest, f"{where}: {len(value)} characters, at most {longest} allowed")
    need(not re.search(r"[<>\x00-\x1f]|https?://|\S@\S", value), f"{where}: contains markup, a link, an email or a line break")
    return value


def items(value, fewest, most, where):
    need(isinstance(value, list) and fewest <= len(value) <= most, f"{where}: needs {fewest} to {most} entries")
    return value


def contains(form, german):
    return re.search(rf"(?<!\w){re.escape(form)}(?!\w)", german) is not None


def build_story(story, day, number):
    where = f"story {number}"
    fields(story, ["title", "titleDe", "topic", "kind", "summary", "summaryDe", "links", "body", "whyItMatters", "glossary"], where, ["photo"])
    for name, longest in [("title", 90), ("titleDe", 90), ("topic", 20), ("summary", 260), ("summaryDe", 260)]:
        text(story[name], longest, f"{where} {name}")
    need(story["kind"] in KINDS, f"{where} kind: must be one of {sorted(KINDS)}")

    for link in items(story["links"], 1, 5, f"{where} links"):
        fields(link, ["title", "url"], f"{where} link")
        text(link["title"], 90, f"{where} link title")
        need(isinstance(link["url"], str) and re.fullmatch(r"https://[\w.-]+\.[a-z]{2,}(/[!-;=?-~]*)?", link["url"]),
             f"{where} link url: must be a plain https address")
    need(len({link["url"] for link in story["links"]}) == len(story["links"]), f"{where} links: same address twice")

    # Sentence ids are unique across all editions. Mixed mode switches language with every sentence.
    count = 0
    def paragraphs(name, most):
        nonlocal count
        result = []
        for paragraph in items(story[name], 1, most, f"{where} {name}"):
            sentences = []
            for sentence in items(paragraph, 1, 6, f"{where} {name} paragraph"):
                fields(sentence, ["de", "en"], f"{where} {name} sentence")
                count += 1
                sentences.append({
                    "id": int(day.strftime("%Y%m%d")) * 1000 + number * 100 + count,
                    "mixed": "en" if count % 2 else "de",
                    "de": text(sentence["de"], 180, f"{where} German sentence {count}"),
                    "en": text(sentence["en"], 200, f"{where} English sentence {count}"),
                })
            result.append(sentences)
        return result

    body = paragraphs("body", 6)
    need(5 <= count <= 16, f"{where} body: {count} sentences, 5 to 16 allowed")
    body_count = count
    why = paragraphs("whyItMatters", 2)
    need(count - body_count <= 4, f"{where} whyItMatters: at most 4 sentences")

    german = [s["de"] for p in body + why for s in p]
    seen = set()
    for entry in items(story["glossary"], 5, 30, f"{where} glossary"):
        fields(entry, ["forms", "headword", "meaning"], f"{where} glossary entry")
        text(entry["headword"], 60, f"{where} headword")
        text(entry["meaning"], 80, f"{where} meaning")
        for form in items(entry["forms"], 1, 6, f"{where} forms of {entry['headword']}"):
            text(form, 80, f"{where} form")
            need(any(contains(form, s) for s in german), f"{where} glossary: '{form}' is not in the German text")
            need(form.lower() not in seen, f"{where} glossary: '{form}' is listed twice")
            seen.add(form.lower())

    if "photo" in story:
        name = text(story["photo"], 240, f"{where} photo")
        need(name.startswith("File:") and "|" not in name, f"{where} photo: must be a Wikimedia Commons title, such as File:Name.jpg")

    checked = f"{day.day} {day.strftime('%B %Y')}"
    return {"id": f"{day}-{number}", "date": str(day),
            "source": f"Written with AI for this app. Sources checked on {checked}.",
            **{name: value for name, value in story.items() if name != "photo"}, "body": body, "whyItMatters": why}


def build_edition(path, today):
    try:
        day = date.fromisoformat(path.stem)
    except ValueError:
        raise Problem("file name must be a day, such as 2026-12-31.json")
    need(day <= today, "the day is in the future")
    try:
        edition = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Problem(f"not valid JSON: {error}")
    fields(edition, ["word", "stories"], "edition")
    stories = [build_story(s, day, n) for n, s in enumerate(items(edition["stories"], 1, 5, "stories"), 1)]
    need(any(edition["word"] == g["headword"] for s in stories for g in s["glossary"]),
         "word: must be a headword from one of the glossaries")
    photos = {s["id"]: raw["photo"] for s, raw in zip(stories, edition["stories"]) if "photo" in raw}
    return stories, edition["word"], photos


def ask_commons(title):
    """Asks Wikimedia Commons for the address, size, author and licence of one file."""
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": 2, "titles": title, "prop": "imageinfo", "iiurlwidth": 1280,
        "iiprop": "url|size|mime|extmetadata", "iiextmetadatafilter": "LicenseShortName|Artist"})
    agent = {"User-Agent": "WortUndWeltStories/1.0 (https://github.com/ellepham/wort-und-welt-stories)"}
    with urllib.request.urlopen(urllib.request.Request(f"{COMMONS}?{query}", headers=agent), timeout=20) as response:
        return json.load(response)["query"]["pages"][0]


def build_photo(title, ask):
    page = ask(title)
    need(page.get("imageinfo"), f"photo: {title} does not exist on Wikimedia Commons")
    info = page["imageinfo"][0]
    need(info["mime"] == "image/jpeg", "photo: must be a JPEG")
    need(info["width"] >= 1280 and info["height"] >= 800, "photo: must be at least 1280 by 800 pixels")
    need(info["width"] >= info["height"], "photo: must not be upright")
    data = {name: plain(value["value"]) for name, value in info["extmetadata"].items()}
    licence, author = data.get("LicenseShortName", ""), data.get("Artist", "")
    need(FREE.fullmatch(licence), f"photo: licence '{licence}' is not on the list")
    need(author and len(author) <= 120, "photo: the author is missing or too long to show")
    return {"url": info["thumburl"].split("?")[0], "credit": f"{author}, {licence}, via Wikimedia Commons",
            "page": info["descriptionurl"]}


def plain(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def build(folder, today, known=None, ask=ask_commons):
    """Returns the content of latest.json and the problems found, newest edition first.

    known holds the photos of the last build by story id, each with its title, so they are not looked up again.
    """
    stories, words, problems = [], {}, []
    for path in sorted(folder.glob("*"), reverse=True):
        if path.name.startswith("."):
            continue
        try:
            need(path.suffix == ".json", "only .json files belong here")
            new, word, photos = build_edition(path, today)
        except Problem as problem:
            problems.append(f"{path.name}: {problem}")
            continue
        if today - date.fromisoformat(path.stem) >= timedelta(days=KEEP_DAYS):
            continue
        for story in new:
            title = photos.get(story["id"])
            if title is None:
                continue
            old = (known or {}).get(story["id"])
            try:
                story["photo"] = old if old and old["file"] == title else {"file": title, **build_photo(title, ask)}
            except (Problem, OSError, ValueError, KeyError) as problem:
                problems.append(f"{path.name}: {story['id']} has no photo. {problem}")
        stories += new
        words[path.stem] = word
    return {"stories": stories, "words": words}, problems


def known_photos(file):
    try:
        return {s["id"]: s["photo"] for s in json.loads(file.read_text(encoding="utf-8"))["stories"] if "photo" in s}
    except (OSError, ValueError, KeyError):
        return {}


if __name__ == "__main__":
    # Two hours ahead of UTC, so an early morning in Berlin already counts as the new day.
    today = (datetime.now(timezone.utc) + timedelta(hours=2)).date()
    latest, problems = build(ROOT / "editions", today, known_photos(ROOT / "latest.json"))
    if latest["stories"]:
        (ROOT / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"latest.json: {len(latest['stories'])} stories from {len(latest['words'])} days")
    for problem in problems:
        print(f"LEFT OUT {problem}")
    sys.exit(1 if problems else 0)
