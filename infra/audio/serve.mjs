// Serves the spoken editions from the R2 bucket under hard-felt.heinzel.team/audio/. Read only.
// Range requests are answered with 206: Safari on a phone does not play audio without them.
const KEY = /^audio\/(latest\.json|\d{4}-\d\d-\d\d\/[A-Za-z0-9._-]+\.(mp3|captions\.json))$/;

export default {
	async fetch(request, env) {
		if (request.method !== "GET" && request.method !== "HEAD") {
			return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
		}
		const key = new URL(request.url).pathname.slice(1);
		if (!KEY.test(key)) return new Response("Not found", { status: 404 });
		const head = await env.AUDIO.head(key);
		if (!head) return new Response("Not found", { status: 404 });

		const headers = new Headers();
		head.writeHttpMetadata(headers);
		headers.set("ETag", head.httpEtag);
		headers.set("Accept-Ranges", "bytes");
		headers.set("X-Content-Type-Options", "nosniff");
		// The manifest changes; every audio file and its captions have their own name and never do.
		headers.set("Cache-Control", key === "audio/latest.json" ? "public, max-age=300" : "public, max-age=31536000, immutable");

		let status = 200;
		let range;
		const wanted = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("Range") ?? "");
		if (wanted && (wanted[1] || wanted[2])) {
			const first = wanted[1] ? Number(wanted[1]) : Math.max(head.size - Number(wanted[2]), 0);
			const last = wanted[1] && wanted[2] ? Math.min(Number(wanted[2]), head.size - 1) : head.size - 1;
			if (first > last || first >= head.size) {
				return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${head.size}` } });
			}
			range = { offset: first, length: last - first + 1 };
			status = 206;
			headers.set("Content-Range", `bytes ${first}-${last}/${head.size}`);
		}
		headers.set("Content-Length", String(range ? range.length : head.size));
		if (request.method === "HEAD") return new Response(null, { status, headers });
		const object = await env.AUDIO.get(key, range ? { range } : undefined);
		return new Response(object.body, { status, headers });
	},
};
