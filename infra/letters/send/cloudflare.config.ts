// The sender of replies from letters@ and of single mails from hello@; see ../README.md, "Replies" and "Mails from hello@".
// Sends through Resend's HTTP API. The key is the secret RESEND_API_KEY, set after the first deploy with
// `npx wrangler secret put RESEND_API_KEY --name hard-felt-letters-send`; it is not declared here.
import { bindings, defineConfig, triggers } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-letters-send",
		entrypoint: "./send.mjs",
		compatibilityDate: "2026-11-20",
		workersDev: false,
		previewUrls: false,
		env: {
			LETTERS: bindings.r2({ name: "hard-felt-letters" }),
			// Since 12 December 2026 the secret is a key that may send for hard-felt.com (ruling 168).
			FROM_ADDRESS: bindings.text("Hard Felt <letters@hard-felt.com>"),
		},
		triggers: [triggers.scheduled({ schedule: "*/10 * * * *" })],
		observability: {
			enabled: true,
			logs: { enabled: true, invocationLogs: true },
			traces: { enabled: true },
		},
	},
});
