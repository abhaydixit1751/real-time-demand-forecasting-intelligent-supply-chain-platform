"use client";

import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer, ReferenceLine, Area, ComposedChart,
} from "recharts";
import { TrendingUp, Calendar, Package, Store, AlertCircle } from "lucide-react";
import { forecastsApi, productsApi } from "@/lib/api";
import { formatNumber, formatDate } from "@/lib/utils";

const forecastSchema = z.object({
  product_id: z.string().min(1, "Product required"),
  store_id: z.string().optional(),
  horizon: z.number().int().min(1).max(90).default(28),
  model: z.string().default("auto"),
  confidence_level: z.number().min(0.5).max(0.99).default(0.9),
});
type ForecastFormValues = z.infer<typeof forecastSchema>;

const MODELS = ["auto", "naive_seasonal", "arima", "prophet", "xgboost", "lightgbm"];

export default function ForecastExplorerPage() {
  const [forecastData, setForecastData] = useState<any>(null);

  const { data: products } = useQuery({
    queryKey: ["products-list"],
    queryFn: () => productsApi.list({ limit: 200 }),
  });

  const { register, handleSubmit, formState: { errors } } = useForm<ForecastFormValues>({
    resolver: zodResolver(forecastSchema),
    defaultValues: { horizon: 28, model: "auto", confidence_level: 0.9 },
  });

  const mutation = useMutation({
    mutationFn: (data: ForecastFormValues) =>
      forecastsApi.generate({
        product_id: parseInt(data.product_id),
        store_id: data.store_id ? parseInt(data.store_id) : undefined,
        horizon_days: data.horizon,
        model_name: data.model === "auto" ? undefined : data.model,
        confidence_level: data.confidence_level,
      }),
    onSuccess: (data) => setForecastData(data),
  });

  const chartData = forecastData?.forecast_points?.map((pt: any) => ({
    date: formatDate(pt.date),
    forecast: parseFloat(pt.quantity_p50.toFixed(1)),
    p10: parseFloat(pt.quantity_p10.toFixed(1)),
    p90: parseFloat(pt.quantity_p90.toFixed(1)),
  })) ?? [];

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Forecast Explorer</h1>
        <p className="text-muted-foreground text-sm mt-1">
          Generate demand forecasts for specific products and stores — synthetic demonstration data
        </p>
      </div>

      {/* Controls */}
      <div className="bg-card border rounded-lg p-5">
        <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div className="col-span-2 md:col-span-1">
            <label className="block text-xs font-medium mb-1">Product *</label>
            <select
              {...register("product_id")}
              className="w-full border rounded-md px-3 py-2 text-sm bg-background"
            >
              <option value="">Select product…</option>
              {products?.items?.map((p: any) => (
                <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
              ))}
            </select>
            {errors.product_id && <p className="text-red-500 text-xs mt-1">{errors.product_id.message}</p>}
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Horizon (days)</label>
            <input
              type="number"
              {...register("horizon", { valueAsNumber: true })}
              className="w-full border rounded-md px-3 py-2 text-sm bg-background"
              min={1} max={90}
            />
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Model</label>
            <select {...register("model")} className="w-full border rounded-md px-3 py-2 text-sm bg-background">
              {MODELS.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Confidence Level</label>
            <select
              {...register("confidence_level", { valueAsNumber: true })}
              className="w-full border rounded-md px-3 py-2 text-sm bg-background"
            >
              <option value={0.8}>80%</option>
              <option value={0.9}>90%</option>
              <option value={0.95}>95%</option>
            </select>
          </div>

          <div className="col-span-2 md:col-span-4 flex items-center gap-3">
            <button
              type="submit"
              disabled={mutation.isPending}
              className="bg-primary text-primary-foreground px-5 py-2 rounded-md text-sm font-medium disabled:opacity-50"
            >
              {mutation.isPending ? "Generating…" : "Generate Forecast"}
            </button>
            {mutation.isError && (
              <div className="flex items-center gap-1 text-red-500 text-xs">
                <AlertCircle className="h-4 w-4" />
                Failed to generate forecast
              </div>
            )}
          </div>
        </form>
      </div>

      {/* Results */}
      {forecastData && (
        <div className="space-y-4">
          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: "Model Used", value: forecastData.model_used, icon: TrendingUp },
              { label: "Horizon", value: `${forecastData.horizon_days}d`, icon: Calendar },
              { label: "Avg Daily Forecast", value: formatNumber(forecastData.total_forecast_quantity / forecastData.horizon_days), icon: Package },
              { label: "Total Forecast", value: formatNumber(forecastData.total_forecast_quantity), icon: Store },
            ].map(({ label, value, icon: Icon }) => (
              <div key={label} className="bg-card border rounded-lg p-4">
                <div className="flex items-center gap-2 text-muted-foreground text-xs mb-1">
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </div>
                <div className="text-xl font-semibold">{value}</div>
              </div>
            ))}
          </div>

          {/* Forecast chart */}
          <div className="bg-card border rounded-lg p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-sm">Demand Forecast with Confidence Intervals</h2>
              <span className="text-xs text-muted-foreground bg-yellow-500/10 text-yellow-600 dark:text-yellow-400 px-2 py-0.5 rounded">
                Synthetic demonstration data
              </span>
            </div>
            <ResponsiveContainer width="100%" height={320}>
              <ComposedChart data={chartData} margin={{ left: 10, right: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickLine={false} />
                <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
                  formatter={(v: any) => formatNumber(v)}
                />
                <Legend />
                <Area dataKey="p90" fill="hsl(var(--primary)/0.1)" stroke="transparent" name="P90 upper" />
                <Area dataKey="p10" fill="hsl(var(--background))" stroke="transparent" name="P10 lower" />
                <Line dataKey="p90" stroke="hsl(var(--primary)/0.4)" strokeDasharray="4 2" dot={false} name="P90" />
                <Line dataKey="p10" stroke="hsl(var(--primary)/0.4)" strokeDasharray="4 2" dot={false} name="P10" />
                <Line dataKey="forecast" stroke="hsl(var(--primary))" strokeWidth={2} dot={false} name="Forecast (P50)" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          {/* Data table */}
          <div className="bg-card border rounded-lg p-5">
            <h2 className="font-semibold text-sm mb-3">Forecast Points</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left border-b text-muted-foreground text-xs">
                    <th className="pb-2 font-medium">Date</th>
                    <th className="pb-2 font-medium text-right">P10</th>
                    <th className="pb-2 font-medium text-right">P50 (Forecast)</th>
                    <th className="pb-2 font-medium text-right">P90</th>
                  </tr>
                </thead>
                <tbody>
                  {forecastData.forecast_points.slice(0, 14).map((pt: any, i: number) => (
                    <tr key={i} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="py-2">{formatDate(pt.date)}</td>
                      <td className="py-2 text-right text-muted-foreground">{formatNumber(pt.quantity_p10)}</td>
                      <td className="py-2 text-right font-medium">{formatNumber(pt.quantity_p50)}</td>
                      <td className="py-2 text-right text-muted-foreground">{formatNumber(pt.quantity_p90)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {forecastData.forecast_points.length > 14 && (
                <p className="text-xs text-muted-foreground mt-2">
                  Showing 14 of {forecastData.forecast_points.length} days
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {!forecastData && !mutation.isPending && (
        <div className="bg-card border rounded-lg p-12 text-center text-muted-foreground">
          <TrendingUp className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">Select a product and generate a forecast to see results</p>
        </div>
      )}
    </div>
  );
}
