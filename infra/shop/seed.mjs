// Writes the SQL that makes the database equal to the built site's /shop/tags.json (from the repository's root:
// build first). Prints it; `npm run seed` sends it.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const text = (s) => `'${String(s).replaceAll("'", "''")}'`;

export function sql({ version, products }) {
	const rows = Object.entries(products).flatMap(([id, tags]) => [...new Set(tags)].map((tag) => `(${text(tag)},${text(id)})`));
	return (
		[
			"CREATE TABLE IF NOT EXISTS filed (tag TEXT NOT NULL, product TEXT NOT NULL, PRIMARY KEY (tag, product))",
			"CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
			"DELETE FROM filed",
			...(rows.length ? [`INSERT INTO filed (tag, product) VALUES ${rows.join(",")}`] : []),
			`INSERT OR REPLACE INTO meta (key, value) VALUES ('version', ${text(version)})`,
		].join(";\n") + ";"
	);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
	console.log(sql(JSON.parse(readFileSync(new URL("../../shop/tags.json", import.meta.url)))));
}
