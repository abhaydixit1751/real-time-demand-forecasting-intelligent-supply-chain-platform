import axios, { AxiosError, AxiosRequestConfig } from "axios"

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1"

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
})

// Auth token injection
apiClient.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("access_token")
    if (token) config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Auto-refresh on 401
apiClient.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as AxiosRequestConfig & { _retry?: boolean }
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true
      try {
        const refreshToken = localStorage.getItem("refresh_token")
        if (!refreshToken) throw new Error("No refresh token")
        const { data } = await axios.post(`${API_BASE}/auth/refresh`, { refresh_token: refreshToken })
        localStorage.setItem("access_token", data.access_token)
        localStorage.setItem("refresh_token", data.refresh_token)
        if (original.headers) original.headers.Authorization = `Bearer ${data.access_token}`
        return apiClient(original)
      } catch {
        localStorage.removeItem("access_token")
        localStorage.removeItem("refresh_token")
        window.location.href = "/login"
      }
    }
    return Promise.reject(error)
  }
)

const get = <T = any>(url: string, params?: Record<string, any>): Promise<T> =>
  apiClient.get(url, { params }).then((r) => r.data)

const post = <T = any>(url: string, body?: any, params?: Record<string, any>): Promise<T> =>
  apiClient.post(url, body, { params }).then((r) => r.data)

// ── API functions ──────────────────────────────────────────────────────────

export const authApi = {
  login: (email: string, password: string) =>
    post("/auth/login", { email, password }),
  register: (data: { email: string; username: string; full_name: string; password: string }) =>
    post("/auth/register", data),
  logout: () => {
    localStorage.removeItem("access_token")
    localStorage.removeItem("refresh_token")
  },
}

export const analyticsApi = {
  getOverview: (days = 30, storeId?: string) =>
    get("/analytics/overview", { days, store_id: storeId }),
  getDemandTrend: (opts: { days?: number; granularity?: string; store_id?: string; product_id?: string } = {}) =>
    get("/analytics/demand", { days: 90, granularity: "day", ...opts }),
  getInventoryAnalytics: (storeId?: string) =>
    get("/analytics/inventory", { store_id: storeId }),
}

export const productsApi = {
  list: (opts: { page?: number; limit?: number; search?: string; category_id?: string } = {}) =>
    get("/products", { page: opts.page ?? 1, page_size: opts.limit ?? 20, search: opts.search, category_id: opts.category_id }),
  get: (id: string | number) => get(`/products/${id}`),
  create: (data: unknown) => post("/products", data),
}

export const inventoryApi = {
  list: (opts: { page?: number; limit?: number; store_id?: string; low_stock_only?: boolean } = {}) =>
    get("/inventory", { page: opts.page ?? 1, page_size: opts.limit ?? 20, store_id: opts.store_id, low_stock_only: opts.low_stock_only }),
  getRisk: (storeId?: string) =>
    get("/inventory/risk", { store_id: storeId }),
  adjust: (data: unknown) => post("/inventory/adjustments", data),
}

export const forecastsApi = {
  list: (opts: { product_id?: string; store_id?: string; page?: number } = {}) =>
    get("/forecasts", opts),
  generate: (data: unknown) => post("/forecasts/generate", data),
  getAccuracy: (modelName?: string) =>
    get("/forecasts/accuracy", { model_name: modelName }),
}

export const modelsApi = {
  list: (status?: string) => get("/models", status ? { status } : undefined),
  compare: () => get("/models/compare"),
  train: (modelName: string) => post("/models/train", null, { model_name: modelName }),
  promote: (modelName: string, stage = "production") =>
    post(`/models/${modelName}/promote`, null, { target_stage: stage }),
  getJob: (jobId: string) => get(`/models/jobs/${jobId}`),
}

export const replenishmentApi = {
  list: (opts: { page?: number; store_id?: string; status?: string } = {}) =>
    get("/replenishment/recommendations", opts),
  optimize: (opts: { store_id?: string; service_level_pct?: number } = {}) =>
    post("/replenishment/optimize", null, opts),
  approve: (data: unknown) => post("/replenishment/approve", data),
  simulate: (data: unknown) => post("/replenishment/simulate", data),
}

export const monitoringApi = {
  getPipelineHealth: () => get("/monitoring/pipeline-health"),
  getDrift: () => get("/monitoring/drift"),
  getModelPerformance: (days = 30) => get("/monitoring/model-performance", { days }),
}
