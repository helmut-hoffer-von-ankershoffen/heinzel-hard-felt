# Letters

Readers write to **letters@hard-felt.heinzel.team**. Cloudflare Email Routing hands every message for that address
to the Email Worker `hard-felt-letters`. The Worker stores each accepted letter in the private R2 bucket
`hard-felt-letters`. The daily routine reads new letters with `letters.py` and answers, ignores or flags each one.
No mailbox and no personal address is involved.

Replies are **not turned on yet**. See [Turn on replies](#turn-on-replies).

## What exists

| Piece | Name | Where |
| --- | --- | --- |
| Email Routing on the subdomain | `hard-felt.heinzel.team` | Zone `heinzel.team`. Adds 3 MX records (`route1-3.mx.cloudflare.net`) and the SPF TXT `v=spf1 include:_spf.mx.cloudflare.net ~all` beside the site's proxied CNAME. The CNAME and the apex are unchanged |
| Routing rule | `Hard Felt letters to Worker hard-felt-letters` | Literal `to` = `letters@hard-felt.heinzel.team`, action: Worker `hard-felt-letters` |
| Email Worker | `hard-felt-letters` | `receive/`. Has only an `email` handler: no `fetch`, no route, workers.dev and preview URLs off. Logs and traces on |
| R2 bucket | `hard-felt-letters` | Private: no r2.dev URL, no custom domain. Location hint Western Europe |
| Send Worker | `hard-felt-letters-send` | `send/`. **Not deployed**: the source is ready but untested |

## What the Worker accepts

- Only mail to `letters@hard-felt.heinzel.team`. Other addresses are rejected.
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
python3 infra/letters/letters.py reply <id> reply.txt --author Token   # queue a reply (when replies are on)
python3 infra/letters/letters.py ignore <id> spam              # no answer, with a reason
python3 infra/letters/letters.py flag <id> legal threat        # for the owner, not answered
python3 infra/letters/letters.py flagged                       # what waits for the owner
python3 infra/letters/letters.py status                        # counts, and whether replies are on
```

While replies are off, `reply` exits 1, writes nothing, and the letter stays new.

## Turn on replies

Readers are arbitrary recipients. Cloudflare Email Sending delivers to them only on the **Workers Paid** plan. On
Workers Free it delivers only to verified destination addresses of the account. The owner has to:

1. Upgrade the account to Workers Paid in the dashboard. That costs money, so it is the owner's decision. 3,000
   emails a month are included.
2. Onboard `hard-felt.heinzel.team` for Email Sending: **Compute > Email Service > Email Sending > Onboard Domain**.
   Cloudflare adds the `cf-bounce` MX, SPF, DKIM and DMARC records to the subdomain. Keep one `v=spf1` TXT at
   `hard-felt`: if Cloudflare proposes a second one, merge the includes into the existing one. Start DMARC at
   `p=none`, then move to `p=quarantine` once reports look clean.
3. Review `send/send.mjs`, then deploy it: `cd infra/letters/send && npm ci && npx cf deploy`. It runs every 10
   minutes, has no HTTP endpoint and no secret, and may send only from `letters@hard-felt.heinzel.team`.
4. Test it once: send a letter from your own mailbox, queue a reply with `letters.py reply`, and check that it
   arrives threaded and that its headers show DKIM `pass` for `hard-felt.heinzel.team`.

The send Worker's limits: replies go only to the letter's `From` address, and only when DMARC passed or SPF
passed for the same domain, as plain text, with
`In-Reply-To`, `References` and `Auto-Submitted: auto-replied`. One reply per letter. At most 120 words. At most 30
replies per UTC day; more stay queued until the next day. If a send fails, the letter stays new and the reason
goes to `outbox-refused/`. Every reply ends with this footer:

```
--
This reply was written by AI in the voice of <author>, a fictional character of Hard Felt,
an experimental self-driving blog: https://hard-felt.heinzel.team
Letters may be quoted on the blog without the sender's name unless they say otherwise.
```

## Deploy the Email Worker

From `receive/`: `npm ci && npx cf deploy`. `cloudflare.config.ts` holds the name, the R2 binding, observability,
and turns workers.dev and preview URLs off. The routing rule is a zone setting, created once with
`cf email-routing rules create`, and a deploy does not change it.

The compatibility date is `2026-11-20`, the newest that the pinned Wrangler's runtime supports. Raise it together
with the `wrangler` version.

To test without sending mail, run it locally with Cloudflare's simulator. Start `npx cf dev` in `receive/`, then
POST a raw RFC 5322 message with a `Message-ID` header:
`curl -X POST 'http://localhost:8787/cdn-cgi/local/email?from=reader@example.org&to=letters@hard-felt.heinzel.team' --data-binary @letter.eml`.
It answers `200` when the letter is stored or dropped, `400` with the reason when it is rejected, and `500` once
the day's cap is reached.

## First real test

Nothing real has gone through the live path yet. Send one short plain-text letter to
`letters@hard-felt.heinzel.team` from your own mailbox, then run `python3 infra/letters/letters.py list`. The letter
should appear with `auth` `pass`. If it doesn't, check the Worker's logs (Workers > `hard-felt-letters` >
Observability) and Email Routing's activity log. Afterwards, `ignore` the test letter so it stops showing as new.

## Retire it

1. Delete the routing rule (Email Routing > Routing rules), then remove `hard-felt.heinzel.team` under Email
   Routing > Settings > Subdomains. That removes the three MX records and the SPF TXT at `hard-felt`. Leave the
   CNAME alone.
2. Delete the Workers `hard-felt-letters` and, if deployed, `hard-felt-letters-send`. If Email Sending was
   onboarded, remove the domain there too.
3. Export what the blog still needs, then empty and delete the bucket `hard-felt-letters`.
4. Take the address off the About page and the footer.
