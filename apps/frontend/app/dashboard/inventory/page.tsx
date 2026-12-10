"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { Package, AlertTriangle, TrendingDown, TrendingUp, ArrowUpRight } from "lucide-react";
import { inventoryApi } from "@/lib/api";
import { formatNumber, formatCurrency, getRiskColor } from "@/lib/utils";

const RISK_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#22c55e",
};

export default function InventoryPage() {
  const { data: inventory, isLoading } = useQuery({
    queryKey: ["inventory"],
    queryFn: () => inventoryApi.list({ limit: 100 }),
    refetchInterval: 60_000,
  });

  const { data: risk } = useQuery({
    queryKey: ["inventory-risk"],
    queryFn: () => inventoryApi.getRisk(),
    refetchInterval: 60_000,
  });

  const items = inventory?.items ?? [];

  // Build distribution chart data
  const distribution = [
    { name: "Healthy", value: items.filter((i: any) => i.stock_level === "healthy").length, color: "#22c55e" },
    { name: "At Risk", value: items.filter((i: any) => i.stock_level === "at_risk").length, color: "#f97316" },
    { name: "Overstocked", value: items.filter((i: any) => i.stock_level === "overstocked").length, color: "#3b82f6" },
    { name: "Zero Stock", value: items.filter((i: any) => i.current_stock === 0).length, color: "#ef4444" },
  ];

  const totalValue = items.reduce((s: number, i: any) => s + (i.current_stock * (i.unit_cost ?? 0)), 0);

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Inventory Intelligence</h1>
        <p className="text-muted-foreground text-sm mt-1">Real-time inventory levels and risk assessment</p>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "Total SKUs", value: formatNumber(items.length), icon: Package, color: "text-blue-500" },
          { label: "Stockout Risk", value: formatNumber(risk?.stockout_count ?? 0), icon: AlertTriangle, color: "text-red-500" },
          { label: "Overstocked", value: formatNumber(risk?.overstock_count ?? 0), icon: TrendingUp, color: "text-orange-500" },
          { label: "Inventory Value", value: formatCurrency(totalValue), icon: TrendingDown, color: "text-green-500" },
        ].map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="bg-card border rounded-lg p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-muted-foreground">{label}</span>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="text-2xl font-bold">{isLoading ? "—" : value}</div>
          </div>
        ))}
      </div>

      {/* Distribution chart */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4">Stock Level Distribution</h2>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={distribution} layout="vertical" margin={{ left: 10, right: 20 }}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="hsl(var(--border))" />
            <XAxis type="number" tick={{ fontSize: 11 }} tickLine={false} />
            <YAxis type="category" dataKey="name" tick={{ fontSize: 12 }} tickLine={false} axisLine={false} width={80} />
            <Tooltip
              contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
            />
            <Bar dataKey="value" name="SKUs" radius={[0, 4, 4, 0]}>
              {distribution.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Inventory table */}
      <div className="bg-card border rounded-lg p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-sm">Inventory Details</h2>
          <span className="text-xs text-muted-foreground">Showing {Math.min(items.length, 50)} of {items.length} items</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b text-muted-foreground text-xs">
                <th className="pb-2 font-medium">SKU</th>
                <th className="pb-2 font-medium">Product</th>
                <th className="pb-2 font-medium text-right">On Hand</th>
                <th className="pb-2 font-medium text-right">Reorder Pt</th>
                <th className="pb-2 font-medium text-right">Safety Stock</th>
                <th className="pb-2 font-medium">Status</th>
                <th className="pb-2 font-medium">Risk</th>
              </tr>
            </thead>
            <tbody>
              {isLoading
                ? Array.from({ length: 10 }).map((_, i) => (
                    <tr key={i} className="border-b">
                      {Array.from({ length: 7 }).map((_, j) => (
                        <td key={j} className="py-3">
                          <div className="h-3 bg-muted rounded animate-pulse" />
                        </td>
                      ))}
                    </tr>
                  ))
                : items.slice(0, 50).map((item: any) => {
                    const risk = item.stockout_risk ?? "low";
                    const riskClass = {
                      critical: "text-red-600 bg-red-50 dark:bg-red-950",
                      high: "text-orange-600 bg-orange-50 dark:bg-orange-950",
                      medium: "text-yellow-600 bg-yellow-50 dark:bg-yellow-950",
                      low: "text-green-600 bg-green-50 dark:bg-green-950",
                    }[risk] ?? "text-muted-foreground bg-muted";
                    return (
                      <tr key={item.id} className="border-b last:border-0 hover:bg-muted/30">
                        <td className="py-2 font-mono text-xs">{item.sku}</td>
                        <td className="py-2 max-w-[180px] truncate">{item.product_name}</td>
                        <td className="py-2 text-right font-medium">{formatNumber(item.current_stock)}</td>
                        <td className="py-2 text-right text-muted-foreground">{formatNumber(item.reorder_point ?? 0)}</td>
                        <td className="py-2 text-right text-muted-foreground">{formatNumber(item.safety_stock ?? 0)}</td>
                        <td className="py-2">
                          <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                            item.stock_level === "healthy" ? "text-green-600 bg-green-50 dark:bg-green-950" :
                            item.stock_level === "at_risk" ? "text-orange-600 bg-orange-50 dark:bg-orange-950" :
                            item.stock_level === "overstocked" ? "text-blue-600 bg-blue-50 dark:bg-blue-950" :
                            "text-red-600 bg-red-50 dark:bg-red-950"
                          }`}>
                            {item.stock_level ?? "unknown"}
                          </span>
                        </td>
                        <td className="py-2">
                          <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${riskClass}`}>
                            {risk}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
