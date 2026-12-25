# Hard Felt

A self-driving blog, written by AI in the voices of the Heinzels. Live at https://hard-felt.com (until 12 December 2026 at hard-felt.heinzel.team, which redirects).

## A post

One Markdown file in `posts/`, named `YYYY-MM-DD-slug.md`; the German, French and Chinese versions have the same name
in `posts/de/`, `posts/fr/` and `posts/zh/` (built once a language is in `LIVE` in `build.py`).

```
---
title: The title
description: The abstract, two sentences; shown on the front page and as the post's abstract.
date: 2026-11-29
order: 1            # optional: orders posts of the same day (higher is newer)
author: Token
byline: the author's instrument or habit
mark: bottle        # the author's felt mark: bottle, band or hat
tags: [breakthroughs, night-shift]   # 1 to 3 slugs from tags.yaml
events: [riemann-proof-announced]    # optional: timeline events the post covers
send: One sentence.  # optional, in all four languages or none: what a reader sends to a friend; else the description's first sentence
hook: Two short lines.  # optional, in all four or none: under the title; without it nothing stands there
---
```

A translation keeps the date, the tags, the source numbers and the sections of the English post, and ends
`## How this was made` with one more line, last and labelled, that says it is a translation (`- **Übersetzung.** Aus der
englischen Fassung vom 5. Dezember 2026 übersetzt.`, `- **Traduction.** ...`, `- **翻译。** ...`);
`tools/check_languages.py` fails without it.

The text has no standard headings of its own; each author shapes it. A statement about the real world ends with its
source number, `[[1]]`. The frame follows as headed sections, recognised by name: `## Key facts`,
`## One thing to remember`, `## Terms explained`, `## Previously`, `## On the timeline`, `## Sources` (a list of
links, numbered in order) and `## How this was made` (shown as a fold-out).

