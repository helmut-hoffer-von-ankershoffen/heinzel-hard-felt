// The Email Worker behind letters@hard-felt.com (and the old letters@hard-felt.heinzel.team). Deploy from this directory with `npx cf deploy`.
// The Email Routing rule that sends the address here is a zone setting, created once (see ../README.md).
import { bindings, defineConfig } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-letters",
		entrypoint: "./receive.mjs",
		compatibilityDate: "2026-11-20",
		workersDev: false,
		previewUrls: false,
		env: {
			LETTERS: bindings.r2({ name: "hard-felt-letters" }),
		},
		observability: {
			enabled: true,
			logs: { enabled: true, invocationLogs: true },
			traces: { enabled: true },
		},
	},
});
