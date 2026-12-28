import { NextRequest, NextResponse } from "next/server";
import { getDb, runInTransaction, BinRecord, computeCollectionRoute } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function POST(request: NextRequest) {
  try {
    const session = await getSessionUser();
    if (!session) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    if (session.role !== "admin") {
      return NextResponse.json({ error: "Forbidden: Administrator access required." }, { status: 403 });
    }

    const body = await request.json();
    const db = getDb();

    if (body?.simulate_wave) {
      const bins = db.prepare("SELECT * FROM bins").all() as unknown as BinRecord[];
      if (bins.length === 0) {
        return NextResponse.json(
          { error: "No smart bins loaded yet. Load the Municipal Dataset first." },
          { status: 400 }
        );
      }

      const updateStmt = db.prepare(`
        UPDATE bins
        SET fill_level = ?, battery_pct = ?, temperature_c = ?, status = ?, last_reading_at = datetime('now')
        WHERE id = ?
      `);

      runInTransaction(db, () => {
        for (const b of bins) {
          const delta = Math.round((Math.random() * 22 - 3) * 10) / 10;
          const nextFill = Math.min(100, Math.max(5, Number((b.fill_level + delta).toFixed(1))));
          const nextBat = Math.max(15, Number((b.battery_pct - Math.random() * 1.5).toFixed(1)));
          const nextTemp = Number((24 + Math.random() * 6).toFixed(1));
          const status = nextFill >= 80 ? "Overflow" : nextFill >= 65 ? "Near Full" : "Active";
          updateStmt.run(nextFill, nextBat, nextTemp, status, b.id);
        }
      });

      const updatedBins = db.prepare("SELECT * FROM bins ORDER BY fill_level DESC").all() as unknown as BinRecord[];
      const route = computeCollectionRoute(updatedBins, [], 75);
      return NextResponse.json({ success: true, updated: updatedBins.length, bins: updatedBins, route });
    }

    const binId = body?.bin_id;
    const fillLevel = Number(body?.fill_level);
    const batteryPct = body?.battery_pct !== undefined ? Number(body.battery_pct) : undefined;
    const temperatureC = body?.temperature_c !== undefined ? Number(body.temperature_c) : undefined;

    if (!binId || Number.isNaN(fillLevel) || fillLevel < 0 || fillLevel > 100) {
      return NextResponse.json(
        { error: "Valid bin_id (id or bin_code) and fill_level (0-100) are required." },
        { status: 400 }
      );
    }

    const existing = db
      .prepare("SELECT * FROM bins WHERE id = ? OR bin_code = ?")
      .get(binId, String(binId)) as unknown as BinRecord | undefined;

    if (!existing) {
      return NextResponse.json({ error: `Bin '${binId}' not found.` }, { status: 404 });
    }

    const nextBat = batteryPct !== undefined && !Number.isNaN(batteryPct)
      ? Math.min(100, Math.max(0, batteryPct))
      : existing.battery_pct;
    const nextTemp = temperatureC !== undefined && !Number.isNaN(temperatureC)
      ? temperatureC
      : existing.temperature_c;
    const status = fillLevel >= 80 ? "Overflow" : fillLevel >= 65 ? "Near Full" : "Active";

    db.prepare(`
      UPDATE bins
      SET fill_level = ?, battery_pct = ?, temperature_c = ?, status = ?, last_reading_at = datetime('now')
      WHERE id = ?
    `).run(fillLevel, nextBat, nextTemp, status, existing.id);

    const updated = db.prepare("SELECT * FROM bins WHERE id = ?").get(existing.id) as unknown as BinRecord;
    return NextResponse.json({ success: true, bin: updated });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Telemetry ingestion failed" },
      { status: 500 }
    );
  }
}
