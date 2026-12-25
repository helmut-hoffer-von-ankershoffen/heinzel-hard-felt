// Single mails from hello@hard-felt.com and hello@latent-heinzels.com, each to one reader (see ../README.md, "Mails
// from hello@"). The team's own command checks a mail and writes it to mail/outbox/<id>.json; the send Worker calls
// drainMail on its timer. What became of it is mail/book/<id>.json: sent, refused (it did not go) or unknown.
//
// Never twice: the book says "trying" before the first request, every request of one mail carries the same
// Idempotency-Key, which Resend honours for 24 hours, and after 23 hours without an answer nothing is tried again.
// Limits held here whatever wrote the outbox: the owner approved the mail (it names the card he answered; only our own
// addresses need none), these two senders, one address, ten mails a Berlin day, no second mail to a house unless it
// names the one before, nothing to a house that asked for no more.

const SENDERS = {
	"hard-felt": { name: "Hard Felt", address: "hello@hard-felt.com" },
	"latent-heinzels": { name: "Latent Heinzels", address: "hello@latent-heinzels.com" },
};
const OWN = /@(?:hard-felt\.com|latent-heinzels\.com)$/; // our own addresses are no house: a test may go there again
const RESEND_URL = "https://api.resend.com/emails";
const DAILY_MAILS = 10;
const TRY_HOURS = 23;
const WATCH_HOURS = 48;
const FINAL = new Set(["delivered", "bounced", "complained", "suppressed", "failed", "canceled"]);
const ID = /^\d{8}T\d{6}Z-[0-9a-f]{8}$/;
const ADDRESS = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@(?:[a-z0-9-]+\.)+[a-z]{2,}$/i;
const SAYS_AI = /(?<![A-Za-z])(?:AIs?|KIs?|IAs?)(?![A-Za-z])|artificial intelligence|人工智能/;
const APPROVED = /^ask:mail-[a-z0-9][a-z0-9-]*-[0-9a-f]{10}/;
const HOUR = 3_600_000;

export async function drainMail(env, fetcher = fetch, now = new Date()) {
	const store = env.LETTERS;
	for (const { key } of (await store.list({ prefix: "mail/outbox/", limit: 20 })).objects) {
		const id = key.slice("mail/outbox/".length).replace(/\.json$/, "");
		const outcome = await sendMail(env, key, id, fetcher, now).catch((error) => `error: ${error?.name || "unknown"}`);
		console.log(JSON.stringify({ event: "mail", id, outcome })); // never an address or a reason that may hold one
	}
	for (const { key } of (await store.list({ prefix: "mail/watch/", limit: 20 })).objects) {
		await follow(env, key, fetcher, now).catch(() => {});
	}
}

async function sendMail(env, key, id, fetcher, now) {
	const store = env.LETTERS;
	const mail = await readJson(store, key);
	const book = `mail/book/${id}.json`;
	const known = await readJson(store, book);
	const write = (entry) => putJson(store, book, { ...mail, ...known, ...entry });
	const settle = async (status, entry) => {
		await write({ status, at: now.toISOString(), ...entry });
		await store.delete(key);
		return status;
	};
	if (known && known.status !== "trying") {
		await store.delete(key);
		return `already ${known.status}`;
	}
	const day = `mail/days/${known?.day || berlinDay(now)}/${id}`;
	const house = `mail/house/${mail.house}.json`;
	const stopped = Boolean(await store.head(`mail/stop/${mail.house}.json`));
	if (known) {
		if (stopped) return settle("unknown", { reason: "the house asked for no more mail while this one was being tried" });
		if (now - new Date(known.first) > TRY_HOURS * HOUR) return settle("unknown", { reason: `no clear answer in ${TRY_HOURS} hours: ${known.reason || "none"}` });
	} else {
		const fault = faultOf(mail, id);
		if (fault) return settle("refused", { reason: fault });
		if (stopped) return settle("refused", { reason: "the house asked for no more mail" });
		const last = await readJson(store, house);
		if (!OWN.test(mail.to) && last && last.id !== mail.after && last.id !== id) {
			return settle("refused", { reason: `a later mail went to this house: ${last.id}` });
		}
		const today = (await store.list({ prefix: day.slice(0, -id.length), limit: DAILY_MAILS + 1 })).objects;
		if (today.length >= DAILY_MAILS && !today.some((one) => one.key === day)) return "waits: ten mails today";
		await store.put(day, "");
		await putJson(store, house, { id });
		await write({ status: "trying", first: now.toISOString(), day: berlinDay(now) });
	}
	const first = known?.first || now.toISOString();

	let status = 0;
	let said = "";
	try {
		const response = await fetcher(RESEND_URL, {
			method: "POST",
			headers: { ...authorized(env), "Content-Type": "application/json", "Idempotency-Key": `hello-mail-${id}` },
			body: JSON.stringify(bodyOf(mail)),
		});
		status = response.status;
		said = (await response.text()).slice(0, 300);
	} catch (error) {
		said = String(error?.message || error).slice(0, 300);
	}
	if (status >= 200 && status < 300) {
		await putJson(store, `mail/watch/${id}.json`, { since: now.toISOString() });
		return settle("sent", { first, day: day.split("/")[2], provider_id: providerId(said), delivery: "accepted", reason: undefined });
	}
	if (status >= 400 && status < 500 && status !== 409 && status !== 429) {
		await store.delete(day);
		await (mail.after ? putJson(store, house, { id: mail.after }) : store.delete(house));
		return settle("refused", { reason: `${status} ${said}` });
	}
	// No clear answer, or "later": the same mail with the same key at the next tick.
	await write({ status: "trying", first, day: day.split("/")[2], reason: `${status || "no answer"} ${said}` });
	return "trying";
}

