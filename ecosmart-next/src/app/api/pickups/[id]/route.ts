import { NextRequest, NextResponse } from "next/server";
import { getDb, PickupRecord } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

const ALLOWED_STATUSES = ["Pending", "Assigned", "En Route", "Collected", "Completed"];

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "admin" && session.role !== "staff") {
    return NextResponse.json({ error: "Forbidden: Only Staff or Admin can update pickup tasks." }, { status: 403 });
  }

  try {
    const { id } = await context.params;
    const body = await request.json();
    const status = body?.status ? String(body.status).trim() : undefined;
    const staffId = body?.staff_id !== undefined ? Number(body.staff_id) : undefined;

    const db = getDb();
    const existing = db.prepare("SELECT * FROM pickups WHERE id = ?").get(Number(id)) as unknown as PickupRecord | undefined;
    if (!existing) {
      return NextResponse.json({ error: "Pickup request not found." }, { status: 404 });
    }

    if (session.role === "staff" && existing.staff_id && existing.staff_id !== session.id) {
      return NextResponse.json({ error: "Forbidden: Task is assigned to another staff member." }, { status: 403 });
    }

    if (staffId !== undefined) {
      if (session.role !== "admin") {
        return NextResponse.json({ error: "Only Administrators can assign staff members." }, { status: 403 });
      }
      const nextStatus = status && ALLOWED_STATUSES.includes(status) ? status : "Assigned";
      db.prepare("UPDATE pickups SET staff_id = ?, status = ?, updated_at = datetime('now') WHERE id = ?")
        .run(staffId || null, nextStatus, Number(id));
    } else if (status) {
      if (!ALLOWED_STATUSES.includes(status)) {
        return NextResponse.json({ error: `Invalid status. Allowed: ${ALLOWED_STATUSES.join(", ")}` }, { status: 400 });
      }
      const nextStaffId = existing.staff_id || (session.role === "staff" ? session.id : null);
      db.prepare("UPDATE pickups SET staff_id = ?, status = ?, updated_at = datetime('now') WHERE id = ?")
        .run(nextStaffId, status, Number(id));

      // Award +25 Eco-Points when a Citizen's pickup is completed/collected
      if ((status === "Completed" || status === "Collected") && existing.citizen_id && existing.status !== "Completed" && existing.status !== "Collected") {
        db.prepare("UPDATE users SET eco_points = eco_points + 25 WHERE id = ?").run(existing.citizen_id);
      }
    }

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
      { error: err instanceof Error ? err.message : "Failed to update pickup" },
      { status: 500 }
    );
  }
}
