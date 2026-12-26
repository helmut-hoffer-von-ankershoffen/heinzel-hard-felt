# The shop's filters

The Worker `hard-felt-shop` answers `GET /shop/api/find?tag=mug&tag=pip` with the things that carry every tag, from
the D1 database `hard-felt-shop` (`03a42ee0-1322-4166-8c93-1792ad6ee68e`, EU). The database holds only what
`/shop/tags.json` says: each product's tags, kind, line and Heinzelmännchen, and the list's version. No cookie, no log, nothing
about a caller.

A tag is a tag: a new one (an occasion such as `christmas-special`) on a product appears as a choice under "Topic"
by itself; give it a name in `i18n.json` as `shop_tag_<tag>` if the slug does not read well.

**Nobody seeds the database.** Before it answers, the Worker compares its version with the published
`/shop/tags.json` (cached 60 s at the edge) and reloads itself when they differ, so whatever publishes products or
tags to the site updates the filters too. Check: `python3 tools/check_shop_filters.py` (from the repository's root)
fails when the database is behind the site. Deploy the code with `npm ci && npm run deploy` (tests first); `npm test`
alone runs them.
