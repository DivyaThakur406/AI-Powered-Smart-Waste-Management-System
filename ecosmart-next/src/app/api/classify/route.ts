import { NextRequest, NextResponse } from "next/server";
import { GoogleGenAI, Type } from "@google/genai";
import { getDb } from "@/lib/db";
import { getSessionUser } from "@/lib/auth";
import { getGeminiApiKey } from "@/lib/geminiConfig";

const CLASSIFICATION_SCHEMA = {
  type: Type.OBJECT,
  properties: {
    item_name: { type: Type.STRING },
    category: { type: Type.STRING, enum: ["Organic / Wet", "Recyclable / Dry", "E-Waste", "Hazardous"] },
    confidence: { type: Type.NUMBER },
    bin_color: { type: Type.STRING, enum: ["Green", "Blue", "Red", "Yellow"] },
    disposal_steps: { type: Type.ARRAY, items: { type: Type.STRING } },
    estimated_weight_kg: { type: Type.NUMBER },
    co2_saved_kg: { type: Type.NUMBER },
  },
  required: ["item_name", "category", "confidence", "bin_color", "disposal_steps", "estimated_weight_kg", "co2_saved_kg"],
};

function isGeminiCredentialError(error: unknown): boolean {
  if (typeof error === "object" && error !== null) {
    if ("status" in error && (error.status === 401 || error.status === 403)) return true;
    if ("statusCode" in error && (error.statusCode === 401 || error.statusCode === 403)) return true;
  }
  return error instanceof Error && /api[\s_-]*key|credential|unauthorized|permission denied|invalid authentication/i.test(error.message);
}

function runFallbackAnalyzer(fileName: string, byteSize: number) {
  const lower = fileName.toLowerCase();
  if (lower.includes("banana") || lower.includes("organic") || lower.includes("peel") || lower.includes("food")) {
    return {
      item_name: "Organic Food / Fruit Peel",
      category: "Organic / Wet",
      confidence: 88.4,
      bin_color: "Green",
      disposal_steps: [
        "Remove any plastic stickers or packaging wraps.",
        "Drain excess liquid before bagging.",
        "Deposit in the Green Organic / Composting Bin.",
      ],
      estimated_weight_kg: 0.35,
      co2_saved_kg: 0.62,
      top3_probabilities: [
        { label: "organic", confidence: 88.4 },
        { label: "trash", confidence: 7.2 },
        { label: "paper", confidence: 4.4 },
      ],
      model_name: "Local Fallback Analyzer",
      inference_ms: 4.0,
    };
  }
  if (lower.includes("battery") || lower.includes("lithium") || lower.includes("ewaste") || lower.includes("e-waste") || lower.includes("phone")) {
    return {
      item_name: "Lithium-Ion Battery / E-Waste",
      category: "E-Waste",
      confidence: 91.2,
      bin_color: "Red",
      disposal_steps: [
        "Tape exposed battery terminals to prevent short circuits.",
        "Do not crush or place in regular household trash.",
        "Drop at a Red E-Waste kiosk or schedule curbside pickup.",
      ],
      estimated_weight_kg: 0.45,
      co2_saved_kg: 1.45,
      top3_probabilities: [
        { label: "hazardous", confidence: 91.2 },
        { label: "metal", confidence: 5.8 },
        { label: "plastic", confidence: 3.0 },
      ],
      model_name: "Local Fallback Analyzer",
      inference_ms: 4.0,
    };
  }
  const estWeight = Number(Math.max(0.15, Math.min(2.5, byteSize / 200000)).toFixed(2));
  return {
    item_name: "PET Plastic Bottle",
    category: "Recyclable / Dry",
    confidence: 89.7,
    bin_color: "Blue",
    disposal_steps: [
      "Empty remaining liquid and rinse lightly.",
      "Crush flat to save collection bin volume.",
      "Place in the Blue Dry / Recyclable Bin.",
    ],
    estimated_weight_kg: estWeight,
    co2_saved_kg: Number((estWeight * 1.8).toFixed(2)),
    top3_probabilities: [
      { label: "plastic", confidence: 89.7 },
      { label: "glass", confidence: 6.1 },
      { label: "metal", confidence: 4.2 },
    ],
    model_name: "Local Fallback Analyzer",
    inference_ms: 4.0,
  };
}

