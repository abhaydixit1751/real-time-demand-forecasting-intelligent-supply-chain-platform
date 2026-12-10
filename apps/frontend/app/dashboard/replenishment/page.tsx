"use client"

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { replenishmentApi } from "@/lib/api"
import { useState } from "react"
import { toast } from "sonner"
import { cn, formatCurrency } from "@/lib/utils"
import { Truck, AlertTriangle, CheckCircle, XCircle, RefreshCw } from "lucide-react"

export default function ReplenishmentPage() {
  const qc = useQueryClient()
  const [page, setPage] = useState(1)

  const { data, isLoading } = useQuery({
    queryKey: ["replenishment", page],
    queryFn: () => replenishmentApi.list({ page }),
  })

  const optimizeMutation = useMutation({
    mutationFn: () => replenishmentApi.optimize(),
    onSuccess: (res) => {
      toast.success((res as any)?.message ?? "Optimization complete")
      qc.invalidateQueries({ queryKey: ["replenishment"] })
    },
    onError: () => toast.error("Optimization failed"),
  })

  const approveMutation = useMutation({
    mutationFn: (id: string) =>
      replenishmentApi.approve({ recommendation_id: id, action: "approve" }),
    onSuccess: () => {
      toast.success("Recommendation approved")
      qc.invalidateQueries({ queryKey: ["replenishment"] })
    },
  })

  const rejectMutation = useMutation({
    mutationFn: (id: string) =>
      replenishmentApi.approve({ recommendation_id: id, action: "reject" }),
    onSuccess: () => {
      toast.success("Recommendation rejected")
      qc.invalidateQueries({ queryKey: ["replenishment"] })
    },
  })

  const recommendations = data?.items ?? []

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Replenishment Planner</h1>
          <p className="text-sm text-muted-foreground">
            Inventory-driven reorder recommendations with safety stock calculations
          </p>
        </div>
        <button
          onClick={() => optimizeMutation.mutate()}
          disabled={optimizeMutation.isPending}
          className="flex items-center gap-2 px-4 py-2 text-sm bg-primary text-primary-foreground rounded-md hover:bg-primary/90 disabled:opacity-50 transition-colors"
        >
          <RefreshCw className={cn("h-4 w-4", optimizeMutation.isPending && "animate-spin")} />
          Run Optimization
        </button>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-3 gap-4">
        {[
          { label: "Pending Recommendations", value: data?.total ?? 0, icon: Truck, color: "text-blue-600" },
          { label: "High Risk SKUs", value: recommendations.filter((r: any) => r.stockout_risk_pct > 70).length, icon: AlertTriangle, color: "text-amber-600" },
          { label: "Total Order Value", value: formatCurrency(recommendations.reduce((s: number, r: any) => s + (r.estimated_cost ?? 0), 0)), icon: CheckCircle, color: "text-emerald-600" },
        ].map((stat) => (
          <div key={stat.label} className="bg-card border border-border rounded-lg p-4 flex items-center gap-3">
            <stat.icon className={cn("h-8 w-8", stat.color)} />
            <div>
              <p className="text-2xl font-bold text-foreground">{stat.value}</p>
              <p className="text-xs text-muted-foreground">{stat.label}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Recommendations table */}
      <div className="bg-card border border-border rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-border flex items-center justify-between">
          <h2 className="text-base font-semibold">Recommendations ({data?.total ?? 0})</h2>
          <span className="text-xs text-muted-foreground">Sorted by stockout risk ↓</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/50">
                <th className="text-left px-4 py-3 text-muted-foreground font-medium">Product / Store</th>
                <th className="text-right px-4 py-3 text-muted-foreground font-medium">On Hand</th>
                <th className="text-right px-4 py-3 text-muted-foreground font-medium">Safety Stock</th>
                <th className="text-right px-4 py-3 text-muted-foreground font-medium">ROP</th>
                <th className="text-right px-4 py-3 text-muted-foreground font-medium">Order Qty</th>
                <th className="text-right px-4 py-3 text-muted-foreground font-medium">Risk</th>
                <th className="text-center px-4 py-3 text-muted-foreground font-medium">Actions</th>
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
                : recommendations.length === 0
                ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-12 text-center text-muted-foreground">
                      No pending recommendations. Run optimization to generate new ones.
                    </td>
                  </tr>
                )
                : recommendations.map((r: any) => (
                    <tr key={r.id} className="border-b border-border hover:bg-muted/30 transition-colors">
                      <td className="px-4 py-3">
                        <p className="font-medium text-foreground text-xs">{r.product_id}</p>
                        <p className="text-xs text-muted-foreground">{r.store_id}</p>
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">{r.current_stock}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{r.safety_stock}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{r.reorder_point}</td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-primary">{r.recommended_qty}</td>
                      <td className="px-4 py-3 text-right">
                        <span className={cn(
                          "text-xs font-medium px-2 py-0.5 rounded-full",
                          r.stockout_risk_pct >= 70 ? "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                          : r.stockout_risk_pct >= 40 ? "bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400"
                          : "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400"
                        )}>
                          {r.stockout_risk_pct}%
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-center gap-2">
                          {r.status === "pending" && (
                            <>
                              <button
                                onClick={() => approveMutation.mutate(r.id)}
                                className="p-1.5 rounded hover:bg-emerald-100 dark:hover:bg-emerald-900/30 text-emerald-600 transition-colors"
                                title="Approve"
                              >
                                <CheckCircle className="h-4 w-4" />
                              </button>
                              <button
                                onClick={() => rejectMutation.mutate(r.id)}
                                className="p-1.5 rounded hover:bg-red-100 dark:hover:bg-red-900/30 text-red-600 transition-colors"
                                title="Reject"
                              >
                                <XCircle className="h-4 w-4" />
                              </button>
                            </>
                          )}
                          {r.status !== "pending" && (
                            <span className={cn(
                              "text-xs capitalize",
                              r.status === "approve" ? "text-emerald-600" : "text-red-600"
                            )}>
                              {r.status}
                            </span>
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
