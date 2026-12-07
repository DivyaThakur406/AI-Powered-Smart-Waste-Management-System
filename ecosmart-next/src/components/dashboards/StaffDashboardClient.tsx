"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { CheckCircle2, Compass, MapPin, Navigation, RefreshCw, Trash2, Truck } from "lucide-react";
import RoleHeader from "@/components/RoleHeader";
import type { SessionUser } from "@/lib/auth";
import type { BinRecord, PickupRecord } from "@/lib/db";

const WasteMap = dynamic(() => import("@/components/WasteMap"), { ssr: false });

export default function StaffDashboardClient({ user }: { user: SessionUser }) {
  const [pickups, setPickups] = useState<PickupRecord[]>([]);
  const [bins, setBins] = useState<BinRecord[]>([]);
  const [polyline, setPolyline] = useState<[number, number][]>([]);
  const [routeDistanceKm, setRouteDistanceKm] = useState(0);
  const [banner, setBanner] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [isLoadingData, setIsLoadingData] = useState(true);

  const loadData = useCallback(async () => {
    setIsLoadingData(true);
    try {
      const [pRes, bRes] = await Promise.all([
        fetch("/api/pickups"),
        fetch("/api/bins?threshold=80"),
      ]);
      if (!pRes.ok || !bRes.ok) throw new Error("Unable to load current field operations.");
      const pData = await pRes.json();
      setPickups(pData.pickups || []);
      const bData = await bRes.json();
      setBins(bData.bins || []);
      setPolyline(bData.route?.polyline || []);
      setRouteDistanceKm(bData.route?.totalDistanceKm || 0);
    } catch (error) {
      setBanner(error instanceof Error ? error.message : "Unable to load current field operations.");
    } finally {
      setIsLoadingData(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const updatePickupStatus = async (id: number, status: "En Route" | "Collected" | "Completed") => {
    setBusyId(id);
    try {
      const res = await fetch(`/api/pickups/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      const data = await res.json();
      if (!res.ok) {
        setBanner(data.error || `Unable to update pickup #${id}.`);
        return;
      }
      setBanner(`Pickup #${id} updated to ${status}.`);
      await loadData();
    } catch {
      setBanner(`Network error while updating pickup #${id}.`);
    } finally {
      setBusyId(null);
    }
  };

  const emptyBin = async (binId: number, binCode: string) => {
    setBusyId(binId);
    try {
      const res = await fetch(`/api/bins/${binId}/empty`, {
        method: "PATCH",
      });
      const data = await res.json();
      if (!res.ok) {
        setBanner(data.error || `Unable to service smart bin ${binCode}.`);
        return;
      }
      setBanner(`Smart Bin ${binCode} emptied & serviced (Fill Level reset to 0%).`);
      await loadData();
    } catch {
      setBanner(`Network error while servicing smart bin ${binCode}.`);
    } finally {
      setBusyId(null);
    }
  };

  const criticalBins = bins.filter((b) => b.fill_level >= 80);
  const activePickups = pickups.filter((p) => p.status !== "Completed" && p.status !== "Collected");
  const completedPickups = pickups.filter((p) => p.status === "Completed" || p.status === "Collected");

  return (
    <div className="min-h-screen bg-[#070B0E] text-slate-100">
      <RoleHeader user={user} subtitle={`Sanitation Field Operations • ${user.ward}`} />

      <main className="dashboard-main max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {banner && (
          <div className="rounded-xl border border-blue-500/40 bg-blue-500/10 px-4 py-3 text-sm text-blue-200 flex justify-between items-center">
            <span>{banner}</span>
            <button onClick={() => setBanner(null)} className="text-xs opacity-75 hover:opacity-100 cursor-pointer">Dismiss</button>
          </div>
        )}
        {isLoadingData && (
          <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-sm text-cyan-200" role="status">
            Loading field operations...
          </div>
        )}

        {/* Staff Field KPIs */}
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Active Pickup Tasks</div>
            <div className="text-2xl font-bold text-blue-400 mt-1">{activePickups.length}</div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Critical Bins (&ge;75%)</div>
            <div className="text-2xl font-bold text-red-400 mt-1">{criticalBins.length}</div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Completed Pickups</div>
            <div className="text-2xl font-bold text-emerald-400 mt-1">{completedPickups.length}</div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Optimized Route</div>
            <div className="text-2xl font-bold text-amber-400 mt-1">{routeDistanceKm} km</div>
          </div>
        </section>

        {/* Interactive Route Map */}
        <section className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Navigation className="w-4 h-4 text-blue-400" /> Interactive Collection Route Map (OpenStreetMap)
            </h2>
            <button onClick={loadData} className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 cursor-pointer">
              <RefreshCw className="w-3.5 h-3.5" /> Refresh Route
            </button>
          </div>
          <WasteMap bins={bins} pickups={activePickups} polyline={polyline} heightClass="h-[340px]" />
        </section>

        {/* Assigned Pickup Tasks & Critical Smart Bins */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Truck className="w-4 h-4 text-blue-400" /> Assigned Collection Tasks
            </h2>
            <div className="space-y-3">
              {isLoadingData ? (
                <div className="text-center py-8 text-xs text-slate-400">Loading assigned tasks...</div>
              ) : activePickups.length === 0 ? (
                <div className="text-center py-8 text-xs text-slate-500">All assigned pickups completed!</div>
              ) : (
                activePickups.map((task) => (
                  <div key={task.id} className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2.5">
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <div className="text-sm font-bold text-white">{task.item_name} ({task.estimated_weight_kg} kg)</div>
                        <div className="text-xs text-slate-400">
                          <MapPin className="w-3 h-3 inline mr-1 text-red-400" />
                          {task.address} &bull; {task.ward}
                        </div>
                        {task.citizen_name && <div className="text-[11px] text-slate-500">Citizen: {task.citizen_name}</div>}
                      </div>
                      <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-blue-500/20 text-blue-300">
                        {task.status}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2 pt-1">
                      {task.latitude != null && task.longitude != null && (
                        <a
                          href={`https://www.google.com/maps/dir/?api=1&destination=${task.latitude},${task.longitude}`}
                          target="_blank"
                          rel="noreferrer"
                          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 inline-flex items-center gap-1"
                        >
                          <Compass className="w-3.5 h-3.5 text-blue-400" /> Navigate
                        </a>
                      )}
                      {task.status === "Assigned" && (
                        <button
                          disabled={busyId === task.id}
                          onClick={() => updatePickupStatus(task.id, "En Route")}
                          className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-300 text-xs font-semibold cursor-pointer"
                        >
                          Start Pickup
                        </button>
                      )}
                      {task.status !== "En Route" && task.status !== "Assigned" && (
                        <button
                          disabled={busyId === task.id}
                          onClick={() => updatePickupStatus(task.id, "En Route")}
                          className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-300 text-xs font-semibold cursor-pointer"
                        >
                          Mark En Route
                        </button>
                      )}
                      <button
                        disabled={busyId === task.id}
                        onClick={() => updatePickupStatus(task.id, "Collected")}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1 cursor-pointer"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Mark Collected
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="lg:col-span-5 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Trash2 className="w-4 h-4 text-red-400" /> Assigned Zone Smart Bins ({user.ward})
            </h2>
            <div className="space-y-3 max-h-[440px] overflow-y-auto pr-1">
              {bins.length === 0 ? (
                <div className="text-center py-8 text-xs text-slate-500">No smart bins in {user.ward}.</div>
              ) : (
                bins.map((b) => {
                  const urgency = b.fill_level >= 80 ? "Critical" : b.fill_level >= 60 ? "Near Full" : "Normal";
                  return (
                  <div key={b.id} className={`p-3.5 rounded-xl bg-slate-950/70 border space-y-2 ${b.fill_level >= 80 ? "border-red-500/40" : b.fill_level >= 60 ? "border-amber-500/40" : "border-slate-800"}`}>
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <div className="text-sm font-bold text-white">{b.bin_code} &bull; {b.name}</div>
                        <div className="text-xs text-slate-400">{b.ward} &bull; {b.category}</div>
                      </div>
                      <span className={`text-xs font-bold ${b.fill_level >= 80 ? "text-red-400" : b.fill_level >= 60 ? "text-amber-400" : "text-emerald-400"}`}>
                        {b.fill_level}% ({urgency})
                      </span>
                    </div>
                    <div className="flex justify-between items-center pt-1">
                      <span className="text-[11px] text-slate-500">Battery: {b.battery_pct}% &bull; {b.temperature_c}&deg;C</span>
                      <button
                        disabled={busyId === b.id}
                        onClick={() => emptyBin(b.id, b.bin_code)}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold cursor-pointer"
                      >
                        Empty &amp; Service Bin
                      </button>
                    </div>
                  </div>
                );})
              )}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
