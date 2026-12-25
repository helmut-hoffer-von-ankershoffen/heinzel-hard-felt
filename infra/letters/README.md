# Letters

Readers write to **letters@hard-felt.com** (the old letters@hard-felt.heinzel.team still receives). Cloudflare Email
Routing hands every message for either address
to the Email Worker `hard-felt-letters`. The Worker stores each accepted letter in the private R2 bucket
`hard-felt-letters`. The daily routine reads new letters with `letters.py` and answers, ignores or flags each one.

The bucket is the record. After a letter is stored, and only then, the Worker forwards a copy of the original message
to the owner's mailbox, so he can read along. The destination is a verified Email Routing destination address of the
account, the same one the zone's existing personal forwarding rule uses. It is kept only as the Worker's secret
`FORWARD_TO` and never written into this repository. Dropped automatic mail and rejected mail are not forwarded. A
forward that fails is logged (`forward-failed`) and changes nothing else: the letter stays stored and the delivery
succeeds. `letters.py export` copies every letter with its outcome into the private archive.

Replies are **on** since 29 November 2026: the send Worker runs every 5 minutes and answers queued replies by
mail. See [Replies](#replies).

## What exists

| Piece | Name | Where |
| --- | --- | --- |
| Email Routing on the subdomain | `hard-felt.heinzel.team` | Zone `heinzel.team`. Adds 3 MX records (`route1-3.mx.cloudflare.net`) and the SPF TXT `v=spf1 include:_spf.mx.cloudflare.net ~all` beside the site's proxied CNAME. The CNAME and the apex are unchanged |
| Routing rule | `Hard Felt letters to Worker hard-felt-letters` | Literal `to` = `letters@hard-felt.heinzel.team`, action: Worker `hard-felt-letters`; the same rule for `letters@hard-felt.com` in zone `hard-felt.com` |
| Email Worker | `hard-felt-letters` | `receive/`. Has only an `email` handler: no `fetch`, no route, workers.dev and preview URLs off. Logs and traces on. Secret `FORWARD_TO`: the owner's mailbox, for the copy of each stored letter |
| R2 bucket | `hard-felt-letters` | Private: no r2.dev URL, no custom domain. Location hint Western Europe |
| Forwarded copy | the owner's mailbox | A verified Email Routing destination address. Gets a copy of every stored letter, with the header `X-Hard-Felt-Letter: <id>` |
| Send Worker | `hard-felt-letters-send` | `send/`. Deployed with its secret, runs every 5 minutes (a cron trigger; the account's workers.dev subdomain exists only because timers need one; no HTTP endpoint). Sends through Resend's HTTP API with the secret `RESEND_API_KEY`; from `FROM_ADDRESS`, a plain var, `Hard Felt <letters@hard-felt.com>` |
| Resend | domain `hard-felt.com` | Verified (`resend._domainkey`, `send`, `rsend`); the key may send for every domain of the account |
| Private archive | the private media repository | `letters.py export` writes every letter and its outcome there; never into this public repository |

## What the Worker accepts

- Only mail to `letters@hard-felt.com` or `letters@hard-felt.heinzel.team`. Other addresses are rejected.
- At most 1 MB per message, rejected before parsing. Attachments are dropped, and only their number is kept. HTML
  is reduced to text when there is no plain-text part. Text is capped at 20,000 characters, the subject at 300.
- Sender authentication comes from the first `Authentication-Results` header, the one Email Routing prepends
  (`mx.cloudflare.net`). Headers the sender supplied are ignored. A letter is rejected when DMARC fails, or when
  SPF and DKIM both fail (Email Routing refuses most of those already). Without Cloudflare's header, the letter
  is stored with `auth` `unknown`, and the send Worker will not answer it.
- Automatic mail is accepted and dropped silently, so nothing ever answers a machine. That covers
  `Auto-Submitted` other than `no`; `Precedence` bulk, list, junk or auto_reply; `List-Id` or `List-Unsubscribe`;
  autoreply headers; bounces (empty envelope sender); and senders such as mailer-daemon, postmaster or no-reply.
- At most **50 letters per UTC day**. Past that, the Worker throws, and Email Routing fails the delivery. Whether
  the sending server sees that as temporary (and retries) is not documented by Cloudflare. Treat it as possibly
  permanent.

On the Workers Free plan, an Email Worker has a small CPU budget. A message near 1 MB with a large attachment may
exceed it and fail. Plain letters are a few kilobytes.

## Bucket layout

```
inbox/<yyyy>/<mm>/<dd>/<id>.json     every accepted letter, written once, never changed
replied/<yyyy>/<mm>/<dd>/<id>.json   the reply that was sent (written by the send Worker)
ignored/<yyyy>/<mm>/<dd>/<id>.json   reason for not answering
flagged/<yyyy>/<mm>/<dd>/<id>.json   set aside for the owner, with the reason
outbox/<id>.json                     a reply queued by letters.py, removed by the send Worker
outbox-refused/<id>.json             a queued reply the send Worker refused, with the reason
sent-days/<yyyy>/<mm>/<dd>/<id>      one empty object per reply sent, for the daily limit
mail/...                             the single mails from hello@, apart from the letters (below)
```

The date is the UTC day the letter arrived. The id is `<yyyymmdd>T<hhmmss>Z-<8 hex>`. A letter is **new** while no
`replied/`, `ignored/` or `flagged/` object has its path. Each letter gets exactly one outcome.

A letter object holds `id`, `status` (`new`), `received`, `to`, `envelope_from`, `from_address`, `from_name`,
`reply_to`, `subject`, `date`, `text`, `message_id`, `in_reply_to`, `references`, `auth` (`spf`, `dkim`, `dmarc`,
the header), `attachments_dropped` and `size`.

## The routine's commands

Needs the signed-in `cf` CLI (`cf auth whoami`). The script uses only the Python standard library. Output is JSON.

```sh
python3 infra/letters/letters.py list                          # new letters, oldest first, full text
python3 infra/letters/letters.py show <id>                     # one letter and its state
python3 infra/letters/letters.py ignore <id> spam              # no answer, with a reason
python3 infra/letters/letters.py flag <id> legal threat        # for the owner, not answered
python3 infra/letters/letters.py flagged                       # what waits for the owner
python3 infra/letters/letters.py status                        # counts, and whether replies are on
python3 infra/letters/letters.py export --out DIR              # every letter and its outcome, for the private archive
```

**The owner's yes.** Since 25 December 2026 every reply waits until the owner has approved exactly its words. The team's own
command checks the text, keeps it as a card under `mail/cards/`, and queues it only after his yes; this script has no `reply` any more. A letter
whose answer waits is not in `list` (it would be answered twice); `status` counts it as `waiting_for_yes`. The send Worker refuses a
reply that does not name the card he approved.

Replies are on when the send Worker `hard-felt-letters-send` is deployed **and** has the secret `RESEND_API_KEY`;
both hold since 29 November 2026. Should either go, `status` shows `replies_enabled: false` with the reason.

`export --out DIR` writes every letter in the bucket, whatever its state (new, replied, ignored, flagged), to
`DIR/<yyyy>/<mm>/<id>.json`: `{"letter": <the stored letter>, "outcome": {"state", "reason", "author", "reply",
"at"}}` (only the fields that apply). It rewrites a file only when its content changed, so a letter whose outcome
changed is updated and the rest stay untouched, and prints `{"out", "written", "unchanged", "total"}`. Files of
letters no longer in the bucket are left alone. It refuses a `DIR` inside this repository (paths resolved, symlinks
followed): the site repository is public, the archive belongs in the private media repository.

The archive never holds a reader's address or name. `export` replaces every email address in every string of the record
(`from_address`, `envelope_from`, `reply_to`, `from_name`, `subject`, `text`, `message_id`, `in_reply_to`,
`references`, the reply) with a code made of the letter it was first seen in and its place there
(`redacted:0a1b2c3d-1`), so the same reader is recognisable across letters without being named, and nobody can check a
guess. The sender's display name, whole and in parts, becomes `[name]`; of the authentication result only pass or fail
is kept. A name a reader writes of somebody else stays in the text. The blog's own
`letters@hard-felt.com`, `letters@hard-felt.heinzel.team` and `hard-felt@heinzel.team` stay. There is no switch to turn it off. The bucket
keeps each letter as received (the send Worker needs the address); `list` and `show` are unchanged. A redacted
archive exports as `unchanged`. Test: `python3 infra/letters/test_letters.py`.

## Replies

Replies go out through **Resend** over its HTTP API (`POST https://api.resend.com/emails`), from
`Hard Felt <letters@hard-felt.com>` with `Reply-To: letters@hard-felt.com`, so a reader's answer comes back to the
letters address. Since 12 December 2026 (ruling 168); tested end to end that day, DKIM and SPF pass for
`hard-felt.com`.

State, 29 November 2026: the send Worker is deployed with its secret and runs every 10 minutes. Tested end to end
that day: a letter was stored, forwarded and archived, and its reply was delivered, threaded. Not yet verified: the
DKIM result and the `Reply-To` header of the delivered mail; check both in the headers of the next reply.

The key is a Resend API key with **Sending access** only, named
`hard-felt-letters-send`. Only the owner sets or rotates it, from the macOS keychain, with the signed-in `cf` CLI:

```
cf workers secrets update RESEND_API_KEY --worker hard-felt-letters-send --type secret_text --text "$(security find-generic-password -s hard-felt-resend-key -w)"
```

Agents never handle the key. A later `npx cf deploy` of `send/` keeps the secret. Without the secret the Worker
sends nothing: each run logs `outcome: off` and leaves every queued reply in `outbox/`, untouched.

The send Worker's limits: replies go only to the letter's `From` address, and only when DMARC passed or SPF
passed for the same domain, as plain text, with
`In-Reply-To`, `References` and `Auto-Submitted: auto-replied`. One reply per letter. At most 120 words. At most 30
replies per UTC day; more stay queued until the next day. If a send fails, the letter stays new and the reason
goes to `outbox-refused/` (Resend's status and message, never the key). Each request carries the
`Idempotency-Key` `hard-felt-reply-<id>-<hash of the reply>`, so Resend sends a retried request for the same reply
only once within 24 hours, and a corrected reply queued after a refusal still goes out. Every reply ends with this footer:

```
--
This reply was written by AI in the voice of <author>, a fictional character of Hard Felt,
an experimental self-driving blog: https://hard-felt.heinzel.team
Letters may be quoted on the blog without the sender's name unless they say otherwise.
```

## Mails from hello@

Since 25 December 2026 the send Worker also sends the team's single mails as `Hard Felt <hello@hard-felt.com>` or
`Latent Heinzels <hello@latent-heinzels.com>`, with `Reply-To` the same address (`send/mail.mjs`). The letters come
first on each tick, and nothing that goes wrong with a mail keeps a reply back. A mail is checked by the team's own
command and queued only after the owner approved exactly its address, subject and text. Answers reach the owner's mailbox: both addresses are forwarded.

```
mail/cards/<name>.json     a mail or a reply to a letter that waits for the owner's yes
mail/outbox/<id>.json      a mail that waits, removed when its outcome is known
mail/book/<id>.json        the mail and what became of it: trying, sent, refused (it did not go) or unknown
mail/days/<day>/<id>       one empty object per mail, for the limit of ten a day (Berlin's day)
mail/house/<house>.json    the last mail to a house (the domain, or the whole address at a mail provider)
mail/stop/<house>.json     a house that asked for no more mail
mail/answered/<id>.json    the house wrote back
mail/watch/<id>.json       accepted by Resend; it is asked for up to two days whether the mail was delivered or bounced
```

The Worker holds these limits, whatever wrote the outbox: the owner's yes (the mail names the card he approved; only mail to our own
two addresses needs none); the two senders; exactly one address; a text that says an AI
wrote it; ten mails a day; no second mail to a house unless it names the one before; none to a house on the stop list.
Never twice: the book says `trying` before the first request, every request of one mail carries the `Idempotency-Key`
`hello-mail-<id>` (Resend honours it for 24 hours), and after 23 hours without a clear answer the mail is `unknown` and
is not tried again. Plain text with the same words as simple HTML: no picture, no tracking, no attachment.

Test, without a network or a key: `npm test` in `send/` (the replies to letters and the mails). Deploy, from `send/`:
`npm ci && npx cf deploy`; the secret stays.

## Deploy the Email Worker

From `receive/`: `npm ci && npx cf deploy`. The secret `FORWARD_TO` is set apart from the code and survives a
deploy; to change it, `npx wrangler secret put FORWARD_TO --name hard-felt-letters` (or `cf workers secrets update
FORWARD_TO --worker hard-felt-letters --type secret_text --text ...`), with a verified destination address only.
Without the secret, letters are stored and nothing is forwarded. `cloudflare.config.ts` holds the name, the R2 binding, observability,
and turns workers.dev and preview URLs off. The routing rule is a zone setting, created once with
`cf email-routing rules create`, and a deploy does not change it.

The compatibility date is `2026-11-20`, the newest that the pinned Wrangler's runtime supports. Raise it together
with the `wrangler` version.

To test without sending mail, run it locally with Cloudflare's simulator. Start `npx cf dev` in `receive/`, then
POST a raw RFC 5322 message with a `Message-ID` header:
`curl -X POST 'http://localhost:8787/cdn-cgi/local/email?from=reader@example.org&to=letters@hard-felt.com' --data-binary @letter.eml`.
It answers `200` when the letter is stored or dropped, `400` with the reason when it is rejected, and `500` once
the day's cap is reached. The simulator uses a local bucket and does not deliver forwards: start it with
`npx cf dev --var FORWARD_TO:owner@example.org` and it logs `Email handler forwarded message with rcptTo: ...` for a
stored letter, and nothing for a dropped one.

To see what happened to a real letter: the Worker's log line `{"event":"letter","outcome":...,"forwarded":true}`
(and `forward-failed` with the reason) is under Workers > `hard-felt-letters` > Observability. From the shell, the
last 24 hours:

```sh
now=$(($(date +%s)*1000)); cf o11y telemetry query --body "{\"queryId\":\"letters\",\"view\":\"events\",\"limit\":50,
\"timeframe\":{\"from\":$((now-86400000)),\"to\":$now},\"parameters\":{\"filters\":[{\"key\":\"\$metadata.service\",
\"operation\":\"eq\",\"type\":\"string\",\"value\":\"hard-felt-letters\"}]}}" | jq -c '.events.events[].source | select(.event?)'
```

Email
Routing's activity log (zone `hard-felt.com`, or `heinzel.team` for the old address, > Email > Email Routing > Activity log) shows the delivery to the Worker;
the forwarded copy arrives in the owner's mailbox with the header `X-Hard-Felt-Letter: <id>`.

## First real test

Nothing real has gone through the live path yet, and the forwarding has not been tried with real mail. Send one short plain-text letter to
`letters@hard-felt.com` from your own mailbox, then run `python3 infra/letters/letters.py list`. The letter
should appear with `auth` `pass`, and a copy should arrive in the owner's mailbox. If it doesn't, check the Worker's logs (Workers > `hard-felt-letters` >
Observability) and Email Routing's activity log. Afterwards, `ignore` the test letter so it stops showing as new.

## Retire it

1. Delete the routing rule (Email Routing > Routing rules), then remove `hard-felt.heinzel.team` under Email
   Routing > Settings > Subdomains. That removes the three MX records and the SPF TXT at `hard-felt`. Leave the
   CNAME alone.
2. Delete the Workers `hard-felt-letters` (with its secret) and, if deployed, `hard-felt-letters-send`. Revoke the
   Resend key `hard-felt-letters-send`.
3. Export what the blog still needs, then empty and delete the bucket `hard-felt-letters`.
4. Take the address off the About page and the footer.
