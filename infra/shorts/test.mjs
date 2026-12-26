// The likes of Hard Felt's Shorts and of the band's New Year's Eve set, against an in-memory SQLite standing in for D1: `npm test`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { beforeEach, test } from "node:test";
import worker from "./likes.mjs";

const FELT = "https://hard-felt.com";
const BAND = "https://latent-heinzels.com";
let env, allowed, asked, files, rows, columns, days, kept, report;

beforeEach(() => {
	const db = new DatabaseSync(":memory:");
	for (const [table] of readFileSync(new URL("schema.sql", import.meta.url), "utf8").matchAll(/CREATE TABLE IF NOT EXISTS (likes|counts|stats|salt|seen|visitor_keys) [^;]*;/g)) db.exec(table);
	rows = () => db.prepare("SELECT key, kind, n FROM counts ORDER BY key, kind").all().map((row) => Object.values(row).join(" "));
	columns = () => db.prepare("SELECT name FROM pragma_table_info('counts')").all().map((row) => row.name);
	days = () => db.prepare("SELECT DISTINCT day FROM counts").all().map((row) => row.day);
	kept = () => db.prepare("SELECT key, lang, metric, n FROM stats ORDER BY key, metric").all().map((row) => Object.values(row).join(" "));
	report = (view) => {
		for (const [made] of readFileSync(new URL("schema.sql", import.meta.url), "utf8").matchAll(/CREATE VIEW [^;]*;/g)) if (made.includes(`VIEW ${view} `)) db.exec(made);
		return db.prepare(`SELECT json FROM ${view} ORDER BY key`).all().map((row) => JSON.parse(row.json));
	};
	const prepare = (query, params = []) => {
		const bound = () => (params.length ? [Object.fromEntries(params.map((v, i) => [`?${i + 1}`, v]))] : []);
		return {
			bind: (...values) => prepare(query, values),
			all: async () => ({ results: db.prepare(query).all(...bound()) }),
			run: async () => db.prepare(query).run(...bound()),
			first: async () => db.prepare(query).get(...bound()) ?? null,
		};
	};
	allowed = true;
	asked = [];
	env = { DB: { prepare, batch: async (all) => Promise.all(all.map((one) => one.run())) }, LIMIT: { limit: async ({ key }) => (asked.push(key), { success: allowed }) } };
	files = {
		[`${FELT}/shorts/keys.json`]: ["defined/1", "night/1"],
		[`${FELT}/stats-keys.json`]: ["post/a"],
		[`${BAND}/night-keys.json`]: ["night/1", "night/14", "night/8/1-defined", "night/0/2-last-time"],
	};
});
globalThis.fetch = async (url) => (files[url] ? Response.json(files[url]) : new Response("no", { status: 503 }));

const post = (site, key, body = "on", origin = site) =>
	worker.fetch(new Request(`${site}/likes/${key}`, { method: "POST", body, headers: { Origin: origin } }), env);
const read = async (site) => (await (await worker.fetch(new Request(`${site}/likes`), env)).json()).likes;

test("a place and a short film of the set count up and down, never below nothing", async () => {
	assert.deepEqual(await (await post(BAND, "night/14")).json(), { key: "night/14", likes: 1 });
	assert.deepEqual(await (await post(BAND, "night/14")).json(), { key: "night/14", likes: 2 });
	assert.equal((await (await post(BAND, "night/14", "off")).json()).likes, 1);
	assert.equal((await (await post(BAND, "night/8/1-defined")).json()).likes, 1);
	assert.equal((await (await post(BAND, "night/0/2-last-time", "off")).json()).likes, 0);
});

test("the set as a whole has a heart of its own, once the site has published it", async () => {
	files[`${BAND}/night-keys.json`].push("night/0");
	assert.deepEqual(await (await post(BAND, "night/0")).json(), { key: "night/0", likes: 1 });
	assert.deepEqual(await read(BAND), { "night/0": 1 });
	assert.equal((await (await post(BAND, "night/0", "off")).json()).likes, 0);
	assert.equal((await post(FELT, "night/0")).status, 404);
});

