import { NextRequest, NextResponse } from "next/server";
import { getDb, UserRecord, UserRole, verifyPassword } from "@/lib/db";
import { dashboardPathForRole, SESSION_COOKIE_NAME, signSessionToken } from "@/lib/auth";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const demoRole = body?.demoRole as UserRole | undefined;
    const selectedRole = body?.selectedRole as UserRole | undefined;
    const identifier = String(body?.email || body?.username || "").trim().toLowerCase();
    const password = String(body?.password || "");

    const db = getDb();
    let user: UserRecord | undefined;

    if (demoRole && ["citizen", "staff", "admin"].includes(demoRole)) {
      const demoEmailMap: Record<UserRole, string> = {
        citizen: "citizen@ecosmart.org",
        staff: "staff1@ecosmart.org",
        admin: "admin@ecosmart.org",
      };
      user = db
        .prepare("SELECT * FROM users WHERE email = ? AND is_active = 1")
        .get(demoEmailMap[demoRole]) as unknown as UserRecord | undefined;
      if (!user) {
        user = db
          .prepare("SELECT * FROM users WHERE role = ? AND is_active = 1 ORDER BY id ASC LIMIT 1")
          .get(demoRole) as unknown as UserRecord | undefined;
      }
      if (!user) {
        return NextResponse.json({ error: `No active ${demoRole} account found.` }, { status: 404 });
      }
    } else {
      if (!identifier || !password) {
        return NextResponse.json({ error: "Email and password are required." }, { status: 400 });
      }
      user = db
        .prepare("SELECT * FROM users WHERE LOWER(email) = ? OR LOWER(name) = ?")
        .get(identifier, identifier) as unknown as UserRecord | undefined;

      if (!user || !verifyPassword(password, user.password_hash)) {
        return NextResponse.json({ error: "Invalid email or password." }, { status: 401 });
      }
      if (!user.is_active) {
        return NextResponse.json({ error: "This account has been deactivated." }, { status: 403 });
      }
      if (selectedRole && user.role !== selectedRole) {
        return NextResponse.json(
          {
            error: `Role mismatch: this account is registered as '${user.role}'. Please select the '${user.role}' role tab.`,
          },
          { status: 403 }
        );
      }
    }

    const token = signSessionToken(user.id, user.role);
    const redirectTo = dashboardPathForRole(user.role);

    const response = NextResponse.json({
      success: true,
      user: {
        id: user.id,
        name: user.name,
        email: user.email,
        role: user.role,
        ward: user.ward,
        eco_points: user.eco_points,
      },
      redirectTo,
    });

    response.cookies.set(SESSION_COOKIE_NAME, token, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 7 * 24 * 60 * 60,
    });

    return response;
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Authentication failed" },
      { status: 500 }
    );
  }
}
