import { NextRequest, NextResponse } from "next/server";
import { getDb, BinRecord, computeCollectionRoute } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function GET(request: NextRequest) {
  try {
    const db = getDb();
    const session = await getSessionUser();
    const wardParam = request.nextUrl.searchParams.get("ward");
    const threshold = Number(request.nextUrl.searchParams.get("threshold") || 75);

    let bins = db.prepare("SELECT * FROM bins ORDER BY fill_level DESC, id ASC").all() as unknown as BinRecord[];
    if (wardParam) {
      bins = bins.filter((b) => b.ward === wardParam);
    } else if (session?.role === "staff" && session.ward && session.ward !== "All Wards") {
      bins = bins.filter((b) => b.ward === session.ward);
    }

    const route = computeCollectionRoute(bins, [], threshold);
    return NextResponse.json({
      count: bins.length,
      overflowCount: route.stops.length,
      bins,
      route,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to fetch bins" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Only Administrators can register smart bins." }, { status: 403 });
  }

  try {
    const body = await request.json();
    const binCode = String(body?.bin_code || "").trim().toUpperCase();
    const name = String(body?.name || "").trim();
    const ward = String(body?.ward || "").trim();
    const category = String(body?.category || "Recyclable / Dry").trim();
    const latitude = Number(body?.latitude);
    const longitude = Number(body?.longitude);
    const capacityKg = Number(body?.capacity_kg ?? 200);
    const fillLevel = Math.min(100, Math.max(0, Number(body?.fill_level ?? 10)));

    if (!binCode || !name || !ward || Number.isNaN(latitude) || Number.isNaN(longitude)) {
      return NextResponse.json(
        { error: "bin_code, name, ward, latitude, and longitude are required." },
        { status: 400 }
      );
    }
    if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
      return NextResponse.json({ error: "GPS coordinates out of valid range." }, { status: 400 });
    }

    const db = getDb();
    if (db.prepare("SELECT id FROM bins WHERE bin_code = ?").get(binCode)) {
      return NextResponse.json({ error: `Bin code '${binCode}' already exists.` }, { status: 409 });
    }

    const status = fillLevel >= 75 ? "Overflow" : fillLevel >= 60 ? "Near Full" : "Active";
    const info = db
      .prepare(`
        INSERT INTO bins (
          bin_code, name, ward, category, latitude, longitude,
          fill_level, battery_pct, temperature_c, capacity_kg, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 100, 25.0, ?, ?)
      `)
      .run(binCode, name, ward, category, latitude, longitude, fillLevel, capacityKg, status);

    const created = db.prepare("SELECT * FROM bins WHERE id = ?").get(info.lastInsertRowid);
    return NextResponse.json({ success: true, bin: created }, { status: 201 });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to register bin" },
      { status: 500 }
    );
  }
}
