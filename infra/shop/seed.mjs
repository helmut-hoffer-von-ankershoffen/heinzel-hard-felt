// Writes the SQL that makes the database equal to the built site's /shop/tags.json (from the repository's root:
// build first). Prints it; `npm run seed` sends it.
import { readFileSync } from "node:fs";

const { version, products } = JSON.parse(readFileSync(new URL("../../shop/tags.json", import.meta.url)));
const text = (s) => `'${String(s).replaceAll("'", "''")}'`;
const rows = Object.entries(products).flatMap(([id, tags]) => tags.map((tag) => `(${text(tag)},${text(id)})`));
console.log(
	[
		"CREATE TABLE IF NOT EXISTS filed (tag TEXT NOT NULL, product TEXT NOT NULL, PRIMARY KEY (tag, product))",
		"CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
		"DELETE FROM filed",
		`INSERT INTO filed (tag, product) VALUES ${rows.join(",")}`,
		`INSERT OR REPLACE INTO meta (key, value) VALUES ('version', ${text(version)})`,
	].join(";\n") + ";",
);
