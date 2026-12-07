import { DatabaseSync } from "node:sqlite";
import crypto from "crypto";
import path from "path";
import { OPEN_MUNICIPAL_WASTE_DATASET } from "@/lib/municipalDataset";

const rawDbUrl = process.env.DATABASE_URL || "file:./dev.db";
const dbFilePath = rawDbUrl.startsWith("file:")
  ? path.resolve(process.cwd(), rawDbUrl.replace(/^file:/, ""))
  : path.resolve(process.cwd(), "dev.db");

export type UserRole = "citizen" | "staff" | "admin";

export interface UserRecord {
  id: number;
  name: string;
  email: string;
  password_hash: string;
  role: UserRole;
  ward: string;
  eco_points: number;
  is_active: number;
  created_at: string;
}

export interface BinRecord {
  id: number;
  bin_code: string;
  name: string;
  ward: string;
  category: string;
  latitude: number;
  longitude: number;
  fill_level: number;
  battery_pct: number;
  temperature_c: number;
  capacity_kg: number;
  daily_tonnage: number;
  organic_pct: number;
  dry_pct: number;
  ewaste_pct: number;
  population_density: number;
  status: string;
  last_reading_at: string;
  last_emptied_at?: string | null;
  predicted_overflow_hours?: number | null;
  pickup_priority?: string | null;
}

export interface PickupRecord {
  id: number;
  citizen_id: number | null;
  citizen_name?: string;
  staff_id: number | null;
  staff_name?: string | null;
  item_name: string;
  category: string;
  estimated_weight_kg: number;
  latitude: number;
  longitude: number;
  address: string;
  ward: string;
  status: "Pending" | "Assigned" | "En Route" | "Collected" | "Completed";
  created_at: string;
  updated_at: string;
}

export function hashPassword(password: string): string {
  const salt = crypto.randomBytes(16).toString("hex");
  const derived = crypto.scryptSync(password, salt, 64).toString("hex");
  return `scrypt:${salt}:${derived}`;
}

export function verifyPassword(password: string, storedHash: string): boolean {
  const parts = storedHash.split(":");
  if (parts.length !== 3 || parts[0] !== "scrypt") return false;
  const [, salt, originalHex] = parts;
  const derived = crypto.scryptSync(password, salt, 64);
  const original = Buffer.from(originalHex, "hex");
  if (derived.length !== original.length) return false;
  return crypto.timingSafeEqual(derived, original);
}

declare global {
  // eslint-disable-next-line no-var
  var __ecosmartDbV2: DatabaseSync | undefined;
}

function ensureColumn(db: DatabaseSync, table: string, column: string, definition: string) {
  const cols = db.prepare(`PRAGMA table_info(${table})`).all() as { name: string }[];
  if (!cols.some((c) => c.name === column)) {
    db.exec(`ALTER TABLE ${table} ADD COLUMN ${column} ${definition}`);
  }
}

