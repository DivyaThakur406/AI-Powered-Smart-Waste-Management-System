import { NextRequest, NextResponse } from "next/server";
import { getDb, BinRecord } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function PATCH(
  _request: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "staff" && session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Staff or Admin access required." }, { status: 403 });
  }

  try {
    const { id } = await context.params;
    const db = getDb();
    const existing = db.prepare("SELECT * FROM bins WHERE id = ?").get(Number(id)) as unknown as BinRecord | undefined;
    if (!existing) {
      return NextResponse.json({ error: "Smart bin not found." }, { status: 404 });
    }

    if (session.role === "staff" && session.ward !== "All Wards" && existing.ward !== session.ward) {
      return NextResponse.json({ error: "Forbidden: You can only service bins in your assigned zone." }, { status: 403 });
    }

    db.prepare(`
      UPDATE bins
      SET fill_level = 0, status = 'Active', last_emptied_at = datetime('now'), last_reading_at = datetime('now')
      WHERE id = ?
    `).run(Number(id));

    const updated = db.prepare("SELECT * FROM bins WHERE id = ?").get(Number(id));
    return NextResponse.json({ success: true, bin: updated });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to empty smart bin" },
      { status: 500 }
    );
  }
}
