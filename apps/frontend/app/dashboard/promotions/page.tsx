"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { Tag, TrendingUp, DollarSign, AlertTriangle } from "lucide-react";
import { replenishmentApi } from "@/lib/api";
import { formatNumber, formatCurrency, formatPct } from "@/lib/utils";

const simulationSchema = z.object({
  product_id: z.number().int().positive(),
  store_id: z.number().int().positive().optional(),
  discount_pct: z.number().min(0).max(80).default(15),
  duration_days: z.number().int().min(1).max(60).default(14),
  promo_type: z.enum(["price_discount", "bogo", "bundle", "feature_display"]).default("price_discount"),
  base_price: z.number().positive().default(29.99),
});
type SimulationFormValues = z.infer<typeof simulationSchema>;

const PROMO_TYPES = [
  { value: "price_discount", label: "Price Discount" },
  { value: "bogo", label: "Buy One Get One" },
  { value: "bundle", label: "Bundle Deal" },
  { value: "feature_display", label: "Feature Display" },
];

function formatImpactLabel(v: number) {
  return v >= 0 ? `+${formatNumber(v)}` : formatNumber(v);
}

export default function PromotionsPage() {
  const [result, setResult] = useState<any>(null);

  const { register, handleSubmit, watch, formState: { errors } } = useForm<SimulationFormValues>({
    resolver: zodResolver(simulationSchema),
    defaultValues: { product_id: 1, discount_pct: 15, duration_days: 14, promo_type: "price_discount", base_price: 29.99 },
  });

  const discountPct = watch("discount_pct");
  const durationDays = watch("duration_days");

  const mutation = useMutation({
    mutationFn: (data: SimulationFormValues) =>
      replenishmentApi.simulate({
        product_id: data.product_id,
        store_id: data.store_id,
        discount_percentage: data.discount_pct,
        promotion_duration_days: data.duration_days,
        promotion_type: data.promo_type,
        base_price: data.base_price,
      }),
    onSuccess: setResult,
  });

  // Build comparison chart data from simulation result
  const chartData = result
    ? [
        { label: "Baseline", units: result.baseline_units, revenue: result.baseline_revenue, fill: "hsl(var(--muted-foreground))" },
        { label: "With Promo", units: result.simulated_units, revenue: result.simulated_revenue, fill: "hsl(var(--primary))" },
      ]
    : [];

  const upliftPct = result
    ? ((result.simulated_units - result.baseline_units) / result.baseline_units) * 100
    : 0;

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Promotion Simulator</h1>
        <p className="text-muted-foreground text-sm mt-1">
          Simulate promotional campaign impacts — observational estimates, not causal inference
        </p>
      </div>

      <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 flex gap-2 text-sm text-amber-700 dark:text-amber-400">
        <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
        <span>
          Results are illustrative estimates based on historical lift patterns. Correlational only —
          not guaranteed causal impact. Treat as directional guidance, not precise business outcomes.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration panel */}
        <div className="bg-card border rounded-lg p-5">
          <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
            <Tag className="h-4 w-4" /> Configure Promotion
          </h2>
          <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="space-y-4">
            <div>
              <label className="block text-xs font-medium mb-1">Product ID</label>
              <input
                type="number"
                {...register("product_id", { valueAsNumber: true })}
                className="w-full border rounded-md px-3 py-2 text-sm bg-background"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Promotion Type</label>
              <select {...register("promo_type")} className="w-full border rounded-md px-3 py-2 text-sm bg-background">
                {PROMO_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">
                Discount: <span className="text-primary font-semibold">{discountPct}%</span>
              </label>
              <input
                type="range" min={0} max={80} step={5}
                {...register("discount_pct", { valueAsNumber: true })}
                className="w-full accent-primary"
              />
              <div className="flex justify-between text-xs text-muted-foreground mt-1">
                <span>0%</span><span>80%</span>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">
                Duration: <span className="text-primary font-semibold">{durationDays} days</span>
              </label>
              <input
                type="range" min={1} max={60} step={1}
                {...register("duration_days", { valueAsNumber: true })}
                className="w-full accent-primary"
              />
              <div className="flex justify-between text-xs text-muted-foreground mt-1">
                <span>1d</span><span>60d</span>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Base Price ($)</label>
              <input
                type="number"
                step="0.01"
                {...register("base_price", { valueAsNumber: true })}
                className="w-full border rounded-md px-3 py-2 text-sm bg-background"
              />
            </div>

            <button
              type="submit"
              disabled={mutation.isPending}
              className="w-full bg-primary text-primary-foreground px-4 py-2 rounded-md text-sm font-medium disabled:opacity-50"
            >
              {mutation.isPending ? "Simulating…" : "Run Simulation"}
            </button>
          </form>
        </div>

        {/* Results */}
        <div className="lg:col-span-2 space-y-4">
          {result ? (
            <>
              {/* KPI row */}
              <div className="grid grid-cols-3 gap-3">
                {[
                  {
                    label: "Unit Uplift",
                    value: formatImpactLabel(result.simulated_units - result.baseline_units),
                    sub: `${upliftPct >= 0 ? "+" : ""}${upliftPct.toFixed(1)}% vs baseline`,
                    icon: TrendingUp,
                    positive: upliftPct >= 0,
                  },
                  {
                    label: "Revenue Change",
                    value: formatCurrency(result.simulated_revenue - result.baseline_revenue),
                    sub: "Incremental revenue",
                    icon: DollarSign,
                    positive: result.simulated_revenue >= result.baseline_revenue,
                  },
                  {
                    label: "Promo Cost",
                    value: formatCurrency(result.estimated_promo_cost ?? 0),
                    sub: "Estimated discount cost",
                    icon: Tag,
                    positive: false,
                  },
                ].map(({ label, value, sub, icon: Icon, positive }) => (
                  <div key={label} className="bg-card border rounded-lg p-4">
                    <div className="flex items-center gap-1.5 text-muted-foreground text-xs mb-1">
                      <Icon className="h-3.5 w-3.5" /> {label}
                    </div>
                    <div className={`text-xl font-bold ${positive ? "text-green-600 dark:text-green-400" : "text-red-500"}`}>
                      {value}
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">{sub}</div>
                  </div>
                ))}
              </div>

              {/* Bar chart */}
              <div className="bg-card border rounded-lg p-5">
                <h3 className="font-semibold text-sm mb-4">Baseline vs Simulated</h3>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={chartData} margin={{ left: 10, right: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
                    />
                    <Bar dataKey="units" name="Units Sold" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Detail table */}
              <div className="bg-card border rounded-lg p-5">
                <h3 className="font-semibold text-sm mb-3">Simulation Details</h3>
                <table className="w-full text-sm">
                  <tbody className="divide-y">
                    {[
                      ["Promo type", result.promo_type],
                      ["Discount", `${result.discount_pct}%`],
                      ["Duration", `${result.duration_days} days`],
                      ["Baseline units", formatNumber(result.baseline_units)],
                      ["Simulated units", formatNumber(result.simulated_units)],
                      ["Demand lift multiplier", `${result.lift_multiplier?.toFixed(2)}×`],
                      ["Baseline revenue", formatCurrency(result.baseline_revenue)],
                      ["Simulated revenue", formatCurrency(result.simulated_revenue)],
                    ].map(([k, v]) => (
                      <tr key={k as string}>
                        <td className="py-2 text-muted-foreground pr-4">{k}</td>
                        <td className="py-2 font-medium text-right">{v}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <div className="bg-card border rounded-lg p-16 text-center text-muted-foreground h-full flex flex-col items-center justify-center">
              <Tag className="h-10 w-10 mb-3 opacity-30" />
              <p className="text-sm">Configure and run a simulation to see results</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