function seedDatabaseIfEmpty(db: DatabaseSync) {
  const defaultAccounts: { name: string; email: string; password: string; role: UserRole; ward: string; eco_points: number }[] = [
    { name: "Municipal Control Admin", email: "admin@ecosmart.org", password: "admin123", role: "admin", ward: "All Wards", eco_points: 0 },
    { name: "Arjun Rao (North Staff)", email: "staff1@ecosmart.org", password: "staff123", role: "staff", ward: "North Zone", eco_points: 0 },
    { name: "Priya Nair (South Staff)", email: "staff2@ecosmart.org", password: "staff123", role: "staff", ward: "South Zone", eco_points: 0 },
    { name: "Aarav Sharma (Citizen)", email: "citizen@ecosmart.org", password: "citizen123", role: "citizen", ward: "North Zone", eco_points: 120 },
    { name: "Meera Iyer (Citizen 2)", email: "citizen2@ecosmart.org", password: "citizen123", role: "citizen", ward: "South Zone", eco_points: 85 },
  ];

  const userCount = (db.prepare("SELECT COUNT(*) AS cnt FROM users").get() as { cnt: number }).cnt;
  if (userCount === 0) {
    const insertUser = db.prepare(`
      INSERT INTO users (name, email, password_hash, role, ward, eco_points, is_active)
      VALUES (?, ?, ?, ?, ?, ?, 1)
    `);
    for (const acc of defaultAccounts) {
      insertUser.run(acc.name, acc.email, hashPassword(acc.password), acc.role, acc.ward, acc.eco_points);
    }
  } else {
    // Ensure seeded demo accounts match current spec credentials & zones without touching user-created accounts
    const updateDemo = db.prepare("UPDATE users SET name = ?, password_hash = ?, ward = ? WHERE email = ?");
    for (const acc of defaultAccounts) {
      updateDemo.run(acc.name, hashPassword(acc.password), acc.ward, acc.email);
    }
  }

  const binCount = (db.prepare("SELECT COUNT(*) AS cnt FROM bins").get() as { cnt: number }).cnt;
  if (binCount === 0) {
    const insertBin = db.prepare(`
      INSERT INTO bins (
        bin_code, name, ward, category, latitude, longitude,
        fill_level, battery_pct, temperature_c, capacity_kg,
        daily_tonnage, organic_pct, dry_pct, ewaste_pct,
        population_density, status, last_reading_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
    `);
    for (const r of OPEN_MUNICIPAL_WASTE_DATASET) {
      const status = r.fill_level >= 80 ? "Overflow" : r.fill_level >= 60 ? "Near Full" : "Active";
      insertBin.run(
        r.bin_code, r.name, r.ward, r.category, r.latitude, r.longitude,
        r.fill_level, r.battery_pct, r.temperature_c, r.capacity_kg,
        r.daily_tonnage, r.organic_pct, r.dry_pct, r.ewaste_pct,
        r.population_density, status
      );
    }
  }

  const pickupCount = (db.prepare("SELECT COUNT(*) AS cnt FROM pickups").get() as { cnt: number }).cnt;
  if (pickupCount === 0) {
    const cit1 = db.prepare("SELECT id FROM users WHERE email = ?").get("citizen@ecosmart.org") as { id: number } | undefined;
    const cit2 = db.prepare("SELECT id FROM users WHERE email = ?").get("citizen2@ecosmart.org") as { id: number } | undefined;
    const stf1 = db.prepare("SELECT id FROM users WHERE email = ?").get("staff1@ecosmart.org") as { id: number } | undefined;
    const stf2 = db.prepare("SELECT id FROM users WHERE email = ?").get("staff2@ecosmart.org") as { id: number } | undefined;

    const insertPickup = db.prepare(`
      INSERT INTO pickups (
        citizen_id, staff_id, item_name, category, estimated_weight_kg,
        latitude, longitude, address, ward, status
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    insertPickup.run(cit1?.id ?? null, null, "Cardboard Packaging Bundle", "Recyclable / Dry", 4.5, 12.9756, 77.6066, "24 MG Road, North Zone", "North Zone", "Pending");
    insertPickup.run(cit1?.id ?? null, stf1?.id ?? null, "Old Laptop & Chargers", "E-Waste", 3.2, 12.9784, 77.6408, "100ft Road, Indiranagar", "North Zone", "Assigned");
    insertPickup.run(cit2?.id ?? null, stf2?.id ?? null, "Kitchen Organic Compost Bag", "Organic / Wet", 6.0, 12.9250, 77.5938, "4th Block Market, Jayanagar", "South Zone", "En Route");
    insertPickup.run(cit2?.id ?? null, stf2?.id ?? null, "Glass Beverage Jars", "Recyclable / Dry", 2.8, 12.9352, 77.6245, "4th Block, Koramangala", "South Zone", "Collected");
  }
}

function initDatabase(): DatabaseSync {
  const db = new DatabaseSync(dbFilePath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec("PRAGMA foreign_keys = ON;");

  db.exec(`
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE,
      password_hash TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'citizen',
      ward TEXT NOT NULL DEFAULT 'Ward 111 - Shantala Nagar',
      eco_points INTEGER NOT NULL DEFAULT 0,
      is_active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS scans (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER,
      item_name TEXT NOT NULL,
      category TEXT NOT NULL,
      confidence REAL NOT NULL,
      bin_color TEXT NOT NULL,
      disposal_instructions TEXT NOT NULL,
      estimated_weight_kg REAL NOT NULL,
      co2_saved_kg REAL NOT NULL,
      image_preview TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS datasets (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      source_type TEXT NOT NULL,
      row_count INTEGER NOT NULL,
      summary_json TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS bins (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      bin_code TEXT NOT NULL UNIQUE,
      name TEXT NOT NULL,
      ward TEXT NOT NULL,
      category TEXT NOT NULL,
      latitude REAL NOT NULL,
      longitude REAL NOT NULL,
      fill_level REAL NOT NULL DEFAULT 0,
      battery_pct REAL NOT NULL DEFAULT 100,
      temperature_c REAL NOT NULL DEFAULT 24.5,
      capacity_kg REAL NOT NULL DEFAULT 150,
      daily_tonnage REAL NOT NULL DEFAULT 0,
      organic_pct REAL NOT NULL DEFAULT 0,
      dry_pct REAL NOT NULL DEFAULT 0,
      ewaste_pct REAL NOT NULL DEFAULT 0,
      population_density INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'Active',
      last_reading_at TEXT NOT NULL DEFAULT (datetime('now')),
      created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS pickups (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      citizen_id INTEGER,
      staff_id INTEGER,
      item_name TEXT NOT NULL,
      category TEXT NOT NULL,
      estimated_weight_kg REAL NOT NULL,
      latitude REAL,
      longitude REAL,
      address TEXT NOT NULL DEFAULT 'Curbside Sensor Zone',
      ward TEXT NOT NULL DEFAULT 'Ward 111 - Shantala Nagar',
      status TEXT NOT NULL DEFAULT 'Pending',
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
  `);

  // Safe column migrations for existing dev.db files
  ensureColumn(db, "bins", "last_emptied_at", "TEXT");
  ensureColumn(db, "bins", "predicted_overflow_hours", "REAL");
  ensureColumn(db, "bins", "pickup_priority", "TEXT");
  ensureColumn(db, "scans", "user_id", "INTEGER");
  ensureColumn(db, "scans", "ml_metadata", "TEXT");
  ensureColumn(db, "pickups", "citizen_id", "INTEGER");
  ensureColumn(db, "pickups", "staff_id", "INTEGER");
  ensureColumn(db, "pickups", "ward", "TEXT NOT NULL DEFAULT 'Ward 111 - Shantala Nagar'");

  seedDatabaseIfEmpty(db);
  return db;
}

export function getDb(): DatabaseSync {
  if (!global.__ecosmartDbV2) {
    global.__ecosmartDbV2 = initDatabase();
  }
  return global.__ecosmartDbV2;
}

export function runInTransaction<T>(db: DatabaseSync, fn: () => T): T {
  db.exec("BEGIN");
  try {
    const result = fn();
    db.exec("COMMIT");
    return result;
  } catch (err) {
    db.exec("ROLLBACK");
    throw err;
  }
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function computeCollectionRoute(
  bins: BinRecord[],
  extraStops: { latitude: number; longitude: number }[] = [],
  thresholdPct = 75
): {
  stops: BinRecord[];
  polyline: [number, number][];
  totalDistanceKm: number;
} {
  const candidates = bins.filter((b) => b.fill_level >= thresholdPct);
  const points: { lat: number; lng: number; bin?: BinRecord }[] = [
    ...candidates.map((b) => ({ lat: b.latitude, lng: b.longitude, bin: b })),
    ...extraStops.map((s) => ({ lat: s.latitude, lng: s.longitude })),
  ];

  if (points.length === 0) {
    return { stops: [], polyline: [], totalDistanceKm: 0 };
  }

  const remaining = [...points];
  const ordered = [remaining.shift()!];
  let totalDistanceKm = 0;

  while (remaining.length > 0) {
    const current = ordered[ordered.length - 1];
    let bestIdx = 0;
    let bestDist = Infinity;
    for (let i = 0; i < remaining.length; i++) {
      const d = haversineKm(current.lat, current.lng, remaining[i].lat, remaining[i].lng);
      if (d < bestDist) {
        bestDist = d;
        bestIdx = i;
      }
    }
    totalDistanceKm += bestDist;
    ordered.push(remaining.splice(bestIdx, 1)[0]);
  }

  return {
    stops: ordered.filter((o) => o.bin).map((o) => o.bin!),
    polyline: ordered.map((o) => [o.lat, o.lng]),
    totalDistanceKm: Number(totalDistanceKm.toFixed(2)),
  };
}
