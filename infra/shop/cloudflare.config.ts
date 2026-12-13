// The shop's filters at /shop/api/find (find.mjs). Deploy from this directory with `npm ci && npm run seed && npx cf deploy`.
import { bindings, defineConfig, triggers } from "cf/config";

export default defineConfig({
	worker: {
		name: "hard-felt-shop",
		entrypoint: "./find.mjs",
		compatibilityDate: "2026-11-20",
		workersDev: false,
		previewUrls: false,
		env: { DB: bindings.d1({ name: "hard-felt-shop", id: "03a42ee0-1322-4166-8c93-1792ad6ee68e" }) },
		triggers: [triggers.fetch({ pattern: "hard-felt.com/shop/api/*", zone: "hard-felt.com" })],
		observability: { enabled: false },
	},
});
