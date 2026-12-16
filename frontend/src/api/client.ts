import axios, { AxiosError } from 'axios'

export interface ApiEnvelope<T> {
  data: T
  meta: { request_id: string; timestamp: string }
}

export interface ProblemDetail {
  type: string
  title: string
  status: number
  detail: string
  errors?: Array<{ field: string; message: string }>
  request_id: string
}

let accessToken = ''
let refreshPromise: Promise<string> | null = null

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL,
  // Normal requests should fail promptly, while import/export screens opt in
  // to a longer timeout for large workbooks.
  timeout: 30000,
  withCredentials: true,
})

export function setAccessToken(token: string) {
  accessToken = token
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ProblemDetail>) => {
    const original = error.config as typeof error.config & { _retried?: boolean }
    const isAuthEndpoint = original?.url?.includes('/auth/')
    if (error.response?.status === 401 && original && !original._retried && !isAuthEndpoint) {
      original._retried = true
      refreshPromise ??= api
        .post<ApiEnvelope<{ access_token: string }>>('/auth/refresh')
        .then((response) => {
          setAccessToken(response.data.data.access_token)
          return response.data.data.access_token
        })
        .finally(() => (refreshPromise = null))
      const token = await refreshPromise
      original.headers.Authorization = `Bearer ${token}`
      return api(original)
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError<ProblemDetail>(error)) {
    if (!error.response) return '无法连接服务器，请检查后端服务或网络连接。'
    if (error.response.status === 429) return '请求过于频繁，请稍后再试；批量操作已改为单次提交。'
    if (error.response.status >= 500) return '服务器暂时不可用，请确认后端服务正在运行后重试。'
    return error.response.data?.detail || '操作未完成，请稍后重试。'
  }
  return error instanceof Error ? error.message : '发生未知错误。'
}
