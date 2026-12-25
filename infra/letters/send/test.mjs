// The send Worker against a bucket in memory and a mail service that is none: `npm test`. Nothing leaves this machine.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { drainMail, htmlOf } from "./mail.mjs";
import worker, { drain } from "./send.mjs";

const LETTER = "20261129T201500Z-0a1b2c3d";
const LETTER_PATH = `2026/11/29/${LETTER}.json`;
let files, env, asked, answers;

beforeEach(() => {
	files = new Map();
	asked = [];
	answers = [];
	const object = (key) => ({ key, json: async () => JSON.parse(files.get(key)) });
	env = {
		RESEND_API_KEY: "a test, no key",
		FROM_ADDRESS: "Hard Felt <letters@hard-felt.com>",
		LETTERS: {
			list: async ({ prefix, limit = 1000 }) => ({ objects: [...files.keys()].filter((k) => k.startsWith(prefix)).sort().slice(0, limit).map((key) => ({ key })) }),
			head: async (key) => (files.has(key) ? { key } : null),
			get: async (key) => (files.has(key) ? object(key) : null),
			put: async (key, value) => void files.set(key, String(value)),
			delete: async (keys) => [keys].flat().forEach((key) => files.delete(key)),
		},
	};
});

const service = async (url, init = {}) => {
	asked.push({ url, method: init.method || "GET", headers: init.headers, body: init.body ? JSON.parse(init.body) : null });
	const next = answers.shift() ?? { id: "re-1" };
	if (next instanceof Error) throw next;
	return next instanceof Response ? next : Response.json(next);
};
const put = (key, value) => files.set(key, JSON.stringify(value));
const read = (key) => JSON.parse(files.get(key));
const keys = (prefix) => [...files.keys()].filter((key) => key.startsWith(prefix));

const letter = (more = {}) => {
	put(`inbox/${LETTER_PATH}`, {
		from_address: "reader@example.org",
		envelope_from: "reader@example.org",
		subject: "A question",
		message_id: "<one@example.org>",
		auth: { spf: "pass", dmarc: "pass" },
		...more,
	});
	put(`outbox/${LETTER}.json`, { id: LETTER, author: "Token", text: "Thank you for the letter.", card: `ask:letter-${LETTER.toLowerCase()}-0123456789` });
};

test("a reply to a letter goes out once, threaded, as letters@", async () => {
	letter();
	await drain(env, service);
	await drain(env, service);
	assert.equal(asked.length, 1);
	const { body, headers } = asked[0];
	assert.equal(body.from, "Hard Felt <letters@hard-felt.com>");
	assert.deepEqual(body.to, ["reader@example.org"]);
	assert.equal(body.reply_to, "letters@hard-felt.com");
	assert.equal(body.subject, "Re: A question");
	assert.equal(body.headers["In-Reply-To"], "<one@example.org>");
	assert.match(body.text, /^Thank you for the letter\.\n\n--\nThis reply was written by AI in the voice of Token/);
	assert.match(headers["Idempotency-Key"], new RegExp(`^hard-felt-reply-${LETTER}-[0-9a-f]{16}$`));
	assert.equal(read(`replied/${LETTER_PATH}`).status, "replied");
	assert.deepEqual(keys("outbox"), []);
});

test("a letter whose sender is not proven gets no reply; a refused one stays new", async () => {
	letter({ auth: { spf: "fail", dmarc: "fail" } });
	await drain(env, service);
	assert.equal(asked.length, 0);
	assert.equal(read(`outbox-refused/${LETTER}.json`).reason, "sender not authenticated");
	letter();
	answers = [new Response("no", { status: 422 })];
	await drain(env, service);
	assert.match(read(`outbox-refused/${LETTER}.json`).reason, /^send failed: 422/);
	assert.deepEqual(keys("replied/"), []);
});

test("a reply the owner has not approved, or for another letter, never goes", async () => {
	for (const card of [undefined, "", "ask:letter-20261129t201500z-ffffffff-0123456789", `ask:mail-${LETTER.toLowerCase()}-0123456789`]) {
		letter();
		put(`outbox/${LETTER}.json`, { ...read(`outbox/${LETTER}.json`), card });
		await drain(env, service);
		assert.equal(read(`outbox-refused/${LETTER}.json`).reason, "the owner has not approved it");
	}
	assert.equal(asked.length, 0);
	assert.deepEqual(keys("replied/"), []);
});

