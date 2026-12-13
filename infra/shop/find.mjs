// The shop's filters: which things carry every one of the chosen tags. Read only, public product data; no cookie is
// read or set, nothing about a caller is stored or logged.
const TAG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const MAX_TAGS = 6;

function reply(status, body, cache = "no-store") {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json", "Cache-Control": cache, "X-Content-Type-Options": "nosniff" },
	});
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
		const marks = tags.map((_, i) => `?${i + 1}`).join(",");
		const [version, found] = await env.DB.batch([
			env.DB.prepare("SELECT value FROM meta WHERE key = 'version'"),
			env.DB.prepare(`SELECT product FROM filed WHERE tag IN (${marks}) GROUP BY product HAVING COUNT(*) = ${tags.length}`).bind(...tags),
		]);
		return reply(200, { v: version.results[0]?.value ?? "", ids: found.results.map((r) => r.product) }, "public, max-age=60");
	},
};