test("each site reads its own numbers only", async () => {
	await post(BAND, "night/1");
	await post(FELT, "defined/1");
	assert.deepEqual(await read(BAND), { "night/1": 1 });
	assert.deepEqual(await read(FELT), { "defined/1": 1 });
	assert.deepEqual(await read("https://hard-felt.heinzel.team"), { "defined/1": 1 });
});

test("only the keys the set has published", async () => {
	for (const key of ["night/2", "night/8/9-not-there", "night/99", "night/0", "night/00", "night/08", "night/15", "night/15/1-defined", "night/8/", "night/8/1-Defined", "night/8/1-defined/x", "night/", "night/8/a", "defined"]) {
		assert.equal((await post(BAND, key)).status, 404, key);
	}
	assert.deepEqual(await read(BAND), {});
	files[`${BAND}/night-keys.json`] = null;
	assert.equal((await post(BAND, "night/1")).status, 404);
});

test("a page can only count for its own site", async () => {
	assert.equal((await post(BAND, "night/1", "on", FELT)).status, 403);
	assert.equal((await post(BAND, "night/1", "on", "https://example.com")).status, 403);
	assert.equal((await post(FELT, "night/1")).status, 404);
	assert.equal((await post(BAND, "defined/1")).status, 404);
	assert.equal((await post(FELT, "defined/1", "on", BAND)).status, 403);
	assert.equal((await post(FELT, "defined/1")).status, 200);
	assert.equal((await post(FELT, "defined/1", "on", "https://hard-felt.heinzel.team")).status, 200);
});

test("the limits against abuse hold for the set, too", async () => {
	assert.equal((await post(BAND, "night/1", "x")).status, 400);
	assert.equal((await post(BAND, "night/1", "on and on")).status, 400);
	assert.equal((await worker.fetch(new Request(`${BAND}/likes/night/1`), env)).status, 405);
	assert.equal((await worker.fetch(new Request(`${BAND}/likes`, { method: "POST", body: "on" }), env)).status, 405);
	allowed = false;
	assert.equal((await post(BAND, "night/1")).status, 429);
	assert.deepEqual(await read(BAND), {});
});

const PHONE = { "User-Agent": "Mozilla/5.0 (iPhone)", "CF-Connecting-IP": "192.0.2.7" };
const tell = (body, more = {}, site = BAND) =>
	worker.fetch(new Request(`${site}/count`, { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body), headers: { Origin: BAND, ...PHONE, ...more } }), env);

test("what happens in the set counts up, by night and kind and day, and nothing else is kept", async () => {
	const answer = await tell({ key: "night/8", kind: "photo_taken" });
	assert.equal(answer.status, 204);
	assert.equal(await answer.text(), "");
	assert.equal(answer.headers.get("Set-Cookie"), null);
	await tell({ key: "night/8", kind: "photo_taken" });
	await tell({ key: "night/8", kind: "link_shared_essay" });
	await tell({ key: "night/0", kind: "link_copied_set" });
	await tell({ key: "night/0", kind: "nights_after_movie" });
	await tell({ key: "night/0", kind: "follow_instagram" });
	await tell({ key: "night/8", kind: "follow_youtube" });
	await tell({ key: "night/8", kind: "follow_x" });
	assert.deepEqual(rows(), ["night/0 follow_instagram 1", "night/0 link_copied_set 1", "night/0 nights_after_movie 1", "night/8 follow_x 1", "night/8 follow_youtube 1", "night/8 link_shared_essay 1", "night/8 photo_taken 2"]);
	assert.deepEqual(columns(), ["day", "key", "kind", "n"]);
	assert.deepEqual(days(), [new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(new Date())]);
	assert.equal(asked.length, 8);
	assert.ok(asked.every((key) => /^[0-9a-f]{64}$/.test(key))); // the limiter sees a hash, never an address
});

