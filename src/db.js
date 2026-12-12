import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

export function openDatabase(databasePath) {
  fs.mkdirSync(path.dirname(databasePath), { recursive: true });
  const db = new Database(databasePath);
  db.pragma("foreign_keys = ON");
  db.pragma("journal_mode = WAL");

  const migrationsDir = path.join(here, "db", "migrations");
  const migrationFiles = fs.readdirSync(migrationsDir).filter((name) => name.endsWith(".sql")).sort();
  db.exec("CREATE TABLE IF NOT EXISTS migrations (id TEXT PRIMARY KEY, applied_at TEXT NOT NULL)");

  for (const filename of migrationFiles) {
    const id = filename;
    const existing = db.prepare("SELECT id FROM migrations WHERE id = ?").get(id);
    if (existing) continue;
    const sql = fs.readFileSync(path.join(migrationsDir, filename), "utf8");
    const apply = db.transaction(() => {
      db.exec(sql);
      db.prepare("INSERT INTO migrations (id, applied_at) VALUES (?, ?)").run(id, new Date().toISOString());
    });
    apply();
  }
  return db;
}
