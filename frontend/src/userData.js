import { ref } from 'vue'
import { apiFetch, auth } from './auth'

export const favoriteIds = ref(new Set())

export async function loadFavoriteIds() {
  if (!auth.token) {
    favoriteIds.value = new Set()
    return
  }
  try {
    const res = await apiFetch('/api/favorites')
    if (!res.ok) return
    const data = await res.json()
    favoriteIds.value = new Set(data.items.map(i => i.id))
  } catch (e) {
    /* 忽略网络错误，保持原状态 */
  }
}

export async function toggleFavorite(recipeId) {
  const on = favoriteIds.value.has(recipeId)
  const res = await apiFetch(
    `/api/favorites/${encodeURIComponent(recipeId)}`,
    { method: on ? 'DELETE' : 'POST' },
  )
  if (!res.ok && res.status !== 404) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail || `HTTP ${res.status}`)
  }
  const next = new Set(favoriteIds.value)
  if (on) next.delete(recipeId)
  else next.add(recipeId)
  favoriteIds.value = next
  return !on
}
