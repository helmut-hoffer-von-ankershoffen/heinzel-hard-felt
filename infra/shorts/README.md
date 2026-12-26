# Shorts likes and the site's own counting

The Worker `hard-felt-shorts` counts likes on Shorts and, for Shorts and articles, daily totals, daily unique
visitors and, with consent, returning visitors. Database: D1 `hard-felt-shorts`
(`eac05f5b-168a-441f-8d8e-7301c5268be2`), tables and views in `schema.sql`. Nothing about a reader is stored, no IP
address ever. The privacy notice (`pages/legal/*/privacy.html`, section 6c) says what is counted: change both
together.

## Routes (all public)

| Request | Answer |
| --- | --- |
| `GET /likes` | `{"version":1,"likes":{"<slug>/<n>":3}}`, cached 60 s |
| `POST /likes/<slug>/<n>`, body `on` or `off` | `{"key":"<slug>/<n>","likes":N}`; never below 0 |
| `POST /likes/post/<slug>`, body `on` or `off` | the same for an article (listed in `/stats-keys.json`); `GET /likes` has it as `post/<slug>` |
| `POST /stats` | 204. Write only: **there is no public read of the statistics** |
| `POST https://latent-heinzels.com/count`, body `{"key":"night/8","kind":"photo_taken"}` | 204. Write only, as above; anything not on the list below: 400 |

The hearts of the band's New Year's Eve set use the same Worker and table, at `https://latent-heinzels.com/likes`:
`night/<1-14>` is a place of the set, `night/0` the set as a whole, `night/<0-14>/<film>` a short film there (`night/8/1-defined`). That site's
build publishes the list of its keys as `/night-keys.json`; nothing else can be counted there. Each site reads and
counts only its own keys. Its privacy notice (repository latentheinzels, `privacy/`, section 7) says the same.

### What happens in the set: `POST /count`

One number per day (Berlin), night and kind in the table `counts`; no cookie, no identifier, no address, no browser name
(`counts.mjs`, which holds the whole list). `night/1` to `night/14` are the places, `night/0` is the set as a whole.

| Kind | Counted when |
| --- | --- |
| `photo_taken` | the print of a photograph lies there |
| `photo_saved` | Save was pressed, or the picture was copied; once for a photograph |
| `photo_shared` | the phone's own sheet said the photograph went out; closing the sheet is not a share |
| `link_shared_<place>`, `link_copied_<place>` | the sheet said the link went out; the link was copied. The place is where the button stood: `night`, `essay`, `bet`, `short`, `movie`, `photo`; `night/0` has `set`, `essay`, `bet`, `short` |
| `night_explored` | somebody stayed at a night of the page for five seconds; once in a visit |
| `nights_after_movie` | "Explore the nights" was pressed in the last picture of the movie, after the credits; `night/0` only |
| `follow_youtube`, `follow_instagram`, `follow_soundcloud`, `follow_x` | a channel of the band was opened from the movie (the button over the film, "Become a fan" in its menu, after a heart) with its night, or after the credits with `night/0` |
| `movie_started`, `movie_ended` | the movie runs; it came to the end. Once in a visit, both for the night at which it was started |

The browser side is `count` in `night.js` of the set. Do Not Track, Global Privacy Control, an automated browser and a
bot's user agent are not counted. The limiter is the one below. The owner reads it with `hm band stats`
(heinzel-media), or:

```sh
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "SELECT key, kind, SUM(n) AS n FROM counts GROUP BY key, kind ORDER BY key, kind"
```

A POST needs `Origin: https://hard-felt.com` (or the old host), for the set `https://latent-heinzels.com`, else 403. 30 requests per 60 s per address and
route (the address only feeds a hash for the limiter), else 429.

