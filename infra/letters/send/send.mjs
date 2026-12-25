// hard-felt-letters-send: sends the daily routine's replies to letters through Resend's HTTP API.
//
// Deployed since 29 November 2026. It needs the secret RESEND_API_KEY (a Resend key restricted to sending); without it
// the Worker sends nothing and leaves every queued reply where it is (see ../README.md, "Replies").
//
// No fetch handler: a cron trigger drains outbox/<id>.json, which letters.py writes with the cf CLI. Each reply goes
// only to the letter's authenticated From address, threaded with In-Reply-To and References, as plain text with the
// AI footer, from FROM_ADDRESS with Reply-To letters@hard-felt.com. Hard limits: one reply per letter (no
// replied/, ignored/ or flagged/ marker may exist yet) and 30 replies per UTC day. inbox/ is never changed.

// The same timer then sends the team's single mails from hello@ (mail.mjs); they share the key and the bucket, no more.

import { drainMail } from "./mail.mjs";

const ADDRESS = "letters@hard-felt.com";
// The apex heinzel.team is the domain the current key may send for. Once a key for hard-felt.com (verified in
// Resend) is the secret, FROM_ADDRESS becomes "Hard Felt <letters@hard-felt.com>".
const DEFAULT_FROM = "Hard Felt <letters@hard-felt.com>";
const RESEND_URL = "https://api.resend.com/emails";
const DAILY_REPLIES = 30;
const MAX_WORDS = 120;
const OUTCOMES = ["replied/", "ignored/", "flagged/"];
const FOOTER = [
	"--",
	"This reply was written by AI in the voice of {author}, a fictional character of Hard Felt,",
	"an experimental self-driving blog: https://hard-felt.com",
	"Letters may be quoted on the blog without the sender's name unless they say otherwise.",
].join("\n");

export default {
	async scheduled(controller, env, ctx) {
		await drain(env);
		// After the letters and apart from them: whatever goes wrong here never keeps a reply back.
		if (String(env.RESEND_API_KEY || "").trim()) {
			await drainMail(env).catch((error) => console.log(JSON.stringify({ event: "mail", outcome: `error: ${error?.name}` })));
		}
	},
};

export async function drain(env, fetcher = fetch) {
	if (!String(env.RESEND_API_KEY || "").trim()) {
		// Refuse before touching the bucket: queued replies stay queued until the key is set.
		console.log(JSON.stringify({ event: "reply", outcome: "off", reason: "RESEND_API_KEY is not set" }));
		return;
	}
	const listed = await env.LETTERS.list({ prefix: "outbox/", limit: 50 });
	for (const object of listed.objects) {
		const result = await sendOne(env, object.key, fetcher).catch((error) => ({ outcome: "error", error: String(error) }));
		console.log(JSON.stringify({ event: "reply", key: object.key, ...result }));
	}
}

