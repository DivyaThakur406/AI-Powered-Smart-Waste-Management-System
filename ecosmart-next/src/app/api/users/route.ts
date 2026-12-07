import { NextRequest, NextResponse } from "next/server";
import { getDb, hashPassword } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function GET() {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Admin access required." }, { status: 403 });
  }

  const db = getDb();
  const users = db
    .prepare("SELECT id, name, email, role, ward, eco_points, is_active, created_at FROM users ORDER BY id ASC")
    .all();

  return NextResponse.json({ users });
}

export async function POST(request: NextRequest) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Admin access required." }, { status: 403 });
  }

  try {
    const body = await request.json();
    const name = String(body?.name || "").trim();
    const email = String(body?.email || "").trim().toLowerCase();
    const password = String(body?.password || "Staff@123");
    const role = body?.role === "admin" ? "admin" : body?.role === "citizen" ? "citizen" : "staff";
    const ward = String(body?.ward || "Ward 111 - Shantala Nagar").trim();

    if (name.length < 2 || !email.includes("@")) {
      return NextResponse.json({ error: "Valid name and email are required." }, { status: 400 });
    }
    if (password.length < 6) {
      return NextResponse.json({ error: "Password must be at least 6 characters." }, { status: 400 });
    }

    const db = getDb();
    if (db.prepare("SELECT id FROM users WHERE LOWER(email) = ?").get(email)) {
      return NextResponse.json({ error: "Email is already registered." }, { status: 409 });
    }

    const info = db
      .prepare(`
        INSERT INTO users (name, email, password_hash, role, ward, eco_points, is_active)
        VALUES (?, ?, ?, ?, ?, 0, 1)
      `)
      .run(name, email, hashPassword(password), role, ward);

    const created = db
      .prepare("SELECT id, name, email, role, ward, eco_points, is_active, created_at FROM users WHERE id = ?")
      .get(info.lastInsertRowid);

    return NextResponse.json({ success: true, user: created }, { status: 201 });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to create user" },
      { status: 500 }
    );
  }
}

export async function PATCH(request: NextRequest) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Admin access required." }, { status: 403 });
  }

  const body = await request.json();
  const userId = Number(body?.user_id);
  const newWard = body?.ward ? String(body.ward).trim() : undefined;

  if (!userId) {
    return NextResponse.json({ error: "user_id is required." }, { status: 400 });
  }

  const db = getDb();
  if (newWard !== undefined) {
    db.prepare("UPDATE users SET ward = ? WHERE id = ?").run(newWard, userId);
    return NextResponse.json({ success: true, user_id: userId, ward: newWard });
  }

  if (userId === session.id) {
    return NextResponse.json({ error: "Cannot toggle your own active status." }, { status: 400 });
  }

  const target = db.prepare("SELECT is_active FROM users WHERE id = ?").get(userId) as { is_active: number } | undefined;
  if (!target) {
    return NextResponse.json({ error: "User not found." }, { status: 404 });
  }

  const nextActive = target.is_active ? 0 : 1;
  db.prepare("UPDATE users SET is_active = ? WHERE id = ?").run(nextActive, userId);
  return NextResponse.json({ success: true, user_id: userId, is_active: Boolean(nextActive) });
}
