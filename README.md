# Wort & Welt stories

Daily news in simple German with English translations, for a small reading app. Every story is an original text written with AI from public sources, which are linked in each story.

## How it works

1. A new edition is added as `editions/YYYY-MM-DD.json`, in the format of `example.json`.
2. A GitHub Action checks every edition and builds `latest.json` from the last 30 days.
3. The app reads only `latest.json`. An edition that fails the check is left out, and the run turns red with the reason.

Never edit `latest.json` by hand. To check an edition before pushing it, run `python3 build.py`.

## Format

An edition has a `word` (the word of the day, a `headword` from one of its glossaries) and 1 to 5 `stories`. Every field except `photo` is required, and no other fields are allowed.

| Field | Content |
|---|---|
| `title`, `titleDe` | Headline in English and German, up to 90 characters |
| `topic` | English topic name, up to 20 characters, such as Berlin, Germany, Europe, Culture or Tech |
| `kind` | `News` or `Explainer` |
| `summary`, `summaryDe` | One or two sentences, up to 260 characters |
| `links` | 1 to 5 sources with `title` and an `https` `url` |
| `body` | 1 to 6 paragraphs with 5 to 16 sentences in total; each sentence has `de` and `en` |
| `whyItMatters` | 1 or 2 paragraphs with up to 4 sentences in total |
| `glossary` | 5 to 30 words: `forms` exactly as they appear in the German text, `headword` with its article, `meaning` in English |
| `photo` | Optional. Title of a photo on Wikimedia Commons, such as `File:Rotes Rathaus June 2023 02.jpg` |

The build looks up the address, author and licence of each photo. It accepts JPEG photos in landscape or square format from 1280 by 800 pixels, in the public domain or under CC0, CC BY or CC BY-SA. A photo that does not pass is left out, and its story still appears.

## Rules for photos

- The photo shows the place or thing the story is about, not just the general topic. No photo is better than a misleading one.
- Look at the photo before choosing it. It is sharp and bright, has no text or logos added, and still works when the sides are cropped.
- Prefer places and things. Show a recognizable person only if the story is about their public role.

## Rules for stories

- Original wording only. No sentence may be copied or closely rephrased from an article.
- Every fact is supported by the linked sources. Two independent sources where possible.
- If a fact cannot be confirmed, the story is left out. No new edition is better than a wrong one.
- No personal data beyond public figures in their public role.
