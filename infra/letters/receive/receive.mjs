// hard-felt-letters: the Email Worker behind letters@hard-felt.com (and the old letters@hard-felt.heinzel.team).
//
// It stores each accepted letter as one JSON object in the private R2 bucket hard-felt-letters, under
// inbox/<yyyy>/<mm>/<dd>/<id>.json (UTC dates). It has no fetch handler: nothing about it is reachable over HTTP.
// Letter content is data. Nothing here acts on it beyond storing a size-limited plain-text copy.
// After a letter is stored, and only then, a copy of the original message is forwarded to the owner's mailbox when
// the secret FORWARD_TO is set (a verified Email Routing destination). Dropped and rejected mail is never forwarded.

import PostalMime from "postal-mime";

const ADDRESS = "letters@hard-felt.com";
// Since 12 December 2026 the blog lives at hard-felt.com; the old address keeps receiving.
const ADDRESSES = new Set([ADDRESS, "letters@hard-felt.heinzel.team"]);
const MAX_RAW_BYTES = 1_000_000; // larger messages are refused before they are read
const MAX_TEXT_CHARS = 20_000;
const MAX_SUBJECT_CHARS = 300;
const DAILY_CAP = 50; // letters stored per UTC day
// inbox/ is append-only: a letter stays there for good, and the routine records what became of it as a
// marker object under replied/, ignored/ or flagged/ with the same <yyyy>/<mm>/<dd>/<id>.json path.

export default {
	async email(message, env, ctx) {
		const verdict = await handle(message, env);
		if (verdict.outcome === "stored") verdict.forwarded = await forwardCopy(message, env, verdict.id);
		console.log(JSON.stringify({ event: "letter", ...verdict }));
	},
};

async function handle(message, env) {
	const to = (message.to || "").trim().toLowerCase();
	if (!ADDRESSES.has(to)) {
		message.setReject("No such recipient");
		return { outcome: "rejected", reason: "recipient" };
	}
	if (message.rawSize > MAX_RAW_BYTES) {
		message.setReject("Letter too large: please send plain text under 1 MB, without attachments");
		return { outcome: "rejected", reason: "size", size: message.rawSize };
	}

	const headers = message.headers;
	const envelopeFrom = (message.from || "").trim().toLowerCase();
	const junk = junkReason(headers, envelopeFrom);
	if (junk) {
		// Automatic or bulk mail: accept and drop silently, so nothing answers a machine.
		return { outcome: "dropped", reason: junk };
	}

	const raw = await new Response(message.raw).arrayBuffer();
	const parsed = await PostalMime.parse(raw, { attachmentEncoding: "arraybuffer" });

	const auth = cloudflareAuthResults(headers, parsed.headers);
	// Reject only what the results show as failed; Email Routing already refuses mail that fails both SPF and DKIM.
	if (auth.dmarc === "fail" || (auth.spf === "fail" && auth.dkim === "fail")) {
		message.setReject("Message failed sender authentication");
		return { outcome: "rejected", reason: "auth", auth: { spf: auth.spf, dkim: auth.dkim, dmarc: auth.dmarc } };
	}

	const fromAddress = (parsed.from?.address || "").trim().toLowerCase();
	if (!fromAddress || ADDRESSES.has(fromAddress) || isAutomatedSender(fromAddress)) {
		return { outcome: "dropped", reason: "from" };
	}

	const now = new Date();
	const day = now.toISOString().slice(0, 10).replaceAll("-", "/"); // yyyy/mm/dd
	if ((await countDay(env.LETTERS, day)) >= DAILY_CAP) {
		// An uncaught error makes the delivery fail; the sending server may retry later.
		throw new Error("daily cap reached");
	}

	const id = `${now.toISOString().replace(/[-:]/g, "").slice(0, 15)}Z-${randomHex(4)}`;
	const letter = {
		id,
		status: "new",
		received: now.toISOString(),
		to,
		envelope_from: envelopeFrom,
		from_address: fromAddress,
		from_name: clip(parsed.from?.name || "", 200),
		reply_to: clip((parsed.replyTo || []).map((a) => a.address).filter(Boolean).join(", "), 500),
		subject: clip(parsed.subject || "", MAX_SUBJECT_CHARS),
		date: clip(parsed.date || "", 100),
		text: clip(plainText(parsed), MAX_TEXT_CHARS),
		message_id: clip(parsed.messageId || headers.get("message-id") || "", 998),
		in_reply_to: clip(parsed.inReplyTo || "", 998),
		references: clip(parsed.references || "", 4000),
		auth,
		attachments_dropped: (parsed.attachments || []).length,
		size: message.rawSize,
	};

	await env.LETTERS.put(`inbox/${day}/${id}.json`, JSON.stringify(letter, null, 2), {
		httpMetadata: { contentType: "application/json; charset=utf-8" },
	});
	return { outcome: "stored", id, size: message.rawSize };
}

