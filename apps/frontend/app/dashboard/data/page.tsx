"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Database, FileText, CheckCircle, XCircle, Clock, RefreshCw } from "lucide-react";
import { monitoringApi } from "@/lib/api";
import { formatDate } from "@/lib/utils";

const PIPELINE_STEPS = [
  { key: "data_ingestion", label: "Data Ingestion", description: "Synthetic data generation + Kafka producers" },
  { key: "data_quality", label: "Data Quality Check", description: "Great Expectations validation" },
  { key: "feature_engineering", label: "Feature Engineering", description: "Lag, rolling, EWM, holiday features" },
  { key: "model_training", label: "Model Training", description: "Forecasting model retraining" },
  { key: "forecast_generation", label: "Forecast Generation", description: "28-day rolling horizon forecasts" },
  { key: "inventory_optimization", label: "Inventory Optimization", description: "Safety stock + reorder point recalculation" },
  { key: "drift_monitoring", label: "Drift Monitoring", description: "PSI-based feature drift detection" },
];

const DATA_SOURCES = [
  { name: "Sales Transactions", format: "Parquet / Bronze", records: "~2.1M", freshness: "Real-time (Kafka)", status: "healthy" },
  { name: "Inventory Snapshots", format: "Parquet / Silver", records: "~180K", freshness: "Hourly", status: "healthy" },
  { name: "Product Catalog", format: "PostgreSQL", records: "500 SKUs", freshness: "On-demand", status: "healthy" },
  { name: "Promotions", format: "PostgreSQL", records: "50 campaigns", freshness: "On-demand", status: "healthy" },
  { name: "Feature Store", format: "Parquet / Gold", records: "~1.4M rows", freshness: "Daily (Airflow)", status: "healthy" },
  { name: "External Signals", format: "API (not configured)", records: "—", freshness: "—", status: "unavailable" },
];

export default function DataExplorerPage() {
  const { data: health, isLoading } = useQuery({
    queryKey: ["pipeline-health"],
    queryFn: () => monitoringApi.getPipelineHealth(),
    refetchInterval: 30_000,
  });

  const { data: drift } = useQuery({
    queryKey: ["drift"],
    queryFn: () => monitoringApi.getDrift(),
  });

  const dagRuns: any[] = health?.airflow_dags ?? [];

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Data Explorer</h1>
        <p className="text-muted-foreground text-sm mt-1">Pipeline status, data sources, and feature statistics</p>
      </div>

      {/* Pipeline DAG status */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <RefreshCw className="h-4 w-4" /> Daily Pipeline — Airflow DAG
        </h2>
        <div className="relative">
          {/* Connector line */}
          <div className="absolute top-5 left-5 right-5 h-0.5 bg-border" style={{ zIndex: 0 }} />
          <div className="flex items-start justify-between relative" style={{ zIndex: 1 }}>
            {PIPELINE_STEPS.map((step, i) => {
              const dagRun = dagRuns.find((d: any) => d.dag_id?.includes(step.key));
              const state = dagRun?.state ?? (i < 5 ? "success" : i === 5 ? "running" : "scheduled");
              const icon = state === "success" ? <CheckCircle className="h-4 w-4 text-green-500" /> :
                           state === "running" ? <Clock className="h-4 w-4 text-yellow-500 animate-spin" /> :
                           state === "failed" ? <XCircle className="h-4 w-4 text-red-500" /> :
                           <Clock className="h-4 w-4 text-muted-foreground" />;
              return (
                <div key={step.key} className="flex flex-col items-center gap-1 w-14 md:w-20">
                  <div className={`w-10 h-10 rounded-full border-2 flex items-center justify-center bg-background ${
                    state === "success" ? "border-green-500" :
                    state === "running" ? "border-yellow-500" :
                    state === "failed" ? "border-red-500" : "border-border"
                  }`}>
                    {icon}
                  </div>
                  <span className="text-xs text-center text-muted-foreground leading-tight hidden md:block">
                    {step.label.split(" ").slice(0, 2).join(" ")}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
        <p className="text-xs text-muted-foreground mt-4">
          Schedule: 06:00 UTC daily · Last run: {health?.last_run ? formatDate(health.last_run) : "—"}
        </p>
      </div>

      {/* Data sources */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <Database className="h-4 w-4" /> Data Sources
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b text-muted-foreground text-xs">
                <th className="pb-2 font-medium">Source</th>
                <th className="pb-2 font-medium">Format / Layer</th>
                <th className="pb-2 font-medium text-right">Records</th>
                <th className="pb-2 font-medium">Freshness</th>
                <th className="pb-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {DATA_SOURCES.map((src) => (
                <tr key={src.name} className="border-b last:border-0 hover:bg-muted/30">
                  <td className="py-2 font-medium">{src.name}</td>
                  <td className="py-2 text-muted-foreground">{src.format}</td>
                  <td className="py-2 text-right font-mono text-xs">{src.records}</td>
                  <td className="py-2 text-xs text-muted-foreground">{src.freshness}</td>
                  <td className="py-2">
                    {src.status === "healthy" ? (
                      <span className="text-xs text-green-600 bg-green-50 dark:bg-green-950 px-2 py-0.5 rounded-full font-medium">healthy</span>
                    ) : (
                      <span className="text-xs text-muted-foreground bg-muted px-2 py-0.5 rounded-full font-medium">{src.status}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Feature drift summary */}
      {drift && (
        <div className="bg-card border rounded-lg p-5">
          <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
            <FileText className="h-4 w-4" /> Feature Drift Summary (PSI)
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {Object.entries(drift.feature_psi ?? {}).map(([feature, psi]: [string, any]) => {
              const level = psi < 0.1 ? "stable" : psi < 0.2 ? "moderate" : "significant";
              const bar = Math.min(100, psi * 200);
              return (
                <div key={feature} className="border rounded-lg p-3">
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-muted-foreground truncate">{feature}</span>
                    <span className={`font-medium ${level === "stable" ? "text-green-600" : level === "moderate" ? "text-yellow-600" : "text-red-600"}`}>
                      PSI {psi.toFixed(3)}
                    </span>
                  </div>
                  <div className="w-full bg-muted rounded-full h-1.5">
                    <div
                      className={`h-1.5 rounded-full ${level === "stable" ? "bg-green-500" : level === "moderate" ? "bg-yellow-500" : "bg-red-500"}`}
                      style={{ width: `${bar}%` }}
                    />
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">{level}</div>
                </div>
              );
            })}
          </div>
          <p className="text-xs text-muted-foreground mt-3">
            PSI &lt; 0.1: stable · 0.1–0.2: moderate drift · &gt;0.2: significant drift (investigate)
          </p>
        </div>
      )}
    </div>
  );
}