export async function GET() {
  try {
    const session = await getSessionUser();
    if (!session) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }

    const db = getDb();
    const scans = (
      session?.role === "citizen"
        ? db.prepare("SELECT * FROM scans WHERE user_id = ? ORDER BY id DESC LIMIT 25").all(session.id)
        : db.prepare("SELECT * FROM scans ORDER BY id DESC LIMIT 25").all()
    ).map((row: Record<string, unknown>) => {
      const steps = JSON.parse((row.disposal_instructions as string) || "[]");
      const mlMeta = row.ml_metadata ? JSON.parse(row.ml_metadata as string) : null;
      return { ...row, disposal_steps: steps, disposal_instructions: steps, ml_metadata: mlMeta };
    });

    const geminiConfigured = Boolean(getGeminiApiKey());

    return NextResponse.json({ scans, geminiConfigured });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load scans" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const session = await getSessionUser();
    let base64Data = "";
    let mimeType = "image/jpeg";
    let imagePreview = "";
    let fileName = "waste_sample.jpg";
    let imageBuffer: Buffer;

    const contentType = request.headers.get("content-type") || "";
    if (contentType.includes("multipart/form-data")) {
      const formData = await request.formData();
      const file = formData.get("image") as File | null;
      if (!file) return NextResponse.json({ error: "No image file provided" }, { status: 400 });
      if (!file.type.startsWith("image/")) {
        return NextResponse.json({ error: "Uploaded file must be a valid image" }, { status: 400 });
      }
      fileName = file.name || fileName;
      mimeType = file.type || "image/jpeg";
      imageBuffer = Buffer.from(await file.arrayBuffer());
      base64Data = imageBuffer.toString("base64");
      imagePreview = `data:${mimeType};base64,${base64Data.slice(0, 120000)}`;
    } else {
      const body = await request.json();
      if (!body?.imageBase64) return NextResponse.json({ error: "imageBase64 is required" }, { status: 400 });
      fileName = String(body.fileName || fileName);
      base64Data = String(body.imageBase64).replace(/^data:image\/\w+;base64,/, "");
      mimeType = body.mimeType || "image/jpeg";
      imageBuffer = Buffer.from(base64Data, "base64");
    }

    let result: {
      item_name: string;
      category: string;
      confidence: number;
      bin_color: string;
      disposal_steps: string[];
      estimated_weight_kg: number;
      co2_saved_kg: number;
      model_name?: string;
      inference_ms?: number;
      top3_probabilities?: { label: string; confidence: number }[];
    } | null = null;
    let fallbackUsed = false;

    // 1. Primary Inference: Python FastAPI TrashNet ML Service
    const mlUrl = (process.env.ML_SERVICE_URL || "http://localhost:8000").replace(/\/$/, "");
    try {
      const mlFd = new FormData();
      mlFd.append("image", new Blob([new Uint8Array(imageBuffer)], { type: mimeType }), fileName);
      const mlRes = await fetch(`${mlUrl}/predict-waste`, {
        method: "POST",
        body: mlFd,
        signal: AbortSignal.timeout(8000),
      });
      if (mlRes.ok) {
        result = await mlRes.json();
      }
    } catch {
      // Python ML service offline -> continue to Gemini or local fallback
    }

    // 2. Optional Gemini Enrichment (gemini-4-hydrogen with gemini-3.5-flash-lite fallback)
    const apiKey = getGeminiApiKey();
    const hasKey = Boolean(apiKey);
    let geminiConfigured = hasKey;
    if (hasKey && (!result || mimeType !== "image/svg+xml")) {
      try {
        const ai = new GoogleGenAI({ apiKey });
        let geminiSucceeded = false;
        for (const geminiModel of ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]) {
          try {
            const response = await ai.models.generateContent({
              model: geminiModel,
              contents: [
                {
                  role: "user",
                  parts: [
                    {
                      text:
                        "Inspect this waste item image. Identify the exact object, category (Organic / Wet -> Green, Recyclable / Dry -> Blue, E-Waste -> Red, Hazardous -> Yellow), confidence (0-100), 3 concise disposal steps, weight kg, and CO2 saved kg.",
                    },
                    { inlineData: { mimeType, data: base64Data } },
                  ],
                },
              ],
              config: { responseMimeType: "application/json", responseSchema: CLASSIFICATION_SCHEMA },
            });
            if (response.text) {
              const gem = JSON.parse(response.text);
              if (result) {
                result.item_name = gem.item_name || result.item_name;
                if (Array.isArray(gem.disposal_steps) && gem.disposal_steps.length > 0) {
                  result.disposal_steps = gem.disposal_steps.slice(0, 3);
                }
              } else {
                result = {
                  ...gem,
                  model_name: `${geminiModel} Vision`,
                  top3_probabilities: [{ label: gem.category, confidence: gem.confidence }],
                };
              }
              geminiSucceeded = true;
              break;
            }
          } catch (error) {
            if (isGeminiCredentialError(error)) {
              geminiConfigured = false;
              break;
            }
            // Try the alternate model or retain the ML prediction / fallback.
          }
        }
        if (!geminiSucceeded) geminiConfigured = false;
      } catch {
        geminiConfigured = false;
      }
    }

    if (!result) {
      fallbackUsed = true;
      result = runFallbackAnalyzer(fileName, imageBuffer.length);
    }

    const steps = Array.isArray(result.disposal_steps) ? result.disposal_steps.slice(0, 3) : [];
    const mlMeta = {
      model_name: result.model_name || "prithivMLmods/Trash-Net (SigLIP2)",
      inference_ms: result.inference_ms || 0,
      top3_probabilities: result.top3_probabilities || [],
    };

    const db = getDb();
    const info = db
      .prepare(`
        INSERT INTO scans (
          user_id, item_name, category, confidence, bin_color,
          disposal_instructions, estimated_weight_kg, co2_saved_kg, image_preview, ml_metadata
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `)
      .run(
        session?.id ?? null,
        result.item_name,
        result.category,
        Number(result.confidence),
        result.bin_color,
        JSON.stringify(steps),
        Number(result.estimated_weight_kg),
        Number(result.co2_saved_kg),
        imagePreview || null,
        JSON.stringify(mlMeta)
      );

    if (session?.id) {
      db.prepare("UPDATE users SET eco_points = eco_points + 15 WHERE id = ?").run(session.id);
    }

    const saved = db.prepare("SELECT * FROM scans WHERE id = ?").get(info.lastInsertRowid) as Record<string, unknown>;
    return NextResponse.json(
      {
        fallbackUsed,
        geminiConfigured,
        scan: {
          ...saved,
          disposal_steps: steps,
          disposal_instructions: steps,
          ml_metadata: mlMeta,
        },
      },
      { status: 201 }
    );
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Classification failed" },
      { status: 500 }
    );
  }
}