test("only what is on the list", async () => {
	for (const body of ["", "x", "null", "[]", '"night/8"', { key: "night/8" }, { key: "night/15", kind: "photo_taken" }, { key: "night/08", kind: "photo_taken" }, { key: "defined/1", kind: "photo_taken" },
		{ key: "night/8", kind: "photo" }, { key: "night/8", kind: "constructor" }, { key: "constructor", kind: "photo_taken" }, { key: ["night/8"], kind: "photo_taken" }, { key: "night/0", kind: "photo_taken" }, { key: "night/8", kind: "link_shared_set" }, { key: "night/8", kind: "nights_after_movie" },
		{ key: "night/8", kind: "photo_taken", who: "me" }, { key: "night/8", kind: "photo_taken" + "x".repeat(100) }]) {
		assert.equal((await tell(body)).status, 400, JSON.stringify(body));
	}
	assert.deepEqual(rows(), []);
});

test("the counts have no public read, belong to the band's pages, and hold against a flood", async () => {
	assert.equal((await worker.fetch(new Request(`${BAND}/count`, { headers: PHONE }), env)).status, 405);
	assert.equal((await tell({ key: "night/8", kind: "photo_taken" }, { Origin: FELT })).status, 403);
	assert.equal((await tell({ key: "night/8", kind: "photo_taken" }, {}, FELT)).status, 404);
	allowed = false;
	assert.equal((await tell({ key: "night/8", kind: "photo_taken" })).status, 429);
	assert.deepEqual(rows(), []);
	await post(FELT, "defined/1");
	assert.deepEqual(await read(BAND), {});
});

test("who asks not to be counted is not, and neither are programs", async () => {
	for (const more of [{ DNT: "1" }, { "Sec-GPC": "1" }, { "User-Agent": "Googlebot/2.1" }, { "User-Agent": "" }]) {
		assert.equal((await tell({ key: "night/8", kind: "movie_started" }, more)).status, 204);
	}
	assert.deepEqual(rows(), []);
});

const collected = (events, more = {}) =>
	worker.fetch(new Request(`${FELT}/stats`, { method: "POST", body: JSON.stringify({ v: 1, lang: "en", events, ...more }), headers: { Origin: FELT, ...PHONE } }), env);

test("from reader to friend: the steps count for the article, and once more for where the visit came from", async () => {
	assert.equal((await collected([["post/a", "view"], ["post/a", "read_25"], ["post/a", "read_50"], ["post/a", "friend_open"], ["post/a", "friend_open_foot_hover"], ["post/a", "friend_press"], ["post/a", "friend_newsletter_foot"]], { from: "instagram" })).status, 204);
	assert.deepEqual(kept(), [
		"post/a en friend_newsletter_foot 1", "post/a en friend_open 1", "post/a en friend_open_foot_hover 1", "post/a en friend_press 1",
		"post/a en from_instagram_friend_newsletter 1", "post/a en from_instagram_friend_open 1", "post/a en from_instagram_friend_press 1", "post/a en from_instagram_read_50 1", "post/a en from_instagram_view 1",
		"post/a en read_25 1", "post/a en read_50 1", "post/a en view 1",
	]);
	const [row] = report("report_friends");
	assert.equal(row.counts.from_instagram_view, 1);
	assert.equal(row.counts.view, undefined); // in report_articles, as before
	assert.deepEqual(report("report_articles").map((one) => [one.key, one.views, one.shares]), [["post/a", 1, 0]]);
});

test("a page that is no article counts under its first folder, and never as a Short", async () => {
	await collected([["page/home", "page_view"], ["page/home", "friend_instagram_foot"], ["page/nobody-knows", "page_view"], ["page/home", "view"], ["page/../x", "page_view"], ["page/home", "read_50"]], { from: "direct" });
	assert.deepEqual(kept(), [
		"page/home en friend_instagram_foot 1", "page/home en from_direct_friend_instagram 1", "page/home en from_direct_page_view 1", "page/home en page_view 1",
		"page/other en from_direct_page_view 1", "page/other en page_view 1",
	]);
	assert.deepEqual(report("report_shorts"), []);
});

