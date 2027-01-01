<script setup>
import { onMounted, ref } from 'vue'
import RecipeDetail from './RecipeDetail.vue'
import RecipeCard from './RecipeCard.vue'
import { API, auth } from '../auth'
import { loadFavoriteIds, toggleFavorite } from '../userData'

const tastes = ['辣', '酸', '甜', '咸鲜', '清淡', '重口']
const RANDOM_FETCH = 10
const RANDOM_SHOW = 5

const randomTaste = ref('')
const randomRecipes = ref([])
const randomTotal = ref(null)
const randomError = ref('')
const randomLoading = ref(false)
const selectedId = ref(null)
let randomSeq = 0

const emit = defineEmits(['require-login'])

async function loadRandom() {
  const seq = ++randomSeq
  randomError.value = ''
  randomLoading.value = true
  try {
    const params = new URLSearchParams()
    params.set('count', String(RANDOM_FETCH))
    if (randomTaste.value) params.set('taste', randomTaste.value)
    const res = await fetch(`${API}/api/random?${params}`, {
      headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {},
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    if (seq !== randomSeq) return
    randomTotal.value = data.total_matched
    randomRecipes.value = data.recipes.slice(0, RANDOM_SHOW)
  } catch (e) {
    if (seq === randomSeq) randomError.value = `随机失败：${e.message}`
  } finally {
    if (seq === randomSeq) randomLoading.value = false
  }
}

async function onToggleFavorite(recipe) {
  if (!auth.token) {
    emit('require-login')
    return
  }
  try {
    await toggleFavorite(recipe.id)
  } catch (e) {
    randomError.value = e.message
  }
}

function openDetail(id) {
  selectedId.value = id
}

onMounted(async () => {
  await loadFavoriteIds()
  loadRandom()
})
</script>

<template>
  <div class="page">
    <RecipeDetail v-if="selectedId" :id="selectedId" :api="API"
                  @back="selectedId = null" @require-login="emit('require-login')" />
    <template v-else>
      <h1 v-reveal class="page-title">随机菜谱</h1>
      <div class="random-bar">
        <select v-model="randomTaste" class="random-select" aria-label="随机菜谱的口味"
                @change="loadRandom">
          <option value="">全部口味</option>
          <option v-for="t in tastes" :key="t" :value="t">{{ t }}</option>
        </select>
        <button class="btn-primary" :disabled="randomLoading" @click="loadRandom">
          随机来 5 道
        </button>
        <button class="btn-tonal" :disabled="randomLoading || !randomRecipes.length"
                @click="loadRandom">
          换一批
        </button>
      </div>
      <p v-if="randomError" class="error" role="alert">{{ randomError }}</p>
      <div v-if="randomRecipes.length" class="cards">
        <RecipeCard
          v-for="(r, index) in randomRecipes"
          v-reveal="index"
          :key="r.id"
          :recipe="r"
          show-taste
          @open="openDetail(r.id)"
          @toggle-favorite="onToggleFavorite"
          @require-login="emit('require-login')"
        />
      </div>
      <p v-if="randomRecipes.length && randomTotal !== null" class="random-note">
        <template v-if="randomRecipes.length < RANDOM_SHOW">
          这个口味一共只有 {{ randomTotal }} 道，都在这里了
        </template>
        <template v-else>
          {{ randomTaste ? randomTaste + '味' : '全部' }}一共 {{ randomTotal }} 道，随机抽了
          {{ randomRecipes.length }} 道
        </template>
      </p>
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
.random-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 18px;
}
.random-select {
  padding: 10px 14px;
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-field);
  font-size: 14px;
  font-family: inherit;
  background: var(--card-bg);
  color: var(--ink);
}
.error {
  color: var(--danger);
  font-size: 14px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 24px;
}
.random-note {
  color: var(--muted);
  font-size: 13px;
  margin: 14px 0 0;
}
@media (max-width: 640px) {
  .page {
    padding-top: 24px;
  }
  .page-title {
    font-size: 28px;
  }
  .random-select {
    flex: 1 1 auto;
  }
}
</style>
