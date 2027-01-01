<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import RecipeDetail from './RecipeDetail.vue'
import RecipeCard from './RecipeCard.vue'
import { API, IS_STATIC, auth } from '../auth'
import { cleanIngredientCategories } from '../ingredientDisplay'
import { loadEngine } from '../localEngine'
import { loadFavoriteIds, toggleFavorite } from '../userData'

const ingredientFilter = ref('')
const nameFilter = ref('')
const exclude = ref('')
const taste = ref('')
const difficulty = ref('')
const maxTime = ref('')

const categories = ref([])
const toolsList = ref([])
const aliases = ref({})
const selected = ref([])
const selectedTools = ref([])
const openGroups = reactive({})

const canMake = ref([])
const almost = ref([])
const searched = ref(false)
const loading = ref(false)
const error = ref('')
const selectedId = ref(null)

const tastes = ['辣', '酸', '甜', '咸鲜', '清淡', '重口']
const emit = defineEmits(['require-login'])

const vegLine = ref('')
const recs = ref([])
const recsLoading = ref(false)
const recsError = ref('')
let staticRecipeMap = null

function canonical(name) {
  let current = (name || '').trim()
  const seen = new Set()
  while (aliases.value[current] && !seen.has(current)) {
    seen.add(current)
    current = aliases.value[current]
  }
  return current
}

function matchFilter(name, q) {
  if (!q) return true
  if (name.includes(q)) return true
  const cn = canonical(name)
  const cq = canonical(q)
  return cn.includes(cq) || cq.includes(cn)
}

const visibleCategories = computed(() => {
  const q = ingredientFilter.value.trim()
  if (!q) return categories.value
  return categories.value
    .map(c => ({ ...c, items: c.items.filter(i => matchFilter(i.name, q)) }))
    .filter(c => c.items.length)
})

const visibleTools = computed(() => {
  const q = ingredientFilter.value.trim()
  return q ? toolsList.value.filter(t => matchFilter(t.name, q)) : toolsList.value
})

function groupExpanded(cat) {
  if (ingredientFilter.value.trim()) return true
  return !!openGroups[cat]
}

function toggleGroup(cat) {
  openGroups[cat] = !groupExpanded(cat)
}

function isSelected(name) {
  return selected.value.includes(name)
}

function toggleIngredient(name) {
  const list = [...selected.value]
  const index = list.indexOf(name)
  if (index >= 0) list.splice(index, 1)
  else list.push(name)
  selected.value = list
}

function addTyped() {
  const name = canonical(ingredientFilter.value)
  if (!name) return
  if (!selected.value.includes(name)) selected.value = [...selected.value, name]
  ingredientFilter.value = ''
}

function removeSelected(name) {
  selected.value = selected.value.filter(x => x !== name)
}

function clearAll() {
  selected.value = []
  selectedTools.value = []
}

function isToolSelected(name) {
  return selectedTools.value.includes(name)
}

function toggleTool(name) {
  selectedTools.value = isToolSelected(name)
    ? selectedTools.value.filter(x => x !== name)
    : [...selectedTools.value, name]
}

const displayCan = computed(() => {
  const q = nameFilter.value.trim()
  return q ? canMake.value.filter(r => r.name.includes(q)) : canMake.value
})
const displayAlmost = computed(() => {
  const q = nameFilter.value.trim()
  return q ? almost.value.filter(r => r.name.includes(q)) : almost.value
})
const totalMakeable = computed(() => canMake.value.length + almost.value.length)

const singleCount = computed(() => {
  if (selected.value.length !== 1) return null
  const name = selected.value[0]
  const cn = canonical(name)
  for (const group of categories.value) {
    for (const item of group.items) {
      if (item.name === name || canonical(item.name) === cn) return item.count
    }
  }
  return null
})

const resultCaveat = computed(() => {
  if (!searched.value) return ''
  const breakdown = `（能做 ${canMake.value.length} / 差一点 ${almost.value.length}）`
  if (selected.value.length === 1) {
    const name = selected.value[0]
    const total = singleCount.value
    const head = total == null ? '' : `共 ${total} 道含${name}，`
    return `${head}其中 ${totalMakeable.value} 道以${name}为主料${breakdown}`
  }
  return `其中 ${totalMakeable.value} 道以所选食材为主料${breakdown}`
})