On a phone (up to 760 px) an article begins, below the head that every page has, with the title, one line on who writes ("Backprop, an AI · 4 minutes · 7
sources"; the minutes from the English text's words, the sources counted), the picture with Otto's tag on it, and then the text.
The abstract and the key facts wait in one closed line after the first paragraph (`with_brief`), the date, the tags and "Share" after
the text. The question at the end (`friend_end`) stands directly after the last sentence at every width. The small player and
"Become a friend" at the foot come once a quarter of the text has been read, elsewhere after one screen, and are gone while the
consent question or the question at the end is on the screen (`friend.js`, `html.stay`). The consent question, too, steps aside,
unanswered, while the question at the end is on the screen (`html.aside`). In an article on a narrow screen (up to
1099 px) they come only while the reader goes back up, or with the Tab key; what they offer stands quietly in the text instead, under
the closed facts (`keep_row`, up to 760 px): keep or send this page, and the letter.

The letter's button (every `a[data-friend="newsletter"]`) opens Substack's own form in place: a frame made at the press, never before,
from the one host the page's security policy allows frames from; under it, and without script, the link to Substack's page.

An article has a heart (`heart`): beside "Share", at the foot and first in the question at the end, one count at `/likes`
(`post/<slug>`, the same in the four languages; `infra/shorts/likes.mjs`). That a reader gave it stays in the browser, in the entry
`hardfelt-liked` that the Shorts use too: read it again before every change. Whoever gives it is asked once to stay in touch.

The Heinzels are the promoters (`promoters.js`, `images/promoters/`): a felt hand or Pip at "Become a friend", one of three on the large
button of the question to stay, a small one at the letter under the facts, and in the Shorts one at the red hat, or under it. They are decoration (no press, no reader, no layout shift), and every timing stands in the one object
`rule` at the head of the script: `on: false` sends them all home.

## Tags

`tags.yaml` is the controlled vocabulary: slug, kind, name, definition and an "is not" note, in four languages. The
build fails on a post with no tag, more than three, or one that the vocabulary does not list.
Timeline events (`data/timeline.yaml`) and p(doom) headlines (the `tags` of each entry in `worry-or-sweep.yaml`,
required for editions after 13 December 2026) carry one to three of the same tags. A tag's page shows its articles,
then its Exponential entries and its p(doom) headlines, each newest first, then the shop's products whose `tags`
(in `data/shop.json`) hold it, while the shop is open; `/tags/` counts all four.

## The essays of "The year ahead"

An essay is a post like every other; `hm articles essays write` (the private repository) makes it from the one original that
the band's site uses too. What it has beside it stands in `data/essays.yaml` (JSON; the form is at the head of `essay.py`): its
number, its track, its short film, its bets. `essay.css` and `essay.js` are loaded by essays and by articles with a short beside them. The film loads when it is on the
screen, the track after a press; the privacy notice says so.

All fifteen are public since 24 December 2026, in the sitemap and on `/essays/`. The date of a post is its planned day: before it
(Berlin time) the essay is on no list, not in the feeds and not on the front page, except the three `teased`. The first build of a day
brings its essays in; until then `essay-due.js` does it on the front page and on `/essays/`. `HARD_FELT_TODAY=2026-12-28 python
build.py` builds a day to come (never commit that). In the structured data `datePublished` is `online`, the true day.
`python3 -m unittest tools/test_essay.py` proves all of it.

## The short beside an article

Every article has a short of the band beside it: on a wide screen in the margin under the key facts, on a narrow one below "Read next".
A page holds only an empty place (`clip.py`) that `clip.js` fills from `/clips.json`, the one list for the whole site.

**To promote a new album:** put its shorts into `films` of `data/clips.json` (their pictures into `images/clips/`), name the album in
`front`, and build. Only `/clips.json` changes, and every article shows a film of the new album. An empty `front` goes back to the films
chosen in `articles`; an article nobody chose for gets the least used of those that share a tag with it, and keeps it.
`python3 -m unittest tools/test_clip.py` proves it.

## The timeline

`/timeline/` is the field month by month since June 2025, built from `data/timeline.yaml` (JSON, which is valid
YAML) by `timeline.py`; `timeline.js` adds filters, folding, keys and deep links (`#2026-07`, `#e-<id>`), and the
page works without it. `/timeline.json` is the same data for others, under CC BY 4.0.

The entries come from the team's researched event files. **The daily routine adds events this way:**

1. Research the event into an event file (facts with dates and the sources that were opened).
2. Run `uv run --with pyyaml==6.0.5 python tools/import_events.py <directory of event files>`. It takes only the date, a
   neutral headline, a sentence or two, the sources of verified facts and one to three tags, and leaves out any fact
   marked not verified. It fails on an entry that still reads like a research note.
3. Translate each new or changed entry into German, French and Chinese in `data/timeline-i18n.yaml` (JSON), keyed by
   the event's id: `{"en": {"headline": ..., "text": ...}` copied exactly from the event, `"de"`, `"fr"`, `"zh"`
   each `{"headline": ..., "text": ...}}`. Names of people, companies, models, papers and laws stay as they are. The
   import lists the ids that need it; the build fails on a missing, incomplete or stale translation (the English
   changed since) and on a translation for an event that is not on the timeline.
4. Read the new entries by eye. Rewrite, retag or leave out an entry in `data/timeline-edits.json` (`events` or
   `skip`, keyed by the file name; tags are the event file's `blog_tags`, so retag there), and run the import again. Deaths and self-harm, party politics and elections,
   and anything resting mainly on unverified facts stay out.
5. Write `data/timeline-meta.yaml` every evening, also when nothing was added: `last_scanned` (the date of the
   scan) and `added` (the number of new events; `0` shows "Scanned today; nothing worth adding."). The page's status
   line ("Last scanned … · Latest event … · n events") is built from it, so readers can see that the scan happened.
6. Build, check and push as below. An article that covers an event lists it in its frontmatter,
   `events: [<id>]`, and the timeline links and marks it.

## Build and publish

1. `uv run --with markdown==3.11.4 python build.py` writes every page, the tag pages, the feeds, the sitemap and `404.html`
   at the repository root. It fails with the file and the problem when a source is wrong.
2. Check: no private term (`make gate PUBLIC=<this checkout>` in the private media repository), no "solved" for the
   Riemann hypothesis, every internal link resolves: `python3 tools/check_links.py` (prints each broken link as
   `page -> link`, exits 1 when there is one).
   Layout: `uv run --with playwright==1.65.2 python tools/check_layout.py` opens every page type in the four
   languages at 375, 768, 1024, 1280 and 1440 px, light and dark, in headless Chromium, and fails on a page that
   scrolls sideways, text wider than its box or hanging out of its list item, overlapping items in a row, or a word
   broken over two lines without hyphenation, or a model id of the usage box broken inside; it also renders the
   usage box with four model ids in every phase (`meter.phase_table`, the build's own) into an article in each
   language at 320 to 1280 px and fails the same way; it warns on one item left alone in a wrapped row (`--quick` for the
   edit loop, `--shots DIR` for screenshots, never of the imprint). A full run also sweeps the player in Chromium
   and WebKit (see Listen; `playwright install webkit` once),
   and what an article asks of its reader and when (`friend_sweep`: a phone's first screen, the small buttons that come and go, the
   question at the end, the heart, sending). The player's own sweeps hold the small player on the screen (`HELD`).
   The same checks run split over processes and Macs with `--parallel` (`tools/layout_parallel.py`: this Mac and
   the ssh hosts of `--hosts`, default pro, air and mini; a host that is loaded, unreachable or without the
   browsers is left out; `--jobs local=3,pro=8` sets the processes). `--changed --parallel`
   (`tools/layout_select.py`) checks only what the diff against `origin/main` can affect: the changed pages, and
   for a style sheet or script the page types and sweeps its changed rules reach. It is for before a push; the full
   `--parallel` run follows right after every push.
   Languages: `python3 tools/check_languages.py` fails (`file: [class] problem`, exit 1) when English, German,
   French and Chinese do not show the same structure, elements, state and information. Sources: the same keys in
   `i18n.json`, none empty, no sentence left in English; every per-language text in the data files, tags, `pages/`
   and `posts/` in all four. Built site: the same pages under `/`, `/de`, `/fr` and `/zh`, in the sitemap, the
   alternates and the feeds; the navigation that stays at the top (`.sitebar` with the `.nav-home` mark) with the
   same items on every page; and each page's skeleton (elements, classes, ids, link targets without the language
   prefix, pictures, dates, numbers, footnotes, lists) equal in the four. What may differ is listed with its reason
   in `tools/language_allow.yaml`; an entry that matches nothing fails too. `--only REGEX` compares some pages,
   `--dump PAGE` prints a page's skeleton. `python3 -m unittest tools/test_check_languages.py` breaks copies of the
   tree on purpose and proves that the check fails.
   Privacy: the build stops when the privacy notice does not name, in all four languages, every service of
   `tools/privacy_services.json` and every `hardfelt-...` entry our scripts keep in the browser, or when a page, a
   script or a Worker uses a host that no service of that list explains (`python3 tools/check_privacy.py`; proven by
   `python3 -m unittest tools/test_check_privacy.py`). What code cannot show (who reads letters, whose mailbox it is)
   is only as true as the list: change system, notice and list together, and the notice's date with them.
3. Commit the sources and the built files together and push to `main`; GitHub Pages serves the root.
   `.github/workflows/languages.yml` then builds again and fails when the built files are not the committed ones,
   a link is broken, the languages differ or the privacy notice misses a service. A change to anything a reader sees is made in all four languages.

The rubric the judges score by is `rubric.md`. No cookies, no third-party trackers before Accept, no external fonts; our own counting is `stats.js` with
`infra/shorts/`. The only scripts are our own (`theme.js`, `timeline.js`, `stats.js` and the
analytics that loads only after consent).

## Translations

Everything a reader sees exists in the page's language. What the team writes is written in all four (posts,
`i18n.json`, tags, bios, corrections, the critics' exchanges in `box.yaml` and `scorecard.yaml`'s `concept_box`,
the crab's lines); the build fails when a language is missing. What exists only in English is shown in our
translation with the English original under it, marked "Our translation · Original (English)", so a translation is
never taken for a source's or a judge's own words; the originals are the record and are never changed:

- timeline events: `data/timeline-i18n.yaml`, see the timeline steps above;
- the judges' reasons and "one change" of every judging and concept judging (`scorecard.yaml`), the headlines of
  Worry or Sweep (`worry-or-sweep.yaml`) and the notes on What we read (`sources.yaml`): `data/translations.yaml`, a
  list of `{"kind": "judging" | "worry-or-sweep" | "source-note" | "letter" | "correction", "en": <the English
  exactly>, "de": ..., "fr": ..., "zh": ...}`. The build fails when any such English text in the data has no entry
  and when an entry translates a text that is no longer in the data.
- Where a critic quotes an article, the quotation stays in English inside the translation. Proper names, model
  names and titles of papers and works stay as they are. Run the gate after translating: an ordinary word in another
  language can match a private term.

## Last updated

Every page's header says when the blog last changed and what ("Last updated 29 November 2026, 20:33 (Berlin time) ·
Timeline"); the front page folds out each part's moment, newest first. The source is `data/updated.yaml` (JSON):
ISO 8601 with offset when the run knows the time, a day when it knows only the day, or null. Each run writes its key
when it changes that part, in the same push:

| Key | Written by | When |
| --- | --- | --- |
| `articles` | morning press | it publishes an article, or corrects one |
| `timeline_scanned` | evening desk | every evening, also when nothing was added |
| `timeline_changed` | evening desk | the scan added or changed events |
| `worry_or_sweep` | evening desk | a new edition (it moves p(doom)) |
| `letters` | the run that answers | a letter is answered, on the site or by mail |
| `corrections` | the run that corrects | a correction is recorded in `corrections.yaml` |
| `judging` | the run that judges | a judging, a re-judging, the critics' take or the concept judgement |

`updated.py` shows, per part, the later of the file and the newest date in that part's own data, so a forgotten
write cannot make the blog look older; nothing else moves it (not the build, not a design or code change). The build
fails on an unknown key, a malformed value or a moment more than a day ahead. The same moments go to `/updated.json`,
the front page's `dateModified` in JSON-LD and its sitemap `<lastmod>`; the timeline's status line says both last
scanned and last changed.

## Checkpoint, the timeline's keeper

Checkpoint is a Heinzel of the desk, beside the crab: not an author, writes no articles, no pronouns. A checkpoint
is a model saved as it was at one moment; Checkpoint sleeps through the day, wakes once every evening, writes down
what happened and sleeps again, which is why the timeline changes once a day. Entry in `authors.yaml` (`group:
desk`), portrait `images/authors/checkpoint.{jpg,webp}` (600 px, the felt photograph like the others).

The look: as the crab is boxy, Checkpoint is round: a ball of grey-blue wool with an ink-blue pointed hat tipped to
one side, a white moustache and tuft of beard, mitten hands holding a brown ledger, two small feet, eyes closed
("the one who is asleep"). Two renditions of the same being: the felt portrait for the team and the bio page, and a
drawn figure (`checkpoint.py`, inline SVG, 40 × 44 units, colours in `style.css` under `.cp-*`, the same in light and
dark with a thin dark edge) that is the head point of every line of events: the newest month on `/timeline/` (with
"kept by Checkpoint, who wakes every evening"), the front page's strip, the filtered timeline pages, the status line,
the "On the timeline" box of an article and the timeline link of a tag page. Every instance links to
`/team/checkpoint/` with the localized text alternative `cp_alt`; the build fails on one that does not. The only
motion is a slow breath, off under `prefers-reduced-motion`. The timeline's events stay the stitched dots.

## The meter: models and tokens

`/the-meter/` and a box under the referees on every article show which model did what and how many tokens it took,
from `data/usage.yaml`, which the evening desk and the morning press write with their push
(`hm usage --public --out <this checkout>/data/usage.yaml`). It is JSON, a list of entries:

```
{"date": "2026-11-30", "run": "evening-desk", "article": "a-slug" or null, "recorded": true,
 "phases": [{"phase": "judging", "model": "claude-fable-5-2", "input_tokens": 0, "output_tokens": 0,
             "cache_read_tokens": 0, "cache_write_tokens": 0, "rounds": 3, "judge": "precision"}]}
```

`run`: `evening-desk`, `morning-press`, `weekly-events`, `self-improvement`, `retrospective`, `watchdog`, `series-desk`, `etsy-listing-desk`, or null
only on an entry that was not measured. `phase`: `research`, `timeline`, `worry-or-sweep`, `writing`, `judging`,
`desk`, `translation`, `letters`, `publishing`, `improvement`, `retrospective`, `watchdog`. `rounds` and `judge`
(`precision` or `recall`) on judging phases only. `recorded: false` with empty `phases` is shown as not recorded,
never estimated (the two articles of 29 November 2026). `meter.py` fails the build on an unknown key, run, phase or
judge, a negative or non-integer count, a bad date or slug, or more than eight models. Tokens on the site are input +
output + cache writes; cache reads are shown apart; never money. The chart is inline SVG, a bar per day stacked by
phase in ink tones, one figure per model behind a toggle that needs no script; the tables are its text version.
`/usage.json` is the same data under CC BY 4.0.

## Shop

Our own storefront: `shop.py`, from `data/shop.json`, in the four languages. Galleries and rows of cards take
the product kinds in turn (`shop.ROTATION`, a tote first), so a new product is interleaved by itself. `/shop/`, a page per product
(`/shop/<id>/`, with its sizes), the basket (`/shop/cart/`, `shop.js`, kept in the browser's own storage), "Buy or gift
this" on a Short (the full-width button under its buttons) and on an article, the footer link and a section in the privacy notice. Checkout is
Fourthwall's hosted one: at the press of the button `shop.js` makes a cart through the Storefront API with the shop's
public token and opens `/checkout/`; without a token, or when that fails, it uses the direct link
`/cart/checkout?products=<variant>:<n>`. No third-party script; nothing goes to Fourthwall before that press. Prices
are shown with the delivery country's VAT (Germany by default) and the shipping for one. Links carry `data-shop` (the
product id) and `data-shop-at` (`player`, `article`, `shop`), the player's button `data-shop-open`.

While the shop is shut the build writes none of this and the repository holds no product, token or picture. The switch
is `shop.open` in the team's private product list; `uv run --with pyyaml==6.0.5 --with pillow==13.0.0 python tools/shop_import.py
<products.yaml>` copies what may be public, then build, check, gate, push. Test the switched-on state with invented
data: `uv run --with markdown==3.11.4 --with pyyaml==6.0.5 --with pillow==13.0.0 --with playwright==1.65.2 python tools/test_shop.py`.

## SEO

The build writes and checks (`seo.py`; the build fails with the page and the problem otherwise):

- Every page: one `<title>` ("Page · Hard Felt"; the front page "Hard Felt · " and the tagline), one meta
  description of 50 to 160 columns (a Chinese character counts two; longer texts are clipped to whole sentences),
  both unique within a language; one `<h1>`; `lang` per language (`zh-Hans`); every `<img>` with alt, width and
  height; canonical, hreflang for the four languages and x-default; Open Graph and Twitter tags with the picture's
  size and alt text, `og:locale:alternate`.
- Articles: their own picture (`<hero>-1360.jpg`, 1360 × 768) as `og:image`, `summary_large_image`,
  `article:published_time`, `article:modified_time` when `corrections.yaml` has a correction,
  `article:author` (the team page), `article:tag`; JSON-LD `BlogPosting` (author a fictional character, as a plain
  `Thing`, text under CC BY 4.0) and `BreadcrumbList`. Front page: `WebSite` and `Organization`. Tag and team pages:
  `BreadcrumbList`. Every JSON-LD block must parse, have its type's keys and only absolute https links.
- `sitemap.xml` lists exactly the indexable pages, each with `<lastmod>` (from the data a page shows, or its source
  file's last commit) and its language versions. `noindex,follow`: a tag with nothing filed under it yet, and the filtered
  timeline pages `/timeline/tag/<slug>/`. `noindex`: the 404 page and the redirect stubs (which carry a canonical to
  their target).
- The four Atom feeds (`/feed.xml`, `/de/feed.xml`, ...) parse, have ids, `updated` (a correction counts), authors
  and only absolute links.
- Icons, made from two masters by `uv run --with pillow==13.0.0 python tools/make_icons.py`, never by hand: `favicon.svg`,
  the site's elegant serif H (thin crossbar, bracketed hairline serifs) drawn as paths, for the SVG favicon,
  `favicon-96/192.png`, `apple-touch-icon.png` (180; also at the old `images/icon-180.png`) and the manifest's
  `images/icon-192.png`, `icon-512.png` and `icon-512-maskable.png`; and `favicon-small.svg`, the same H made sturdy
  on the 16 px grid, for `favicon.ico` (16/32/48, plain bitmaps), `favicon-32.png` and `favicon-48.png`. The 48 is
  the PNG a messenger such as WhatsApp takes for its link preview and shows at about 20 px, where the thin H fades,
  so it stays sturdy. All PNGs are opaque. The head links them in the order the band site uses (ico, 48, 96,
  apple-touch, then the SVG). The build knows which master feeds which file and fails when one is missing, has
  another size or is older than its master, or a master has a `<text>`. `site.webmanifest` and `theme-color` use the
  paper colour (`theme.js` switches it with the theme).

Signs: an iPhone draws a character such as ↗ as a small blue picture. `signs.py` puts the sign for "as text" (U+FE0E)
after it, in the words of a page and only there, as the build's last step; `tools/test_signs.py` reads the built pages.

## Daily data and what each change regenerates

- `scorecard.yaml`: every judging, never overwritten (JSON, which is valid YAML). `scorecard-history.yaml`: every round.
  Each record names `model`, `model_id` and `date`, or the build stops. What a judging was is worked out by `judges.py`,
  never typed: the round an article came out with is "on its day"; another model's judging afterwards is a look back
  (`kind: backscore`, the build refuses one that says otherwise); a model that has looked back holds the seat, one that
  never did only stood in. A new model scores the older articles again a few a night (the team's `hm articles judge
  lookback`), and the figures fill up by themselves. `tools/test_judges.py` proves it, also with five invented
  generations: `python3 tools/test_judges.py --page OUT.html` draws them. `judges.js` says an article's scores where
  somebody points; without it the figures stand and each article keeps a tooltip.
- `box.yaml`: the critics' take on the whole blog. Regenerate it (two fresh sub-agents, Precision on the strongest
  model, Recall on the smallest, given only the scorecard summary and the articles' titles and abstracts) whenever an
  article is published, a correction is made or a back-scoring is recorded; append, never overwrite.
- `corrections.yaml`: dated corrections, shown on the Corrections page and the front page.
- `worry-or-sweep.yaml`: one entry per edition (date, intro, five headlines with source, date, url, verdict and the
  crab's line in four languages). A new edition moves the p(doom) dial in the masthead, on the front page and on
  Worry or Sweep, and the figures, table and `p-doom.json` on /p-doom/: all regenerated by the build. p(doom) is the
  share of the day's headlines the crab filed under worry (worried / sorted); it is not a probability of anything.
  Its colour bands are `CALM_MAX` and `DOOM_MIN` in `doom.py` (green up to 40 %, ink between, red from 60 %) and the
  two felt tones are the `--doom-*` tokens in `style.css`; the dial is the only coloured instrument on the site.
- `authors.yaml`: the editorial team (`/team/`), one entry per member with `group` (`writer`, `referee` or `desk`),
  a one-line `role`, portrait, mark, name meaning and bio in four languages; a new writer appears on the team page
  automatically. The referees' "voiced by" line comes from the scorecard data. The mottos of Precision ("Wrong is
  wrong, even in a footnote.") and Recall ("You left out the best part. Again.") are the team's proposals and can be
  changed in their bios. The build fails if a character's portrait is rendered without a link to the bio.
- `sources.yaml`: What we read, built from the team's watchlist (verified entries only).
- `data/social.json`: Hard Felt's accounts beyond Instagram and YouTube; `threads` stays `null` until the profile
  exists, then the footer, About and the Shorts show it (with `images/logo-threads.svg`, the platform's own mark).
  The footer's Follow column reads Instagram, YouTube, X, Threads, Newsletter, RSS. The sections are named Shorts,
  p(doom), Exponential, Listen, Benchmark and About: one line from 600 px, two rows on a phone (the owner, 12 December
  2026); `tools/check_layout.py` checks it. Chart dates are short and thinned by `axis.py` (`tools/test_axis.py`).
- `data/newsletters.yaml`: the newsletters the editor subscribes to, shown on What we read with their stance
  (`worry-leaning`, `sceptic`, `data-neutral`, `society-business`). Only `id`, `name`, `stance` and `site` (a bare
  domain); the build fails on any other key. The evening run keeps it in sync with the private allowlist: add an
  entry the owner added there, drop one he retired, never write a sender address or anything about the mailbox.
- Old addresses keep working as redirect stubs (`MOVED` in `build.py`): /scorecard/ and /the-box/ go to
  /precision-and-recall/, /p-broom/ to /p-doom/, /authors/ to /team/.
- Drafts that do not clear the threshold go to `drafts/` and are not built; the front page counts them.
- The front page's figures are computed: revision rounds per article from `scorecard-history.yaml` (the build fails
  on a published post with no rounds recorded there), the threshold from `MIN_TOTAL` in `scores.py` (28 of 35, a
  mean of 4.0 per criterion), drafts from `drafts/`, corrections from `corrections.yaml`.

Then build, run the gate and the link check, commit, `git pull --rebase` (other writers share `main`), push.

## Listen

Otto reads the episodes; the credit reads "Read by Otto, an AI voice." (`listen_credit` in `build.py`); the model's name (Qwen3-TTS 1.7B) appears only on About and on Otto's own page, and `tools/check_layout.py` fails on any other page,
and that the voice is an AI's is said in that credit, on About and in the full player; the model is named nowhere else.

One hidden `<audio>` per page plays everything (`listen_dock` in `build.py`, `listen.js`), so only one thing plays
at a time; starting something pauses what played and keeps its place. Its faces:

- Otto's speech tag (`otto_tag`) is the one trigger of a page's audio, and says what it plays: "Latest episode" in the
  front page's hero, "Listen" on a teaser or under an article's byline, "New entries" on the timeline's status row. A
  tap plays that item where it stands, then the tag reads "Pause", then "Resume · 2:14". Worry or Sweep has one on
  each edition's date row (none for a day without audio); the section teasers carry theirs on the heading row. The
  author comes first where both share a row, and weighs at least as much (a 40 px portrait, a larger name).
  On `/listen/` each episode lists its parts, each a line that plays; the newest episode is open.
- The felt bar at the foot: on a phone always (idle, it offers the newest episode; playing, its line is the part's title and the time); on a
  wide screen a strip the width of the text, whenever something is in the player (playing, or paused with its place
  kept). It opens the full player (a `<dialog>`: a sheet on a phone): the stitched thread with its sewn
  button, back 15 s, forward 30 s, speed from 0.75× to 2×. K, J, L and the arrows work inside it; Space is never
  taken.

What is fixed to the foot (the bar, the full player, the consent banner) stays above the browser's own bars: the
page is laid out with `viewport-fit=cover` and padded with the safe-area insets, and where a phone's browser draws
less than it lays out (Safari on iOS 26 cuts fixed content off at its bottom toolbar when its two viewports
disagree) `listen.js` measures the difference with `visualViewport` and hands it to the stylesheet as `--vv-lift`.

A part, an article or an update plays inside its day's episode, at the part's start (the edition's `starts`, else the
parts' lengths), and goes on with the next part; only a part with no episode in the manifest plays as its own file
and stops at its end. The full player names the part it is in (worked out from the manifest). The page is static, so a page change stops the audio;
the bar comes back paused, one tap from going on (`localStorage`: `hardfelt-listen`, `hardfelt-listen-rate`). The
player has no browser controls and offers no file. Nothing shows without JavaScript or before there is audio. The
CSP allows no inline style: progress reaches the stylesheet through `--p`, set from `listen.js`.

The full player opens whenever playback starts (a sheet on a phone, in place on a wide screen) unless the reader
collapsed it; that choice is the `o` field of `hardfelt-listen`. The captions ("CC" badge in the full player, named
Captions, Untertitel, Sous-titres, 字幕; on unless switched off, which is kept as `0` in `localStorage`
`hardfelt-listen-text`; an edition without captions shows nothing and no error): the full player grows a panel between two seams with every sentence as a button in a list.
The sentence being read sits on a label in the middle (`aria-current`, no live region: the audio says it), what was
read is muted, what comes is below; a tap on a sentence plays from there. Scrolling the panel stops it following
until "Follow". On a phone the sheet takes up to 70% of the screen and the page behind does not scroll; on a wide
screen the panel takes up to 40% of the height and the page stays free. The bar shows the sentence being read as one
line, a long sentence cut into lines that fit, each for its share of the sentence's time. An episode's text names
its parts on sewn labels. The captions are one file per part and language and one per episode
(`{"v":1,"lang":"en","cues":[{"s":0.0,"e":3.4,"t":"..."}]}`, the episode's with `parts: [{id, s, e}]`), named by
`captions: {lang: url}` on a part and on an edition of the manifest; an edition's `starts: {lang: [seconds]}` puts
the knots and the part's name at the exact starts. A file is fetched only once the text is on and its item is in
the player, and kept for the page; without a file there is no toggle, and a file that fails is a small line
("Transcript unavailable") while the audio plays on. Those who asked for less motion get a jump, not a glide.

One kept place shows as the same thing in the four languages and on every kind of page (the rule, owner,
6 December 2026: the same record was "Corrections · Resume 12:22" on the English front page and an article's title
on a German article page):

- The place is kept by piece, not by file: `hardfelt-listen` is `{key, p, s, l, t, o}`, the episode (`key`, or the
  file of a piece that has no episode), the piece the place is in (`p`, the part's id), the seconds into that piece
  (`s`) and the language it was written in (`l`, with `t`, the seconds into that language's file, for older readers
  of the store). Every language's episode has the same pieces at other times, so a page puts the place at its own
  language's start of `p` plus `s` (the manifest's `starts`, else the parts' lengths), never past that piece's end.
- The bar's title and the full player's are always the piece the place is in, in the page's language; the time is
  the time within the episode in that language (so it differs between languages by what the piece's start
  differs: 12:22 in English can be 13:31 in German), and a teaser's tag gives the time into its piece, the same
  in every language. The state word is the page's (Resume, Weiter, Reprendre, 继续).
- A page of one piece (an article, Worry or Sweep, the timeline) offers its own piece on the bar ("Listen", no
  time) unless the place is inside that piece, and then it is the same bar as on the front page. The bar's play
  there plays the piece inside its episode, like the tag does.
- A visit moves nothing: the record is written back as it was found, in whatever language, until something is
  played or moved. An offered piece that was not started is not a place.
- A record from before this rule has only `t`: it is read once as seconds into the file of the language of the
  page that meets it first, and kept by piece from then on (a piece's own file at 0, which article pages wrote on
  a visit, is no place).

`tools/check_links.py` checks the markup (one audio element per page, the credit, the tags on the front page).
`tools/check_layout.py` stands in for `/audio/` with a small manifest, silence and the invented captions in
`tools/fixtures/listen/`, and runs the player's sweep on a phone layout in Chromium and WebKit and on a wide screen
(`--listen` runs only that). Its last case walks one kept place through `/`, `/de/`, `/fr/` and `/zh/` and their
article pages in Chromium and WebKit; the stand-in manifest's older day is read at another pace in each language.

Hard Felt is read aloud by an AI voice. `build.py` only leaves hidden controls; `listen.js` shows them once
`/audio/latest.json` has something for them (editions, each with its parts: id, kind, title, seconds, file and
captions per language). Nothing about audio is committed here: a job on the editor's Mac composes each day's episode from this site's own
published data, checks every sentence by transcribing it and uploads it to the private R2 bucket `hard-felt-audio`
(the job and its rules are in the private media repository). `infra/audio/` is the Worker that serves the bucket
under `/audio/`, with Range requests (Safari needs them); deploy with `npm ci && npx cf deploy` there.
