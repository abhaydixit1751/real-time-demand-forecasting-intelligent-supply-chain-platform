"use client";

import { useQuery } from "@tanstack/react-query";
import { Shield, Users, Key, Settings, AlertTriangle } from "lucide-react";
import { useAuthStore } from "@/store/auth";

const ROLES = [
  { name: "admin", label: "Admin", description: "Full system access, user management, model promotion" },
  { name: "supply_chain_manager", label: "Supply Chain Manager", description: "Replenishment approval, scenario planning" },
  { name: "demand_planner", label: "Demand Planner", description: "Forecast generation, model training, promotions" },
  { name: "inventory_analyst", label: "Inventory Analyst", description: "Inventory view, adjustments, reporting" },
  { name: "viewer", label: "Viewer", description: "Read-only access to dashboards and reports" },
];

const ENV_VARS = [
  { key: "DATABASE_URL", status: "configured", sensitive: true },
  { key: "REDIS_URL", status: "configured", sensitive: true },
  { key: "SECRET_KEY", status: "configured", sensitive: true },
  { key: "KAFKA_BOOTSTRAP_SERVERS", status: "configured", sensitive: false },
  { key: "MLFLOW_TRACKING_URI", status: "configured", sensitive: false },
  { key: "MINIO_ENDPOINT", status: "configured", sensitive: false },
  { key: "MINIO_ACCESS_KEY", status: "configured", sensitive: true },
  { key: "OPENWEATHER_API_KEY", status: "not_set", sensitive: true },
  { key: "FRED_API_KEY", status: "not_set", sensitive: true },
];

export default function AdminPage() {
  const user = useAuthStore((s) => s.user);

  const isAdmin = user?.role === "admin";

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Administration</h1>
        <p className="text-muted-foreground text-sm mt-1">System configuration, user roles, and security settings</p>
      </div>

      {!isAdmin && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-4 flex gap-2 text-sm text-amber-700 dark:text-amber-400">
          <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>Some settings require admin role. Log in as an admin to manage users and credentials.</span>
        </div>
      )}

      {/* Role definitions */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <Shield className="h-4 w-4" /> Role-Based Access Control (RBAC)
        </h2>
        <div className="space-y-2">
          {ROLES.map((role) => (
            <div key={role.name} className="flex items-start gap-3 p-3 rounded-lg bg-muted/30 hover:bg-muted/50 transition-colors">
              <div className="w-2 h-2 rounded-full bg-primary mt-1.5 shrink-0" />
              <div>
                <span className="font-medium text-sm">{role.label}</span>
                <span className="text-xs text-muted-foreground font-mono ml-2">({role.name})</span>
                <p className="text-xs text-muted-foreground mt-0.5">{role.description}</p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Environment variables */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <Key className="h-4 w-4" /> Environment Configuration
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b text-muted-foreground text-xs">
                <th className="pb-2 font-medium">Variable</th>
                <th className="pb-2 font-medium">Status</th>
                <th className="pb-2 font-medium">Type</th>
              </tr>
            </thead>
            <tbody>
              {ENV_VARS.map((v) => (
                <tr key={v.key} className="border-b last:border-0 hover:bg-muted/30">
                  <td className="py-2 font-mono text-xs">{v.key}</td>
                  <td className="py-2">
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                      v.status === "configured"
                        ? "text-green-600 bg-green-50 dark:bg-green-950"
                        : "text-muted-foreground bg-muted"
                    }`}>
                      {v.status === "configured" ? "set" : "not configured"}
                    </span>
                  </td>
                  <td className="py-2 text-xs text-muted-foreground">
                    {v.sensitive ? "🔒 sensitive" : "public"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground mt-3">
          Configure sensitive values in <code className="bg-muted px-1 rounded">.env</code> (copy from{" "}
          <code className="bg-muted px-1 rounded">.env.example</code>). Never commit real credentials.
        </p>
      </div>

      {/* System info */}
      <div className="bg-card border rounded-lg p-5">
        <h2 className="font-semibold text-sm mb-4 flex items-center gap-2">
          <Settings className="h-4 w-4" /> System Information
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {[
            { label: "Backend", value: "FastAPI 0.115.5" },
            { label: "Frontend", value: "Next.js 14.2" },
            { label: "Database", value: "PostgreSQL 15" },
            { label: "Cache", value: "Redis 7" },
            { label: "Message Queue", value: "Apache Kafka 3.7" },
            { label: "Object Storage", value: "MinIO (S3-compatible)" },
            { label: "ML Tracking", value: "MLflow 2.17" },
            { label: "Feature Store", value: "Feast 0.40" },
            { label: "Orchestration", value: "Apache Airflow 2.9" },
          ].map(({ label, value }) => (
            <div key={label} className="border rounded-lg p-3">
              <div className="text-xs text-muted-foreground mb-0.5">{label}</div>
              <div className="text-sm font-medium">{value}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
