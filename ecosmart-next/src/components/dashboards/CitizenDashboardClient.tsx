"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Image from "next/image";
import {
  AlertTriangle,
  Award,
  Camera,
  CheckCircle2,
  Leaf,
  Loader2,
  MapPin,
  Sparkles,
  Truck,
  Upload,
} from "lucide-react";
import RoleHeader from "@/components/RoleHeader";
import type { SessionUser } from "@/lib/auth";
import type { BinRecord, PickupRecord } from "@/lib/db";

const WasteMap = dynamic(() => import("@/components/WasteMap"), { ssr: false });

interface ScanResult {
  id: number;
  item_name: string;
  category: string;
  confidence: number;
  bin_color: string;
  disposal_instructions: string[];
  estimated_weight_kg: number;
  co2_saved_kg: number;
  ml_metadata?: {
    model_name?: string;
    inference_ms?: number;
    top3_probabilities?: { label: string; confidence: number }[];
  } | null;
  created_at: string;
}

const SEGREGATION_GUIDE = [
  {
    title: "Wet / Organic (Green Bin)",
    color: "border-emerald-500/60 bg-emerald-500/10 text-emerald-300",
    items: "Fruit & vegetable peels, leftover food, coffee grounds, garden leaves.",
    tip: "Composts naturally; keep strictly free of plastic wrappers.",
  },
  {
    title: "Dry / Recyclable (Blue Bin)",
    color: "border-blue-500/60 bg-blue-500/10 text-blue-300",
    items: "PET plastic bottles, cardboard boxes, clean paper, glass jars, metal cans.",
    tip: "Rinse & flatten containers before placing in the Blue Bin.",
  },
  {
    title: "E-Waste (Red Bin)",
    color: "border-red-500/60 bg-red-500/10 text-red-300",
    items: "Chargers, circuit boards, old phones, cables, small appliances.",
    tip: "Never mix with household trash; schedule certified e-waste pickup.",
  },
  {
    title: "Hazardous (Yellow Bin)",
    color: "border-amber-500/60 bg-amber-500/10 text-amber-300",
    items: "Lithium batteries, CFL bulbs, paint cans, aerosol sprays, medical sharps.",
    tip: "Tape battery terminals and handle with sealed containment.",
  },
];

