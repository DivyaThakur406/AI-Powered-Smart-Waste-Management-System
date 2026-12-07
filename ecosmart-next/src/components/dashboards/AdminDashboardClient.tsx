"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Papa from "papaparse";
import {
  Activity,
  Database,
  FileSpreadsheet,
  Loader2,
  MapPin,
  Plus,
  Trash2,
  Truck,
  Upload,
  UserPlus,
  Users,
} from "lucide-react";
import RoleHeader from "@/components/RoleHeader";
import AnalyticsCharts from "@/components/AnalyticsCharts";
import type { SessionUser } from "@/lib/auth";
import type { BinRecord, PickupRecord, UserRecord } from "@/lib/db";

const WasteMap = dynamic(() => import("@/components/WasteMap"), { ssr: false });

interface AnalyticsPayload {
  kpis: {
    totalWasteDivertedKg: number;
    totalBins: number;
    overflowBins: number;
    pendingPickups: number;
    collectedPickups: number;
    totalCitizens: number;
    totalStaff: number;
  };
  categoryBreakdown: { category: string; scans: number; municipalNodes: number; dailyTonnage: number }[];
  wardAnalytics: { ward: string; avgFillLevel: number; diversionEfficiency: number; dailyTonnage: number }[];
}

export default function AdminDashboardClient({ user }: { user: SessionUser }) {
  const [analytics, setAnalytics] = useState<AnalyticsPayload | null>(null);
  const [bins, setBins] = useState<BinRecord[]>([]);
  const [polyline, setPolyline] = useState<[number, number][]>([]);
  const [pickups, setPickups] = useState<PickupRecord[]>([]);
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isLoadingData, setIsLoadingData] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // New Smart Bin form state
  const [binCode, setBinCode] = useState("");
  const [binName, setBinName] = useState("");
  const [binWard, setBinWard] = useState("Ward 111 - Shantala Nagar");
  const [binLat, setBinLat] = useState("12.9740");
  const [binLng, setBinLng] = useState("77.6010");

  // New Staff account form state
  const [staffName, setStaffName] = useState("");
  const [staffEmail, setStaffEmail] = useState("");
  const [staffPassword, setStaffPassword] = useState("Staff@123");
  const [staffWard, setStaffWard] = useState("Ward 111 - Shantala Nagar");

  const csvInputRef = useRef<HTMLInputElement>(null);

  const loadAll = useCallback(async () => {
    setIsLoadingData(true);
    try {
      const [anRes, binRes, pkRes, usrRes] = await Promise.all([
        fetch("/api/analytics"),
        fetch("/api/bins?threshold=75"),
        fetch("/api/pickups"),
        fetch("/api/users"),
      ]);
      if (!anRes.ok || !binRes.ok || !pkRes.ok || !usrRes.ok) {
        throw new Error("Unable to load municipal dashboard data.");
      }
      const [analyticsData, bData, pData, uData] = await Promise.all([
        anRes.json(),
        binRes.json(),
        pkRes.json(),
        usrRes.json(),
      ]);
      setAnalytics(analyticsData);
      setBins(bData.bins || []);
      setPolyline(bData.route?.polyline || []);
      setPickups(pData.pickups || []);
      setUsers(uData.users || []);
    } catch (error) {
      setBanner({
        type: "error",
        text: error instanceof Error ? error.message : "Unable to load municipal dashboard data.",
      });
    } finally {
      setIsLoadingData(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleLoadMunicipalDataset = async () => {
    setBusyAction("dataset");
    try {
      const res = await fetch("/api/datasets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "bbmp_ml_sync" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Municipal dataset sync failed.");
      setBanner({ type: "success", text: `Synced ${data.importedRows} BBMP wards & ML overflow predictions.` });
      await loadAll();
    } catch (error) {
      setBanner({ type: "error", text: error instanceof Error ? error.message : "Municipal dataset sync failed." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCsvUpload = (file: File | undefined) => {
    if (!file) return;
    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      complete: async (results) => {
        setBusyAction("dataset");
        try {
          if (results.errors.length > 0) throw new Error(results.errors[0].message);
          const res = await fetch("/api/datasets", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: "csv", name: file.name, rows: results.data }),
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.error || "CSV import failed.");
          setBanner({ type: "success", text: `Imported ${data.importedRows} CSV records from ${file.name}.` });
          await loadAll();
        } catch (error) {
          setBanner({ type: "error", text: error instanceof Error ? error.message : "CSV import failed." });
        } finally {
          setBusyAction(null);
        }
      },
    });
  };

  const handleIngestTelemetry = async () => {
    setBusyAction("telemetry");
    try {
      const res = await fetch("/api/bins/telemetry", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ simulate_wave: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Telemetry ingestion failed.");
      setBanner({ type: "success", text: "Live IoT telemetry wave ingested across all smart bins." });
      await loadAll();
    } catch (error) {
      setBanner({ type: "error", text: error instanceof Error ? error.message : "Telemetry ingestion failed." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRegisterBin = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyAction("bin");
    try {
      const res = await fetch("/api/bins", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          bin_code: binCode,
          name: binName,
          ward: binWard,
          latitude: Number(binLat),
          longitude: Number(binLng),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to register bin.");
      setBanner({ type: "success", text: `Registered smart bin ${data.bin.bin_code}.` });
      setBinCode("");
      setBinName("");
      await loadAll();
    } catch (error) {
      setBanner({ type: "error", text: error instanceof Error ? error.message : "Failed to register bin." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyAction("staff");
    try {
      const res = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: staffName,
          email: staffEmail,
          password: staffPassword,
          role: "staff",
          ward: staffWard,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to create staff.");
      setBanner({ type: "success", text: `Created Staff account for ${data.user.name}.` });
      setStaffName("");
      setStaffEmail("");
      await loadAll();
    } catch (error) {
      setBanner({ type: "error", text: error instanceof Error ? error.message : "Failed to create staff." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleAssignStaff = async (pickupId: number, staffId: string) => {
    if (!staffId) return;
    setBusyAction(`pickup-${pickupId}`);
    try {
      const res = await fetch(`/api/pickups/${pickupId}/assign`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ staff_id: Number(staffId) }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Unable to assign pickup #${pickupId}.`);
      setBanner({ type: "success", text: `Assigned pickup #${pickupId} to staff.` });
      await loadAll();
    } catch (error) {
      setBanner({ type: "error", text: error instanceof Error ? error.message : `Unable to assign pickup #${pickupId}.` });
    } finally {
      setBusyAction(null);
    }
  };

  const handleStaffZoneChange = async (userId: number, ward: string) => {
    const res = await fetch("/api/users", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, ward }),
    });
    if (res.ok) {
      setBanner({ type: "success", text: `Updated staff zone to ${ward}.` });
      await loadAll();
    }
  };

  const toggleUserActive = async (userId: number) => {
    const res = await fetch("/api/users", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId }),
    });
    if (res.ok) await loadAll();
  };

  const staffUsers = users.filter((u) => u.role === "staff" && u.is_active);

  return (
    <div className="min-h-screen bg-[#070B0E] text-slate-100">
      <RoleHeader user={user} subtitle="Municipal Administrator Control Center" />

      <main className="dashboard-main max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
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
        {isLoadingData && (
          <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-sm text-cyan-200" role="status">
            Loading municipal telemetry and analytics...
          </div>
        )}

        {/* System-Wide KPI Cards */}
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Total Waste Diverted</div>
            <div className="text-2xl font-bold text-emerald-400 mt-1">{analytics?.kpis.totalWasteDivertedKg ?? 0} kg</div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Active Smart Bins</div>
            <div className="text-2xl font-bold text-white mt-1">
              {analytics?.kpis.totalBins ?? 0} <span className="text-xs text-red-400">({analytics?.kpis.overflowBins ?? 0} critical)</span>
            </div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Pending Pickups</div>
            <div className="text-2xl font-bold text-amber-400 mt-1">{analytics?.kpis.pendingPickups ?? 0}</div>
          </div>
          <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-4">
            <div className="text-xs text-slate-400">Citizens &amp; Staff</div>
            <div className="text-2xl font-bold text-blue-400 mt-1">
              {analytics?.kpis.totalCitizens ?? 0} / {analytics?.kpis.totalStaff ?? 0}
            </div>
          </div>
        </section>

        {/* Dataset Importer & Recharts Analytics */}
        <section className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <FileSpreadsheet className="w-4 h-4 text-blue-400" /> Real Municipal Dataset &amp; Telemetry Controls
            </h2>
            <p className="text-xs text-slate-400">Import CSV waste datasets or trigger live IoT sensor readings across receptacles.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button disabled={busyAction !== null} onClick={handleLoadMunicipalDataset} className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50">
              {busyAction === "dataset" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Database className="w-3.5 h-3.5" />}
              {busyAction === "dataset" ? "Syncing dataset..." : "Sync Real BBMP Ward Dataset & ML Predictions"}
            </button>
            <button disabled={busyAction !== null} onClick={() => csvInputRef.current?.click()} className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50">
              <Upload className="w-3.5 h-3.5 text-blue-400" /> Upload CSV Dataset
            </button>
            <input ref={csvInputRef} type="file" accept=".csv" className="hidden" onChange={(e) => { handleCsvUpload(e.target.files?.[0]); e.currentTarget.value = ""; }} />
            <button disabled={busyAction !== null} onClick={handleIngestTelemetry} className="px-3.5 py-2 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-300 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50">
              {busyAction === "telemetry" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Activity className="w-3.5 h-3.5" />}
              {busyAction === "telemetry" ? "Ingesting telemetry..." : "Simulate Live IoT Sensor Ping"}
            </button>
          </div>
        </section>

        <AnalyticsCharts
          categoryBreakdown={analytics?.categoryBreakdown || []}
          wardAnalytics={analytics?.wardAnalytics || []}
        />

        {/* Map + Register Smart Bin */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <MapPin className="w-4 h-4 text-emerald-400" /> Municipal Smart Receptacle Network
            </h2>
            <WasteMap bins={bins} polyline={polyline} heightClass="h-[340px]" />
          </div>

          <div className="lg:col-span-4 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Trash2 className="w-4 h-4 text-emerald-400" /> Register New Smart Bin
            </h2>
            <form onSubmit={handleRegisterBin} className="space-y-2.5">
              <input type="text" required value={binCode} onChange={(e) => setBinCode(e.target.value)} placeholder="Bin Code (e.g. BBMP-W12-01)" className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white" />
              <input type="text" required value={binName} onChange={(e) => setBinName(e.target.value)} placeholder="Receptacle Display Name" className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white" />
              <input type="text" required value={binWard} onChange={(e) => setBinWard(e.target.value)} placeholder="Ward / Municipal Zone" className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white" />
              <div className="grid grid-cols-2 gap-2">
                <input type="number" step="any" required value={binLat} onChange={(e) => setBinLat(e.target.value)} placeholder="Latitude" className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white" />
                <input type="number" step="any" required value={binLng} onChange={(e) => setBinLng(e.target.value)} placeholder="Longitude" className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white" />
              </div>
              <button type="submit" disabled={busyAction !== null} className="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center justify-center gap-1 cursor-pointer disabled:opacity-50">
                {busyAction === "bin" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
                {busyAction === "bin" ? "Registering..." : "Register Smart Bin"}
              </button>
            </form>
          </div>
        </section>

        {/* Smart Bin Fleet Table with ML Overflow Forecast */}
        <section className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="text-base font-semibold text-white">Smart Bin Fleet &amp; ML Overflow Risk Forecast</h2>
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Bin Code</th>
                  <th className="py-2 pr-3">Ward / Zone</th>
                  <th className="py-2 pr-3">Fill %</th>
                  <th className="py-2 pr-3">Daily Tonnage</th>
                  <th className="py-2 pr-3">Predicted Overflow Risk (Hours Remaining)</th>
                  <th className="py-2">Pickup Priority</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {bins.map((b) => (
                  <tr key={b.id}>
                    <td className="py-2 pr-3 font-semibold text-white">{b.bin_code}<div className="text-[11px] font-normal text-slate-400">{b.name}</div></td>
                    <td className="py-2 pr-3 text-slate-300">{b.ward}</td>
                    <td className="py-2 pr-3 font-bold">{b.fill_level}%</td>
                    <td className="py-2 pr-3 text-slate-300">{b.daily_tonnage} MT</td>
                    <td className="py-2 pr-3 text-amber-300 font-semibold">
                      {b.predicted_overflow_hours != null ? `${b.predicted_overflow_hours} hrs` : `${Math.max(0.5, Number(((100 - b.fill_level) / 4).toFixed(1)))} hrs`}
                    </td>
                    <td className="py-2">
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        (b.pickup_priority || (b.fill_level >= 85 ? "Critical" : "Medium")) === "Critical"
                          ? "bg-red-500/20 text-red-300"
                          : (b.pickup_priority || "") === "High"
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-emerald-500/20 text-emerald-300"
                      }`}>
                        {b.pickup_priority || (b.fill_level >= 85 ? "Critical" : b.fill_level >= 70 ? "High" : "Normal")}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Pickup Assignment & User Management */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Truck className="w-4 h-4 text-blue-400" /> Assign Citizen Pickup Requests to Staff
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-2">Request</th>
                    <th className="py-2 pr-2">Ward</th>
                    <th className="py-2 pr-2">Status</th>
                    <th className="py-2">Assign Staff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {pickups.map((p) => (
                    <tr key={p.id}>
                      <td className="py-2.5 pr-2">
                        <strong className="text-white">{p.item_name}</strong>
                        <div className="text-[11px] text-slate-500">{p.citizen_name || "Citizen"} &bull; {p.estimated_weight_kg} kg</div>
                      </td>
                      <td className="py-2.5 pr-2 text-slate-300">{p.ward}</td>
                      <td className="py-2.5 pr-2">
                        <span className="px-2 py-0.5 rounded-full bg-slate-800 text-slate-200">{p.status}</span>
                      </td>
                      <td className="py-2.5">
                        <select
                          disabled={busyAction !== null}
                          value={p.staff_id || ""}
                          onChange={(e) => handleAssignStaff(p.id, e.target.value)}
                          className="px-2 py-1 rounded-lg bg-slate-950 border border-slate-700 text-xs text-white"
                        >
                          <option value="">-- Assign Staff --</option>
                          {staffUsers.map((s) => (
                            <option key={s.id} value={s.id}>{s.name}</option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="lg:col-span-5 bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Users className="w-4 h-4 text-amber-400" /> Citizens &amp; Staff Management
            </h2>

            <form onSubmit={handleCreateStaff} className="p-3 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2">
              <div className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                <UserPlus className="w-3.5 h-3.5 text-blue-400" /> Create Collection Staff Account
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input type="text" required value={staffName} onChange={(e) => setStaffName(e.target.value)} placeholder="Staff Name" className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-white" />
                <input type="email" required value={staffEmail} onChange={(e) => setStaffEmail(e.target.value)} placeholder="staff@ecosmart.org" className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-white" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input type="password" required minLength={6} value={staffPassword} onChange={(e) => setStaffPassword(e.target.value)} placeholder="Password" className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-white" />
                <input type="text" required value={staffWard} onChange={(e) => setStaffWard(e.target.value)} placeholder="Assigned Ward" className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-white" />
              </div>
              <button type="submit" disabled={busyAction !== null} className="w-full py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50">
                {busyAction === "staff" ? "Creating account..." : "Create Staff Account"}
              </button>
            </form>

            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {users.map((u) => (
                <div key={u.id} className="p-2.5 rounded-xl bg-slate-950/60 border border-slate-800 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <div className="font-semibold text-white truncate">{u.name}</div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {u.email} &bull; {u.role.toUpperCase()}
                      {u.role === "citizen" ? ` • ${u.eco_points} pts` : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {u.role === "staff" && (
                      <select
                        value={u.ward}
                        onChange={(e) => handleStaffZoneChange(u.id, e.target.value)}
                        className="px-1.5 py-1 rounded bg-slate-900 border border-slate-700 text-[11px] text-white"
                      >
                        <option value="North Zone">North Zone</option>
                        <option value="South Zone">South Zone</option>
                      </select>
                    )}
                    {u.id !== user.id && (
                      <button
                        onClick={() => toggleUserActive(u.id)}
                        className={`px-2 py-1 rounded text-[11px] font-semibold cursor-pointer ${
                          u.is_active ? "bg-amber-500/20 text-amber-300" : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
