# The shop's filters

The Worker `hard-felt-shop` answers `GET /shop/api/find?tag=mug&tag=pip` with the things that carry every tag, from
the D1 database `hard-felt-shop` (`03a42ee0-1322-4166-8c93-1792ad6ee68e`, EU). The database holds only what
`/shop/tags.json` says: each product's tags, kind, line and Heinzels, and the list's version. No cookie, no log, nothing
about a caller.

A tag is a tag: a new one (an occasion such as `christmas-special`) on a product appears as a choice under "Topic"
by itself; give it a name in `i18n.json` as `shop_tag_<tag>` if the slug does not read well.

**After the products or their tags change:** build the site, then here `npm ci && npm run seed`. Deploy code and
data together with `npm run deploy` (tests first); `npm test` alone runs them. Until the database is seeded, its version differs from the page's and the page filters by itself,
so nothing is ever wrong, only unasked. Check: `curl -s "https://hard-felt.com/shop/api/find?tag=mug"` shows the
version `/shop/tags.json` has.
