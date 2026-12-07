"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Cpu,
  Globe2,
  Loader2,
  Lock,
  Mail,
  MapPin,
  Recycle,
  ShieldCheck,
  Sparkles,
  Truck,
  User,
  UserPlus,
} from "lucide-react";

type RoleType = "citizen" | "staff" | "admin";

const WARDS = ["North Zone", "South Zone"];

export default function LoginPortalPage() {
  const router = useRouter();
  const [selectedRole, setSelectedRole] = useState<RoleType>("citizen");
  const [tab, setTab] = useState<"login" | "register">("login");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [regName, setRegName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [regWard, setRegWard] = useState(WARDS[0]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, selectedRole }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Sign in failed.");
        return;
      }
      router.push(data.redirectTo);
      router.refresh();
    } catch {
      setError("Network error while signing in.");
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async (demoRole: RoleType) => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ demoRole }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Demo sign in failed.");
        return;
      }
      router.push(data.redirectTo);
      router.refresh();
    } catch {
      setError("Network error during demo sign in.");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: regName,
          email: regEmail,
          password: regPassword,
          ward: regWard,
          role: selectedRole,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Registration failed.");
        return;
      }
      router.push(data.redirectTo);
      router.refresh();
    } catch {
      setError("Network error while registering.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070B0E] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 rounded-3xl overflow-hidden border border-white/[0.08] bg-[#0D1419] shadow-2xl">
        {/* Left Showcase Column */}
        <div className="lg:col-span-5 p-8 sm:p-10 bg-gradient-to-br from-[#0D1419] via-[#0B191B] to-[#070B0E] border-b lg:border-b-0 lg:border-r border-white/[0.08] flex flex-col justify-between space-y-8">
          <div className="space-y-5">
            <div className="inline-flex items-center gap-2.5 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              Clean-Tech Municipal OS v2.5
            </div>

            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-emerald-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-emerald-500/20">
                <Recycle className="w-7 h-7 text-white" />
              </div>
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-white">
                  ECO-<span className="text-emerald-400">SMART</span>
                </h1>
                <p className="text-xs text-slate-400">AI-Powered Smart Waste Platform</p>
              </div>
            </div>

            <p className="text-sm text-slate-300 leading-relaxed">
              Unified municipal solid waste intelligence combining real computer vision classification, BBMP ward telemetry, and shortest-path collection routing.
            </p>
          </div>

          <div className="space-y-3">
            <div className="p-3.5 rounded-2xl bg-[#131D24] border border-white/[0.08] flex items-start gap-3">
              <Cpu className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-semibold text-white">TrashNet + Gemini Vision AI</div>
                <div className="text-[11px] text-slate-400">Instant multi-class segregation, confidence bars &amp; CO&#8322; savings</div>
              </div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#131D24] border border-white/[0.08] flex items-start gap-3">
              <Globe2 className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-semibold text-white">25 Bengaluru BBMP Wards</div>
                <div className="text-[11px] text-slate-400">Real OpenStreetMap GIS telemetry &amp; ML overflow hours predictor</div>
              </div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#131D24] border border-white/[0.08] flex items-start gap-3">
              <Activity className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-semibold text-white">End-to-End 3-Role Workflow</div>
                <div className="text-[11px] text-slate-400">Citizen scan &amp; pickup &rarr; Admin dispatch &rarr; Staff route execution</div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Auth Portal Column */}
        <div className="lg:col-span-7 p-6 sm:p-10 space-y-6">
          <div>
            <h2 className="text-xl font-bold text-white">Sign In or Register</h2>
            <p className="text-xs text-slate-400 mt-0.5">Select your portal role or jump straight in with 1-click demo access.</p>
            {tab === "register" && selectedRole === "admin" && (
              <p className="mt-1.5 text-xs text-amber-300">Administrator accounts can be created by an active administrator.</p>
            )}
          </div>

          {/* 3-Role Selector */}
          <div className="grid grid-cols-3 gap-2 p-1.5 rounded-2xl bg-[#070B0E] border border-white/[0.08]">
            {[
              { id: "citizen" as RoleType, label: "Citizen", icon: User, active: "bg-emerald-500/20 text-emerald-300 border-emerald-500/50" },
              { id: "staff" as RoleType, label: "Collection Staff", icon: Truck, active: "bg-cyan-500/20 text-cyan-300 border-cyan-500/50" },
              { id: "admin" as RoleType, label: "Administrator", icon: ShieldCheck, active: "bg-amber-500/20 text-amber-300 border-amber-500/50" },
            ].map((role) => {
              const Icon = role.icon;
              const isSelected = selectedRole === role.id;
              return (
                <button
                  key={role.id}
                  type="button"
                  onClick={() => {
                    if (selectedRole !== role.id) {
                      setEmail("");
                      setPassword("");
                      setRegEmail("");
                      setRegPassword("");
                    }
                    setSelectedRole(role.id);
                    setError("");
                  }}
                  className={`py-2.5 px-2 rounded-xl border text-xs font-semibold flex flex-col items-center gap-1 transition cursor-pointer ${
                    isSelected
                      ? role.active
                      : "border-transparent text-slate-400 hover:text-slate-200 hover:bg-[#131D24]"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{role.label}</span>
                </button>
              );
            })}
          </div>

          {/* Role-aware sign-in and registration tabs */}
          <div className="flex border-b border-white/[0.08] text-sm font-semibold">
            <button
              type="button"
              onClick={() => {
                setTab("login");
                setError("");
              }}
              className={`flex-1 pb-2.5 border-b-2 transition cursor-pointer ${
                tab === "login"
                  ? "border-emerald-400 text-emerald-300"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In ({selectedRole === "staff" ? "Staff" : selectedRole === "admin" ? "Admin" : "Citizen"})
            </button>
            <button
              type="button"
              onClick={() => {
                setTab("register");
                setError("");
              }}
              className={`flex-1 pb-2.5 border-b-2 transition cursor-pointer ${
                tab === "register"
                  ? "border-emerald-400 text-emerald-300"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              Register {selectedRole === "staff" ? "Staff" : selectedRole === "admin" ? "Admin" : "Citizen"}
            </button>
          </div>

          {error && (
            <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {tab === "login" ? (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">Email or Name</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                  <input
                    type="text"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={
                      selectedRole === "admin"
                        ? "admin@ecosmart.org"
                        : selectedRole === "staff"
                        ? "staff1@ecosmart.org"
                        : "citizen@ecosmart.org"
                    }
                    className="w-full pl-10 pr-3.5 py-2.5 rounded-xl bg-[#070B0E] border border-white/[0.08] text-sm text-white focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-10 pr-3.5 py-2.5 rounded-xl bg-[#070B0E] border border-white/[0.08] text-sm text-white focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-sm flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4" />}
                Sign In to {selectedRole === "staff" ? "Staff" : selectedRole === "admin" ? "Admin" : "Citizen"} Dashboard
              </button>
            </form>
          ) : (
            <form onSubmit={handleRegister} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                  placeholder={selectedRole === "admin" ? "e.g., Asha Rao" : selectedRole === "staff" ? "e.g., Rohan Verma" : "e.g., Meera Iyer"}
                  className="w-full px-3.5 py-2 rounded-xl bg-[#070B0E] border border-white/[0.08] text-sm text-white focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Email Address</label>
                <input
                  type="email"
                  required
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  placeholder={selectedRole === "admin" ? "admin@example.org" : selectedRole === "staff" ? "staff@example.org" : "citizen@example.org"}
                  className="w-full px-3.5 py-2 rounded-xl bg-[#070B0E] border border-white/[0.08] text-sm text-white focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div className={`grid grid-cols-1 ${selectedRole === "admin" ? "" : "sm:grid-cols-2"} gap-3`}>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={regPassword}
                    onChange={(e) => setRegPassword(e.target.value)}
                    placeholder="Min 6 characters"
                    className="w-full px-3.5 py-2 rounded-xl bg-[#070B0E] border border-white/[0.08] text-sm text-white focus:outline-none focus:border-emerald-500"
                  />
                </div>
                {selectedRole !== "admin" && (
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1 flex items-center gap-1">
                      <MapPin className="w-3 h-3 text-emerald-400" /> Ward / Zone
                    </label>
                    <select
                      value={regWard}
                      onChange={(e) => setRegWard(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-[#070B0E] border border-white/[0.08] text-xs text-white focus:outline-none focus:border-emerald-500"
                    >
                      {WARDS.map((w) => (
                        <option key={w} value={w}>{w}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-sm flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4" />}
                Register {selectedRole === "staff" ? "Staff" : selectedRole === "admin" ? "Admin" : "Citizen"}
              </button>
            </form>
          )}

          {/* 3 One-Click Demo Login Buttons */}
          <div className="pt-4 border-t border-white/[0.08] space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-emerald-400" /> One-Click Pre-Seeded Demo Access
            </div>
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin("citizen")}
                className="py-2 px-2 rounded-xl bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
              >
                Demo Citizen
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin("staff")}
                className="py-2 px-2 rounded-xl bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 text-cyan-300 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
              >
                Demo Staff
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin("admin")}
                className="py-2 px-2 rounded-xl bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-300 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
              >
                Demo Admin
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
