// Daily totals for Shorts and articles, and unique and returning visitors. See README.md and schema.sql.
// Nothing here has a public read: the owner's tools read the database with his Cloudflare sign-in.
const TARGETS = ["native", "copy", "email", "messages", "whatsapp", "telegram", "signal", "x", "linkedin", "facebook", "bluesky", "mastodon", "threads", "reddit", "hackernews", "wechat", "weibo", "other"];
// "Become a friend" (friend.js): opened by a mouse, a press or after a heart, and which way was pressed: under the first
// lines of an article (top), at the foot of a page, the end of an article or of the Shorts, in a Short or on the card
// between two of them (friend_card: that card was in view). friend_heart: an article was given a heart (how many it has
// now: likes.mjs); a Short's heart is "like".
const PLACES = ["top", "foot", "end", "short", "card"];
const WAYS = ["newsletter", "instagram", "youtube", "x", "share"];
const FRIEND = [
	"friend_open", "friend_press", "friend_heart", "friend_card",
	// marks beside these, never to be added: a Heinzel pointed (at the button, at the letter), opened or pressed meanwhile
	"friend_pointed", "friend_pointed_button", "friend_pointed_letter", "friend_open_pointed", "friend_press_pointed",
	...PLACES.flatMap((at) => [`friend_open_${at}_hover`, `friend_open_${at}_press`, `friend_open_${at}_heart`, ...WAYS.map((way) => `friend_${way}_${at}`)]),
];
// Where a visit came from, as the one word the browser made of it. These steps are also kept per word, from_<word>_<step>:
// a total like every other, beside the page's own.
const FROM = new Set(["newsletter", "instagram", "youtube", "soundcloud", "x", "search", "band", "friend", "qr", "other", "direct", "inside"]);
const STEPS = new Set(["view", "page_view", "read_50", "finished", "complete", "like", "friend_open", "friend_press", "friend_heart", ...PLACES.flatMap((at) => WAYS.map((way) => `friend_${way}_${at}`))]);
const step = (metric) => metric.replace(/_(top|foot|end|short|card)$/, "");
// Pages that are no article and no Short count under their first folder; what is not on the list is "other".
const PAGE = /^page\/[a-z0-9-]{1,40}$/;
const PAGES = new Set(["home", "about", "authors", "corrections", "essays", "imprint", "judges", "letters", "listen", "p-broom", "p-doom", "precision-and-recall", "privacy", "rubric", "scorecard", "series", "shop", "shorts", "sources", "tags", "team", "the-box", "the-meter", "timeline", "worry-or-sweep"]);
const METRICS = new Set([
	"view", "like", "unlike", "sound_off", "sound_on", "complete", "repeat",
	"watch_0-5", "watch_5-15", "watch_15-30", "watch_30-60", "watch_60+",
	"read_25", "read_50", "read_75", "finished",
	"time_0-15", "time_15-60", "time_60-180", "time_180-300", "time_300+",
	"audio_play", "audio_complete",
	"shop_open", "shop_click",
	...TARGETS.map((t) => `share_${t}`),
	...FRIEND,
]);
const ON_PAGES = new Set(["page_view", ...FRIEND]);
// A shop link also says which product (data/shop.json ids).
const PRODUCT = /^product_[a-z0-9]+(-[a-z0-9]+)*$/;
const counted = (metric) => METRICS.has(metric) || (typeof metric === "string" && metric.length <= 80 && PRODUCT.test(metric));
const LANGS = new Set(["en", "de", "fr", "zh"]);
const VID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const BOTS = /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|curl|wget|python|httpclient/i;
// Few enough that one request stays within D1's limit of queries per invocation.
const MAX_EVENTS = 10;
const MAX_BODY = 2048;
const KEPT_DAYS = 395;

export const day = (when = Date.now()) => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(new Date(when));

const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const sha256 = async (text) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));

const done = () => new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });

export async function smallText(request, max) {
	if (!request.body) return "";
	const reader = request.body.getReader();
	const decoder = new TextDecoder();
	let text = "";
	let size = 0;
	for (;;) {
		const { done: end, value } = await reader.read();
		if (end) return text + decoder.decode();
		size += value.byteLength;
		if (size > max) {
			await reader.cancel();
			return null;
		}
		text += decoder.decode(value, { stream: true });
	}
}

// Readers who ask not to be tracked, and programs that say what they are, are not counted.
export function asksNotToCount(request) {
	const agent = request.headers.get("User-Agent") ?? "";
	return request.headers.get("DNT") === "1" || request.headers.get("Sec-GPC") === "1" || !agent || BOTS.test(agent);
}

