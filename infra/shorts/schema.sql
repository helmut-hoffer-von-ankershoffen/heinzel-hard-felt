-- The D1 database hard-felt-shorts. Apply (repeatable), from this directory:
--   npx cf d1 query eac05f5b-168a-441f-8d8e-7301c5268be2 --sql="$(cat schema.sql)"
CREATE TABLE IF NOT EXISTS likes (key TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0);

-- Aggregates, the only thing kept for good: one number per day, page, language and metric.
CREATE TABLE IF NOT EXISTS stats (day TEXT NOT NULL, key TEXT NOT NULL, lang TEXT NOT NULL, metric TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, key, lang, metric));

-- The band's New Year's Eve set (counts.mjs): one number per day (Berlin), place and kind. Nothing else is written down.
CREATE TABLE IF NOT EXISTS counts (day TEXT NOT NULL, key TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, key, kind));

-- Daily uniques, everyone: a hash of IP address and browser with the day's random salt. Both deleted the next day.
CREATE TABLE IF NOT EXISTS salt (day TEXT PRIMARY KEY, salt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen (day TEXT NOT NULL, hash TEXT NOT NULL, key TEXT NOT NULL, PRIMARY KEY (day, hash, key));
CREATE TRIGGER IF NOT EXISTS seen_new AFTER INSERT ON seen BEGIN
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.day, NEW.key, '*', 'visitors', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
END;

-- Returning visitors, only after Accept: hash of the browser's random ID. Deleted 395 days after first seen, or on withdrawal.
CREATE TABLE IF NOT EXISTS visitor_keys (vid TEXT NOT NULL, key TEXT NOT NULL, first TEXT NOT NULL, last TEXT NOT NULL, PRIMARY KEY (vid, key));
CREATE TRIGGER IF NOT EXISTS visitor_new AFTER INSERT ON visitor_keys BEGIN
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.last, NEW.key, '*', 'consented', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
END;
CREATE TRIGGER IF NOT EXISTS visitor_next_day AFTER UPDATE ON visitor_keys WHEN NEW.last > OLD.last BEGIN
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.last, NEW.key, '*', 'consented', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.last, NEW.key, '*', 'returning', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
END;
CREATE TRIGGER IF NOT EXISTS visitor_again AFTER UPDATE ON visitor_keys WHEN NEW.key <> '*' BEGIN
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.last, NEW.key, '*', 'repeat_views', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
  INSERT INTO stats (day, key, lang, metric, n) VALUES (NEW.last, '*', '*', 'repeat_views', 1) ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + 1;
END;

-- What the owner's tools read (README.md): the column json is one object of the report.
DROP VIEW IF EXISTS report_shorts;
CREATE VIEW report_shorts AS SELECT day, key, lang, json_object(
  'day', day, 'key', key, 'lang', lang,
  'views', SUM(n * (metric = 'view')),
  'shares', SUM(n * (substr(metric, 1, 6) = 'share_')),
  'share_targets', json((SELECT json_group_object(substr(t.metric, 7), t.n) FROM stats t WHERE t.day = s.day AND t.key = s.key AND t.lang = s.lang AND substr(t.metric, 1, 6) = 'share_')),
  'sound_off', SUM(n * (metric = 'sound_off')), 'sound_on', SUM(n * (metric = 'sound_on')),
  'completes', SUM(n * (metric = 'complete')), 'repeats', SUM(n * (metric = 'repeat')),
  'skips', SUM(n * (metric = 'watch_0-5')),
  'watch', json_object('0-5', SUM(n * (metric = 'watch_0-5')), '5-15', SUM(n * (metric = 'watch_5-15')), '15-30', SUM(n * (metric = 'watch_15-30')), '30-60', SUM(n * (metric = 'watch_30-60')), '60+', SUM(n * (metric = 'watch_60+'))),
  'likes', SUM(n * (metric = 'like')), 'unlikes', SUM(n * (metric = 'unlike')),
  'shop_opens', SUM(n * (metric = 'shop_open')),
  'shop_clicks', SUM(n * (metric = 'shop_click')),
  'shop_products', json((SELECT json_group_object(substr(t.metric, 9), t.n) FROM stats t WHERE t.day = s.day AND t.key = s.key AND t.lang = s.lang AND substr(t.metric, 1, 8) = 'product_'))
) AS json FROM stats s WHERE lang <> '*' AND substr(key, 1, 5) <> 'post/' AND substr(key, 1, 5) <> 'page/' AND key <> 'shop' GROUP BY day, key, lang;

DROP VIEW IF EXISTS report_articles;
CREATE VIEW report_articles AS SELECT day, key, lang, json_object(
  'day', day, 'key', key, 'slug', substr(key, 6), 'lang', lang,
  'views', SUM(n * (metric = 'view')),
  'read', json_object('25', SUM(n * (metric = 'read_25')), '50', SUM(n * (metric = 'read_50')), '75', SUM(n * (metric = 'read_75'))),
  'finished', SUM(n * (metric = 'finished')),
  'time', json_object('0-15', SUM(n * (metric = 'time_0-15')), '15-60', SUM(n * (metric = 'time_15-60')), '60-180', SUM(n * (metric = 'time_60-180')), '180-300', SUM(n * (metric = 'time_180-300')), '300+', SUM(n * (metric = 'time_300+'))),
  'audio_plays', SUM(n * (metric = 'audio_play')), 'audio_completes', SUM(n * (metric = 'audio_complete')),
  'shares', SUM(n * (substr(metric, 1, 6) = 'share_')),
  'share_targets', json((SELECT json_group_object(substr(t.metric, 7), t.n) FROM stats t WHERE t.day = s.day AND t.key = s.key AND t.lang = s.lang AND substr(t.metric, 1, 6) = 'share_')),
  'shop_clicks', SUM(n * (metric = 'shop_click')),
  'shop_products', json((SELECT json_group_object(substr(t.metric, 9), t.n) FROM stats t WHERE t.day = s.day AND t.key = s.key AND t.lang = s.lang AND substr(t.metric, 1, 8) = 'product_'))
) AS json FROM stats s WHERE lang <> '*' AND substr(key, 1, 5) = 'post/' GROUP BY day, key, lang;

-- The /shop/ page's own links (a Short's or an article's are in its row above).
DROP VIEW IF EXISTS report_shop;
CREATE VIEW report_shop AS SELECT day, key, lang, json_object(
  'day', day, 'key', key, 'lang', lang,
  'shop_clicks', SUM(n * (metric = 'shop_click')),
  'shop_products', json((SELECT json_group_object(substr(t.metric, 9), t.n) FROM stats t WHERE t.day = s.day AND t.key = s.key AND t.lang = s.lang AND substr(t.metric, 1, 8) = 'product_'))
) AS json FROM stats s WHERE lang <> '*' AND key = 'shop' GROUP BY day, key, lang;

DROP VIEW IF EXISTS report_visitors;
CREATE VIEW report_visitors AS SELECT day, key, json_object(
  'day', day, 'key', key,
  'visitors', SUM(n * (metric = 'visitors')), 'consented', SUM(n * (metric = 'consented')),
  'returning', SUM(n * (metric = 'returning')), 'repeat_views', SUM(n * (metric = 'repeat_views'))
) AS json FROM stats WHERE lang = '*' GROUP BY day, key;

-- "Become a friend", and where visits came from: articles (post/...) and the other pages (page/...).
DROP VIEW IF EXISTS report_friends;
CREATE VIEW report_friends AS SELECT day, key, lang, json_object(
  'day', day, 'key', key, 'lang', lang, 'counts', json_group_object(metric, n)
) AS json FROM stats
WHERE lang <> '*' AND (substr(metric, 1, 7) = 'friend_' OR substr(metric, 1, 5) = 'from_' OR metric = 'page_view') GROUP BY day, key, lang;
