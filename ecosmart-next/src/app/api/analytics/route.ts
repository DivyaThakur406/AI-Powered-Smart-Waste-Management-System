import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";

export async function GET() {
  try {
    const session = await getSessionUser();
    if (!session) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    if (session.role !== "admin") {
      return NextResponse.json({ error: "Forbidden: Administrator access required." }, { status: 403 });
    }

    const db = getDb();

    const scanTotals = db
      .prepare(`
        SELECT
          COUNT(*) AS totalScans,
          COALESCE(SUM(estimated_weight_kg), 0) AS totalScannedKg,
          COALESCE(SUM(co2_saved_kg), 0) AS totalCo2SavedKg
        FROM scans
      `)
      .get() as unknown as { totalScans: number; totalScannedKg: number; totalCo2SavedKg: number };

    const scanBreakdown = db
      .prepare("SELECT category, COUNT(*) AS count, ROUND(SUM(estimated_weight_kg), 2) AS weightKg FROM scans GROUP BY category")
      .all() as unknown as { category: string; count: number; weightKg: number }[];

    const binBreakdown = db
      .prepare("SELECT category, COUNT(*) AS count, ROUND(SUM(daily_tonnage), 2) AS tonnage FROM bins GROUP BY category")
      .all() as unknown as { category: string; count: number; tonnage: number }[];

    const categoryMap = new Map<string, { category: string; scans: number; municipalNodes: number; dailyTonnage: number }>();
    for (const s of scanBreakdown) {
      categoryMap.set(s.category, { category: s.category, scans: s.count, municipalNodes: 0, dailyTonnage: 0 });
    }
    for (const b of binBreakdown) {
      const existing = categoryMap.get(b.category) || {
        category: b.category,
        scans: 0,
        municipalNodes: 0,
        dailyTonnage: 0,
      };
      existing.municipalNodes = b.count;
      existing.dailyTonnage = b.tonnage;
      categoryMap.set(b.category, existing);
    }

    const wardAnalytics = db
      .prepare(`
        SELECT
          ward,
          ROUND(AVG(fill_level), 1) AS avgFillLevel,
          ROUND(AVG(organic_pct + dry_pct), 1) AS diversionEfficiency,
          ROUND(SUM(daily_tonnage), 1) AS dailyTonnage
        FROM bins
        GROUP BY ward
        ORDER BY avgFillLevel DESC
      `)
      .all();

    const binStats = db
      .prepare(`
        SELECT
          COUNT(*) AS totalBins,
          SUM(CASE WHEN fill_level >= 75 THEN 1 ELSE 0 END) AS overflowBins
        FROM bins
      `)
      .get() as unknown as { totalBins: number; overflowBins: number };

    const pickupStats = db
      .prepare(`
        SELECT
          COUNT(*) AS totalPickups,
          SUM(CASE WHEN status IN ('Pending', 'Assigned') THEN 1 ELSE 0 END) AS pendingPickups,
          SUM(CASE WHEN status IN ('Collected', 'Completed') THEN 1 ELSE 0 END) AS collectedPickups,
          COALESCE(SUM(CASE WHEN status IN ('Collected', 'Completed') THEN estimated_weight_kg ELSE 0 END), 0) AS collectedKg
        FROM pickups
      `)
      .get() as unknown as {
        totalPickups: number;
        pendingPickups: number;
        collectedPickups: number;
        collectedKg: number;
      };

    const userStats = db
      .prepare(`
        SELECT
          SUM(CASE WHEN role = 'citizen' THEN 1 ELSE 0 END) AS totalCitizens,
          SUM(CASE WHEN role = 'staff' AND is_active = 1 THEN 1 ELSE 0 END) AS totalStaff
        FROM users
      `)
      .get() as unknown as { totalCitizens: number; totalStaff: number };

    return NextResponse.json({
      kpis: {
        totalScans: scanTotals.totalScans,
        totalScannedKg: Number(scanTotals.totalScannedKg.toFixed(2)),
        totalCo2SavedKg: Number(scanTotals.totalCo2SavedKg.toFixed(2)),
        totalWasteDivertedKg: Number((scanTotals.totalScannedKg + pickupStats.collectedKg).toFixed(2)),
        totalBins: binStats.totalBins || 0,
        overflowBins: binStats.overflowBins || 0,
        pendingPickups: pickupStats.pendingPickups || 0,
        collectedPickups: pickupStats.collectedPickups || 0,
        totalCitizens: userStats.totalCitizens || 0,
        totalStaff: userStats.totalStaff || 0,
      },
      categoryBreakdown: Array.from(categoryMap.values()),
      wardAnalytics,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to compute analytics" },
      { status: 500 }
    );
  }
}