async function todaysSalt(env, today) {
	await env.DB.prepare("INSERT OR IGNORE INTO salt (day, salt) VALUES (?1, ?2)")
		.bind(today, hex(crypto.getRandomValues(new Uint8Array(32))))
		.run();
	return (await env.DB.prepare("SELECT salt FROM salt WHERE day = ?1").bind(today).first()).salt;
}

// What of a batch may be counted, as [key, metric].
function countable(events, known) {
	const found = [];
	for (const event of events) {
		if (!Array.isArray(event)) continue;
		const [key, metric] = event;
		if (known.has(key) || key === "shop") {
			if (counted(metric)) found.push([key, metric]);
		} else if (typeof key === "string" && PAGE.test(key) && ON_PAGES.has(metric)) {
			found.push([PAGES.has(key.slice(5)) ? key : "page/other", metric]);
		}
	}
	return found;
}

// POST body: {"v":1,"lang":"en","from":"instagram","vid":"<uuid, only after Accept>","events":[["<key>","<metric>"], ...]}
// or, on withdrawal, {"v":1,"forget":"<uuid>"}.
export async function collect(request, env, { reply, limited, keys }) {
	if (await limited(request, env, "stats")) return reply(429, "Too many requests", "no-store", { "Retry-After": "60" });
	let data;
	try {
		data = JSON.parse(await smallText(request, MAX_BODY));
	} catch {
		return reply(400, "Bad request");
	}
	if (data?.v !== 1) return reply(400, "Bad request");
	if (typeof data.forget === "string") {
		if (!VID.test(data.forget)) return reply(400, "Bad request");
		await env.DB.prepare("DELETE FROM visitor_keys WHERE vid = ?1").bind(await sha256(data.forget)).run();
		return done();
	}
	if (!LANGS.has(data.lang) || !Array.isArray(data.events) || data.events.length > MAX_EVENTS) return reply(400, "Bad request");
	if (asksNotToCount(request)) return done();

	const known = await keys();
	const events = countable(data.events, known);
	if (!events.length) return done();
	const today = day();
	const statements = [];

	const totals = new Map();
	const one = (key, metric) => totals.set(`${key} ${metric}`, (totals.get(`${key} ${metric}`) ?? 0) + 1);
	for (const [key, metric] of events) {
		one(key, metric);
		if (FROM.has(data.from) && STEPS.has(metric) && key !== "shop") one(key, `from_${data.from}_${step(metric)}`);
	}
	const add = env.DB.prepare(
		"INSERT INTO stats (day, key, lang, metric, n) VALUES (?1, ?2, ?3, ?4, ?5) " +
			"ON CONFLICT (day, key, lang, metric) DO UPDATE SET n = n + excluded.n",
	);
	for (const [id, n] of totals) {
		const [key, metric] = id.split(" ");
		statements.push(add.bind(today, key, data.lang, metric, n));
	}

	const viewed = events.filter(([, metric]) => metric === "view").map(([key]) => key);
	if (viewed.length) {
		// The address and browser name only feed this hash; they are never stored or logged.
		const ip = request.headers.get("CF-Connecting-IP") ?? "";
		const agent = request.headers.get("User-Agent");
		const hash = await sha256(`${await todaysSalt(env, today)}\n${ip}\n${agent}`);
		const see = env.DB.prepare("INSERT OR IGNORE INTO seen (day, hash, key) VALUES (?1, ?2, ?3)");
		for (const key of new Set([...viewed, "*"])) statements.push(see.bind(today, hash, key));
		if (typeof data.vid === "string" && VID.test(data.vid)) {
			const vid = await sha256(data.vid);
			const visit = env.DB.prepare(
				"INSERT INTO visitor_keys (vid, key, first, last) VALUES (?1, ?2, ?3, ?3) " +
					"ON CONFLICT (vid, key) DO UPDATE SET last = MAX(last, excluded.last)",
			);
			// one per view, so that a repeat view counts; the total only once per batch
			for (const key of [...viewed, "*"]) statements.push(visit.bind(vid, key, today));
		}
	}
	await env.DB.batch(statements);
	return done();
}

// Retention: the daily hashes and their salt go the next day, a visitor's rows 395 days after first seen.
export async function purge(env) {
	const today = day();
	await env.DB.batch([
		env.DB.prepare("DELETE FROM seen WHERE day < ?1").bind(today),
		env.DB.prepare("DELETE FROM salt WHERE day < ?1").bind(today),
		env.DB.prepare("DELETE FROM visitor_keys WHERE first < ?1").bind(day(Date.now() - KEPT_DAYS * 86400000)),
	]);
}