async function sendOne(env, outboxKey, fetcher) {
	const id = outboxKey.slice("outbox/".length).replace(/\.json$/, "");
	const match = id.match(/^(\d{4})(\d{2})(\d{2})T\d{6}Z-[0-9a-f]{8}$/);
	if (!match) return refuse(env, outboxKey, "bad id");
	const path = `${match[1]}/${match[2]}/${match[3]}/${id}.json`;

	for (const prefix of OUTCOMES) {
		if (await env.LETTERS.head(prefix + path)) return refuse(env, outboxKey, `already ${prefix.slice(0, -1)}`);
	}
	const letterObject = await env.LETTERS.get(`inbox/${path}`);
	if (!letterObject) return refuse(env, outboxKey, "no such letter");
	const letter = await letterObject.json();
	// Reply only to an authenticated From address, so a forged letter cannot aim a reply at someone else.
	const domain = (address) => String(address || "").split("@").pop().toLowerCase();
	const aligned = letter.auth?.spf === "pass" && domain(letter.envelope_from) === domain(letter.from_address);
	if (letter.auth?.dmarc !== "pass" && !aligned) return refuse(env, outboxKey, "sender not authenticated");

	const reply = await (await env.LETTERS.get(outboxKey)).json();
	const body = String(reply.text || "").trim();
	const author = String(reply.author || "").trim();
	const words = body.split(/\s+/).filter(Boolean).length;
	if (!body || words > MAX_WORDS || !/^[A-Za-z][A-Za-z .'-]{0,40}$/.test(author)) {
		return refuse(env, outboxKey, "invalid reply");
	}
	// Since 25 December 2026 the owner approves every reply before it goes; the reply names the card he answered.
	if (!String(reply.card || "").startsWith(`ask:letter-${id.toLowerCase()}-`)) return refuse(env, outboxKey, "the owner has not approved it");

	const today = new Date().toISOString().slice(0, 10).replaceAll("-", "/");
	const sentToday = await env.LETTERS.list({ prefix: `sent-days/${today}/`, limit: DAILY_REPLIES + 1 });
	if (sentToday.objects.length >= DAILY_REPLIES) return { outcome: "deferred", reason: "daily limit" };

	const subject = /^re:/i.test(letter.subject) ? letter.subject : `Re: ${letter.subject || "your letter"}`;
	const headers = { "Auto-Submitted": "auto-replied" };
	if (letter.message_id) {
		headers["In-Reply-To"] = letter.message_id;
		headers["References"] = [letter.references, letter.message_id].filter(Boolean).join(" ").trim();
	}

	// Record first, then send: a crash in between loses one reply rather than sending it twice. A send that
	// fails takes the record back, so the letter is new again and the failure is kept.
	const sent = new Date().toISOString();
	const repliedKey = `replied/${path}`;
	const dayKey = `sent-days/${today}/${id}`;
	await env.LETTERS.put(repliedKey, JSON.stringify({ id, status: "replied", author, text: body, sent }, null, 2), {
		httpMetadata: { contentType: "application/json; charset=utf-8" },
	});
	await env.LETTERS.put(dayKey, "");
	let failure = "";
	try {
		const response = await fetcher(RESEND_URL, {
			method: "POST",
			headers: {
				Authorization: `Bearer ${env.RESEND_API_KEY.trim()}`,
				"Content-Type": "application/json",
				// Resend sends a retried request with the same key only once (within 24 hours). The key covers the
				// letter and the reply's text, so a corrected reply queued after a refusal is not blocked by it.
				"Idempotency-Key": await idempotencyKey(id, author, body),
			},
			body: JSON.stringify({
				from: String(env.FROM_ADDRESS || "").trim() || DEFAULT_FROM,
				to: [letter.from_address],
				reply_to: ADDRESS,
				subject: subject.slice(0, 300),
				text: `${body}\n\n${FOOTER.replace("{author}", author)}\n`,
				headers,
			}),
		});
		if (!response.ok) {
			const detail = await response.text().catch(() => "");
			failure = `${response.status} ${detail.slice(0, 300)}`;
		}
	} catch (error) {
		failure = String(error?.message || error).slice(0, 300);
	}
	if (failure) {
		await env.LETTERS.delete([repliedKey, dayKey]);
		return refuse(env, outboxKey, `send failed: ${failure}`);
	}
	await env.LETTERS.delete(outboxKey);
	return { outcome: "sent", id };
}

async function idempotencyKey(id, author, body) {
	const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${author}\n${body}`));
	const hex = [...new Uint8Array(digest)].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
	return `hard-felt-reply-${id}-${hex}`;
}

async function refuse(env, outboxKey, reason) {
	await env.LETTERS.put(outboxKey.replace(/^outbox\//, "outbox-refused/"), JSON.stringify({ reason, at: new Date().toISOString() }));
	await env.LETTERS.delete(outboxKey);
	return { outcome: "refused", reason };
}