// What Resend says of a mail it accepted, until it says something final or two days have passed.
async function follow(env, key, fetcher, now) {
	const store = env.LETTERS;
	const book = key.replace("mail/watch/", "mail/book/");
	const entry = await readJson(store, book);
	const { since } = await readJson(store, key);
	const response = await fetcher(`${RESEND_URL}/${encodeURIComponent(entry.provider_id)}`, { headers: authorized(env) });
	let delivery = entry.delivery;
	if (response.ok) delivery = (await response.json()).last_event || delivery;
	const closed = response.status === 401 || response.status === 403;
	if (closed) delivery = "accepted; what followed is not known, the key may only send";
	if (delivery !== entry.delivery) await putJson(store, book, { ...entry, delivery, delivery_at: now.toISOString() });
	if (closed || FINAL.has(delivery) || now - new Date(since) > WATCH_HOURS * HOUR) await store.delete(key);
}

function faultOf(mail, id) {
	const at = String(mail.to || "").split("@")[1] || "";
	if (!ID.test(id) || mail.id !== id) return "bad id";
	if (!Object.hasOwn(SENDERS, mail.from)) return "no such sender";
	if (!ADDRESS.test(mail.to || "")) return "not exactly one address";
	if (!mail.house || (mail.house !== mail.to && mail.house !== at && !at.endsWith(`.${mail.house}`))) return "the house is not the address's";
	if (!mail.subject?.trim() || mail.subject.length > 200 || /[\r\n]/.test(mail.subject)) return "bad subject";
	if (!mail.text?.trim() || mail.text.length > 10_000) return "bad text";
	if (!SAYS_AI.test(mail.text)) return "it does not say that an AI wrote it";
	if (!OWN.test(mail.to) && !APPROVED.test(mail.card || "")) return "the owner has not approved it";
	return "";
}

export function bodyOf(mail) {
	const { name, address } = SENDERS[mail.from];
	const headers = {};
	if (mail.in_reply_to) headers["In-Reply-To"] = headers.References = mail.in_reply_to;
	return { from: `${name} <${address}>`, to: [mail.to], reply_to: address, subject: mail.subject, text: `${mail.text.trim()}\n`, html: htmlOf(mail.text), headers };
}

// The same words as paragraphs and links: no picture, no style sheet, nothing that is loaded or counted.
export function htmlOf(text) {
	const safe = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
	const linked = (line) => line.split(/(https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]])/).map((part, i) => (i % 2 ? `<a href="${safe(part)}">${safe(part)}</a>` : safe(part))).join("");
	const paragraphs = text.trim().split(/\n\s*\n/).map((p) => `<p>${p.split("\n").map(linked).join("<br>\n")}</p>`);
	return `<!DOCTYPE html>\n<html><head><meta charset="utf-8"></head><body>\n${paragraphs.join("\n")}\n</body></html>\n`;
}

const berlinDay = (now) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin" }).format(now);
const authorized = (env) => ({ Authorization: `Bearer ${env.RESEND_API_KEY.trim()}` });

async function readJson(store, key) {
	const object = await store.get(key);
	return object ? object.json() : null;
}

function putJson(store, key, value) {
	return store.put(key, JSON.stringify(value, null, 2), { httpMetadata: { contentType: "application/json; charset=utf-8" } });
}

function providerId(said) {
	try {
		return JSON.parse(said).id || "";
	} catch {
		return "";
	}
}
