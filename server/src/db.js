import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';

const DEFAULT_DB_PATH = path.resolve(import.meta.dirname, '..', 'data', 'cablog.db');

export function createDatabase(dbPath = process.env.CAB_LOG_DB_PATH || DEFAULT_DB_PATH) {
  if (dbPath !== ':memory:') {
    fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  }

  const db = new DatabaseSync(dbPath);
  db.exec(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS trips (
      id TEXT PRIMARY KEY,
      created_at TEXT NOT NULL,
      truck_name TEXT NOT NULL,
      source_city TEXT NOT NULL,
      destination_city TEXT NOT NULL,
      cargo TEXT NOT NULL DEFAULT '',
      distance_km REAL NOT NULL,
      duration_seconds INTEGER NOT NULL,
      final_score REAL NOT NULL,
      longest_clean_streak_seconds INTEGER NOT NULL DEFAULT 0,
      longest_clean_streak_km REAL NOT NULL DEFAULT 0,
      worst_moment_minute INTEGER,
      worst_moment_type TEXT,
      worst_moment_deduction REAL,
      worst_moment_detail TEXT,
      deductions_json TEXT NOT NULL,
      timeline_json TEXT NOT NULL,
      events_json TEXT NOT NULL,
      is_demo INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_trips_created_at ON trips(created_at DESC);
  `);

  return db;
}