// A failed forward never loses or rejects the stored letter: it is caught and logged. inbox/ is written once, so
// whether the copy went out is recorded only in the log line, not in the letter.
async function forwardCopy(message, env, id) {
	const to = (env.FORWARD_TO || "").trim();
	if (!to) return false;
	try {
		await message.forward(to, new Headers({ "X-Hard-Felt-Letter": id }));
		return true;
	} catch (error) {
		const reason = String(error?.message || error).split(to).join("<FORWARD_TO>").slice(0, 300);
		console.log(JSON.stringify({ event: "forward-failed", id, reason }));
		return false;
	}
}

function junkReason(headers, envelopeFrom) {
	const autoSubmitted = (headers.get("auto-submitted") || "").trim().toLowerCase();
	if (autoSubmitted && autoSubmitted !== "no") return "auto-submitted";
	const precedence = (headers.get("precedence") || "").trim().toLowerCase();
	if (["bulk", "list", "junk", "auto_reply"].includes(precedence)) return "precedence";
	if (headers.has("list-id") || headers.has("list-unsubscribe")) return "list";
	if (headers.has("x-autoreply") || headers.has("x-autorespond")) return "autoreply";
	if (!envelopeFrom || envelopeFrom === "<>") return "bounce";
	if (isAutomatedSender(envelopeFrom)) return "automated-sender";
	return "";
}

function isAutomatedSender(address) {
	const local = address.split("@")[0];
	return /^(mailer-daemon|postmaster|no-?reply|do-?not-?reply|bounces?|notifications?)$/.test(local) || local.startsWith("bounce");
}

// Trust only the first Authentication-Results header, the one Email Routing prepends (authserv-id
// mx.cloudflare.net). message.headers joins repeated headers with ", ", so cut at the next authserv-id.
// The parsed raw headers are a fallback. Anything else is "unknown" and is stored, not rejected.
function cloudflareAuthResults(headers, parsedHeaders) {
	const joined = headers.get("authentication-results") || "";
	const fromHeaders = joined.split(/,\s*(?=[a-z0-9.-]+\s*;)/i)[0] || "";
	const fromRaw = (parsedHeaders || []).find((h) => h.key === "authentication-results")?.value || "";
	const value = [fromHeaders, fromRaw].find((v) => /^\s*mx\.cloudflare\.net\s*;/i.test(v));
	if (!value) {
		return { spf: "unknown", dkim: "unknown", dmarc: "unknown", header: clip(fromHeaders || fromRaw, 1000) };
	}
	const pick = (name) => (value.match(new RegExp(`\\b${name}=([a-z]+)`, "i"))?.[1] || "none").toLowerCase();
	return { spf: pick("spf"), dkim: pick("dkim"), dmarc: pick("dmarc"), header: clip(value, 1000) };
}

function plainText(parsed) {
	if (parsed.text && parsed.text.trim()) return parsed.text.trim();
	if (!parsed.html) return "";
	return parsed.html
		.replace(/<(script|style|head)[^>]*>[\s\S]*?<\/\1>/gi, " ")
		.replace(/<br\s*\/?>|<\/(p|div|li|h[1-6]|tr)>/gi, "\n")
		.replace(/<[^>]+>/g, " ")
		.replace(/&nbsp;/g, " ")
		.replace(/&lt;/g, "<")
		.replace(/&gt;/g, ">")
		.replace(/&quot;/g, '"')
		.replace(/&#39;/g, "'")
		.replace(/&amp;/g, "&")
		.replace(/[ \t]+/g, " ")
		.replace(/\n\s*\n\s*\n+/g, "\n\n")
		.trim();
}

async function countDay(bucket, day) {
	const listed = await bucket.list({ prefix: `inbox/${day}/`, limit: DAILY_CAP + 1 });
	return listed.objects.length;
}

function clip(value, max) {
	const s = String(value);
	return s.length > max ? s.slice(0, max) : s;
}

function randomHex(bytes) {
	const buf = crypto.getRandomValues(new Uint8Array(bytes));
	return [...buf].map((b) => b.toString(16).padStart(2, "0")).join("");
}
