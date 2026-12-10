"use client"

import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Legend,
} from "recharts"
import { formatDate, formatNumber } from "@/lib/utils"
import { useMemo } from "react"

interface TrendPoint {
  period: string
  units: number
  revenue: number
}

interface DemandTrendChartProps {
  data: TrendPoint[]
  isLoading?: boolean
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-card border border-border rounded-lg shadow-lg p-3 text-sm">
      <p className="font-medium text-foreground mb-2">{label ? formatDate(label) : ""}</p>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <div className="h-2 w-2 rounded-full" style={{ background: p.color }} />
          <span className="text-muted-foreground capitalize">{p.name}:</span>
          <span className="font-medium text-foreground">{formatNumber(p.value)}</span>
        </div>
      ))}
    </div>
  )
}

export function DemandTrendChart({ data, isLoading }: DemandTrendChartProps) {
  const formatted = useMemo(
    () =>
      data.map((d) => ({
        ...d,
        date: d.period ? new Date(d.period).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "",
      })),
    [data]
  )

  if (isLoading) {
    return (
      <div className="h-64 flex items-center justify-center">
        <div className="h-full w-full bg-muted animate-pulse rounded-lg" />
      </div>
    )
  }

  if (!data.length) {
    return (
      <div className="h-64 flex items-center justify-center text-muted-foreground text-sm">
        No demand data available. Connect to backend and generate forecasts.
      </div>
    )
  }

  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={formatted} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="colorUnits" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="hsl(221.2 83.2% 53.3%)" stopOpacity={0.2} />
              <stop offset="95%" stopColor="hsl(221.2 83.2% 53.3%)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
            axisLine={false}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
            axisLine={false}
            tickLine={false}
            tickFormatter={formatNumber}
            width={50}
          />
          <Tooltip content={<CustomTooltip />} />
          <Area
            type="monotone"
            dataKey="units"
            name="Units Sold"
            stroke="hsl(221.2 83.2% 53.3%)"
            strokeWidth={2}
            fill="url(#colorUnits)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
