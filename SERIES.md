# The series pages: the data contract

`series.py` builds the Shorts (the owner's name for them since 12 December 2026; the data keeps the word "series"):
`/shorts/` (every Short as a full-screen vertical stream, `shorts.js`), `/shorts/<slug>/<n>/` (the same stream opened
at that Short, with its own link preview: the address to forward), `/shorts/<slug>/` (one series and who signs it),
`/shorts/keys.json` (every published Short's id, `<slug>/<n>`, which the like counter accepts), Atom feeds at
`/shorts/atom.xml` and `/shorts/<slug>/atom.xml`, the front page's Shorts row and the Team page's Shorts section. The
old `/series/...` addresses answer 301 from the Worker `hard-felt-shorts` (`infra/shorts/`), with a stub each as a
fallback. Likes: one aggregate count per Short at `/likes` (read only, JSON), nothing about the reader. It reads one
file, `data/series.json`, written by the renderer in the private repository. Without that file nothing is built.
A working example with placeholder media: `tools/fixtures/series/series.json`.

A Short's own page carries three Shorts before it and eight after it; `shorts.js` fetches the others from `/shorts/` as
soon as the page stands and puts them at their places, so a page does not grow with the number of Shorts.

In the stream Down/Up, Right/Left and a sideways swipe move to the next and previous Short; on a Short with several
pictures Right/Left and the swipe go through them first.

## Guards the build keeps

- Only items with `"approved": true` (the owner's yes) are built; a series with no approved item is left out.
- Every series needs `"reveal": "public"`; anything else fails the build. Sealed Universe material never gets a page.
- Every picture and film named must exist; a quoted line needs a source; links are `https://`.
- A film may lie in the band's media store instead (`src` is `https://latent-heinzels.com/media/hard-felt/shorts/media/<name>-<hash>.mp4`,
  the hash of its content, and `poster` its first frame beside the data): 224 films of the New Year's Eve set would have
  doubled this repository. The page policy and the privacy notice name that host. A changed film gets a new name.
- **Every Short is on the site in all four languages** (`/shorts/`, `/de/shorts/`, `/fr/shorts/`, `/zh/shorts/`),
  its cards and film drawn in that language, or the build fails: each series and item carries `i18n` for de, fr and
  zh, and each item a `transcript`. The series' titles and the characters' names stay English.
- No Short ships without its words as real text on its page (the lines, the sources and the transcript of the
  cards), a descriptive alt text on every picture, a title and meta description made from its own words, and
  `VideoObject` or `CreativeWork` structured data; every page is indexable, in the sitemap, with `hreflang`.
  `tools/check_languages.py` fails a page that shows another language's picture or film.
- The house line "AI-made. Written at night, while you slept." (translated) is the series pages' label. The sender
  is Hard Felt (ruling 138). The interface strings are `EN`, `DE`, `FR`, `ZH` in `series.py`.

## The file (version 1)

```
{
 "version": 1,
 "media": "series-media",              // folder of the files, relative to this file
 "channels": {                          // the house accounts; null where none exists
  "instagram": {"url": "https://...", "handle": "..."},
  "youtube": null                       // or {"url": "https://...", "name": "..."}
 },
 "series": [{
  "slug": "lower-case-words",
  "title": "...", "reveal": "public",
  "owners": [{"name": "...", "team": "team-page-slug or null"}],
  "genre": "...", "format": "...", "cadence": "...",
  "description": "one or two sentences",
  "accent": "#3c6b3f",
  "cta": {"text": "the series' own call to action", "url": "/path/ or https://..."},
  "caption_end": "fixed closing line, or null",
  "instagram": null, "youtube": null,   // the series' own account or playlist, if any
  "i18n": {"de": {"genre": "...", "format": "...", "cadence": "...", "description": "...", "cta": "..."},
           "fr": {}, "zh": {}},
  "items": [{
   "n": 1, "date": "2026-12-14", "title": "at most 48 characters",
   "kind": "card | comic | postcard | reel",
   "approved": false,
   "still": {"src": "a.jpg", "width": 1080, "height": 1350, "alt": "what it shows"},
   "slides": [ /* pictures as above, in order; empty for a single picture */ ],
   "film": {"src": "a.mp4", "width": 1080, "height": 1350, "sound": true, "seconds": 8, "music": false},   // or null
   "lines": [{"text": "...", "cite": "Author, Book IV.17, tr. Translator"},              // a quote
             {"who": "Speaker", "text": "..."},                                        // a spoken line
             {"text": "..."}],                                                         // plain text
   "caption": "or null",
   "transcript": ["every word on the cards, in their order"],
   "spoken": true,                       // only for a film in which somebody speaks: `transcript` is what he says; it stands under
                                         // the film on its own page, with the buttons to stay and to share
   "i18n": {"de": {"title": "...", "still": {}, "slides": [], "film": {}, "lines": [], "transcript": [],
                   "caption": null}, "fr": {}, "zh": {}},   // same shapes and counts as the English
   "sources": [{"title": "...", "url": "https://..."}],
   "set_track": 8,                       // only for a Short of the band's DJ set: its track; links that place (data/set.json)
   "order": 1,                           // only for many published on one day: their order, 1 first, after the day's own Shorts
   "instagram": "https://... the post, or null", "youtube": "https://... or null"
  }]
 }]
}
```

A call to action whose `url` holds `{url}` sends the page on: it is a share button (the system share sheet with the
card picture where the browser has one, else copy link, email and messages; a `mailto:` address is the mail link and
the fallback without script). A film with `"sound": true` plays only with `"music": true` (a real music theme);
without it the page shows the still, because the code-made sound was rejected by the owner.

The still is the item's link preview. The film's poster is its own first frame (9:16 like the film, so nothing jumps
when it starts): the build makes it with `ffmpeg` for a new or changed film into `data/posters/`, which is committed. Films play on the page (self-hosted, `media-src 'self'`);
YouTube and Instagram are links, never embeds (the CSP allows no frames).

## Commands

The file is written by the private repository's renderer: `hm series site <this checkout> --films` draws every
language's cards and films and writes their `i18n` blocks from its translations.

```
uv run --with markdown==3.11.4 python build.py                                                  # with data/series.json
uv run --with markdown==3.11.4 python series.py --data tools/fixtures/series/series.json --drafts   # local preview only
python3 -m unittest tools/test_series.py
```

A `--drafts` preview writes `series/` into the tree with every item marked "Preview, not published": never commit
it; `rm -r series` after looking.
