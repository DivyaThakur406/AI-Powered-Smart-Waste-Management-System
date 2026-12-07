import { NextRequest, NextResponse } from "next/server";
import { getDb, PickupRecord } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Only Administrators can assign pickup tasks." }, { status: 403 });
  }

  try {
    const { id } = await context.params;
    const body = await request.json();
    const staffId = Number(body?.staff_id);
    if (!staffId) {
      return NextResponse.json({ error: "staff_id is required." }, { status: 400 });
    }

    const db = getDb();
    const existing = db.prepare("SELECT * FROM pickups WHERE id = ?").get(Number(id)) as unknown as PickupRecord | undefined;
    if (!existing) {
      return NextResponse.json({ error: "Pickup request not found." }, { status: 404 });
    }

    const staff = db.prepare("SELECT id, role, is_active FROM users WHERE id = ?").get(staffId) as
      | { id: number; role: string; is_active: number }
      | undefined;
    if (!staff || staff.role !== "staff" || !staff.is_active) {
      return NextResponse.json({ error: "Selected user is not an active Collection Staff member." }, { status: 400 });
    }

    db.prepare("UPDATE pickups SET staff_id = ?, status = 'Assigned', updated_at = datetime('now') WHERE id = ?")
      .run(staffId, Number(id));

    const updated = db
      .prepare(`
        SELECT p.*, c.name AS citizen_name, s.name AS staff_name
        FROM pickups p
        LEFT JOIN users c ON p.citizen_id = c.id
        LEFT JOIN users s ON p.staff_id = s.id
        WHERE p.id = ?
      `)
      .get(Number(id));

    return NextResponse.json({ success: true, pickup: updated });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to assign pickup" },
      { status: 500 }
    );
  }
}
