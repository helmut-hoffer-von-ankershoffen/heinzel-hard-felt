// The shop's filters: which things carry every one of the chosen tags. Public product data only; no cookie is read or
// set, nothing about a caller is stored or logged. The database follows the site by itself: when the published
// /shop/tags.json has another version than the database, it is reloaded before the answer, so nobody seeds by hand.
const TAG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const MAX_TAGS = 6;
const SOURCE = "https://hard-felt.com/shop/tags.json";

function reply(status, body, cache = "no-store") {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json", "Cache-Control": cache, "X-Content-Type-Options": "nosniff" },
	});
}

// What the site says now; null when it cannot be read (the database then stays as it is).
async function published() {
	try {
		const response = await fetch(SOURCE, { cf: { cacheTtl: 60, cacheEverything: true } });
		if (!response.ok) return null;
		const { version, products } = await response.json();
		return typeof version === "string" && version && products && typeof products === "object" ? { version, products } : null;
	} catch {
		return null;
	}
}

// One transaction of five statements, whatever the size of the shop.
async function load(env, { version, products }) {
	await env.DB.batch([
		env.DB.prepare("CREATE TABLE IF NOT EXISTS filed (tag TEXT NOT NULL, product TEXT NOT NULL, PRIMARY KEY (tag, product))"),
		env.DB.prepare("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"),
		env.DB.prepare("DELETE FROM filed"),
		env.DB.prepare(
			"INSERT OR IGNORE INTO filed (tag, product) SELECT t.value, p.key FROM json_each(?1) p, json_each(p.value) t",
		).bind(JSON.stringify(products)),
		env.DB.prepare("INSERT OR REPLACE INTO meta (key, value) VALUES ('version', ?1)").bind(version),
	]);
}

async function follow(env) {
	const site = await published();
	if (!site) return;
	const held = await env.DB.prepare("SELECT value FROM meta WHERE key = 'version'")
		.first()
		.catch(() => null); // an empty database has no table yet
	if (held?.value !== site.version) await load(env, site);
}

export default {
	async fetch(request, env) {
		const url = new URL(request.url);
		if (url.pathname !== "/shop/api/find") return reply(404, { error: "not found" });
		if (request.method !== "GET") return reply(405, { error: "method not allowed" });
		const tags = [...new Set(url.searchParams.getAll("tag"))];
		if (!tags.length || tags.length > MAX_TAGS || !tags.every((t) => t.length <= 60 && TAG.test(t))) {
			return reply(400, { error: "bad request" });
		}
		await follow(env);
		const marks = tags.map((_, i) => `?${i + 1}`).join(",");
		const [version, found] = await env.DB.batch([
			env.DB.prepare("SELECT value FROM meta WHERE key = 'version'"),
			env.DB.prepare(`SELECT product FROM filed WHERE tag IN (${marks}) GROUP BY product HAVING COUNT(*) = ${tags.length}`).bind(...tags),
		]);
		return reply(200, { v: version.results[0]?.value ?? "", ids: found.results.map((r) => r.product) }, "public, max-age=60");
	},
};
