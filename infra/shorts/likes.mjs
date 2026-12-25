// Like counter for Shorts and articles (one aggregate number for each, nothing about who clicked) and the daily totals
// (stats.mjs). A Short is "<series>/<n>", an article "post/<slug>", each only once the site has published it.
// It also counts the hearts of the band's New Year's Eve set at latent-heinzels.com/likes, the same way: "night/8" is a
// place of the set, "night/0" the set as a whole, "night/8/1-defined" a short film there. What else happens there is counted at /count (counts.mjs).
import { count } from "./counts.mjs";
import { collect, purge } from "./stats.mjs";

const ORIGIN = "https://hard-felt.com";
// The old address redirects to ORIGIN since 12 December 2026; a page still open there may still post a like.
const ORIGINS = new Set([ORIGIN, "https://hard-felt.heinzel.team"]);
const KEYS_URL = `${ORIGIN}/shorts/keys.json`;
const ARTICLE_KEYS_URL = `${ORIGIN}/stats-keys.json`;
const KEY = /^[a-z0-9]+(-[a-z0-9]+)*\/[1-9]\d*$/;
const ARTICLE = /^post\/[a-z0-9]+(-[a-z0-9]+)*$/;

// The set's keys are the band site's: only its pages may count them, and only the ones it has published.
const BAND = "https://latent-heinzels.com";
const NIGHT = { origins: new Set([BAND]), keys: `${BAND}/night-keys.json`, key: /^night\/(\d|1[0-4])(\/[1-9]\d?(-[a-z0-9]+)+)?$/, rows: "key LIKE 'night/%'" };
const SHORTS = { origins: ORIGINS, keys: KEYS_URL, key: KEY, rows: "key NOT LIKE 'night/%'" };

function reply(status, body, cache = "no-store", extra = {}) {
	return new Response(typeof body === "string" ? body : JSON.stringify(body), {
		status,
		headers: {
			"Content-Type": typeof body === "string" ? "text/plain; charset=utf-8" : "application/json",
			"Cache-Control": cache,
			"X-Content-Type-Options": "nosniff",
			...extra,
		},
	});
}

// The body is "on" or "off": stop reading as soon as it is longer than 3 bytes.
async function shortBody(request) {
	if (!request.body) return "";
	const reader = request.body.getReader();
	let text = "";
	let size = 0;
	for (;;) {
		const { done, value } = await reader.read();
		if (done) return text;
		size += value.byteLength;
		if (size > 3) {
			await reader.cancel();
			return null;
		}
		text += new TextDecoder().decode(value);
	}
}

async function listed(url) {
	try {
		const response = await fetch(url, { cf: { cacheTtl: 300, cacheEverything: true } });
		if (!response.ok) return [];
		const keys = await response.json();
		return Array.isArray(keys) ? keys : [];
	} catch {
		return [];
	}
}

// What can be counted: the published Shorts and articles.
const countable = async () => new Set((await Promise.all([listed(KEYS_URL), listed(ARTICLE_KEYS_URL)])).flat());

// The address only feeds a hash for the rate limiter; it is never stored or logged.
async function limited(request, env, key) {
	const data = new TextEncoder().encode(`${request.headers.get("CF-Connecting-IP") ?? ""}\n${key}`);
	const digest = await crypto.subtle.digest("SHA-256", data);
	const hash = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
	return !(await env.LIMIT.limit({ key: hash })).success;
}

export default {
	async scheduled(event, env) {
		await purge(env);
	},

	async fetch(request, env) {
		const { origin, pathname, search } = new URL(request.url);
		const site = origin === BAND ? NIGHT : SHORTS;

		// Until 12 December 2026 the Shorts were "series": the old addresses move for good.
		if (pathname === "/series" || pathname.startsWith("/series/")) {
			return new Response(null, {
				status: 301,
				headers: { Location: `${ORIGIN}/shorts${pathname.slice("/series".length) || "/"}${search}`, "Cache-Control": "public, max-age=86400" },
			});
		}

		if (pathname === "/stats") {
			if (request.method !== "POST") return reply(405, "Method not allowed", "no-store", { Allow: "POST" });
			if (!ORIGINS.has(request.headers.get("Origin"))) return reply(403, "Forbidden");
			return collect(request, env, { reply, limited, keys: countable });
		}

		if (pathname === "/count" && origin === BAND) {
			if (request.method !== "POST") return reply(405, "Method not allowed", "no-store", { Allow: "POST" });
			if (!NIGHT.origins.has(request.headers.get("Origin"))) return reply(403, "Forbidden");
			return count(request, env, { reply, limited });
		}

		if (pathname === "/likes") {
			if (request.method !== "GET") return reply(405, "Method not allowed", "no-store", { Allow: "GET" });
			const { results } = await env.DB.prepare(`SELECT key, n FROM likes WHERE ${site.rows} ORDER BY key`).all();
			const likes = Object.fromEntries(results.map((row) => [row.key, row.n]));
			return reply(200, { version: 1, likes }, "public, max-age=60");
		}

		const key = pathname.startsWith("/likes/") ? pathname.slice("/likes/".length) : "";
		const article = site === SHORTS && ARTICLE.test(key);
		if (!article && (!site.key.test(key) || (site === SHORTS && /^(night|post)\//.test(key)))) return reply(404, "Not found");
		if (request.method !== "POST") return reply(405, "Method not allowed", "no-store", { Allow: "POST" });
		if (!site.origins.has(request.headers.get("Origin"))) return reply(403, "Forbidden");
		if (await limited(request, env, key)) return reply(429, "Too many requests", "no-store", { "Retry-After": "60" });
		const vote = await shortBody(request);
		if (vote !== "on" && vote !== "off") return reply(400, 'Body must be "on" or "off"');
		if (!(await listed(article ? ARTICLE_KEYS_URL : site.keys)).includes(key)) return reply(404, "Not found");

		const statement =
			vote === "on"
				? "INSERT INTO likes (key, n) VALUES (?1, 1) ON CONFLICT(key) DO UPDATE SET n = n + 1 RETURNING n"
				: "UPDATE likes SET n = MAX(n - 1, 0) WHERE key = ?1 RETURNING n";
		const row = await env.DB.prepare(statement).bind(key).first();
		return reply(200, { key, likes: row?.n ?? 0 });
	},
};
