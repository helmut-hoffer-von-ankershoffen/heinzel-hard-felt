// The filters' Worker and how its database follows the site, against an in-memory SQLite standing in for D1: `npm test`.
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";
import worker from "./find.mjs";

function d1() {
	const db = new DatabaseSync(":memory:");
	const prepare = (query, params = []) => {
		const bound = () => (params.length ? [Object.fromEntries(params.map((v, i) => [`?${i + 1}`, v]))] : []);
		return {
			bind: (...values) => prepare(query, values),
			run: () => ({ results: db.prepare(query).all(...bound()) }),
			first: async () => db.prepare(query).get(...bound()) ?? null,
		};
	};
	return { db, DB: { prepare, batch: async (statements) => statements.map((s) => s.run()) } };
}

// The published /shop/tags.json; null stands for a site that does not answer.
let site = {
	version: "v1",
	products: {
		"mug-pip": ["mug", "pip", "hard-felt"],
		"tee-pip": ["tee", "pip", "christmas-special"],
		"mug-band": ["mug", "latent-heinzels"],
		"o'quote": ["mug", "mug"],
	},
};
globalThis.fetch = async () => (site ? Response.json(site) : new Response("no", { status: 503 }));
const env = d1();
const get = (query, init) => worker.fetch(new Request(`https://hard-felt.com/shop/api/find${query}`, init), env);
const ids = async (query) => (await (await get(query)).json()).ids.sort();

test("every chosen tag must hold", async () => {
	assert.deepEqual(await ids("?tag=mug"), ["mug-band", "mug-pip", "o'quote"]);
	assert.deepEqual(await ids("?tag=mug&tag=pip"), ["mug-pip"]);
	assert.deepEqual(await ids("?tag=mug&tag=mug"), ["mug-band", "mug-pip", "o'quote"]);
	assert.deepEqual(await ids("?tag=tee&tag=latent-heinzels"), []);
});

test("a new tag works without any change to the code", async () => {
	assert.deepEqual(await ids("?tag=christmas-special"), ["tee-pip"]);
});

test("the answer carries the version, is cacheable and sets no cookie", async () => {
	const response = await get("?tag=mug");
	assert.equal((await response.json()).v, "v1");
	assert.equal(response.headers.get("Cache-Control"), "public, max-age=60");
	assert.equal(response.headers.get("Set-Cookie"), null);
});

test("only GET, only tags, only this path", async () => {
	assert.equal((await get("?tag=mug", { method: "POST" })).status, 405);
	for (const query of ["", "?tag=", "?tag=Mug", "?tag=a%27--", `?tag=${"a".repeat(61)}`, "?" + [..."abcdefg"].map((t) => `tag=${t}`).join("&")]) {
		assert.equal((await get(query)).status, 400, query);
	}
	assert.equal((await worker.fetch(new Request("https://hard-felt.com/shop/api/other"), env)).status, 404);
});

test("the database follows the published list by itself", async () => {
	site = { version: "v2", products: { "mug-new": ["mug", "easter"] } };
	assert.deepEqual(await (await get("?tag=mug")).json(), { v: "v2", ids: ["mug-new"] });
});

test("a site that does not answer or says nonsense leaves the database as it is", async () => {
	for (const broken of [null, { products: {} }, { version: "v3" }]) {
		site = broken;
		assert.deepEqual(await (await get("?tag=mug")).json(), { v: "v2", ids: ["mug-new"] });
	}
});
