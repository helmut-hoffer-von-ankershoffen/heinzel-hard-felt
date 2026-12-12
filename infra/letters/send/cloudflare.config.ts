// The reply sender for letters@hard-felt.com; see ../README.md, "Turn on replies".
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
			// The current key may send for the apex only. Once the secret is a key for hard-felt.com, this becomes
			// "Hard Felt <letters@hard-felt.com>".
			FROM_ADDRESS: bindings.text("Hard Felt <hard-felt@heinzel.team>"),
		},
		triggers: [triggers.scheduled({ schedule: "*/10 * * * *" })],
		observability: {
			enabled: true,
			logs: { enabled: true, invocationLogs: true },
			traces: { enabled: true },
		},
	},
});
