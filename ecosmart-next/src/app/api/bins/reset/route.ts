import { NextRequest, NextResponse } from "next/server";
import { getDb, runInTransaction, BinRecord, computeCollectionRoute } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function PATCH(request: NextRequest) {
  const session = await getSessionUser();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  if (session.role !== "staff" && session.role !== "admin") {
    return NextResponse.json({ error: "Forbidden: Staff or Admin access required." }, { status: 403 });
  }

  try {
    const body = await request.json().catch(() => ({}));
    const db = getDb();
    const binId = body?.bin_id ? Number(body.bin_id) : undefined;
    const binIds: number[] | undefined = Array.isArray(body?.bin_ids) ? body.bin_ids : undefined;

    let resetCount = 0;
    if (binId) {
      const res = db
        .prepare("UPDATE bins SET fill_level = 0, status = 'Active', last_reading_at = datetime('now') WHERE id = ?")
        .run(binId);
      resetCount = Number(res.changes);
    } else if (binIds && binIds.length > 0) {
      const stmt = db.prepare(
        "UPDATE bins SET fill_level = 0, status = 'Active', last_reading_at = datetime('now') WHERE id = ?"
      );
      runInTransaction(db, () => {
        for (const id of binIds) {
          resetCount += Number(stmt.run(id).changes);
        }
      });
    } else {
      const res = db
        .prepare(
          "UPDATE bins SET fill_level = 0, status = 'Active', last_reading_at = datetime('now') WHERE fill_level >= 75"
        )
        .run();
      resetCount = Number(res.changes);
    }

    const bins = db.prepare("SELECT * FROM bins ORDER BY fill_level DESC").all() as unknown as BinRecord[];
    const route = computeCollectionRoute(bins, [], 75);

    return NextResponse.json({ success: true, resetCount, bins, route });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to reset collected bins" },
      { status: 500 }
    );
  }
}
