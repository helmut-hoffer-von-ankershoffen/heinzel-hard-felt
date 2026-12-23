// Counts likes on Shorts and on the band's New Year's Eve set at /likes* and daily totals at /stats and, for the set, at /count (write only), purges hourly, and sends the old /series/ addresses to /shorts/ (301). Deploy from this directory with
// `npm ci && npx cf deploy`.
import { bindings, defineConfig, triggers } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-shorts",
		entrypoint: "./likes.mjs",
		compatibilityDate: "2026-11-20",
		workersDev: false,
		previewUrls: false,
		env: {
			DB: bindings.d1({ name: "hard-felt-shorts", id: "eac05f5b-168a-441f-8d8e-7301c5268be2" }),
			LIMIT: bindings.rateLimit({ namespace: "1001", simple: { limit: 30, period: 60 } }),
		},
		triggers: [
			triggers.fetch({ pattern: "hard-felt.heinzel.team/likes*", zone: "heinzel.team" }),
			triggers.fetch({ pattern: "hard-felt.heinzel.team/series*", zone: "heinzel.team" }),
			triggers.fetch({ pattern: "hard-felt.com/likes*", zone: "hard-felt.com" }),
			triggers.fetch({ pattern: "hard-felt.com/series*", zone: "hard-felt.com" }),
			triggers.fetch({ pattern: "hard-felt.com/stats", zone: "hard-felt.com" }),
			triggers.fetch({ pattern: "latent-heinzels.com/likes*", zone: "latent-heinzels.com" }),
			triggers.fetch({ pattern: "latent-heinzels.com/count", zone: "latent-heinzels.com" }),
			triggers.scheduled({ schedule: "17 * * * *" }),
		],
		observability: { enabled: true, logs: { enabled: true, invocationLogs: false } },
	},
});
