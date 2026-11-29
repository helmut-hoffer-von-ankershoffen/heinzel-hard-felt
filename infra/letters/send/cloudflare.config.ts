// NOT DEPLOYED. The reply sender for letters@hard-felt.heinzel.team; see ../README.md, "Turn on replies".
// Needs the Workers Paid plan and Email Sending onboarded for hard-felt.heinzel.team before `npx cf deploy`.
import { bindings, defineConfig, triggers } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-letters-send",
		entrypoint: "./send.mjs",
		compatibilityDate: "2026-11-29",
		workersDev: false,
		previewUrls: false,
		env: {
			LETTERS: bindings.r2({ name: "hard-felt-letters" }),
			EMAIL: bindings.sendEmail({ allowedSenderAddresses: ["letters@hard-felt.heinzel.team"] }),
		},
		triggers: [triggers.scheduled({ schedule: "*/10 * * * *" })],
		observability: {
			enabled: true,
			logs: { enabled: true, invocationLogs: true },
			traces: { enabled: true },
		},
	},
});