`POST /stats` body, at most 2 KB and 10 events:
`{"v":1,"lang":"en","from":"<origin>","vid":"<uuid, only after Accept>","events":[["<key>","<metric>"]]}`, or on withdrawal
`{"v":1,"forget":"<uuid>"}`. Keys: `<series>/<n>` (listed in `/shorts/keys.json`) and `post/<slug>` (listed in
`/stats-keys.json`), and `page/<first folder>` for every other page (`page/home`; not on the Worker's list: `page/other`);
others are dropped. Requests with `DNT: 1`, `Sec-GPC: 1` or a bot's user agent are answered
and not counted. The browser side is `stats.js` (and `shorts.js` for a Short's visit); it sends nothing with Do Not
Track, Global Privacy Control or an automated browser.

Articles' share buttons are counted when they carry `data-share="<target>"` inside an element with
`data-article="<slug>"` (or on an article page). Targets: native, copy, email, messages, whatsapp, telegram,
signal, x, linkedin, facebook, bluesky, mastodon, threads, reddit, hackernews, wechat, weibo, other.

### From reader to friend

"Become a friend" (`friend.js`) is counted by `stats.js`, each thing once in a visit of a page, for the article or the page:
`friend_heart` (the article was given a heart; each press is `like` or `unlike` beside it, as for a Short), `friend_open` (and `friend_open_<foot|end>_<hover|press|heart>`), `friend_press` (any way), `friend_<newsletter|instagram|youtube|x|share>_<top|foot|end|short|card>`. In the stream they count for the Short in view; `friend_card` is the card between two Shorts, in view.
Markup: `data-friend="<way>"` with `data-friend-at="top|foot|end|short|card"`; opening is the event `hardfelt:friend`
(`{what:"open", at, how}`), a heart the same event (`{what:"heart", on}`; the button has no `data-friend`, for a heart is no way to stay). While a Heinzelmännchen points at the button or the letter and shortly after, `<html data-pointed="button|letter">` stands there:
`friend_pointed` (and `friend_pointed_<button|letter>`) is a visit that saw one, `friend_open_pointed` and `friend_press_pointed`
a visit that opened or pressed meanwhile. They are marks beside `friend_open` and `friend_press`, which count as ever: do not add them.
A press is not yet a subscriber or a follower: that happens at Substack, Instagram and YouTube.

`from` is one word for where the page was opened from: newsletter, instagram, youtube, soundcloud, x, search, band, friend (an address that was
shared, `utm_source=friend`), qr (a code in a film, `utm_medium=qr`), other, direct, inside (another page of ours). The browser makes it from `utm_source`, `utm_medium` and the
page before, and sends nothing else of them. The steps view, page_view, read_50, finished, complete and like (a Short), friend_heart, friend_open, friend_press and
friend_<way> are kept once more as `from_<origin>_<step>`: totals like every other. Since 25 December 2026.

## Reading (the owner's tools)

With the owner's Cloudflare sign-in (`npx cf auth whoami`, or wrangler). Each row's column `json` is one object:

```sh
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "SELECT json FROM report_shorts   WHERE day BETWEEN '2026-12-01' AND '2026-12-31' ORDER BY day, key, lang"
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "SELECT json FROM report_articles WHERE day BETWEEN '2026-12-01' AND '2026-12-31' ORDER BY day, key, lang"
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "SELECT json FROM report_friends  WHERE day BETWEEN '2026-12-25' AND '2026-12-31' ORDER BY day, key, lang"
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "SELECT json FROM report_visitors WHERE day BETWEEN '2026-12-01' AND '2026-12-31' ORDER BY day, key"
```

`cf` prints `[{"results":[{"json":"{...}"}],"success":true,"meta":{...}}]`. The report is
`{"version":1,"timezone":"Europe/Berlin","shorts":[...],"articles":[...],"visitors":[...]}`:

```jsonc
// shorts: one per day, Short and page language
{"day":"2026-12-12","key":"defined/1","lang":"en","views":12,"shares":1,"share_targets":{"copy":1},
 "sound_off":2,"sound_on":0,"completes":5,"repeats":2,"skips":3,
 "watch":{"0-5":3,"5-15":4,"15-30":3,"30-60":2,"60+":0},"likes":1,"unlikes":0,
 "shop_opens":2,"shop_clicks":1,"shop_products":{"defined-1-mug":1}}
// articles: one per day, article and page language
{"day":"2026-12-12","key":"post/the-usual-delay","slug":"the-usual-delay","lang":"de","views":9,
 "read":{"25":7,"50":5,"75":4},"finished":3,
 "time":{"0-15":2,"15-60":2,"60-180":3,"180-300":1,"300+":1},
 "audio_plays":2,"audio_completes":1,"shares":1,"share_targets":{"whatsapp":1},"shop_clicks":0,"shop_products":{}}
// shop (view report_shop, same query): links pressed on the /shop/ page itself
{"day":"2026-12-12","key":"shop","lang":"en","shop_clicks":3,"shop_products":{"pip-asks-1-mug":2,"all":1}}
// friends (view report_friends, same query): one per day, article or page, and page language; only what happened is there
{"day":"2026-12-26","key":"post/the-usual-delay","lang":"en","counts":{"friend_open":3,"friend_open_foot_hover":3,"friend_press":1,
 "friend_newsletter_foot":1,"from_instagram_view":9,"from_instagram_read_50":4,"from_instagram_friend_open":3}}
// visitors: one per day and page, and one with key "*" for the whole of the counted pages
{"day":"2026-12-12","key":"*","visitors":40,"consented":9,"returning":4,"repeat_views":6}
```

All numbers are per day, not cumulative (the cumulative like count is `GET /likes`). `share_targets` is `{}` when
nothing was shared. Days are Europe/Berlin and start on 12 December 2026.

| Field | Meaning |
| --- | --- |
| `views` | times a Short or article was looked at for at least 0.5 s |
| `watch`, `time` | visits by how long they lasted, seconds, lower bound included; a visit ends at the next Short, or when the page is hidden or left |
| `skips` | Shorts left in under 5 s (equals `watch["0-5"]`) |
| `completes`, `repeats` | visits in which the film played to its end; further full passes in the same visit |
| `read` | visits that scrolled to 25, 50, 75 % of the text |
| `finished` | end of the text in view after at least 15 s on the page |
| `shares`, `share_targets` | Shorts: a share that went through (sheet finished, link copied, mail or message link used). Articles: presses of a share button, by its target (`native` opens the system sheet) |
| `shop_opens`, `shop_clicks`, `shop_products` | the shop button on a Short opened; shop links pressed, in all and by product (`data-shop`; `all` is the link to the whole shop). Zero while the shop is off |
| `audio_plays`, `audio_completes` | the article read aloud, started and finished, wherever it was played (not the whole episode) |
| `visitors` | different visitors that day, everyone, without cookies (IP and browser hashed with that day's salt); not additive across days or pages |
| `consented` | of them, visitors with an ID (after Accept) |
| `returning` | consented visitors seen on an earlier day (for a page: on that page) |
| `repeat_views` | views by a consented visitor of a page they had viewed before |

Returning and repeat figures cover consented visitors only; put them beside `consented`, not `visitors`.

## Retention

Totals: kept. Daily hashes and salt: deleted by the hourly trigger after the day ends (D1 Time Travel keeps restore
copies for up to 30 days). Visitor ID rows: hashed ID, page, first and last day; deleted 395 days after the first
visit, and on withdrawal.

## Deploy

From this directory, on a current `main`: `npm test && npm ci && npx cf deploy`. Schema (repeatable; before the Worker when a view changes):
`npx cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql="$(cat schema.sql)"`.

Read-only check: `curl -s https://hard-felt.com/likes`, `curl -s https://latent-heinzels.com/likes`, and
`curl -s -o /dev/null -w '%{http_code}' https://latent-heinzels.com/count` (405: it only takes a POST)
