// The filters' Worker and its seed, against an in-memory SQLite standing in for D1: `npm test`.
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";
import worker from "./find.mjs";
import { sql } from "./seed.mjs";

function d1(data) {
	const db = new DatabaseSync(":memory:");
	db.exec(sql(data));
	const prepare = (query, params = []) => ({
		bind: (...values) => prepare(query, values),
		run: () => ({ results: db.prepare(query).all(Object.fromEntries(params.map((v, i) => [`?${i + 1}`, v]))) }),
	});
	return { db, DB: { prepare, batch: async (statements) => statements.map((s) => s.run()) } };
}

const data = {
	version: "v1",
	products: {
		"mug-pip": ["mug", "pip", "hard-felt"],
		"tee-pip": ["tee", "pip", "christmas-special"],
		"mug-band": ["mug", "latent-heinzels"],
		"o'quote": ["mug"],
	},
};
const env = d1(data);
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

test("seeding again replaces what was there, and an empty shop empties it", () => {
	env.db.exec(sql({ version: "v2", products: { "mug-pip": ["mug"] } }));
	assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM filed").get().n, 1);
	env.db.exec(sql({ version: "v3", products: {} }));
	assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM filed").get().n, 0);
});
