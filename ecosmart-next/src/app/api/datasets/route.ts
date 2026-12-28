import { NextRequest, NextResponse } from "next/server";
import { getDb, runInTransaction } from "@/lib/db";
import { OPEN_MUNICIPAL_WASTE_DATASET } from "@/lib/municipalDataset";
import { getSessionUser } from "@/lib/auth";

function normalizeCategory(raw: string | undefined): string {
  const val = (raw || "").toLowerCase();
  if (val.includes("organic") || val.includes("wet") || val.includes("compost")) return "Organic / Wet";
  if (val.includes("e-waste") || val.includes("ewaste") || val.includes("electronic")) return "E-Waste";
  if (val.includes("hazard") || val.includes("battery")) return "Hazardous";
  if (val.includes("reject") || val.includes("sanitary") || val.includes("general") || val.includes("trash")) {
    return "Reject / Sanitary";
  }
  return "Recyclable / Dry";
}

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
    const datasets = db.prepare("SELECT * FROM datasets ORDER BY id DESC LIMIT 20").all();
    return NextResponse.json({ datasets });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load datasets" },
      { status: 500 }
    );
  }
}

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
    const mode = body?.mode || "open_municipal";
    const db = getDb();

    const upsertBin = db.prepare(`
      INSERT INTO bins (
        bin_code, name, ward, category, latitude, longitude,
        fill_level, battery_pct, temperature_c, capacity_kg,
        daily_tonnage, organic_pct, dry_pct, ewaste_pct,
        population_density, status, predicted_overflow_hours, pickup_priority, last_reading_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
      ON CONFLICT(bin_code) DO UPDATE SET
        name = excluded.name,
        ward = excluded.ward,
        category = excluded.category,
        latitude = excluded.latitude,
        longitude = excluded.longitude,
        fill_level = excluded.fill_level,
        battery_pct = excluded.battery_pct,
        temperature_c = excluded.temperature_c,
        capacity_kg = excluded.capacity_kg,
        daily_tonnage = excluded.daily_tonnage,
        organic_pct = excluded.organic_pct,
        dry_pct = excluded.dry_pct,
        ewaste_pct = excluded.ewaste_pct,
        population_density = excluded.population_density,
        status = excluded.status,
        predicted_overflow_hours = excluded.predicted_overflow_hours,
        pickup_priority = excluded.pickup_priority,
        last_reading_at = datetime('now')
    `);

    let insertedCount = 0;
    let datasetName = "Open Municipal Urban Waste Composition Dataset";
    let sourceType = "open_municipal";

    if (mode === "bbmp_ml_sync") {
      datasetName = "Bengaluru BBMP SWM Ward Dataset + ML Overflow Forecast";
      sourceType = "bbmp_ml_sync";
      const mlUrl = (process.env.ML_SERVICE_URL || "http://localhost:8000").replace(/\/$/, "");
      let wards: Record<string, unknown>[] = [];
      const predictionsMap = new Map<string, { hours_to_overflow: number; pickup_priority: string }>();

      try {
        const wRes = await fetch(`${mlUrl}/dataset/wards`, { signal: AbortSignal.timeout(5000) });
        if (wRes.ok) {
          const wData = await wRes.json();
          wards = wData.wards || [];
          const pRes = await fetch(`${mlUrl}/predict-overflow`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              bins: wards.map((w) => ({
                bin_code: w.ward_code,
                fill_level: Number(w.avg_fill_pct || 65),
                daily_tonnage_mt: Number(w.daily_wet_mt || 14) + Number(w.daily_dry_mt || 8) + Number(w.daily_reject_mt || 2),
                population_density: Number(w.population_density || 20000),
              })),
            }),
            signal: AbortSignal.timeout(5000),
          });
          if (pRes.ok) {
            const pData = await pRes.json();
            for (const pred of pData.predictions || []) {
              predictionsMap.set(pred.bin_code, pred);
            }
          }
        }
      } catch {
        // Fallback to bundled dataset if ML service is offline
      }

      if (wards.length === 0) {
        wards = OPEN_MUNICIPAL_WASTE_DATASET.map((r) => ({
          ward_code: r.bin_code,
          ward_name: r.name,
          zone: r.ward,
          latitude: r.latitude,
          longitude: r.longitude,
          population_density: r.population_density,
          daily_wet_mt: Number((r.daily_tonnage * (r.organic_pct / 100)).toFixed(1)),
          daily_dry_mt: Number((r.daily_tonnage * (r.dry_pct / 100)).toFixed(1)),
          daily_reject_mt: Number((r.daily_tonnage * (r.ewaste_pct / 100)).toFixed(1)),
          avg_fill_pct: r.fill_level,
        }));
      }

      runInTransaction(db, () => {
        for (const w of wards) {
          const code = String(w.ward_code);
          const fill = Number(w.avg_fill_pct ?? 65);
          const wet = Number(w.daily_wet_mt ?? 12);
          const dry = Number(w.daily_dry_mt ?? 8);
          const rej = Number(w.daily_reject_mt ?? 2);
          const totalMt = Number((wet + dry + rej).toFixed(1));
          const orgPct = Math.round((wet / Math.max(1, totalMt)) * 100);
          const dryPct = Math.round((dry / Math.max(1, totalMt)) * 100);
          const ewPct = Math.max(2, 100 - orgPct - dryPct);
          const cat = orgPct >= 55 ? "Organic / Wet" : dryPct >= 42 ? "Recyclable / Dry" : "E-Waste";
          const pred = predictionsMap.get(code) || {
            hours_to_overflow: Number(Math.max(0.5, (100 - fill) / 4.2).toFixed(1)),
            pickup_priority: fill >= 85 ? "Critical" : fill >= 70 ? "High" : fill >= 50 ? "Medium" : "Low",
          };
          const status = fill >= 80 ? "Overflow" : fill >= 60 ? "Near Full" : "Active";

          upsertBin.run(
            code,
            `${w.ward_name} Smart Node`,
            String(w.zone || "North Zone"),
            cat,
            Number(w.latitude),
            Number(w.longitude),
            fill,
            88,
            26.5,
            240,
            totalMt,
            orgPct,
            dryPct,
            ewPct,
            Number(w.population_density || 20000),
            status,
            pred.hours_to_overflow,
            pred.pickup_priority
          );
          insertedCount++;
        }
      });
    } else if (mode === "open_municipal") {
      runInTransaction(db, () => {
        for (const r of OPEN_MUNICIPAL_WASTE_DATASET) {
          const status = r.fill_level >= 80 ? "Overflow" : r.fill_level >= 65 ? "Near Full" : "Active";
          const predHrs = Number(Math.max(0.5, (100 - r.fill_level) / 4.0).toFixed(1));
          const prio = r.fill_level >= 85 ? "Critical" : r.fill_level >= 70 ? "High" : "Medium";
          upsertBin.run(
            r.bin_code, r.name, r.ward, r.category, r.latitude, r.longitude,
            r.fill_level, r.battery_pct, r.temperature_c, r.capacity_kg,
            r.daily_tonnage, r.organic_pct, r.dry_pct, r.ewaste_pct,
            r.population_density, status, predHrs, prio
          );
          insertedCount++;
        }
      });
    } else if (mode === "csv") {
      const rows = Array.isArray(body?.rows) ? body.rows : [];
      if (rows.length === 0) {
        return NextResponse.json({ error: "CSV contains no data rows." }, { status: 400 });
      }
      datasetName = String(body?.name || "Uploaded Municipal CSV Dataset");
      sourceType = "uploaded_csv";

      runInTransaction(db, () => {
        rows.slice(0, 200).forEach((raw: Record<string, unknown>, idx: number) => {
          const lat = Number(raw.latitude ?? raw.lat ?? raw.Latitude ?? 12.9716);
          const lng = Number(raw.longitude ?? raw.lng ?? raw.lon ?? raw.Longitude ?? 77.5946);
          if (Number.isNaN(lat) || Number.isNaN(lng) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
            return;
          }
          const binCode = String(
            raw.bin_code ?? raw.bin_id ?? raw.id ?? `CSV-BIN-${String(idx + 1).padStart(3, "0")}`
          ).trim();
          const name = String(raw.name ?? raw.location ?? raw.station ?? `CSV Node ${idx + 1}`).trim();
          const ward = String(raw.ward ?? raw.zone ?? raw.district ?? "Imported Ward").trim();
          const category = normalizeCategory(String(raw.category ?? raw.waste_type ?? "Recyclable / Dry"));
          const fill = Math.min(100, Math.max(0, Number(raw.fill_level ?? raw.fill ?? 55)));
          const battery = Math.min(100, Math.max(0, Number(raw.battery_pct ?? raw.battery ?? 90)));
          const temp = Number(raw.temperature_c ?? raw.temp ?? 25.5);
          const capacity = Number(raw.capacity_kg ?? raw.capacity ?? 200);
          const tonnage = Number(raw.daily_tonnage ?? raw.tonnage ?? 12.0);
          const orgPct = Number(raw.organic_pct ?? 50);
          const dryPct = Number(raw.dry_pct ?? 40);
          const ewPct = Number(raw.ewaste_pct ?? 10);
          const pop = Math.round(Number(raw.population_density ?? 15000));
          const status = fill >= 80 ? "Overflow" : fill >= 65 ? "Near Full" : "Active";

          upsertBin.run(
            binCode,
            name,
            ward,
            category,
            lat,
            lng,
            fill,
            battery,
            temp,
            capacity,
            tonnage,
            orgPct,
            dryPct,
            ewPct,
            pop,
            status,
            Number(Math.max(0.5, (100 - fill) / 4.0).toFixed(1)),
            fill >= 85 ? "Critical" : fill >= 70 ? "High" : "Medium"
          );
          insertedCount++;
        });
      });

      if (insertedCount === 0) {
        return NextResponse.json(
          { error: "No valid rows with coordinates found in CSV." },
          { status: 400 }
        );
      }
    } else {
      return NextResponse.json({ error: "Unsupported dataset mode." }, { status: 400 });
    }

    const dsInfo = db
      .prepare("INSERT INTO datasets (name, source_type, row_count, summary_json) VALUES (?, ?, ?, ?)")
      .run(datasetName, sourceType, insertedCount, JSON.stringify({ imported: insertedCount, mode }));

    return NextResponse.json(
      {
        success: true,
        datasetId: dsInfo.lastInsertRowid,
        datasetName,
        importedRows: insertedCount,
      },
      { status: 201 }
    );
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Dataset import failed" },
      { status: 500 }
    );
  }
}
