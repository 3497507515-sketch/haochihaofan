import { reactive } from 'vue'

// 三种运行形态：
// 1) npm run dev                      → 本地 FastAPI http://127.0.0.1:8000
// 2) npm run build                    → Qoder Sites 静态只读版（本地引擎，隐藏登录/家庭）
// 3) VITE_API_BASE=https://api.xxx npm run build → 静态前端 + 你自己的云后端（全功能）
const ENV_API = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '')
export const IS_STATIC = import.meta.env.PROD && !ENV_API
export const API = ENV_API || (import.meta.env.PROD ? '/functions/v1/app' : 'http://127.0.0.1:8000')

export const auth = reactive({
  token: localStorage.getItem('token') || '',
  user: JSON.parse(localStorage.getItem('user') || 'null'),
})

export function setAuth(token, user) {
  auth.token = token
  auth.user = user
  localStorage.setItem('token', token)
  localStorage.setItem('user', JSON.stringify(user))
}

export function clearAuth() {
  auth.token = ''
  auth.user = null
  localStorage.removeItem('token')
  localStorage.removeItem('user')
}

export async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (options.body) headers['Content-Type'] = 'application/json'
  if (auth.token) headers['Authorization'] = `Bearer ${auth.token}`
  const res = await fetch(`${API}${path}`, { ...options, headers })
  if (res.status === 401) {
    clearAuth()
    throw new Error('登录已失效，请重新登录')
  }
  return res
}