test("without its key the Worker leaves every reply where it is", async () => {
	letter();
	env.RESEND_API_KEY = "";
	await worker.scheduled({}, env, {});
	assert.deepEqual(keys("outbox/"), [`outbox/${LETTER}.json`]);
});

// --- single mails from hello@ ---

const NOW = new Date("2026-12-25T10:00:00Z");
const later = (hours) => new Date(NOW.getTime() + hours * 3_600_000);
const id = (n) => `20261225T0900${String(n).padStart(2, "0")}Z-0000000${n % 10}`;
const book = (n) => read(`mail/book/${id(n)}.json`);
const queue = (n, more = {}) => {
	const house = more.house ?? `house${n}.example`;
	put(`mail/outbox/${id(n)}.json`, { id: id(n), from: "hard-felt", to: `desk@${house}`, house, subject: "A tip", text: "Hello,\n\nan AI wrote this mail.", after: "", card: `ask:mail-house-${n}-0123456789`, ...more });
};
const posts = () => asked.filter((one) => one.method === "POST");

test("a mail goes out once, from the address it names, in text and in plain HTML", async () => {
	queue(1);
	queue(2, { from: "latent-heinzels", in_reply_to: "<answer@house2.example>" });
	await drainMail(env, service, NOW);
	await drainMail(env, service, later(1));
	const [one, two] = posts();
	assert.equal(posts().length, 2);
	assert.deepEqual([one.body.from, one.body.reply_to, one.body.to], ["Hard Felt <hello@hard-felt.com>", "hello@hard-felt.com", ["desk@house1.example"]]);
	assert.deepEqual([two.body.from, two.body.reply_to], ["Latent Heinzels <hello@latent-heinzels.com>", "hello@latent-heinzels.com"]);
	assert.equal(two.body.headers["In-Reply-To"], "<answer@house2.example>");
	assert.match(one.body.html, /<p>Hello,<\/p>\n<p>an AI wrote this mail\.<\/p>/);
	assert.equal(one.headers["Idempotency-Key"], `hello-mail-${id(1)}`);
	assert.deepEqual([book(1).status, book(1).provider_id, book(1).day], ["sent", "re-1", "2026-12-25"]);
	assert.deepEqual(keys("mail/outbox/"), []);
});

test("no clear answer: the same key again, and never after 23 hours", async () => {
	queue(1);
	answers = [new Error("connection lost"), new Response("later", { status: 503 }), new Response("busy", { status: 429 })];
	for (const hour of [0, 1, 2]) await drainMail(env, service, later(hour));
	assert.equal(book(1).status, "trying");
	assert.equal(new Set(posts().map((one) => one.headers["Idempotency-Key"])).size, 1);
	assert.equal(new Set(posts().map((one) => JSON.stringify(one.body))).size, 1);
	await drainMail(env, service, later(23.5));
	assert.equal(posts().length, 3);
	assert.equal(book(1).status, "unknown");
	assert.deepEqual(keys("mail/outbox/"), []);
});

test("a crash after the request does not lose the record or send a second mail", async () => {
	queue(1);
	const store = env.LETTERS.put;
	env.LETTERS.put = async (key, value) => {
		if (String(value).includes('"sent"')) throw new Error("gone");
		return store(key, value);
	};
	await drainMail(env, service, NOW);
	env.LETTERS.put = store;
	assert.equal(book(1).status, "trying");
	await drainMail(env, service, later(0.2));
	assert.equal(book(1).status, "sent");
	assert.equal(new Set(posts().map((one) => one.headers["Idempotency-Key"])).size, 1); // Resend sends one of the two
});

test("a clear no is written down, and the house and the day are free again", async () => {
	queue(1);
	answers = [new Response("the address is not valid", { status: 422 })];
	await drainMail(env, service, NOW);
	assert.deepEqual([book(1).status, book(1).reason], ["refused", "422 the address is not valid"]);
	assert.deepEqual([keys("mail/days/"), keys("mail/house/"), keys("mail/outbox/")], [[], [], []]);
});

