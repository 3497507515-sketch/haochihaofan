<script setup>
import { onMounted, ref } from 'vue'
import RecipeDetail from './RecipeDetail.vue'
import RecipeCard from './RecipeCard.vue'
import { API, apiFetch } from '../auth'
import { loadFavoriteIds, toggleFavorite } from '../userData'

const items = ref([])
const error = ref('')
const loading = ref(true)
const selectedId = ref(null)

async function load() {
  error.value = ''
  loading.value = true
  try {
    const res = await apiFetch('/api/history')
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    items.value = data.items
    await loadFavoriteIds()
  } catch (e) {
    error.value = `加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}

async function clearAll() {
  if (!confirm('确定清空全部历史记录吗？')) return
  try {
    const res = await apiFetch('/api/history', { method: 'DELETE' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    items.value = []
  } catch (e) {
    error.value = e.message
  }
}

async function onToggleFavorite(recipe) {
  try {
    await toggleFavorite(recipe.id)
  } catch (e) {
    error.value = e.message
  }
}

function openDetail(id) {
  selectedId.value = id
}

async function back() {
  selectedId.value = null
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <RecipeDetail v-if="selectedId" :id="selectedId" :api="API" @back="back" />
    <template v-else>
      <div v-reveal class="head-row">
        <h1 class="page-title">历史记录</h1>
        <button v-if="items.length" class="btn-tonal" @click="clearAll">清空</button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="loading" class="hint">加载中…</p>
      <div v-else-if="items.length" class="cards">
        <RecipeCard
          v-for="(r, index) in items"
          v-reveal="index"
          :key="r.id"
          :recipe="r"
          show-taste
          @open="openDetail(r.id)"
          @toggle-favorite="onToggleFavorite"
        />
      </div>
      <p v-else-if="!error" class="hint">还没有看过的菜谱</p>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
  padding-top: 40px;
}
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}
.page-title {
  font-size: 28px;
  letter-spacing: -0.4px;
  margin: 0;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 24px;
}
.hint {
  color: var(--muted);
  margin-top: 40px;
}
.error {
  color: var(--danger);
  font-size: 14px;
}
@media (max-width: 640px) {
  .page {
    padding-top: 24px;
  }
  .page-title {
    font-size: 28px;
  }
}
</style>