test("an origin is one of the known words or nothing, and an unknown step is dropped", async () => {
	for (const from of ["https://example.com/who", "Instagram", 7, null, undefined]) await collected([["post/a", "view"], ["post/a", "page_view"], ["post/a", "friend_nobody_foot"], ["post/b", "view"]], { from });
	assert.deepEqual(kept(), ["post/a en view 5"]);
	await collected([["defined/1", "view"], ["shop", "shop_click"]], { from: "x" });
	assert.deepEqual(kept(), ["defined/1 en from_x_view 1", "defined/1 en view 1", "post/a en view 5", "shop en shop_click 1"]);
	await collected([["post/a", "view"]], { from: "soundcloud" });
	assert.ok(kept().includes("post/a en from_soundcloud_view 1"));
	await collected([["page/home", "page_view"]], { from: "qr" }); // a code in one of our films
	assert.ok(kept().includes("page/home en from_qr_page_view 1"));
});

test("an article has a heart like a Short, once the site has published it, and only from its own pages", async () => {
	assert.deepEqual(await (await post(FELT, "post/a")).json(), { key: "post/a", likes: 1 });
	assert.deepEqual(await (await post(FELT, "post/a")).json(), { key: "post/a", likes: 2 });
	assert.equal((await (await post(FELT, "post/a", "off")).json()).likes, 1);
	await post(FELT, "defined/1");
	assert.deepEqual(await read(FELT), { "defined/1": 1, "post/a": 1 });
	assert.deepEqual(await read(BAND), {});
	for (const key of ["post/b", "post/", "post/1", "post/A", "post/a/1", "post/a-", "page/home"]) assert.equal((await post(FELT, key)).status, 404, key);
	assert.equal((await post(BAND, "post/a")).status, 404);
	assert.equal((await post(FELT, "post/a", "on", BAND)).status, 403);
	allowed = false;
	assert.equal((await post(FELT, "post/a")).status, 429);
});

test("a heart is a step of the way, and the menu it opens says so", async () => {
	await collected([["post/a", "friend_heart"], ["post/a", "friend_open"], ["post/a", "friend_open_foot_heart"]], { from: "x" });
	assert.deepEqual(kept(), ["post/a en friend_heart 1", "post/a en friend_open 1", "post/a en friend_open_foot_heart 1", "post/a en from_x_friend_heart 1", "post/a en from_x_friend_open 1"]);
});

test("a Short has the same way, and X is one more", async () => {
	await collected([["defined/1", "complete"], ["defined/1", "friend_open"], ["defined/1", "friend_open_short_press"], ["defined/1", "friend_press"], ["defined/1", "friend_x_short"], ["defined/1", "friend_card"], ["defined/1", "friend_x_nowhere"]], { from: "instagram" });
	await collected([["post/a", "friend_newsletter_top"], ["post/a", "friend_share_top"]]);
	assert.deepEqual(kept(), [
		"defined/1 en complete 1", "defined/1 en friend_card 1", "defined/1 en friend_open 1", "defined/1 en friend_open_short_press 1", "defined/1 en friend_press 1", "defined/1 en friend_x_short 1",
		"defined/1 en from_instagram_complete 1", "defined/1 en from_instagram_friend_open 1", "defined/1 en from_instagram_friend_press 1", "defined/1 en from_instagram_friend_x 1",
		"post/a en friend_newsletter_top 1", "post/a en friend_share_top 1",
	]);
	assert.equal(report("report_shorts")[0].completes, 1);
});

test("that a Heinzel pointed is a mark beside the press, for the page and never a second press", async () => {
	await collected([["post/a", "friend_pointed"], ["post/a", "friend_pointed_letter"], ["post/a", "friend_press"], ["post/a", "friend_press_pointed"], ["post/a", "friend_newsletter_end"], ["post/a", "friend_pointed_moon"]], { from: "x" });
	assert.deepEqual(kept(), [
		"post/a en friend_newsletter_end 1", "post/a en friend_pointed 1", "post/a en friend_pointed_letter 1", "post/a en friend_press 1", "post/a en friend_press_pointed 1",
		"post/a en from_x_friend_newsletter 1", "post/a en from_x_friend_press 1",
	]);
});
