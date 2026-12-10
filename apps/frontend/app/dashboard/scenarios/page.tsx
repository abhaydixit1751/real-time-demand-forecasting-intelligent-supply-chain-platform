"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer,
} from "recharts";
import { FlaskConical, Plus, Trash2, AlertCircle } from "lucide-react";
import { replenishmentApi } from "@/lib/api";
import { formatNumber } from "@/lib/utils";

const COLORS = ["hsl(var(--primary))", "#22c55e", "#f97316", "#3b82f6", "#a855f7"];

const scenarioSchema = z.object({
  name: z.string().min(1),
  product_id: z.number().int().positive().default(1),
  demand_multiplier: z.number().min(0.1).max(5).default(1.0),
  lead_time_days: z.number().int().min(1).max(60).default(7),
  service_level: z.number().min(0.5).max(0.999).default(0.95),
  horizon_days: z.number().int().min(7).max(90).default(28),
});
type ScenarioFormValues = z.infer<typeof scenarioSchema>;

interface ScenarioResult {
  name: string;
  color: string;
  data: Array<{ day: number; demand: number; stock: number }>;
  reorder_point: number;
  safety_stock: number;
  recommended_order_qty: number;
}

export default function ScenariosPage() {
  const [scenarios, setScenarios] = useState<ScenarioResult[]>([]);
  const [showForm, setShowForm] = useState(true);

  const { register, handleSubmit, reset, formState: { errors } } = useForm<ScenarioFormValues>({
    resolver: zodResolver(scenarioSchema),
    defaultValues: { name: "Baseline", demand_multiplier: 1.0, lead_time_days: 7, service_level: 0.95, horizon_days: 28, product_id: 1 },
  });

  const mutation = useMutation({
    mutationFn: (data: ScenarioFormValues) =>
      replenishmentApi.simulate({
        product_id: data.product_id,
        demand_multiplier: data.demand_multiplier,
        lead_time_days: data.lead_time_days,
        service_level: data.service_level,
        horizon_days: data.horizon_days,
      }),
    onSuccess: (result, variables) => {
      const color = COLORS[scenarios.length % COLORS.length];
      // Build a simple day-by-day stock projection from scenario params
      const dailyDemand = (result.baseline_units / variables.horizon_days) * variables.demand_multiplier;
      const startStock = result.baseline_units * 0.6;
      const ss = result.safety_stock ?? dailyDemand * variables.lead_time_days * 0.5;
      const rop = result.reorder_point ?? dailyDemand * variables.lead_time_days + ss;

      const data = Array.from({ length: variables.horizon_days }, (_, day) => ({
        day: day + 1,
        demand: parseFloat((dailyDemand * (0.9 + Math.sin(day * 0.4) * 0.1)).toFixed(1)),
        stock: parseFloat(Math.max(0, startStock - dailyDemand * (day + 1)).toFixed(0)),
      }));

      setScenarios((prev) => [
        ...prev,
        {
          name: variables.name,
          color,
          data,
          reorder_point: rop,
          safety_stock: ss,
          recommended_order_qty: result.simulated_units ?? 0,
        },
      ]);
      reset({ name: `Scenario ${scenarios.length + 2}`, demand_multiplier: 1.0, lead_time_days: 7, service_level: 0.95, horizon_days: 28, product_id: 1 });
    },
  });

  // Merge all scenarios into unified chart data
  const maxDays = scenarios.length > 0 ? Math.max(...scenarios.map((s) => s.data.length)) : 0;
  const mergedData = Array.from({ length: maxDays }, (_, i) => {
    const pt: Record<string, any> = { day: i + 1 };
    scenarios.forEach((s) => { pt[s.name] = s.data[i]?.stock ?? null; });
    return pt;
  });

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Scenario Planning</h1>
          <p className="text-muted-foreground text-sm mt-1">
            Compare what-if scenarios side by side — illustrative projections only
          </p>
        </div>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="flex items-center gap-2 bg-primary text-primary-foreground px-4 py-2 rounded-md text-sm font-medium"
        >
          <Plus className="h-4 w-4" /> Add Scenario
        </button>
      </div>

      {showForm && (
        <div className="bg-card border rounded-lg p-5">
          <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
            <FlaskConical className="h-4 w-4" /> New Scenario
          </h2>
          <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="grid grid-cols-2 md:grid-cols-6 gap-3">
            {[
              { key: "name", label: "Scenario Name", type: "text", span: "col-span-2" },
              { key: "demand_multiplier", label: "Demand Multiplier", type: "number", span: "" },
              { key: "lead_time_days", label: "Lead Time (days)", type: "number", span: "" },
              { key: "service_level", label: "Service Level", type: "number", span: "" },
              { key: "horizon_days", label: "Horizon (days)", type: "number", span: "" },
            ].map(({ key, label, type, span }) => (
              <div key={key} className={span}>
                <label className="block text-xs font-medium mb-1">{label}</label>
                <input
                  type={type}
                  step={key === "demand_multiplier" || key === "service_level" ? "0.01" : "1"}
                  {...register(key as any, { valueAsNumber: type === "number" })}
                  className="w-full border rounded-md px-3 py-2 text-sm bg-background"
                />
              </div>
            ))}
            <div className="col-span-2 md:col-span-6 flex gap-2">
              <button
                type="submit"
                disabled={mutation.isPending}
                className="bg-primary text-primary-foreground px-4 py-2 rounded-md text-sm font-medium disabled:opacity-50"
              >
                {mutation.isPending ? "Running…" : "Add to Comparison"}
              </button>
              {mutation.isError && (
                <span className="flex items-center gap-1 text-red-500 text-xs">
                  <AlertCircle className="h-3.5 w-3.5" /> Failed
                </span>
              )}
            </div>
          </form>
        </div>
      )}

      {scenarios.length > 0 ? (
        <>
          {/* Comparison chart */}
          <div className="bg-card border rounded-lg p-5">
            <h2 className="font-semibold text-sm mb-4">Stock Level Comparison</h2>
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={mergedData} margin={{ left: 10, right: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="day" label={{ value: "Day", position: "insideBottom", offset: -2, fontSize: 11 }} tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 }}
                />
                <Legend />
                {scenarios.map((s) => (
                  <Line
                    key={s.name}
                    dataKey={s.name}
                    stroke={s.color}
                    strokeWidth={2}
                    dot={false}
                    connectNulls
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Scenario summary table */}
          <div className="bg-card border rounded-lg p-5">
            <h2 className="font-semibold text-sm mb-3">Scenario Summary</h2>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left border-b text-muted-foreground text-xs">
                  <th className="pb-2 font-medium">Scenario</th>
                  <th className="pb-2 font-medium text-right">Safety Stock</th>
                  <th className="pb-2 font-medium text-right">Reorder Point</th>
                  <th className="pb-2 font-medium text-right">Rec. Order Qty</th>
                  <th className="pb-2 font-medium"></th>
                </tr>
              </thead>
              <tbody>
                {scenarios.map((s, i) => (
                  <tr key={s.name} className="border-b last:border-0">
                    <td className="py-2 flex items-center gap-2">
                      <span className="inline-block w-3 h-3 rounded-full" style={{ background: s.color }} />
                      {s.name}
                    </td>
                    <td className="py-2 text-right">{formatNumber(s.safety_stock)}</td>
                    <td className="py-2 text-right">{formatNumber(s.reorder_point)}</td>
                    <td className="py-2 text-right">{formatNumber(s.recommended_order_qty)}</td>
                    <td className="py-2 text-right">
                      <button
                        onClick={() => setScenarios((prev) => prev.filter((_, j) => j !== i))}
                        className="text-muted-foreground hover:text-red-500 transition-colors"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="bg-card border rounded-lg p-16 text-center text-muted-foreground">
          <FlaskConical className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">Add scenarios to compare them side by side</p>
        </div>
      )}
    </div>
  );
}
