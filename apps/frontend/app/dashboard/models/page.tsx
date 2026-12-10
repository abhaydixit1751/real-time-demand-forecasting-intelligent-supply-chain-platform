"use client"

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { modelsApi } from "@/lib/api"
import { useState } from "react"
import { toast } from "sonner"
import { cn } from "@/lib/utils"
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts"
import { RefreshCw, Award, Play, ChevronUp, ChevronDown } from "lucide-react"

const METRIC_COLS = ["mae", "rmse", "wape", "mape_pct", "bias"]

export default function ModelLaboratoryPage() {
  const qc = useQueryClient()
  const [trainingModel, setTrainingModel] = useState<string | null>(null)

  const { data: comparison, isLoading } = useQuery({
    queryKey: ["models-compare"],
    queryFn: () => modelsApi.compare(),
  })

  const trainMutation = useMutation({
    mutationFn: (modelName: string) => modelsApi.train(modelName),
    onSuccess: (_, modelName) => {
      toast.success(`Training job started for ${modelName}`)
      setTrainingModel(null)
    },
    onError: () => toast.error("Failed to start training job"),
  })

  const promoteMutation = useMutation({
    mutationFn: (modelName: string) => modelsApi.promote(modelName),
    onSuccess: (_, modelName) => {
      toast.success(`${modelName} promoted to production`)
      qc.invalidateQueries({ queryKey: ["models-compare"] })
    },
    onError: () => toast.error("Failed to promote model"),
  })

  const models = comparison?.models ?? []
  const baseline = comparison?.baseline_model ?? "naive_seasonal"

  const chartData = models
    .filter((m: any) => !m.error)
    .map((m: any) => ({
      name: m.name,
      mae: m.metrics?.mae ?? 0,
      wape: (m.metrics?.wape ?? 0) * 100,
      is_champion: m.is_champion,
    }))

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Model Laboratory</h1>
          <p className="text-sm text-muted-foreground">Rolling-window backtesting across all registered models</p>
        </div>
        <button
          onClick={() => qc.invalidateQueries({ queryKey: ["models-compare"] })}
          className="flex items-center gap-2 px-3 py-2 text-sm bg-primary text-primary-foreground rounded-md hover:bg-primary/90 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {/* MAE Comparison Chart */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-base font-semibold mb-4">Model Comparison — Mean Absolute Error</h2>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical" margin={{ left: 80 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
              <XAxis type="number" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
              <YAxis
                type="category"
                dataKey="name"
                tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                width={80}
              />
              <Tooltip
                formatter={(v: number) => [v.toFixed(2), "MAE"]}
                contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: "8px", fontSize: "12px" }}
              />
              <Bar dataKey="mae" radius={[0, 4, 4, 0]}>
                {chartData.map((entry: any) => (
                  <Cell
                    key={entry.name}
                    fill={entry.is_champion ? "#22c55e" : "hsl(221.2 83.2% 53.3%)"}
                    fillOpacity={entry.is_champion ? 1 : 0.7}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Model Table */}
      <div className="bg-card border border-border rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-border">
          <h2 className="text-base font-semibold">Model Registry</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/50">
                <th className="text-left px-4 py-3 font-medium text-muted-foreground">Model</th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">MAE</th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">RMSE</th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">WAPE</th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">vs Baseline</th>
                <th className="text-center px-4 py-3 font-medium text-muted-foreground">Status</th>
                <th className="text-center px-4 py-3 font-medium text-muted-foreground">Actions</th>
              </tr>
            </thead>
            <tbody>
              {isLoading
                ? Array.from({ length: 5 }).map((_, i) => (
                    <tr key={i} className="border-b border-border">
                      {Array.from({ length: 7 }).map((_, j) => (
                        <td key={j} className="px-4 py-3">
                          <div className="h-4 bg-muted animate-pulse rounded" />
                        </td>
                      ))}
                    </tr>
                  ))
                : models.map((m: any) => (
                    <tr key={m.id} className="border-b border-border hover:bg-muted/30 transition-colors">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          {m.is_champion && <Award className="h-4 w-4 text-amber-500" />}
                          <div>
                            <p className="font-medium text-foreground">{m.name}</p>
                            <p className="text-xs text-muted-foreground">v{m.version}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">{m.metrics?.mae?.toFixed(2)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{m.metrics?.rmse?.toFixed(2)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{((m.metrics?.wape ?? 0) * 100).toFixed(1)}%</td>
                      <td className="px-4 py-3 text-right">
                        {m.improvement_vs_baseline_pct !== undefined && (
                          <span className={cn(
                            "text-xs font-medium",
                            m.improvement_vs_baseline_pct > 0 ? "text-emerald-600" : "text-red-600"
                          )}>
                            {m.improvement_vs_baseline_pct > 0 ? "+" : ""}
                            {m.improvement_vs_baseline_pct.toFixed(1)}%
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className={cn(
                          "px-2 py-0.5 text-xs rounded-full font-medium",
                          m.status === "production" ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400"
                          : m.status === "staging" ? "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400"
                          : "bg-muted text-muted-foreground"
                        )}>
                          {m.status}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-center gap-2">
                          <button
                            onClick={() => trainMutation.mutate(m.id)}
                            className="p-1.5 rounded hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
                            title="Trigger training"
                          >
                            <Play className="h-3.5 w-3.5" />
                          </button>
                          {!m.is_champion && (
                            <button
                              onClick={() => promoteMutation.mutate(m.id)}
                              className="p-1.5 rounded hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
                              title="Promote to production"
                            >
                              <ChevronUp className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
