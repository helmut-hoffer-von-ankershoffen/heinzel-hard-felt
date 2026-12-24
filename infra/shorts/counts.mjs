// What happens on the pages of the band's New Year's Eve set, as numbers: one per day, night and kind, nothing about who.
// See README.md and schema.sql. There is no public read: the owner's tool (`hm band stats`) reads the database with his sign-in.
import { asksNotToCount, day, smallText } from "./stats.mjs";

// A link counts with the place where its button stood.
const links = (...places) => places.flatMap((place) => [`link_shared_${place}`, `link_copied_${place}`]);
// "Follow us" was pressed: in the movie and its menu for its night, after the credits for the whole set.
const FOLLOW = ["follow_youtube", "follow_instagram", "follow_soundcloud", "follow_x"];
const WHOLE = new Set(["nights_after_movie", ...FOLLOW, ...links("set", "essay", "bet", "short")]);
const NIGHT = new Set([
	"photo_taken", "photo_saved", "photo_shared",
	"movie_started", "movie_ended", "night_explored", ...FOLLOW,
	...links("night", "essay", "bet", "short", "movie", "photo"),
]);
// Everything that can be counted: night/0 is the whole set, night/1 to night/14 its places.
const COUNTABLE = new Map([["night/0", WHOLE], ...Array.from({ length: 14 }, (_, i) => [`night/${i + 1}`, NIGHT])]);
const MAX_BODY = 100;

// POST body: {"key":"night/8","kind":"photo_taken"}
export async function count(request, env, { reply, limited }) {
	if (await limited(request, env, "count")) return reply(429, "Too many requests", "no-store", { "Retry-After": "60" });
	let data;
	try {
		data = JSON.parse(await smallText(request, MAX_BODY));
	} catch {
		return reply(400, "Bad request");
	}
	if (!COUNTABLE.get(data?.key)?.has(data.kind) || Object.keys(data).length !== 2) return reply(400, "Bad request");
	if (!asksNotToCount(request)) {
		await env.DB.prepare("INSERT INTO counts (day, key, kind, n) VALUES (?1, ?2, ?3, 1) ON CONFLICT (day, key, kind) DO UPDATE SET n = n + 1")
			.bind(day(), data.key, data.kind)
			.run();
	}
	return new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });
}