export default function CitizenDashboardClient({ user }: { user: SessionUser }) {
  const [geminiConfigured, setGeminiConfigured] = useState(true);
  const [scans, setScans] = useState<ScanResult[]>([]);
  const [latestScan, setLatestScan] = useState<ScanResult | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [isClassifying, setIsClassifying] = useState(false);

  const [pickups, setPickups] = useState<PickupRecord[]>([]);
  const [bins, setBins] = useState<BinRecord[]>([]);
  const [selectedPin, setSelectedPin] = useState<[number, number]>([12.9716, 77.5946]);

  const [manualItem, setManualItem] = useState("");
  const [manualCategory, setManualCategory] = useState("Recyclable / Dry");
  const [manualWeight, setManualWeight] = useState("2.5");
  const [manualAddress, setManualAddress] = useState("");
  const [submittingPickup, setSubmittingPickup] = useState(false);

  const [ecoPoints, setEcoPoints] = useState(user.eco_points);
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isLoadingData, setIsLoadingData] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);

  const loadData = useCallback(async () => {
    setIsLoadingData(true);
    try {
      const [scanRes, pickupRes, binRes, meRes] = await Promise.all([
        fetch("/api/classify"),
        fetch("/api/pickups"),
        fetch("/api/bins"),
        fetch("/api/auth/me"),
      ]);
      if (!scanRes.ok || !pickupRes.ok || !binRes.ok || !meRes.ok) {
        throw new Error("Unable to load your latest eco activity.");
      }
      const [sData, pData, bData, mData] = await Promise.all([
        scanRes.json(),
        pickupRes.json(),
        binRes.json(),
        meRes.json(),
      ]);
      setScans(sData.scans || []);
      setGeminiConfigured(Boolean(sData.geminiConfigured));
      if (!latestScan && sData.scans?.length > 0) setLatestScan(sData.scans[0]);
      setPickups(pData.pickups || []);
      const allBins: BinRecord[] = bData.bins || [];
      const zoneBins = allBins.filter((b: BinRecord) => b.ward === user.ward);
      setBins(zoneBins.length > 0 ? zoneBins : allBins);
      if (mData.user?.eco_points !== undefined) setEcoPoints(mData.user.eco_points);
    } catch (error) {
      setBanner({
        type: "error",
        text: error instanceof Error ? error.message : "Unable to load your latest eco activity.",
      });
    } finally {
      setIsLoadingData(false);
    }
  }, [latestScan, user.ward]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const totalCo2Saved = scans.reduce((acc, s) => acc + Number(s.co2_saved_kg || 0), 0).toFixed(2);

  const handleClassify = async () => {
    if (!selectedFile) return;
    setIsClassifying(true);
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append("image", selectedFile);
      const res = await fetch("/api/classify", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        if (data.geminiConfigured === false) setGeminiConfigured(false);
        setBanner({ type: "error", text: data.message || data.error || "Classification failed." });
        return;
      }
      if (data.geminiConfigured === false) setGeminiConfigured(false);
      setLatestScan(data.scan);
      setBanner({
        type: "success",
        text: data.fallbackUsed
          ? `Local fallback classified "${data.scan.item_name}" (+15 Eco-Points).`
          : `Classified "${data.scan.item_name}" (+15 Eco-Points!).`,
      });
      await loadData();
    } catch {
      setBanner({ type: "error", text: "Network error during classification. Please try again." });
    } finally {
      setIsClassifying(false);
    }
  };

  const handleSampleScan = async (sampleName: string, svgLabel: string, color: string) => {
    setIsClassifying(true);
    setBanner(null);
    try {
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160"><rect width="100%" height="100%" fill="#0f172a"/><circle cx="120" cy="70" r="36" fill="${color}"/><text x="120" y="135" font-family="sans-serif" font-size="14" fill="#ffffff" text-anchor="middle">${svgLabel}</text></svg>`;
      const base64 = btoa(svg);
      setPreviewUrl(`data:image/svg+xml;base64,${base64}`);
      const res = await fetch("/api/classify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fileName: sampleName, imageBase64: base64, mimeType: "image/svg+xml" }),
      });
      const data = await res.json();
      if (res.ok) {
        if (data.geminiConfigured === false) setGeminiConfigured(false);
        setLatestScan(data.scan);
        setBanner({
          type: "success",
          text: data.fallbackUsed
            ? `Local fallback classified "${data.scan.item_name}" (+15 Eco-Points).`
            : `Classified "${data.scan.item_name}" (+15 Eco-Points!).`,
        });
        await loadData();
      } else {
        setBanner({ type: "error", text: data.error || "Sample scan failed." });
      }
    } catch {
      setBanner({ type: "error", text: "Network error during sample classification. Please try again." });
    } finally {
      setIsClassifying(false);
    }
  };

  const submitPickup = async (payload: {
    item_name: string;
    category: string;
    estimated_weight_kg: number;
    address: string;
  }) => {
    setSubmittingPickup(true);
    setBanner(null);
    try {
      const res = await fetch("/api/pickups", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...payload,
          latitude: selectedPin[0],
          longitude: selectedPin[1],
          ward: user.ward,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setBanner({ type: "error", text: data.error || "Could not submit pickup request." });
        return;
      }
      setBanner({ type: "success", text: `Pickup scheduled for "${payload.item_name}" at ${selectedPin[0]}, ${selectedPin[1]}.` });
      setManualItem("");
      setManualAddress("");
      await loadData();
    } catch {
      setBanner({ type: "error", text: "Network error while submitting pickup request." });
    } finally {
      setSubmittingPickup(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070B0E] text-slate-100">
      <RoleHeader user={user} subtitle="Citizen Eco Portal • AI Waste Scanner & Curbside Pickups" />

      <main className="dashboard-main max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {isLoadingData && (
          <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-sm text-cyan-200" role="status">
            Loading your eco activity...
          </div>
        )}
        {!geminiConfigured && (
          <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-sm text-amber-200">
            <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <strong>Gemini image enrichment is unavailable.</strong> Classification will continue using the local/ML fallback.
            </div>
          </div>
        )}

        {banner && (
          <div
            className={`rounded-xl border px-4 py-3 text-sm flex justify-between items-center ${
              banner.type === "error"
                ? "border-red-500/40 bg-red-500/10 text-red-200"
                : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
            }`}
          >
            <span>{banner.text}</span>
            <button onClick={() => setBanner(null)} className="text-xs opacity-75 hover:opacity-100 cursor-pointer">Dismiss</button>
          </div>
        )}

        {/* Personal Eco-Impact KPIs */}
        <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4 flex items-center gap-3.5">
            <div className="p-2.5 rounded-xl bg-emerald-500/15 text-emerald-400"><Award className="w-6 h-6" /></div>
            <div>
              <div className="text-2xl font-bold text-emerald-400">{ecoPoints}</div>
              <div className="text-xs text-slate-400">Personal Eco-Points</div>
            </div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4 flex items-center gap-3.5">
            <div className="p-2.5 rounded-xl bg-teal-500/15 text-teal-400"><Leaf className="w-6 h-6" /></div>
            <div>
              <div className="text-2xl font-bold text-white">{totalCo2Saved} kg</div>
              <div className="text-xs text-slate-400">CO&#8322; Saved ({scans.length} AI Scans)</div>
            </div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4 flex items-center gap-3.5">
            <div className="p-2.5 rounded-xl bg-blue-500/15 text-blue-400"><Truck className="w-6 h-6" /></div>
            <div>
              <div className="text-2xl font-bold text-white">{pickups.length}</div>
              <div className="text-xs text-slate-400">Your Pickup Requests</div>
            </div>
          </div>
        </section>

        {/* AI Waste Scanner & Result */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Camera className="w-4 h-4 text-emerald-400" /> AI Waste Vision Scanner
            </h2>
            <div
              onClick={() => fileRef.current?.click()}
              className="relative overflow-hidden border-2 border-dashed border-white/[0.12] hover:border-emerald-500/60 rounded-xl p-6 text-center cursor-pointer bg-[#070B0E] transition"
            >
              <input
                ref={fileRef}
                type="file"
                accept="image/*"
                capture="environment"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    setSelectedFile(f);
                    setPreviewUrl(URL.createObjectURL(f));
                  }
                }}
              />
              {isClassifying && <div className="laser-sweep-line" />}
              {previewUrl ? (
                <div className="relative mx-auto h-40 w-full">
                  <Image
                    src={previewUrl}
                    alt="Waste preview"
                    fill
                    unoptimized
                    className="rounded-lg object-contain"
                  />
                </div>
              ) : (
                <div className="py-3 space-y-1.5">
                  <Upload className="w-7 h-7 mx-auto text-emerald-400" />
                  <p className="text-sm font-medium text-slate-200">Tap or drop waste image</p>
                  <p className="text-xs text-slate-400">TrashNet ML + Gemini Vision</p>
                </div>
              )}
            </div>
            <button
              onClick={handleClassify}
              disabled={isClassifying || !selectedFile}
              className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold flex items-center justify-center gap-2 transition disabled:opacity-50 cursor-pointer"
            >
              {isClassifying ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              {isClassifying ? "Classifying..." : "Scan Waste Item"}
            </button>
            <div className="pt-1">
              <div className="text-[11px] text-slate-400 mb-1.5">Or click a sample waste image to test immediately:</div>
              <div className="grid grid-cols-3 gap-1.5">
                <button type="button" disabled={isClassifying} onClick={() => handleSampleScan("pet_bottle.jpg", "PET Bottle", "#3b82f6")} className="px-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-blue-300 cursor-pointer">PET Bottle</button>
                <button type="button" disabled={isClassifying} onClick={() => handleSampleScan("banana_peel.jpg", "Banana Peel", "#10b981")} className="px-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-emerald-300 cursor-pointer">Banana Peel</button>
                <button type="button" disabled={isClassifying} onClick={() => handleSampleScan("lithium_battery.jpg", "Li-Ion Battery", "#ef4444")} className="px-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-red-300 cursor-pointer">Li-Ion Battery</button>
              </div>
            </div>
          </div>

          <div className="lg:col-span-7 bg-slate-900/70 border border-slate-800 rounded-2xl p-5">
            {latestScan ? (
              <div className="space-y-3">
                <div className="flex flex-wrap justify-between items-start gap-2">
                  <div>
                    <div className="text-xs text-slate-400">Detected Item</div>
                    <h3 className="text-xl font-bold text-white">{latestScan.item_name}</h3>
                  </div>
                  <div className="flex gap-2">
                    <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700">{latestScan.category}</span>
                    <span
                      className={`text-xs px-2.5 py-1 rounded-full border ${
                        latestScan.bin_color === "Blue"
                          ? "bg-blue-500/15 text-blue-300 border-blue-500/40"
                          : latestScan.bin_color === "Red"
                          ? "bg-red-500/15 text-red-300 border-red-500/40"
                          : latestScan.bin_color === "Yellow"
                          ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
                          : "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                      }`}
                    >
                      {latestScan.bin_color} Bin
                    </span>
                  </div>
                </div>
                <div className="text-xs text-slate-400">
                  Confidence: <strong className="text-emerald-400">{latestScan.confidence.toFixed(1)}%</strong> &bull; Est. {latestScan.estimated_weight_kg} kg &bull; CO&#8322; Saved: <strong className="text-emerald-400">{latestScan.co2_saved_kg} kg</strong>
                </div>
                {latestScan.ml_metadata?.top3_probabilities && latestScan.ml_metadata.top3_probabilities.length > 0 && (
                  <div className="rounded-xl bg-[#070B0E] border border-white/[0.08] p-3 space-y-2">
                    <div className="flex justify-between text-[11px] text-slate-400">
                      <span>ML Probability Breakdown ({latestScan.ml_metadata.model_name})</span>
                      {latestScan.ml_metadata.inference_ms ? <span className="font-mono text-cyan-300">{latestScan.ml_metadata.inference_ms} ms</span> : null}
                    </div>
                    <div className="space-y-1.5">
                      {latestScan.ml_metadata.top3_probabilities.map((p, idx) => (
                        <div key={idx} className="space-y-0.5">
                          <div className="flex justify-between text-xs">
                            <span className="capitalize text-slate-200">{p.label}</span>
                            <span className="font-mono text-emerald-400">{p.confidence}%</span>
                          </div>
                          <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                            <div className="h-full bg-gradient-to-r from-emerald-500 to-cyan-400" style={{ width: `${Math.min(100, p.confidence)}%` }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <ul className="space-y-1.5 text-sm text-slate-200 pt-1">
                  {latestScan.disposal_instructions.map((step, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{step}</span>
                    </li>
                  ))}
                </ul>
                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() =>
                      submitPickup({
                        item_name: latestScan.item_name,
                        category: latestScan.category,
                        estimated_weight_kg: latestScan.estimated_weight_kg,
                        address: manualAddress || `${user.ward} Curbside`,
                      })
                    }
                    disabled={submittingPickup}
                    className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <Truck className="w-4 h-4" /> 1-Click Request Pickup
                  </button>
                </div>
              </div>
            ) : (
              <div className="h-full min-h-[200px] flex items-center justify-center text-sm text-slate-500">
                Upload a waste photo to view AI classification and disposal instructions.
              </div>
            )}
          </div>
        </section>

        {/* Pickup Request Form with Map Pin + Live Tracker */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-6 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <MapPin className="w-4 h-4 text-blue-400" /> Schedule Curbside Pickup (Click Map to Pin)
            </h2>
            <WasteMap
              bins={bins}
              selectedPin={selectedPin}
              onSelectPin={(lat, lng) => setSelectedPin([lat, lng])}
              heightClass="h-[240px]"
            />
            <form
              onSubmit={(e) => {
                e.preventDefault();
                submitPickup({
                  item_name: manualItem,
                  category: manualCategory,
                  estimated_weight_kg: Number(manualWeight || 2),
                  address: manualAddress || `${user.ward} Curbside`,
                });
              }}
              className="space-y-3"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <input
                  type="text"
                  required
                  value={manualItem}
                  onChange={(e) => setManualItem(e.target.value)}
                  placeholder="Waste item (e.g., Old Monitor)"
                  className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
                />
                <select
                  value={manualCategory}
                  onChange={(e) => setManualCategory(e.target.value)}
                  className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
                >
                  <option>Recyclable / Dry</option>
                  <option>Organic / Wet</option>
                  <option>E-Waste</option>
                  <option>Hazardous</option>
                  <option>Reject / Sanitary</option>
                </select>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <input
                  type="number"
                  step="0.5"
                  min="0.5"
                  required
                  value={manualWeight}
                  onChange={(e) => setManualWeight(e.target.value)}
                  placeholder="Weight (kg)"
                  className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
                />
                <input
                  type="text"
                  required
                  value={manualAddress}
                  onChange={(e) => setManualAddress(e.target.value)}
                  placeholder="Street address / landmark"
                  className="sm:col-span-2 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
                />
              </div>
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Selected Pin: {selectedPin[0]}, {selectedPin[1]}</span>
                <button
                  type="submit"
                  disabled={submittingPickup}
                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold cursor-pointer"
                >
                  {submittingPickup ? "Submitting..." : "Submit Pickup Request"}
                </button>
              </div>
            </form>
          </div>

          <div className="lg:col-span-6 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white">My Pickup Status Tracker</h2>
            <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
              {isLoadingData ? (
                <p className="text-xs text-slate-400 py-8 text-center">Loading pickup status...</p>
              ) : pickups.length === 0 ? (
                <p className="text-xs text-slate-500 py-8 text-center">No pickup requests yet.</p>
              ) : (
                pickups.map((p) => {
                  const steps = ["Pending", "Assigned", "En Route", "Collected"];
                  const curIdx = p.status === "Completed" ? 3 : Math.max(0, steps.indexOf(p.status));
                  return (
                  <div key={p.id} className="p-3.5 rounded-xl bg-[#070B0E] border border-white/[0.08] space-y-2.5">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-semibold text-white">{p.item_name}</div>
                        <div className="text-xs text-slate-400">
                          {p.category} &bull; <span className="font-mono">{p.estimated_weight_kg} kg</span> &bull; {p.address}
                        </div>
                        {p.staff_name && <div className="text-[11px] text-cyan-300 mt-0.5">Collector: {p.staff_name}</div>}
                      </div>
                      <span
                        className={`text-xs font-semibold px-2.5 py-1 rounded-full shrink-0 ${
                          p.status === "Completed" || p.status === "Collected"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : p.status === "En Route"
                            ? "bg-cyan-500/20 text-cyan-300"
                            : p.status === "Assigned"
                            ? "bg-indigo-500/20 text-indigo-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {p.status === "Pending" ? "Pending Assignment" : p.status === "Assigned" ? "Assigned to Staff" : p.status}
                      </span>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5 pt-1">
                      {steps.map((st, idx) => (
                        <div key={st} className="space-y-1">
                          <div className={`h-1 rounded-full ${idx <= curIdx ? "bg-emerald-400" : "bg-slate-800"}`} />
                          <div className={`text-[10px] ${idx <= curIdx ? "text-emerald-300 font-semibold" : "text-slate-500"}`}>{st}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                );})
              )}
            </div>
          </div>
        </section>

        {/* Interactive Segregation Guide */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {SEGREGATION_GUIDE.map((g) => (
            <div key={g.title} className={`rounded-2xl border p-4 space-y-2 ${g.color}`}>
              <h3 className="text-sm font-bold">{g.title}</h3>
              <p className="text-xs text-slate-200">{g.items}</p>
              <p className="text-[11px] opacity-80">{g.tip}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
