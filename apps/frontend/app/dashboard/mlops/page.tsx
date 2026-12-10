"use client";

import { useQuery } from "@tanstack/react-query";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Award, Cpu, Database, RefreshCw, CheckCircle, XCircle, Clock } from "lucide-react";
import { modelsApi } from "@/lib/api";
import { formatDate } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  champion: "text-green-600 bg-green-50 dark:bg-green-950",
  challenger: "text-blue-600 bg-blue-50 dark:bg-blue-950",
  training: "text-yellow-600 bg-yellow-50 dark:bg-yellow-950",
  failed: "text-red-600 bg-red-50 dark:bg-red-950",
  archived: "text-muted-foreground bg-muted",
};

export default function MLOpsPage() {
  const qc = useQueryClient();

  const { data: models, isLoading } = useQuery({
    queryKey: ["models"],
    queryFn: () => modelsApi.list(),
    refetchInterval: 15_000,
  });

  const { data: comparison } = useQuery({
    queryKey: ["models-compare"],
    queryFn: () => modelsApi.compare(),
  });

  const trainMutation = useMutation({
    mutationFn: (name: string) => modelsApi.train(name),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }),
  });

  const promoteMutation = useMutation({
    mutationFn: (name: string) => modelsApi.promote(name),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }),
  });

  const modelList: any[] = models?.models ?? [];

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">MLOps Center</h1>
        <p className="text-muted-foreground text-sm mt-1">Model registry, experiment tracking, and champion selection</p>
      </div>

      {/* Model registry */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <Database className="h-4 w-4" /> Model Registry
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b text-muted-foreground text-xs">
                <th className="pb-2 font-medium">Model</th>
                <th className="pb-2 font-medium">Status</th>
                <th className="pb-2 font-medium text-right">MAE</th>
                <th className="pb-2 font-medium text-right">WAPE</th>
                <th className="pb-2 font-medium text-right">sMAPE</th>
                <th className="pb-2 font-medium">Last Trained</th>
                <th className="pb-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {isLoading
                ? Array.from({ length: 6 }).map((_, i) => (
                    <tr key={i} className="border-b">
                      {Array.from({ length: 7 }).map((_, j) => (
                        <td key={j} className="py-3 pr-4">
                          <div className="h-3 bg-muted rounded animate-pulse" />
                        </td>
                      ))}
                    </tr>
                  ))
                : modelList.map((m: any) => (
                    <tr key={m.name} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="py-2.5 font-medium flex items-center gap-1.5">
                        {m.status === "champion" && <Award className="h-3.5 w-3.5 text-yellow-500" />}
                        {m.name}
                      </td>
                      <td className="py-2.5">
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${STATUS_STYLES[m.status] ?? ""}`}>
                          {m.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-right font-mono text-xs">
                        {m.metrics?.mae != null ? m.metrics.mae.toFixed(2) : "—"}
                      </td>
                      <td className="py-2.5 text-right font-mono text-xs">
                        {m.metrics?.wape != null ? (m.metrics.wape * 100).toFixed(1) + "%" : "—"}
                      </td>
                      <td className="py-2.5 text-right font-mono text-xs">
                        {m.metrics?.smape != null ? m.metrics.smape.toFixed(1) + "%" : "—"}
                      </td>
                      <td className="py-2.5 text-xs text-muted-foreground">
                        {m.last_trained ? formatDate(m.last_trained) : "Never"}
                      </td>
                      <td className="py-2.5">
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => trainMutation.mutate(m.name)}
                            disabled={trainMutation.isPending || m.status === "training"}
                            className="text-xs text-blue-600 hover:underline disabled:opacity-40"
                          >
                            {m.status === "training" ? (
                              <span className="flex items-center gap-1"><Clock className="h-3 w-3" /> Training</span>
                            ) : "Train"}
                          </button>
                          {m.status !== "champion" && m.metrics && (
                            <button
                              onClick={() => promoteMutation.mutate(m.name)}
                              disabled={promoteMutation.isPending}
                              className="text-xs text-green-600 hover:underline disabled:opacity-40"
                            >
                              Promote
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

      {/* Model comparison */}
      {comparison && (
        <div className="bg-card border rounded-lg p-5">
          <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
            <Cpu className="h-4 w-4" /> Champion vs Baseline Comparison
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: "Champion", value: comparison.champion_model },
              { label: "Champion MAE", value: comparison.champion_mae?.toFixed(2) ?? "—" },
              { label: "Baseline MAE", value: comparison.baseline_mae?.toFixed(2) ?? "—" },
              { label: "Improvement", value: comparison.improvement_pct != null ? `${comparison.improvement_pct.toFixed(1)}%` : "—" },
            ].map(({ label, value }) => (
              <div key={label} className="border rounded-lg p-3">
                <div className="text-xs text-muted-foreground mb-1">{label}</div>
                <div className="font-semibold">{value}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Feature store status */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4">Feature Store Status</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {[
            { name: "Sales Features", views: 4, entities: 2, status: "healthy" },
            { name: "Inventory Features", views: 3, entities: 2, status: "healthy" },
            { name: "Temporal Features", views: 1, entities: 1, status: "healthy" },
            { name: "Promotion Features", views: 2, entities: 2, status: "stale" },
            { name: "External Features", views: 1, entities: 1, status: "unavailable" },
            { name: "Demand Volatility", views: 2, entities: 1, status: "healthy" },
          ].map((fv) => (
            <div key={fv.name} className="border rounded-lg p-3 flex items-start justify-between gap-2">
              <div>
                <div className="font-medium text-sm">{fv.name}</div>
                <div className="text-xs text-muted-foreground mt-0.5">{fv.views} views · {fv.entities} entities</div>
              </div>
              {fv.status === "healthy" ? (
                <CheckCircle className="h-4 w-4 text-green-500 shrink-0 mt-0.5" />
              ) : fv.status === "stale" ? (
                <Clock className="h-4 w-4 text-yellow-500 shrink-0 mt-0.5" />
              ) : (
                <XCircle className="h-4 w-4 text-red-500 shrink-0 mt-0.5" />
              )}
            </div>
          ))}
        </div>
        <p className="text-xs text-muted-foreground mt-3">Feature store powered by Feast · materialization via Airflow</p>
      </div>
    </div>
  );
}
