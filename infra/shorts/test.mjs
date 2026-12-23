// The likes of Hard Felt's Shorts and of the band's New Year's Eve set, against an in-memory SQLite standing in for D1: `npm test`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { beforeEach, test } from "node:test";
import worker from "./likes.mjs";

const FELT = "https://hard-felt.com";
const BAND = "https://latent-heinzels.com";
let env, allowed, files;

beforeEach(() => {
	const db = new DatabaseSync(":memory:");
	db.exec(readFileSync(new URL("schema.sql", import.meta.url), "utf8").match(/CREATE TABLE IF NOT EXISTS likes [^;]*;/)[0]);
	const prepare = (query, params = []) => {
		const bound = () => (params.length ? [Object.fromEntries(params.map((v, i) => [`?${i + 1}`, v]))] : []);
		return {
			bind: (...values) => prepare(query, values),
			all: async () => ({ results: db.prepare(query).all(...bound()) }),
			first: async () => db.prepare(query).get(...bound()) ?? null,
		};
	};
	allowed = true;
	env = { DB: { prepare }, LIMIT: { limit: async () => ({ success: allowed }) } };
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

test("each site reads its own numbers only", async () => {
	await post(BAND, "night/1");
	await post(FELT, "defined/1");
	assert.deepEqual(await read(BAND), { "night/1": 1 });
	assert.deepEqual(await read(FELT), { "defined/1": 1 });
	assert.deepEqual(await read("https://hard-felt.heinzel.team"), { "defined/1": 1 });
});

test("only the keys the set has published", async () => {
	for (const key of ["night/2", "night/8/9-not-there", "night/99", "night/0", "night/15/1-defined", "night/8/", "night/8/1-Defined", "night/8/1-defined/x", "night/", "night/8/a", "defined"]) {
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
