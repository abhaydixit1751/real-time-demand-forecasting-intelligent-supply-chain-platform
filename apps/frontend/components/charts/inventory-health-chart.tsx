"use client"

import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from "recharts"

interface Distribution {
  healthy_pct?: number
  at_risk_pct?: number
  overstocked_pct?: number
  zero_stock_pct?: number
}

interface Props {
  data: Distribution
  isLoading?: boolean
}

const COLORS = {
  Healthy: "#22c55e",
  "At Risk": "#f59e0b",
  Overstocked: "#3b82f6",
  "Zero Stock": "#ef4444",
}

export function InventoryHealthChart({ data, isLoading }: Props) {
  if (isLoading) {
    return <div className="h-48 bg-muted animate-pulse rounded-lg" />
  }

  const chartData = [
    { name: "Healthy", value: data.healthy_pct ?? 60 },
    { name: "At Risk", value: data.at_risk_pct ?? 25 },
    { name: "Overstocked", value: data.overstocked_pct ?? 10 },
    { name: "Zero Stock", value: data.zero_stock_pct ?? 5 },
  ].filter((d) => d.value > 0)

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={chartData}
            cx="50%"
            cy="50%"
            innerRadius={45}
            outerRadius={70}
            paddingAngle={2}
            dataKey="value"
          >
            {chartData.map((entry) => (
              <Cell
                key={entry.name}
                fill={COLORS[entry.name as keyof typeof COLORS] ?? "#6b7280"}
              />
            ))}
          </Pie>
          <Tooltip
            formatter={(value: number) => [`${value.toFixed(1)}%`, ""]}
            contentStyle={{
              background: "hsl(var(--card))",
              border: "1px solid hsl(var(--border))",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
