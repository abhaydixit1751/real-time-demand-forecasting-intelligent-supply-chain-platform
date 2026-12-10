"use client";

import { FileText, Download, Calendar, TrendingUp, Package, BarChart2 } from "lucide-react";
import { formatDate } from "@/lib/utils";

const REPORTS = [
  {
    id: "weekly-forecast",
    name: "Weekly Demand Forecast Report",
    description: "7-day forward-looking demand forecast with confidence intervals for all active SKUs",
    icon: TrendingUp,
    category: "Forecasting",
    frequency: "Weekly",
    lastGenerated: new Date().toISOString(),
  },
  {
    id: "inventory-health",
    name: "Inventory Health Assessment",
    description: "Current stock levels, stockout risks, and excess inventory analysis across all locations",
    icon: Package,
    category: "Inventory",
    frequency: "Daily",
    lastGenerated: new Date().toISOString(),
  },
  {
    id: "model-performance",
    name: "Model Performance Summary",
    description: "Forecast accuracy metrics (MAE, RMSE, WAPE) for all active models over the past 30 days",
    icon: BarChart2,
    category: "MLOps",
    frequency: "Weekly",
    lastGenerated: new Date(Date.now() - 86400000 * 2).toISOString(),
  },
  {
    id: "replenishment-summary",
    name: "Replenishment Recommendations Summary",
    description: "Pending, approved, and rejected replenishment orders with cost and service-level impact estimates",
    icon: FileText,
    category: "Supply Chain",
    frequency: "Daily",
    lastGenerated: new Date().toISOString(),
  },
  {
    id: "promo-uplift",
    name: "Promotional Uplift Analysis",
    description: "Observational analysis of past promotions — correlation-based lift estimates, not causal inference",
    icon: TrendingUp,
    category: "Promotions",
    frequency: "Monthly",
    lastGenerated: new Date(Date.now() - 86400000 * 15).toISOString(),
  },
  {
    id: "drift-report",
    name: "Data Drift & Model Health Report",
    description: "PSI-based feature drift tracking and champion model degradation alerts",
    icon: BarChart2,
    category: "Monitoring",
    frequency: "Weekly",
    lastGenerated: new Date(Date.now() - 86400000).toISOString(),
  },
];

const CATEGORY_COLORS: Record<string, string> = {
  Forecasting: "text-blue-600 bg-blue-50 dark:bg-blue-950",
  Inventory: "text-green-600 bg-green-50 dark:bg-green-950",
  MLOps: "text-purple-600 bg-purple-50 dark:bg-purple-950",
  "Supply Chain": "text-orange-600 bg-orange-50 dark:bg-orange-950",
  Promotions: "text-pink-600 bg-pink-50 dark:bg-pink-950",
  Monitoring: "text-yellow-600 bg-yellow-50 dark:bg-yellow-950",
};

export default function ReportsPage() {
  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Reports</h1>
        <p className="text-muted-foreground text-sm mt-1">
          Scheduled and on-demand reports — data exports currently disabled (configure storage to enable)
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {REPORTS.map((report) => {
          const Icon = report.icon;
          const catStyle = CATEGORY_COLORS[report.category] ?? "text-muted-foreground bg-muted";
          return (
            <div key={report.id} className="bg-card border rounded-lg p-5 flex flex-col gap-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="w-9 h-9 rounded-lg bg-primary/10 flex items-center justify-center">
                    <Icon className="h-4.5 w-4.5 text-primary" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-sm">{report.name}</h3>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${catStyle}`}>
                        {report.category}
                      </span>
                      <span className="text-xs text-muted-foreground flex items-center gap-1">
                        <Calendar className="h-3 w-3" /> {report.frequency}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <p className="text-xs text-muted-foreground leading-relaxed">{report.description}</p>

              <div className="flex items-center justify-between pt-1 border-t">
                <span className="text-xs text-muted-foreground">
                  Last generated: {formatDate(report.lastGenerated)}
                </span>
                <button
                  disabled
                  title="Configure MinIO/S3 storage to enable downloads"
                  className="flex items-center gap-1.5 text-xs text-muted-foreground px-3 py-1.5 rounded-md border opacity-50 cursor-not-allowed"
                >
                  <Download className="h-3.5 w-3.5" /> Export
                </button>
              </div>
            </div>
          );
        })}
      </div>

      <div className="bg-muted/40 border rounded-lg p-4 text-sm text-muted-foreground">
        <strong>Note:</strong> Report generation is managed by the Airflow DAG pipeline.
        To download reports, configure MinIO (local) or S3 (production) storage and restart the pipeline.
        See <code className="text-xs bg-muted px-1 rounded">docker-compose.yml</code> for MinIO setup.
      </div>
    </div>
  );
}
