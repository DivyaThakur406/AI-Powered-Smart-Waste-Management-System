"use client";

import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";

interface CategoryDatum {
  category: string;
  scans: number;
  municipalNodes: number;
  dailyTonnage: number;
}

interface WardDatum {
  ward: string;
  avgFillLevel: number;
  diversionEfficiency: number;
  dailyTonnage: number;
}

const DONUT_COLORS = ["#10b981", "#3b82f6", "#ef4444", "#f59e0b", "#8b5cf6"];

export default function AnalyticsCharts({
  categoryBreakdown,
  wardAnalytics,
}: {
  categoryBreakdown: CategoryDatum[];
  wardAnalytics: WardDatum[];
}) {
  const donutData = categoryBreakdown.map((c) => ({
    name: c.category,
    value: Number((c.dailyTonnage > 0 ? c.dailyTonnage : c.scans).toFixed(1)),
  }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5">
        <div className="mb-4">
          <h3 className="text-base font-semibold text-white">Waste Composition Donut Chart</h3>
          <p className="text-xs text-slate-400">Live Organic, Dry/Recyclable, E-Waste &amp; Hazardous distribution</p>
        </div>
        {donutData.length === 0 ? (
          <div className="h-64 flex items-center justify-center text-sm text-slate-500">
            No category data available yet.
          </div>
        ) : (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={donutData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={92}
                  paddingAngle={3}
                >
                  {donutData.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={DONUT_COLORS[index % DONUT_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "0.75rem",
                    color: "#f8fafc",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5">
        <div className="mb-4">
          <h3 className="text-base font-semibold text-white">Zone-Wise Diversion &amp; Fill Efficiency</h3>
          <p className="text-xs text-slate-400">Average Fill (%) vs Organic/Dry Diversion Efficiency (%)</p>
        </div>
        {wardAnalytics.length === 0 ? (
          <div className="h-64 flex items-center justify-center text-sm text-slate-500">
            Load the Municipal Dataset to view zone analytics.
          </div>
        ) : (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={wardAnalytics} margin={{ top: 10, right: 12, left: -12, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="ward" stroke="#94a3b8" tick={{ fontSize: 11 }} />
                <YAxis stroke="#94a3b8" tick={{ fontSize: 11 }} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "0.75rem",
                    color: "#f8fafc",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="avgFillLevel" name="Avg Fill (%)" fill="#f59e0b" radius={[6, 6, 0, 0]} />
                <Bar dataKey="diversionEfficiency" name="Diversion (%)" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