test("ten a day; the eleventh waits for the next day of Berlin", async () => {
	for (let n = 1; n <= 11; n++) queue(n);
	await drainMail(env, service, NOW);
	assert.equal(posts().length, 10);
	assert.deepEqual(keys("mail/outbox/"), [`mail/outbox/${id(11)}.json`]);
	await drainMail(env, service, new Date("2026-12-25T23:10:00Z")); // 00:10 in Berlin
	assert.equal(posts().length, 11);
});

test("no second mail to a house that nobody knew of, and none to one that asked for no more", async () => {
	queue(1, { house: "house.example" });
	await drainMail(env, service, NOW);
	queue(2, { house: "house.example" });
	queue(3, { house: "quiet.example" });
	put("mail/stop/quiet.example.json", {});
	await drainMail(env, service, later(1));
	assert.equal(posts().length, 1);
	assert.match(book(2).reason, /a later mail went to this house/);
	assert.match(book(3).reason, /asked for no more/);
	queue(4, { house: "house.example", after: id(1) });
	await drainMail(env, service, later(2));
	assert.equal(book(4).status, "sent");
});

test("our own addresses are no house", async () => {
	for (const n of [1, 2]) queue(n, { to: "hello@latent-heinzels.com", house: "latent-heinzels.com", card: undefined });
	await drainMail(env, service, NOW);
	assert.equal(posts().length, 2);
});

test("what is no proper mail never reaches the service", async () => {
	const wrong = [{ from: "helmut" }, { to: "a@x.example, b@x.example" }, { to: "" }, { house: "other.example", to: "a@x.example" }, { subject: "a\nBcc: b@x.example" }, { text: "Hello." }, { text: "Maize and wine." }, { card: undefined }, { card: "yes" }, { card: "ask:letter-house-0123456789" }];
	wrong.forEach((more, n) => queue(n + 1, more));
	put("mail/outbox/../x.json", { id: "../x" });
	await drainMail(env, service, NOW);
	assert.equal(asked.length, 0);
	wrong.forEach((_, n) => assert.equal(book(n + 1).status, "refused"));
});

test("what the service says later is written down, once and for all", async () => {
	queue(1);
	queue(2);
	answers = [{ id: "a" }, { id: "b" }, { last_event: "sent" }, { last_event: "bounced" }, { last_event: "delivered" }];
	await drainMail(env, service, NOW);
	await drainMail(env, service, later(0.2));
	assert.deepEqual([book(1).delivery, book(2).delivery], ["delivered", "bounced"]);
	assert.deepEqual(keys("mail/watch/"), []);
	assert.equal(asked.length, 5);
});

test("a key that may only send says so, and is asked once", async () => {
	queue(1);
	answers = [{ id: "a" }, new Response("restricted", { status: 401 })];
	await drainMail(env, service, NOW);
	assert.match(book(1).delivery, /may only send/);
	assert.equal(book(1).status, "sent");
	assert.deepEqual(keys("mail/watch/"), []);
});

test("the timer sends the letters first; a mail that breaks keeps none back", async () => {
	letter();
	queue(1);
	const real = globalThis.fetch;
	globalThis.fetch = service;
	const list = env.LETTERS.list;
	env.LETTERS.list = async (words) => {
		if (words.prefix.startsWith("mail/")) throw new Error("broken");
		return list(words);
	};
	await worker.scheduled({}, env, {}).finally(() => (globalThis.fetch = real));
	assert.equal(read(`replied/${LETTER_PATH}`).status, "replied");
});

test("the HTML holds the same words, safe, with its links", () => {
	const html = htmlOf('One <b> & "two"\nsee https://a.example/x?y=1&z=2.\n\nEnd');
	assert.match(html, /One &lt;b&gt; &amp; &quot;two&quot;<br>\nsee <a href="https:\/\/a\.example\/x\?y=1&amp;z=2">/);
	assert.match(html, /<\/a>\.<\/p>\n<p>End<\/p>/);
	assert.doesNotMatch(html, /<img|<script|<style/);
});
