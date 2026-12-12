// Serves hard-felt.heinzel.team/audio/* from the private bucket `hard-felt-audio`. Deploy from this
// directory with `npm ci && npx cf deploy`.
import { bindings, defineConfig, triggers } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-audio",
		entrypoint: "./serve.mjs",
		compatibilityDate: "2026-11-20",
		workersDev: false,
		previewUrls: false,
		env: {
			AUDIO: bindings.r2({ name: "hard-felt-audio" }),
		},
		triggers: [
			triggers.fetch({ pattern: "hard-felt.heinzel.team/audio/*", zone: "heinzel.team" }),
			triggers.fetch({ pattern: "hard-felt.com/audio/*", zone: "hard-felt.com" }),
		],
		observability: { enabled: true, logs: { enabled: true, invocationLogs: false } },
	},
});
