"use client"

import { cn, formatNumber, formatCurrency } from "@/lib/utils"
import { LucideIcon, TrendingUp, TrendingDown, Minus } from "lucide-react"

interface StatCardProps {
  title: string
  value: number | string
  format?: "number" | "currency" | "percent" | "raw"
  change?: number
  changeLabel?: string
  icon?: LucideIcon
  iconColor?: string
  description?: string
  isLoading?: boolean
  className?: string
}

export function StatCard({
  title,
  value,
  format = "number",
  change,
  changeLabel,
  icon: Icon,
  iconColor = "text-primary",
  description,
  isLoading,
  className,
}: StatCardProps) {
  const formatted =
    isLoading
      ? "—"
      : typeof value === "string"
      ? value
      : format === "currency"
      ? formatCurrency(value)
      : format === "percent"
      ? `${typeof value === "number" ? value.toFixed(1) : value}%`
      : format === "number"
      ? formatNumber(value)
      : String(value)

  const isPositive = change !== undefined && change > 0
  const isNegative = change !== undefined && change < 0
  const TrendIcon = isPositive ? TrendingUp : isNegative ? TrendingDown : Minus

  return (
    <div
      className={cn(
        "bg-card border border-border rounded-lg p-5 flex flex-col gap-3",
        className
      )}
    >
      <div className="flex items-start justify-between">
        <p className="text-sm font-medium text-muted-foreground">{title}</p>
        {Icon && (
          <div className={cn("p-2 rounded-md bg-primary/10", iconColor)}>
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>

      <div>
        {isLoading ? (
          <div className="h-8 w-24 bg-muted animate-pulse rounded" />
        ) : (
          <p className="text-2xl font-bold text-foreground tabular-nums">{formatted}</p>
        )}

        {description && (
          <p className="text-xs text-muted-foreground mt-1">{description}</p>
        )}
      </div>

      {change !== undefined && (
        <div className="flex items-center gap-1.5">
          <TrendIcon
            className={cn(
              "h-3.5 w-3.5",
              isPositive ? "text-emerald-500" : isNegative ? "text-red-500" : "text-muted-foreground"
            )}
          />
          <span
            className={cn(
              "text-xs font-medium",
              isPositive ? "text-emerald-600 dark:text-emerald-400"
              : isNegative ? "text-red-600 dark:text-red-400"
              : "text-muted-foreground"
            )}
          >
            {change > 0 ? "+" : ""}{change.toFixed(1)}%
          </span>
          {changeLabel && (
            <span className="text-xs text-muted-foreground">{changeLabel}</span>
          )}
        </div>
      )}
    </div>
  )
}
