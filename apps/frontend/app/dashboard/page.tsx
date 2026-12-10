"use client"

import { useQuery } from "@tanstack/react-query"
import { analyticsApi, inventoryApi } from "@/lib/api"
import { Header } from "@/components/layout/header"
import { StatCard } from "@/components/dashboard/stat-card"
import { DemandTrendChart } from "@/components/charts/demand-trend-chart"
import { InventoryHealthChart } from "@/components/charts/inventory-health-chart"
import { formatDate } from "@/lib/utils"
import { useState } from "react"
import {
  DollarSign, Package, TrendingUp, AlertTriangle,
  CheckCircle, Truck, BarChart2, Zap,
} from "lucide-react"

const PERIOD_OPTIONS = [
  { label: "7 days", value: 7 },
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
  { label: "1 year", value: 365 },
]

export default function OverviewPage() {
  const [days, setDays] = useState(30)

  const { data: overview, isLoading: overviewLoading } = useQuery({
    queryKey: ["analytics-overview", days],
    queryFn: () => analyticsApi.getOverview(days),
    staleTime: 2 * 60 * 1000,
  })

  const { data: trends, isLoading: trendsLoading } = useQuery({
    queryKey: ["demand-trends", days],
    queryFn: () => analyticsApi.getDemandTrend({ days, granularity: "day" }),
    staleTime: 5 * 60 * 1000,
  })

  const { data: invAnalytics, isLoading: invLoading } = useQuery({
    queryKey: ["inventory-analytics"],
    queryFn: () => analyticsApi.getInventoryAnalytics(),
    staleTime: 5 * 60 * 1000,
  })

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Executive Overview</h1>
          <p className="text-sm text-muted-foreground mt-0.5">
            Supply chain performance dashboard
          </p>
        </div>

        {/* Period selector */}
        <div className="flex gap-1 p-1 bg-muted rounded-lg">
          {PERIOD_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setDays(opt.value)}
              className={`px-3 py-1.5 text-sm rounded-md transition-colors ${
                days === opt.value
                  ? "bg-background text-foreground shadow-sm font-medium"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Sales"
          value={overview?.total_sales_value ?? 0}
          format="currency"
          icon={DollarSign}
          change={4.2}
          changeLabel="vs prior period"
          isLoading={overviewLoading}
        />
        <StatCard
          title="Inventory Value"
          value={overview?.inventory_value ?? 0}
          format="currency"
          icon={Package}
          isLoading={overviewLoading}
        />
        <StatCard
          title="Forecast Accuracy"
          value={overview?.forecast_accuracy_pct ?? 0}
          format="percent"
          icon={BarChart2}
          change={1.8}
          changeLabel="vs last month"
          isLoading={overviewLoading}
        />
        <StatCard
          title="Inventory Turnover"
          value={overview?.inventory_turnover ?? 0}
          format="number"
          icon={TrendingUp}
          description="annualized"
          isLoading={overviewLoading}
        />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Stockout Risk"
          value={overview?.stockout_risk_count ?? 0}
          format="raw"
          icon={AlertTriangle}
          iconColor="text-amber-600 dark:text-amber-400"
          description="SKUs at or below ROP"
          isLoading={overviewLoading}
        />
        <StatCard
          title="Excess Inventory"
          value={overview?.excess_inventory_count ?? 0}
          format="raw"
          icon={Package}
          description="SKUs overstocked"
          isLoading={overviewLoading}
        />
        <StatCard
          title="Open Recommendations"
          value={overview?.open_recommendations ?? 0}
          format="raw"
          icon={Truck}
          description="Pending replenishment orders"
          isLoading={overviewLoading}
        />
        <StatCard
          title="Models Active"
          value={5}
          format="raw"
          icon={Zap}
          description="Forecasting models in production"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 bg-card border border-border rounded-lg p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-foreground">Demand Trends</h2>
            <span className="text-xs text-muted-foreground">Last {days} days</span>
          </div>
          <DemandTrendChart data={trends?.trends ?? []} isLoading={trendsLoading} />
        </div>

        <div className="bg-card border border-border rounded-lg p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-foreground">Inventory Health</h2>
          </div>
          <InventoryHealthChart data={invAnalytics?.distribution ?? {}} isLoading={invLoading} />
          {invAnalytics && (
            <div className="mt-4 space-y-2">
              {[
                { label: "Total SKUs", value: invAnalytics.total_skus },
                { label: "Healthy", value: invAnalytics.healthy_count, color: "text-emerald-600" },
                { label: "At Risk", value: invAnalytics.at_risk_count, color: "text-amber-600" },
                { label: "Overstocked", value: invAnalytics.overstocked_count, color: "text-blue-600" },
                { label: "Zero Stock", value: invAnalytics.zero_stock_count, color: "text-red-600" },
              ].map((row) => (
                <div key={row.label} className="flex justify-between text-sm">
                  <span className="text-muted-foreground">{row.label}</span>
                  <span className={`font-medium ${row.color ?? "text-foreground"}`}>{row.value}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
