<script setup>
import { onMounted, ref } from 'vue'
import RecipeDetail from './RecipeDetail.vue'
import RecipeCard from './RecipeCard.vue'
import { API, apiFetch, auth } from '../auth'
import { loadFavoriteIds, favoriteIds, toggleFavorite } from '../userData'

const items = ref([])
const error = ref('')
const loading = ref(true)
const selectedId = ref(null)

async function load() {
  error.value = ''
  loading.value = true
  try {
    const res = await apiFetch('/api/favorites')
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

async function onToggleFavorite(recipe) {
  try {
    await toggleFavorite(recipe.id)
    if (!favoriteIds.value.has(recipe.id)) {
      items.value = items.value.filter(i => i.id !== recipe.id)
    }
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
      <h1 v-reveal class="page-title">我的收藏</h1>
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
      <p v-else-if="!error" class="hint">还没有收藏的菜谱，去搜菜页逛逛吧</p>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
  padding-top: 40px;
}
.page-title {
  font-size: 28px;
  letter-spacing: -0.4px;
  margin: 0 0 24px;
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
