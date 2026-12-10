"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer,
} from "recharts";
import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import { analyticsApi } from "@/lib/api";
import { formatNumber, formatDate } from "@/lib/utils";

const PERIODS = [
  { label: "7 days", value: 7 },
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
  { label: "365 days", value: 365 },
];

const GRANULARITIES = ["day", "week", "month"] as const;

export default function DemandPage() {
  const [period, setPeriod] = useState(30);
  const [granularity, setGranularity] = useState<"day" | "week" | "month">("day");

  const { data: demand, isLoading } = useQuery({
    queryKey: ["demand-trend", period, granularity],
    queryFn: () => analyticsApi.getDemandTrend({ days: period, granularity }),
    refetchInterval: 120_000,
  });

  const trend: any[] = demand?.trend ?? [];
  const totalDemand = trend.reduce((s: number, t: any) => s + (t.total_quantity ?? 0), 0);
  const avgPeriod = trend.length > 0 ? totalDemand / trend.length : 0;

  // Compute simple trend direction (last half vs first half)
  const half = Math.floor(trend.length / 2);
  const firstHalf = trend.slice(0, half).reduce((s: number, t: any) => s + (t.total_quantity ?? 0), 0);
  const secondHalf = trend.slice(half).reduce((s: number, t: any) => s + (t.total_quantity ?? 0), 0);
  const trendDir = secondHalf > firstHalf * 1.05 ? "up" : secondHalf < firstHalf * 0.95 ? "down" : "flat";

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold">Demand Intelligence</h1>
          <p className="text-muted-foreground text-sm mt-1">Historical demand trends and patterns — synthetic data</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex border rounded-md overflow-hidden">
            {PERIODS.map(({ label, value }) => (
              <button
                key={value}
                onClick={() => setPeriod(value)}
                className={`px-3 py-1.5 text-xs font-medium transition-colors ${
                  period === value ? "bg-primary text-primary-foreground" : "hover:bg-muted text-muted-foreground"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="flex border rounded-md overflow-hidden">
            {GRANULARITIES.map((g) => (
              <button
                key={g}
                onClick={() => setGranularity(g)}
                className={`px-3 py-1.5 text-xs font-medium transition-colors capitalize ${
                  granularity === g ? "bg-primary text-primary-foreground" : "hover:bg-muted text-muted-foreground"
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* KPI summary */}
      <div className="grid grid-cols-3 gap-4">
        {[
          {
            label: "Total Demand",
            value: formatNumber(totalDemand),
            icon: trendDir === "up" ? TrendingUp : trendDir === "down" ? TrendingDown : Minus,
            color: trendDir === "up" ? "text-green-500" : trendDir === "down" ? "text-red-500" : "text-muted-foreground",
          },
          { label: `Avg per ${granularity}`, value: formatNumber(avgPeriod), icon: Minus, color: "text-muted-foreground" },
          { label: "Data Points", value: formatNumber(trend.length), icon: Minus, color: "text-muted-foreground" },
        ].map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="bg-card border rounded-lg p-4">
            <div className="text-xs text-muted-foreground mb-1">{label}</div>
            <div className="text-2xl font-bold flex items-center gap-2">
              {value}
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
          </div>
        ))}
      </div>

      {/* Demand trend area chart */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4">Demand Over Time</h2>
        {isLoading ? (
          <div className="h-64 bg-muted animate-pulse rounded-md" />
        ) : (
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={trend} margin={{ left: 10, right: 10 }}>
              <defs>
                <linearGradient id="demandGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
              <XAxis
                dataKey="period"
                tick={{ fontSize: 11 }}
                tickLine={false}
                interval={Math.max(0, Math.floor(trend.length / 10) - 1)}
              />
              <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip
                contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
                formatter={(v: any) => [formatNumber(v), "Units"]}
              />
              <Area
                type="monotone"
                dataKey="total_quantity"
                stroke="hsl(var(--primary))"
                fill="url(#demandGrad)"
                strokeWidth={2}
                name="Demand (units)"
                dot={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Revenue trend */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4">Revenue Trend</h2>
        {isLoading ? (
          <div className="h-48 bg-muted animate-pulse rounded-md" />
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={trend.slice(-30)} margin={{ left: 10, right: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
              <XAxis dataKey="period" tick={{ fontSize: 10 }} tickLine={false} />
              <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip
                contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
                formatter={(v: any) => [`$${formatNumber(v)}`, "Revenue"]}
              />
              <Bar dataKey="total_revenue" fill="hsl(var(--primary)/0.7)" name="Revenue ($)" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
