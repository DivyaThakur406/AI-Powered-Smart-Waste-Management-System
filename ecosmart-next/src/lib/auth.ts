import crypto from "crypto";
import { cookies } from "next/headers";
import { getDb, UserRecord, UserRole } from "@/lib/db";

export const SESSION_COOKIE_NAME = "ecosmart_session";
const DEVELOPMENT_SESSION_SECRET = crypto.randomBytes(32).toString("base64url");

function getSessionSecret(): string {
  const configuredSecret = process.env.SESSION_SECRET?.trim();
  if (configuredSecret) return configuredSecret;
  if (process.env.NODE_ENV === "production") {
    throw new Error("SESSION_SECRET must be configured in production.");
  }
  return DEVELOPMENT_SESSION_SECRET;
}

export interface SessionUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  ward: string;
  eco_points: number;
}

export function signSessionToken(userId: number, role: UserRole): string {
  const payload = Buffer.from(
    JSON.stringify({ uid: userId, role, exp: Date.now() + 7 * 24 * 60 * 60 * 1000 })
  ).toString("base64url");
  const sig = crypto.createHmac("sha256", getSessionSecret()).update(payload).digest("base64url");
  return `${payload}.${sig}`;
}

export function verifySessionToken(token: string | undefined): { uid: number; role: UserRole } | null {
  if (!token || !token.includes(".")) return null;
  const [payload, sig] = token.split(".");
  if (!payload || !sig) return null;
  const expected = crypto.createHmac("sha256", getSessionSecret()).update(payload).digest("base64url");
  const sigBuf = Buffer.from(sig);
  const expBuf = Buffer.from(expected);
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
    return null;
  }
  try {
    const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
    if (!parsed.uid || !parsed.exp || Date.now() > Number(parsed.exp)) {
      return null;
    }
    return { uid: Number(parsed.uid), role: parsed.role as UserRole };
  } catch {
    return null;
  }
}

export async function getSessionUser(): Promise<SessionUser | null> {
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  const verified = verifySessionToken(token);
  if (!verified) return null;

  const db = getDb();
  const user = db
    .prepare("SELECT id, name, email, role, ward, eco_points, is_active FROM users WHERE id = ?")
    .get(verified.uid) as unknown as (UserRecord & { is_active: number }) | undefined;

  if (!user || !user.is_active) return null;
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    role: user.role,
    ward: user.ward,
    eco_points: user.eco_points,
  };
}

export function dashboardPathForRole(role: UserRole): string {
  if (role === "admin") return "/dashboard/admin";
  if (role === "staff") return "/dashboard/staff";
  return "/dashboard/citizen";
}