const containsText = computed(() => (selected.value.length === 1 ? selected.value[0] : ''))

async function loadRecommendations() {
  recsLoading.value = true
  recsError.value = ''
  try {
    if (IS_STATIC) {
      const engine = await loadEngine()
      const data = engine.random(null, 5)
      recs.value = data?.recipes?.slice(0, 5) || []
    } else {
      const res = await fetch(`${API}/api/random?count=5`, {
        headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {},
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      recs.value = (data.recipes || []).slice(0, 5)
    }
  } catch (e) {
    recsError.value = `推荐加载失败：${e.message}`
  } finally {
    recsLoading.value = false
  }
}

async function fetchResults() {
  if (!selected.value.length) {
    canMake.value = []
    almost.value = []
    searched.value = false
    return
  }
  if (IS_STATIC) {
    loading.value = true
    try {
      const engine = await loadEngine()
      let results = engine.search(
        selected.value,
        exclude.value.split(/[,、，]/).map(s => s.trim()).filter(Boolean),
        taste.value || null,
        difficulty.value ? Number(difficulty.value) : null,
        maxTime.value ? Number(maxTime.value) : null,
      )
      if (selectedTools.value.length) {
        if (!staticRecipeMap) {
          staticRecipeMap = new Map(
            (await fetch('/data/recipes.json').then(r => r.json())).map(r => [r.id, r]))
        }
        results = results.filter(item => {
          const tools = staticRecipeMap.get(item.id)?.tools || []
          return !tools.length || tools.some(t => selectedTools.value.includes(t))
        })
      }
      canMake.value = results.filter(r => r.match_type === 'can_make')
      almost.value = results.filter(r => r.match_type === 'almost')
      searched.value = true
    } catch (e) {
      error.value = `搜索失败：${e.message}`
    } finally {
      loading.value = false
    }
    return
  }
  loading.value = true
  error.value = ''
  try {
    const params = new URLSearchParams()
    params.set('ingredient', selected.value.join(','))
    exclude.value.split(/[,，、]/).map(s => s.trim()).filter(Boolean)
      .forEach(e => params.append('exclude', e))
    selectedTools.value.forEach(t => params.append('tools', t))
    if (taste.value) params.set('taste', taste.value)
    if (difficulty.value) params.set('difficulty', difficulty.value)
    if (maxTime.value) params.set('max_time', maxTime.value)
    const res = await fetch(`${API}/api/search?${params}`, {
      headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {},
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    canMake.value = data.can_make
    almost.value = data.almost
    searched.value = true
  } catch (e) {
    error.value = `搜索失败：${e.message}`
  } finally {
    loading.value = false
  }
}

watch([selected, selectedTools, exclude, taste, difficulty, maxTime], fetchResults)

function onToggleFavorite(recipe) {
  if (!auth.token) {
    emit('require-login')
    return
  }
  toggleFavorite(recipe.id).catch(e => { error.value = e.message })
}

function openDetail(id) {
  selectedId.value = id
}

function difficultyText(d) {
  return d ? '★'.repeat(d) : '未知'
}

onMounted(async () => {
  await loadFavoriteIds()
  loadRecommendations()
  try {
    const aliasesJson = await fetch('/data/aliases.json').then(r => r.json()).catch(() => ({}))
    aliases.value = aliasesJson || {}
    if (IS_STATIC) {
      const [cats, tools, prices] = await Promise.all([
        fetch('/data/ingredients.json').then(r => r.json()),
        fetch('/data/tools.json').then(r => r.json()),
        fetch('/data/prices.json').then(r => r.json()),
      ])
      categories.value = cleanIngredientCategories(cats)
      toolsList.value = tools.items || []
      renderVegLine(prices.cctv || {})
    } else {
      const [catRes, toolRes, priceRes] = await Promise.all([
        fetch(`${API}/api/ingredients`).then(r => r.json()),
        fetch(`${API}/api/tools`).then(r => r.json()),
        fetch(`${API}/api/prices`).then(r => r.json()),
      ])
      categories.value = cleanIngredientCategories(catRes)
      toolsList.value = toolRes.items || []
      renderVegLine(priceRes.cctv || {})
    }
  } catch (e) {
    error.value = `加载失败：${e.message}`
  }
})

function renderVegLine(cctv) {
  if (cctv.veg_avg_28 == null) {
    vegLine.value = '最新蔬菜均价暂未更新'
    return
  }
  let line = `最新蔬菜均价 ${cctv.veg_avg_28.toFixed(2)} 元/公斤（28 种，央视/农业部，${cctv.date}）`
  if (cctv.previous != null) {
    const diff = Math.round((cctv.veg_avg_28 - cctv.previous) * 100) / 100
    let ref = '较上次'
    if (cctv.previous_date) {
      const [, mm, dd] = cctv.previous_date.split('-')
      ref = `较上次（${Number(mm)}月${Number(dd)}日）`
    }
    if (diff > 0) line += `，${ref}涨 ${diff.toFixed(2)} 元`
    else if (diff < 0) line += `，${ref}跌 ${Math.abs(diff).toFixed(2)} 元`
    else line += `，${ref}持平`
  }
  vegLine.value = line
}
</script>

<template>
  <div class="page">
    <RecipeDetail v-if="selectedId" :id="selectedId" :api="API"
                  @back="selectedId = null; loadFavoriteIds()"
                  @require-login="emit('require-login')" />
    <template v-else>
      <section class="hero-search">
        <header v-reveal class="hero-heading">
          <h1 class="hero-title">好好吃饭——一个懂你的家庭菜谱</h1>
          <p class="hero-subtitle">今晚吃什么，家里人一起定</p>
          <p class="hero-scene">不知道今晚吃什么？输入冰箱里的一种食材，全家人一起投票定菜。</p>
          <p v-if="vegLine" class="veg-line">{{ vegLine }}</p>
        </header>

        <div class="picker-layout">
          <aside class="picker">
            <div class="picked">
              <div class="picked-head">
                <span class="picked-count">已选 {{ selected.length }} 种</span>
                <button v-if="selected.length || selectedTools.length" class="clear-all"
                        @click="clearAll">全部清空</button>
              </div>
              <div v-if="selected.length" class="picked-chips">
                <button v-for="name in selected" :key="name" class="picked-chip"
                        :aria-label="`取消选择 ${name}`" @click="removeSelected(name)">
                  {{ name }} <span class="x">×</span>
                </button>
              </div>
              <p v-else class="picked-empty">还没选食材</p>
            </div>

            <input
              v-model="ingredientFilter"
              class="picker-search"
              placeholder="输入食材试一试"
              aria-label="输入食材试一试"
              @keyup.enter="addTyped"
            />
            <p class="count-note">数字是含该食材的菜谱数</p>

            <div v-for="group in visibleCategories" :key="group.category" class="group-block">
              <button class="group-head" @click="toggleGroup(group.category)">
                <span class="group-name">{{ group.category }}</span>
                <span class="group-count">全部 {{ group.items.length }}</span>
                <span class="group-caret">{{ groupExpanded(group.category) ? '收起' : '展开' }}</span>
              </button>
              <div v-if="groupExpanded(group.category)" class="chip-wrap">
                <button v-for="item in group.items" :key="item.name" class="chip"
                        :class="{ on: isSelected(item.name) }" @click="toggleIngredient(item.name)">
                  <span class="dot"></span>{{ item.name }}<span class="chip-count">{{ item.count }} 道</span>
                </button>
              </div>
            </div>

            <div v-if="visibleTools.length" class="group-block">
              <button class="group-head" @click="toggleGroup('厨具')">
                <span class="group-name">厨具</span>
                <span class="group-count">全部 {{ visibleTools.length }}</span>
                <span class="group-caret">{{ groupExpanded('厨具') ? '收起' : '展开' }}</span>
              </button>
              <div v-if="groupExpanded('厨具')" class="chip-wrap">
                <button v-for="tool in visibleTools" :key="tool.name" class="chip"
                        :class="{ on: isToolSelected(tool.name) }" @click="toggleTool(tool.name)">
                  <span class="dot"></span>{{ tool.name }}<span class="chip-count">{{ tool.count }} 道</span>
                </button>
              </div>
            </div>

            <div class="filters-block">
              <div class="field">
                <label class="field-label" for="exclude-input">不想用的食材</label>
                <input v-model="exclude" id="exclude-input" class="filter-input" type="search"
                       placeholder="不想用的食材（逗号分隔），如：鸡蛋、香菜" @keyup.enter="fetchResults" />
              </div>
              <div class="filter-row">
                <div class="field">
                  <label class="field-label" for="taste-select">口味</label>
                  <select id="taste-select" v-model="taste">
                    <option value="">口味不限</option>
                    <option v-for="t in tastes" :key="t" :value="t">{{ t }}</option>
                  </select>
                </div>
                <div class="field">
                  <label class="field-label" for="difficulty-select">难度</label>
                  <select id="difficulty-select" v-model="difficulty">
                    <option value="">难度不限</option>
                    <option v-for="n in 5" :key="n" :value="n">{{ '★'.repeat(n) }}</option>
                  </select>
                </div>
                <div class="field">
                  <label class="field-label" for="time-input">最长用时（分钟）</label>
                  <input id="time-input" v-model="maxTime" class="filter-input" type="number" min="1"
                         placeholder="最长用时（分钟）" />
                </div>
              </div>
            </div>
          </aside>

          <section class="results">
            <p v-if="error" class="error" role="alert">{{ error }}</p>
            <p v-if="loading" class="hint">搜索中…</p>
            <template v-else-if="!selected.length">
              <div class="results-head">
                <h2 class="results-title">今日推荐</h2>
                <span class="recommend-note">还没选食材，先看看这 5 道</span>
              </div>
              <p v-if="recsError" class="error" role="alert">{{ recsError }}</p>
              <p v-else-if="recsLoading" class="hint">推荐加载中…</p>
              <div v-else class="cards">
                <RecipeCard
                  v-for="(r, index) in recs"
                  :key="r.id"
                  v-reveal="index"
                  :recipe="r"
                  show-taste
                  @open="openDetail(r.id)"
                  @toggle-favorite="onToggleFavorite"
                  @require-login="emit('require-login')"
                />
              </div>
              <p class="empty-state">从左侧选几样食材，看看今天能做什么。</p>
            </template>
            <template v-else-if="searched">
              <div class="results-head">
                <h2 class="results-title">可选做 {{ totalMakeable }} 道菜</h2>
                <input v-model="nameFilter" class="name-filter" type="search"
                       placeholder="在结果里找菜名" aria-label="在结果里找菜名" />
              </div>
              <p class="result-caveat">{{ resultCaveat }}</p>

              <section v-if="displayCan.length" class="group">
                <h3 v-reveal>能做 {{ displayCan.length }} 道</h3>
                <div class="cards">
                  <RecipeCard
                    v-for="(r, index) in displayCan"
                    :key="r.id"
                    v-reveal="index"
                    :recipe="r"
                    :contains="containsText"
                    @open="openDetail(r.id)"
                    @toggle-favorite="onToggleFavorite"
                    @require-login="emit('require-login')"
                  />
                </div>
              </section>

              <section v-if="displayAlmost.length" class="group">
                <h3 v-reveal>差一点就能做 {{ displayAlmost.length }} 道</h3>
                <div class="cards">
                  <RecipeCard
                    v-for="(r, index) in displayAlmost"
                    :key="r.id"
                    v-reveal="index"
                    :recipe="r"
                    @open="openDetail(r.id)"
                    @toggle-favorite="onToggleFavorite"
                    @require-login="emit('require-login')"
                  />
                </div>
              </section>

              <p v-if="!displayCan.length && !displayAlmost.length" class="empty-state">
                没找到匹配的菜。
              </p>
            </template>
          </section>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 1200px;
}
.hero-search {
  padding: 40px 0 16px;
}
.hero-heading {
  margin-bottom: 28px;
}
.hero-title {
  width: 100%;
  font-size: 44px;
  line-height: 1.15;
  letter-spacing: -0.5px;
  margin: 0 0 14px;
}
.hero-subtitle {
  margin: 16px 0;
  color: var(--muted);
  font-size: 20px;
  line-height: 1.6;
}
.hero-scene {
  margin: 0 0 12px;
  color: var(--ink);
  font-size: 16px;
  line-height: 1.6;
}
.veg-line {
  width: 100%;
  color: var(--muted);
  font-size: 14px;
  margin: 0 0 8px;
}
.picker-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 32px;
  align-items: start;
}
.picker {
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  background: var(--card-bg);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
  padding: 16px;
  scrollbar-width: thin;
}
.picked {
  border-bottom: 1px solid var(--line);
  padding-bottom: 12px;
  margin-bottom: 12px;
}
.picked-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.picked-count {
  font-size: 14px;
  font-weight: 600;
}
.clear-all {
  background: none;
  border: none;
  color: var(--link);
  font-size: 13px;
  cursor: pointer;
  padding: 4px 6px;
  min-height: 32px;
}
.picked-empty {
  color: var(--muted);
  font-size: 13px;
  margin: 8px 0 0;
}
.picked-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.picked-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: var(--link);
  color: var(--site-on-accent);
  border: none;
  border-radius: var(--radius-pill);
  padding: 5px 12px;
  font-size: 13px;
  cursor: pointer;
}
.picked-chip .x {
  opacity: 0.8;
  font-size: 14px;
}
.picker-search {
  width: 100%;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 14px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
  margin-bottom: 12px;
}
.picker-search:focus,
.filter-input:focus,
.filter-row select:focus,
.name-filter:focus {
  outline: none;
  border-color: var(--link);
  box-shadow: 0 0 0 4px rgba(0, 113, 227, 0.15);
}
.count-note {
  margin: 0 0 10px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
}
.group-block {
  margin-bottom: 8px;
}
.group-head {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  background: none;
  border: none;
  border-radius: 8px;
  padding: 8px 6px;
  cursor: pointer;
  min-height: 40px;
  text-align: left;
}
.group-head:hover {
  background: var(--bg-soft);
}
.group-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
}
.group-count {
  font-size: 12px;
  color: var(--muted);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 1px 8px;
}
.group-caret {
  margin-left: auto;
  font-size: 12px;
  color: var(--link);
}
.chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 4px 2px 10px;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  background: var(--card-bg);
  color: var(--ink);
  padding: 5px 11px;
  font-size: 13px;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.chip:hover {
  border-color: var(--link);
}
.chip .dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--muted);
}
.chip-count {
  font-size: 11px;
  color: var(--muted);
}
.chip.on {
  background: var(--link);
  border-color: var(--link);
  color: var(--site-on-accent);
}
.chip.on .dot {
  background: rgba(255, 255, 255, 0.9);
}
.chip.on .chip-count {
  color: rgba(255, 255, 255, 0.8);
}
.filters-block {
  border-top: 1px solid var(--line);
  padding-top: 12px;
  margin-top: 8px;
}
.field {
  min-width: 0;
}
.field-label {
  display: block;
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 4px;
}
.filter-input,
.filter-row select {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 13px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
}
.filter-input {
  margin-bottom: 10px;
}
.filter-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.filter-row .field:last-child {
  grid-column: span 2;
}
.results {
  min-width: 0;
}
.results-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}
.results-title {
  font-size: 28px;
  letter-spacing: -0.3px;
  margin: 0;
}
.name-filter {
  width: 200px;
  max-width: 100%;
  padding: 8px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  font-size: 13px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
}
.group h3 {
  font-size: 22px;
  margin: 28px 0 14px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 20px;
}
.empty-state {
  color: var(--muted);
  text-align: center;
  margin-top: 30px;
  font-size: 16px;
}
.recommend-note {
  color: var(--muted);
  font-size: 13px;
}
.result-caveat {
  color: var(--muted);
  font-size: 13px;
  margin: 0 0 4px;
}
.hint {
  color: var(--muted);
}
.error {
  color: var(--danger);
  font-size: 14px;
}
@media (max-width: 1023px) {
  .picker-layout {
    grid-template-columns: 1fr;
    gap: 20px;
  }
  .picker {
    position: static;
    max-height: none;
    overflow: visible;
  }
}
@media (max-width: 640px) {
  .hero-search {
    padding-top: 24px;
  }
  .hero-title {
    font-size: 28px;
  }
  .hero-subtitle {
    font-size: 18px;
  }
  .results-title {
    font-size: 24px;
  }
  .name-filter {
    width: 100%;
  }
}
</style>
