import { NextRequest, NextResponse } from "next/server";
import { getDb, hashPassword, UserRecord } from "@/lib/db";
import { dashboardPathForRole, getSessionUser, SESSION_COOKIE_NAME, signSessionToken } from "@/lib/auth";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const name = String(body?.name || "").trim();
    const email = String(body?.email || "").trim().toLowerCase();
    const password = String(body?.password || "");
    const role = body?.role || "citizen";
    const ward = role === "admin"
      ? "All Wards"
      : String(body?.ward || "Ward 111 - Shantala Nagar").trim();

    if (!["citizen", "staff", "admin"].includes(role)) {
      return NextResponse.json({ error: "Please select a valid registration role." }, { status: 400 });
    }

    if (role === "admin") {
      const currentUser = await getSessionUser();
      if (currentUser?.role !== "admin") {
        return NextResponse.json(
          { error: "Administrator registration requires an active administrator session." },
          { status: 403 }
        );
      }
    }

    if (name.length < 2) {
      return NextResponse.json({ error: "Full name must be at least 2 characters." }, { status: 400 });
    }
    if (!email.includes("@") || !email.includes(".")) {
      return NextResponse.json({ error: "Please enter a valid email address." }, { status: 400 });
    }
    if (password.length < 6) {
      return NextResponse.json({ error: "Password must be at least 6 characters." }, { status: 400 });
    }

    const db = getDb();
    const existing = db.prepare("SELECT id FROM users WHERE LOWER(email) = ?").get(email);
    if (existing) {
      return NextResponse.json({ error: "An account with this email already exists." }, { status: 409 });
    }

    const info = db
      .prepare(`
        INSERT INTO users (name, email, password_hash, role, ward, eco_points, is_active)
        VALUES (?, ?, ?, ?, ?, ?, 1)
      `)
      .run(name, email, hashPassword(password), role, ward, role === "citizen" ? 20 : 0);

    const created = db
      .prepare("SELECT id, name, email, role, ward, eco_points FROM users WHERE id = ?")
      .get(info.lastInsertRowid) as unknown as UserRecord;

    const token = signSessionToken(created.id, created.role);
    const response = NextResponse.json(
      {
        success: true,
        user: created,
        redirectTo: dashboardPathForRole(created.role),
      },
      { status: 201 }
    );

    response.cookies.set(SESSION_COOKIE_NAME, token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: 7 * 24 * 60 * 60,
    });

    return response;
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Registration failed" },
      { status: 500 }
    );
  }
}
