"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { cn } from "@/lib/utils"
import {
  BarChart3, TrendingUp, FlaskConical, Boxes, RefreshCw,
  Tag, Layers, Database, Cpu, Activity, FileText,
  Settings, Home, ChevronLeft, ChevronRight, Moon, Sun,
} from "lucide-react"
import { useTheme } from "next-themes"
import { useState } from "react"

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: Home },
  { href: "/dashboard/demand", label: "Demand Intelligence", icon: TrendingUp },
  { href: "/dashboard/forecasts", label: "Forecast Explorer", icon: BarChart3 },
  { href: "/dashboard/models", label: "Model Laboratory", icon: FlaskConical },
  { href: "/dashboard/inventory", label: "Inventory Intelligence", icon: Boxes },
  { href: "/dashboard/replenishment", label: "Replenishment Planner", icon: RefreshCw },
  { href: "/dashboard/promotions", label: "Promotion Simulator", icon: Tag },
  { href: "/dashboard/scenarios", label: "Scenario Planning", icon: Layers },
  { href: "/dashboard/data", label: "Data Explorer", icon: Database },
  { href: "/dashboard/mlops", label: "MLOps Center", icon: Cpu },
  { href: "/dashboard/monitoring", label: "Monitoring & Alerts", icon: Activity },
  { href: "/dashboard/reports", label: "Reports", icon: FileText },
  { href: "/dashboard/admin", label: "Administration", icon: Settings },
]

export function Sidebar() {
  const pathname = usePathname()
  const { theme, setTheme } = useTheme()
  const [collapsed, setCollapsed] = useState(false)

  return (
    <aside
      className={cn(
        "flex flex-col h-screen border-r border-border bg-card transition-all duration-200",
        collapsed ? "w-16" : "w-64"
      )}
    >
      {/* Logo */}
      <div className="flex items-center gap-3 px-4 py-5 border-b border-border">
        <div className="flex-shrink-0 w-8 h-8 bg-primary rounded-lg flex items-center justify-center">
          <TrendingUp className="h-5 w-5 text-primary-foreground" />
        </div>
        {!collapsed && (
          <div>
            <p className="text-sm font-semibold text-foreground leading-tight">Demand</p>
            <p className="text-xs text-muted-foreground">Intelligence Platform</p>
          </div>
        )}
      </div>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto py-4 px-2">
        <ul className="space-y-1">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const isActive = pathname === href || (href !== "/dashboard" && pathname.startsWith(href))
            return (
              <li key={href}>
                <Link
                  href={href}
                  className={cn(
                    "flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors",
                    "hover:bg-accent hover:text-accent-foreground",
                    isActive
                      ? "bg-primary/10 text-primary font-medium"
                      : "text-muted-foreground"
                  )}
                >
                  <Icon className="h-4 w-4 flex-shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>

      {/* Footer */}
      <div className="border-t border-border p-2 flex items-center justify-between">
        <button
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          className="p-2 rounded-md hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
          aria-label="Toggle theme"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="p-2 rounded-md hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
          aria-label="Toggle sidebar"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>
    </aside>
  )
}
