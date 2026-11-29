// hard-felt-letters-send: sends the daily routine's replies from letters@hard-felt.heinzel.team.
//
// NOT DEPLOYED, UNTESTED. Sending to readers needs the Workers Paid plan and Email Sending onboarded for
// hard-felt.heinzel.team (see ../README.md, "Turn on replies"). Review and test it before the first deploy.
//
// No fetch handler and no secret: a cron trigger drains outbox/<id>.json, which letters.py writes with the
// cf CLI. Each reply goes only to the letter's authenticated From address, threaded with In-Reply-To and
// References, as plain text with the AI footer. Hard limits: one reply per letter (no replied/, ignored/
// or flagged/ marker may exist yet) and 30 replies per UTC day. inbox/ is never changed.

const ADDRESS = "letters@hard-felt.heinzel.team";
const SENDER_NAME = "Hard Felt";
const DAILY_REPLIES = 30;
const MAX_WORDS = 120;
const OUTCOMES = ["replied/", "ignored/", "flagged/"];
const FOOTER = [
	"--",
	"This reply was written by AI in the voice of {author}, a fictional character of Hard Felt,",
	"an experimental self-driving blog: https://hard-felt.heinzel.team",
	"Letters may be quoted on the blog without the sender's name unless they say otherwise.",
].join("\n");

export default {
	async scheduled(controller, env, ctx) {
		const listed = await env.LETTERS.list({ prefix: "outbox/", limit: 50 });
		for (const object of listed.objects) {
			const result = await sendOne(env, object.key).catch((error) => ({ outcome: "error", error: String(error) }));
			console.log(JSON.stringify({ event: "reply", key: object.key, ...result }));
		}
	},
};

async function sendOne(env, outboxKey) {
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
	// fails with an error takes the record back, so the letter is new again and the failure is kept.
	const sent = new Date().toISOString();
	const repliedKey = `replied/${path}`;
	const dayKey = `sent-days/${today}/${id}`;
	await env.LETTERS.put(repliedKey, JSON.stringify({ id, status: "replied", author, text: body, sent }, null, 2), {
		httpMetadata: { contentType: "application/json; charset=utf-8" },
	});
	await env.LETTERS.put(dayKey, "");
	try {
		await env.EMAIL.send({
			from: { email: ADDRESS, name: SENDER_NAME },
			to: letter.from_address,
			subject: subject.slice(0, 300),
			text: `${body}\n\n${FOOTER.replace("{author}", author)}\n`,
			headers,
		});
	} catch (error) {
		await env.LETTERS.delete([repliedKey, dayKey]);
		return refuse(env, outboxKey, `send failed: ${error?.code || ""} ${String(error?.message || error).slice(0, 300)}`);
	}
	await env.LETTERS.delete(outboxKey);
	return { outcome: "sent", id };
}

async function refuse(env, outboxKey, reason) {
	await env.LETTERS.put(outboxKey.replace(/^outbox\//, "outbox-refused/"), JSON.stringify({ reason, at: new Date().toISOString() }));
	await env.LETTERS.delete(outboxKey);
	return { outcome: "refused", reason };
}
