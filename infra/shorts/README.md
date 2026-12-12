# Shorts likes

The Worker `hard-felt-shorts` counts likes on Shorts. It stores only one aggregate count per short, in the D1
database `hard-felt-shorts`: `likes(key TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0)`, with `key` as
`<slug>/<n>`. No cookies, no accounts, nothing about the reader. The connecting address is hashed together with the
key for the rate limiter (30 requests per 60 s) and is never stored or logged.

## Endpoints

| Request | Answer |
| --- | --- |
| `GET /likes` | `{"version":1,"likes":{"<slug>/<n>":3}}`, cached 60 s |
| `POST /likes/<slug>/<n>`, body `on` or `off` | `{"key":"<slug>/<n>","likes":N}`; never below 0 |

A POST needs `Origin: https://hard-felt.heinzel.team` (else 403) and a key listed in
`https://hard-felt.heinzel.team/shorts/keys.json`, a JSON array of `"slug/n"` strings (else 404, also while the
file is missing). The list is cached for up to 300 s.

## Deploy

From this directory: `npm ci && npx cf deploy`. The table was created once:

```sh
cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql "CREATE TABLE IF NOT EXISTS likes (key TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0)"
```

Read-only check: `curl -s https://hard-felt.heinzel.team/likes`
