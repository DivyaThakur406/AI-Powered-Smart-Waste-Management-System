import { NextRequest, NextResponse } from "next/server";
import { getDb, PickupRecord } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function GET() {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  try {
    const db = getDb();
    let sql = `
      SELECT p.*, c.name AS citizen_name, s.name AS staff_name
      FROM pickups p
      LEFT JOIN users c ON p.citizen_id = c.id
      LEFT JOIN users s ON p.staff_id = s.id
    `;
    let params: (string | number)[] = [];

    if (session.role === "citizen") {
      sql += " WHERE p.citizen_id = ? ";
      params = [session.id];
    } else if (session.role === "staff") {
      sql += " WHERE p.staff_id = ? ";
      params = [session.id];
    }

    sql += " ORDER BY p.id DESC LIMIT 100";
    const pickups = db.prepare(sql).all(...params) as unknown as PickupRecord[];
    return NextResponse.json({ pickups });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to fetch pickups" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  try {
    const body = await request.json();
    const itemName = String(body?.item_name || "").trim();
    const category = String(body?.category || "").trim();
    const weightKg = Number(body?.estimated_weight_kg ?? 1.0);
    const latitude = body?.latitude !== undefined && body?.latitude !== null ? Number(body.latitude) : 12.9716;
    const longitude = body?.longitude !== undefined && body?.longitude !== null ? Number(body.longitude) : 77.5946;
    const address = String(body?.address || "Curbside Smart Zone").trim();
    const ward = String(body?.ward || session.ward || "Ward 111 - Shantala Nagar").trim();

    if (!itemName || !category || Number.isNaN(weightKg) || weightKg <= 0) {
      return NextResponse.json(
        { error: "item_name, category, and positive estimated_weight_kg are required." },
        { status: 400 }
      );
    }

    const db = getDb();
    const info = db
      .prepare(`
        INSERT INTO pickups (
          citizen_id, item_name, category, estimated_weight_kg,
          latitude, longitude, address, ward, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')
      `)
      .run(session.id, itemName, category, weightKg, latitude, longitude, address, ward);

    const pickup = db
      .prepare(`
        SELECT p.*, c.name AS citizen_name, s.name AS staff_name
        FROM pickups p
        LEFT JOIN users c ON p.citizen_id = c.id
        LEFT JOIN users s ON p.staff_id = s.id
        WHERE p.id = ?
      `)
      .get(info.lastInsertRowid);

    return NextResponse.json({ success: true, pickup }, { status: 201 });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to create pickup" },
      { status: 500 }
    );
  }
}
