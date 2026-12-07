"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut, Radio, Recycle, ShieldCheck, Truck, User } from "lucide-react";
import type { SessionUser } from "@/lib/auth";

interface RoleHeaderProps {
  user: SessionUser;
  subtitle: string;
}

const ROLE_STYLES = {
  citizen: {
    label: "Citizen",
    badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
    icon: User,
  },
  staff: {
    label: "Collection Staff",
    badge: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
    icon: Truck,
  },
  admin: {
    label: "Administrator",
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    icon: ShieldCheck,
  },
};

export default function RoleHeader({ user, subtitle }: RoleHeaderProps) {
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);
  const style = ROLE_STYLES[user.role] || ROLE_STYLES.citizen;
  const Icon = style.icon;

  const handleLogout = async () => {
    setLoggingOut(true);
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
    router.refresh();
  };

  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.08] bg-[#070B0E]/90 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-emerald-500/20">
            <Recycle className="w-6 h-6 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-white">
              ECO-<span className="text-emerald-400">SMART</span>
            </h1>
            <p className="text-xs text-slate-400">{subtitle}</p>
          </div>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] font-mono px-2.5 py-1 rounded-full bg-[#0D1419] border border-white/[0.08] text-cyan-300">
            <Radio className="w-3 h-3 text-emerald-400 animate-pulse" />
            ML + IoT Active
          </span>

          <div className="text-right hidden sm:block">
            <div className="text-xs font-semibold text-white">{user.name}</div>
            <div className="text-[11px] font-mono text-slate-400">{user.ward}</div>
          </div>

          <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-full border ${style.badge}`}>
            <Icon className="w-3.5 h-3.5" />
            {style.label}
          </span>

          <button
            onClick={handleLogout}
            disabled={loggingOut}
            className="inline-flex items-center gap-1.5 text-xs font-semibold px-3.5 py-1.5 rounded-lg bg-[#131D24] hover:bg-red-500/20 hover:text-red-300 hover:border-red-500/40 border border-white/[0.08] text-slate-200 transition cursor-pointer disabled:opacity-50"
          >
            <LogOut className="w-3.5 h-3.5" />
            {loggingOut ? "Signing out..." : "Logout"}
          </button>
        </div>
      </div>
    </header>
  );
}
