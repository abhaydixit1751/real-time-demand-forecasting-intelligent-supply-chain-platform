"use client"

import { useQuery } from "@tanstack/react-query"
import { monitoringApi } from "@/lib/api"
import { cn } from "@/lib/utils"
import { CheckCircle, AlertTriangle, XCircle, Activity } from "lucide-react"

const StatusIcon = ({ status }: { status: string }) => {
  if (status === "healthy" || status === "success") return <CheckCircle className="h-4 w-4 text-emerald-500" />
  if (status === "warning") return <AlertTriangle className="h-4 w-4 text-amber-500" />
  return <XCircle className="h-4 w-4 text-red-500" />
}

export default function MonitoringPage() {
  const { data: health, isLoading: healthLoading } = useQuery({
    queryKey: ["pipeline-health"],
    queryFn: () => monitoringApi.getPipelineHealth(),
    refetchInterval: 30000,
  })

  const { data: drift, isLoading: driftLoading } = useQuery({
    queryKey: ["drift-report"],
    queryFn: () => monitoringApi.getDrift(),
  })

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-foreground">Monitoring & Alerts</h1>
        <p className="text-sm text-muted-foreground">Pipeline health, model drift, and observability</p>
      </div>

      {/* Pipeline Health */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-base font-semibold mb-4">Pipeline Health</h2>
        <div className="space-y-3">
          {healthLoading
            ? Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-12 bg-muted animate-pulse rounded-lg" />
              ))
            : health?.pipelines?.map((p: any) => (
                <div key={p.name} className="flex items-center justify-between p-3 bg-muted/30 rounded-lg">
                  <div className="flex items-center gap-3">
                    <StatusIcon status={p.status} />
                    <div>
                      <p className="text-sm font-medium text-foreground">{p.name}</p>
                      <p className="text-xs text-muted-foreground">Last run: {p.last_run}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-medium text-foreground tabular-nums">
                      {p.records_processed?.toLocaleString()}
                    </p>
                    <p className="text-xs text-muted-foreground">records processed</p>
                  </div>
                </div>
              ))}
        </div>
      </div>

      {/* Kafka Consumer Lag */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-base font-semibold mb-4">Kafka Consumer Lag</h2>
        <div className="grid grid-cols-3 gap-3">
          {Object.entries(health?.kafka_consumer_lag ?? {}).map(([topic, lag]) => (
            <div key={topic} className="p-3 bg-muted/30 rounded-lg">
              <p className="text-xs text-muted-foreground mb-1 truncate">{topic}</p>
              <p className={cn(
                "text-xl font-bold tabular-nums",
                (lag as number) === 0 ? "text-emerald-600" : (lag as number) < 100 ? "text-amber-600" : "text-red-600"
              )}>
                {String(lag)}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Feature Drift */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-base font-semibold mb-4">Feature Drift (PSI)</h2>
        <div className="space-y-2">
          {driftLoading
            ? Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-8 bg-muted animate-pulse rounded" />
              ))
            : drift?.feature_drift?.map((f: any) => (
                <div key={f.feature} className="flex items-center gap-4">
                  <span className="text-sm text-muted-foreground w-32 truncate">{f.feature}</span>
                  <div className="flex-1 bg-muted rounded-full h-2">
                    <div
                      className={cn(
                        "h-2 rounded-full transition-all",
                        f.psi < 0.1 ? "bg-emerald-500"
                        : f.psi < 0.2 ? "bg-amber-500"
                        : "bg-red-500"
                      )}
                      style={{ width: `${Math.min(100, (f.psi / f.threshold) * 100)}%` }}
                    />
                  </div>
                  <span className={cn(
                    "text-xs font-mono w-12 text-right",
                    f.status === "stable" ? "text-emerald-600"
                    : f.status === "warning" ? "text-amber-600"
                    : "text-red-600"
                  )}>
                    {f.psi.toFixed(3)}
                  </span>
                  <span className={cn(
                    "text-xs capitalize",
                    f.status === "stable" ? "text-emerald-600" : "text-amber-600"
                  )}>
                    {f.status}
                  </span>
                </div>
              ))}
        </div>
        {drift && (
          <p className="text-xs text-muted-foreground mt-4">
            PSI threshold: {drift.feature_drift?.[0]?.threshold ?? 0.2} — values above trigger retraining alert
          </p>
        )}
      </div>

      {/* Airflow DAG Health */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-base font-semibold mb-4">Airflow DAG Status</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {Object.entries(health?.airflow_dag_health ?? {}).map(([dag, status]) => (
            <div key={dag} className="p-3 bg-muted/30 rounded-lg flex items-center gap-2">
              <StatusIcon status={status as string} />
              <div>
                <p className="text-xs font-medium text-foreground capitalize">{dag.replace("_", " ")}</p>
                <p className="text-xs text-muted-foreground capitalize">{String(status)}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
