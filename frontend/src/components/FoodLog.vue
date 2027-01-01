<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { API, apiFetch } from '../auth'
import RecipeDetail from './RecipeDetail.vue'

const emit = defineEmits(['go-profile'])

const MEAL_TYPES = ['早餐', '午餐', '晚餐', '加餐']
const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六']

function localToday() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const date = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${date}`
}

function fmtNumber(value) {
  if (value == null) return '—'
  const number = Number(value)
  if (Number.isInteger(number)) return String(number)
  return String(Math.round(number * 10) / 10)
}

function fmtCalories(value) {
  return value == null ? '暂无营养数据' : `${Math.round(value)} 大卡`
}

function numberOrNull(value) {
  return value === '' ? null : Number(value)
}

const day = ref(localToday())
const groups = ref([])
const summary = ref(null)
const summaryError = ref('')
const loading = ref(true)
const error = ref('')
const notice = ref('')
const selectedId = ref(null)

const dayLabel = computed(() => {
  const date = new Date(`${day.value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return day.value
  return `${date.getMonth() + 1}月${date.getDate()}日 周${WEEKDAYS[date.getDay()]}`
})
const isToday = computed(() => day.value === localToday())
const remainingLow = computed(() => summary.value && summary.value.remaining.calories < 0)

function hasLoggedMacro(key) {
  return groups.value.some(group => group.items.some(item => item[key] != null))
}

const macroRows = computed(() => {
  if (!summary.value) return []
  const eatenMacro = key => (hasLoggedMacro(key) ? summary.value.eaten[key] : null)
  return [
    {
      label: '热量',
      eaten: summary.value.eaten.calories,
      target: summary.value.target.calories,
      unit: '大卡',
    },
    {
      label: '蛋白质',
      eaten: eatenMacro('protein_g'),
      target: summary.value.target.protein_g,
      unit: '克',
    },
    {
      label: '碳水化合物',
      eaten: eatenMacro('carbs_g'),
      target: summary.value.target.carbs_g,
      unit: '克',
    },
    {
      label: '脂肪',
      eaten: eatenMacro('fat_g'),
      target: summary.value.target.fat_g,
      unit: '克',
    },
  ]
})

function progress(row) {
  if (!row.target || row.target <= 0) return 0
  return Math.min(100, Math.round((row.eaten / row.target) * 100))
}

async function loadDay() {
  error.value = ''
  summaryError.value = ''
  loading.value = true
  try {
    const [logsRes, summaryRes] = await Promise.all([
      apiFetch(`/api/health/food-logs?date=${day.value}`),
      apiFetch(`/api/health/daily-summary?date=${day.value}`),
    ])
    const logs = await logsRes.json().catch(() => ({}))
    if (!logsRes.ok) throw new Error(logs.detail || `HTTP ${logsRes.status}`)
    groups.value = logs.meals
    const totals = await summaryRes.json().catch(() => ({}))
    if (summaryRes.ok) {
      summary.value = totals
    } else {
      summary.value = null
      summaryError.value = totals.detail || `HTTP ${summaryRes.status}`
    }
  } catch (e) {
    error.value = `加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}

function shiftDay(delta) {
  const date = new Date(`${day.value}T00:00:00`)
  date.setDate(date.getDate() + delta)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const dayOfMonth = String(date.getDate()).padStart(2, '0')
  day.value = `${date.getFullYear()}-${month}-${dayOfMonth}`
  notice.value = ''
  loadDay()
}

function goToday() {
  day.value = localToday()
  notice.value = ''
  loadDay()
}

function changeDate() {
  notice.value = ''
  loadDay()
}

async function removeItem(item) {
  if (!window.confirm(`删除“${item.food_name}”？`)) return
  error.value = ''
  try {
    const res = await apiFetch(`/api/health/food-logs/${item.id}`, { method: 'DELETE' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    await loadDay()
    notice.value = '饮食记录已删除'
  } catch (e) {
    error.value = e.message
  }
}

// ---------------- 添加饮食 ----------------

const modalOpen = ref(false)
const mode = ref('recipe')
const addMeal = ref('午餐')
const servings = ref(1)
const recipeQuery = ref('')
const searchResults = ref([])
const selectedRecipe = ref(null)
const searching = ref(false)
const submitting = ref(false)
const formError = ref('')
const queryInput = ref(null)
const manual = reactive({
  food_name: '',
  calories: '',
  protein_g: '',
  carbs_g: '',
  fat_g: '',
})
let searchTimer = null
let searchSeq = 0

const canSubmit = computed(() => {
  if (mode.value === 'recipe') return Boolean(selectedRecipe.value)
  return Boolean(
    manual.food_name.trim()
    && manual.calories !== ''
    && Number(manual.calories) >= 0,
  ) && Number(servings.value) > 0
})

function openAdd(mealType = '午餐') {
  addMeal.value = mealType
  mode.value = 'recipe'
  servings.value = 1
  recipeQuery.value = ''
  searchResults.value = []
  selectedRecipe.value = null
  formError.value = ''
  Object.assign(manual, {
    food_name: '',
    calories: '',
    protein_g: '',
    carbs_g: '',
    fat_g: '',
  })
  modalOpen.value = true
  nextTick(() => queryInput.value?.focus())
}

function closeAdd() {
  if (submitting.value) return
  modalOpen.value = false
}

function switchMode(next) {
  mode.value = next
  formError.value = ''
}

function onQueryInput() {
  if (selectedRecipe.value && recipeQuery.value !== selectedRecipe.value.name) {
    selectedRecipe.value = null
  }
  clearTimeout(searchTimer)
  searchTimer = setTimeout(searchRecipes, 250)
}

async function searchRecipes() {
  const keyword = recipeQuery.value.trim()
  const seq = ++searchSeq
  if (!keyword) {
    searchResults.value = []
    searching.value = false
    return
  }
  searching.value = true
  try {
    const res = await apiFetch(`/api/recipes/search?q=${encodeURIComponent(keyword)}`)
    const data = await res.json().catch(() => ({}))
    if (seq !== searchSeq) return
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    searchResults.value = data.items
  } catch (e) {
    if (seq === searchSeq) {
      searchResults.value = []
      formError.value = e.message
    }
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}

function chooseRecipe(item) {
  selectedRecipe.value = item
  recipeQuery.value = item.name
  searchResults.value = []
}

async function submitLog() {
  formError.value = ''
  if (!canSubmit.value) return
  submitting.value = true
  try {
    const payload = {
      date: day.value,
      meal_type: addMeal.value,
      servings: Number(servings.value),
    }
    if (mode.value === 'recipe') {
      payload.recipe_id = selectedRecipe.value.id
    } else {
      Object.assign(payload, {
        food_name: manual.food_name.trim(),
        calories: Number(manual.calories),
        protein_g: numberOrNull(manual.protein_g),
        carbs_g: numberOrNull(manual.carbs_g),
        fat_g: numberOrNull(manual.fat_g),
      })
    }
    const res = await apiFetch('/api/health/food-logs', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    const addedName = data.log.food_name
    modalOpen.value = false
    await loadDay()
    notice.value = `已加入${addMeal.value}：${addedName}`
  } catch (e) {
    formError.value = e.message
  } finally {
    submitting.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Escape' && modalOpen.value) closeAdd()
}

onMounted(() => {
  loadDay()
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  clearTimeout(searchTimer)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="page">
    <RecipeDetail
      v-if="selectedId"
      :id="selectedId"
      :api="API"
      @back="selectedId = null; loadDay()"
    />
    <template v-else>
      <header v-reveal class="page-head">
        <div>
          <p class="eyebrow">健康</p>
          <h1>饮食记录</h1>
          <p>记下每天三餐和加餐，热量与营养目标一目了然。</p>
        </div>
        <button class="btn-primary" @click="openAdd('午餐')">添加饮食</button>
      </header>

      <div v-reveal class="date-bar card">
        <button class="date-arrow" aria-label="前一天" @click="shiftDay(-1)">‹</button>
        <div class="date-center">
          <strong>{{ dayLabel }}</strong>
          <input v-model="day" type="date" aria-label="选择日期" @change="changeDate" />
        </div>
        <button class="date-arrow" aria-label="后一天" @click="shiftDay(1)">›</button>
        <button v-if="!isToday" class="btn-tonal today-btn" @click="goToday">回到今天</button>
      </div>

      <p v-if="loading" class="hint">加载中…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>

      <section v-if="summaryError" class="profile-needed card">
        <p>{{ summaryError }}</p>
        <button
          v-if="summaryError === '请先填写身体档案'"
          class="btn-primary"
          @click="emit('go-profile')"
        >去填写身体档案</button>
      </section>

      <template v-if="summary">
        <section v-reveal class="summary-grid">
          <article class="summary-card card">
            <span>目标热量</span>
            <strong>{{ fmtNumber(summary.target.calories) }}</strong>
            <small>大卡</small>
          </article>
          <article class="summary-card card">
            <span>已吃</span>
            <strong>{{ fmtNumber(summary.eaten.calories) }}</strong>
            <small>大卡</small>
          </article>
          <article class="summary-card card accent" :class="{ over: remainingLow }">
            <span>剩余</span>
            <strong>{{ fmtNumber(summary.remaining.calories) }}</strong>
            <small>大卡</small>
          </article>
        </section>

        <section v-reveal class="macro-card card">
          <h2>营养进度</h2>
          <div v-for="row in macroRows" :key="row.label" class="macro-row">
            <div class="macro-head">
              <span>{{ row.label }}</span>
              <span>{{ fmtNumber(row.eaten) }} / {{ fmtNumber(row.target) }} {{ row.unit }}</span>
            </div>
            <div class="macro-track" role="presentation">
              <span :style="{ width: `${progress(row)}%` }"></span>
            </div>
          </div>
        </section>
      </template>

      <section v-reveal class="meals" aria-label="当日饮食">
        <article v-for="group in groups" :key="group.meal_type" class="meal-group card">
          <header class="meal-head">
            <div>
              <h2>{{ group.meal_type }}</h2>
              <span>{{ fmtNumber(group.totals.calories) }} 大卡</span>
            </div>
            <button class="btn-tonal" @click="openAdd(group.meal_type)">添加</button>
          </header>
          <p v-if="!group.items.length" class="empty">还没有记录</p>
          <ul v-else class="log-list">
            <li v-for="item in group.items" :key="item.id" class="log-item">
              <div class="log-main">
                <button
                  v-if="item.recipe_id"
                  class="log-name link"
                  @click="selectedId = item.recipe_id"
                >{{ item.food_name }}</button>
                <span v-else class="log-name">{{ item.food_name }}</span>
                <span class="log-meta">
                  {{ fmtNumber(item.servings) }} 份 · {{ fmtCalories(item.calories) }}
                </span>
              </div>
              <button class="delete-btn" @click="removeItem(item)">删除</button>
            </li>
          </ul>
        </article>
      </section>
    </template>

    <div v-if="modalOpen" class="modal-mask" @click.self="closeAdd">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="add-log-title">
        <header class="modal-head">
          <h2 id="add-log-title">添加饮食</h2>
          <button class="close-btn" aria-label="关闭" @click="closeAdd">×</button>
        </header>
        <div class="modal-body">
          <label>
            餐次
            <select v-model="addMeal">
              <option v-for="meal in MEAL_TYPES" :key="meal">{{ meal }}</option>
            </select>
          </label>

          <div class="mode-tabs" role="tablist" aria-label="添加方式">
            <button
              role="tab"
              :aria-selected="mode === 'recipe'"
              :class="{ active: mode === 'recipe' }"
              @click="switchMode('recipe')"
            >从菜谱选</button>
            <button
              role="tab"
              :aria-selected="mode === 'manual'"
              :class="{ active: mode === 'manual' }"
              @click="switchMode('manual')"
            >手动填写</button>
          </div>

          <template v-if="mode === 'recipe'">
            <label>
              搜索菜名
              <input
                ref="queryInput"
                v-model="recipeQuery"
                type="search"
                placeholder="输入菜名，如西红柿炒鸡蛋"
                @input="onQueryInput"
              />
            </label>
            <p v-if="searching" class="hint small">搜索中…</p>
            <ul v-if="searchResults.length" class="search-results">
              <li v-for="item in searchResults" :key="item.id">
                <button
                  class="search-item"
                  :class="{ selected: selectedRecipe && selectedRecipe.id === item.id }"
                  @click="chooseRecipe(item)"
                >
                  <span class="search-name">{{ item.name }}</span>
                  <span class="search-cal">{{ fmtCalories(item.calories) }}</span>
                </button>
              </li>
            </ul>
            <p v-else-if="recipeQuery.trim() && !searching && !selectedRecipe" class="hint small">没有找到菜谱</p>
            <p v-if="selectedRecipe" class="selected-tip">
              已选：{{ selectedRecipe.name }} · {{ fmtCalories(selectedRecipe.calories) }}
            </p>
          </template>

          <template v-else>
            <label>
              食物名
              <input v-model="manual.food_name" type="text" placeholder="如自制酸奶" />
            </label>
            <div class="field-grid">
              <label>
                热量（大卡）
                <input v-model="manual.calories" type="number" min="0" step="1" />
              </label>
              <label>
                蛋白质（克，选填）
                <input v-model="manual.protein_g" type="number" min="0" step="0.1" />
              </label>
              <label>
                碳水（克，选填）
                <input v-model="manual.carbs_g" type="number" min="0" step="0.1" />
              </label>
              <label>
                脂肪（克，选填）
                <input v-model="manual.fat_g" type="number" min="0" step="0.1" />
              </label>
            </div>
          </template>

          <label>
            份数
            <input v-model="servings" type="number" min="0.1" max="100" step="0.5" />
          </label>
          <p v-if="formError" class="error" role="alert">{{ formError }}</p>
        </div>
        <footer class="modal-foot">
          <button class="btn-tonal" :disabled="submitting" @click="closeAdd">取消</button>
          <button class="btn-primary" :disabled="submitting || !canSubmit" @click="submitLog">
            {{ submitting ? '添加中…' : '添加' }}
          </button>
        </footer>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
  padding: 40px 0 24px;
}
.page-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20px;
  margin-bottom: 22px;
}
.eyebrow {
  color: var(--link);
  font-size: 13px;
  font-weight: 600;
  margin: 0 0 6px;
}
.page-head h1 {
  font-size: 32px;
  letter-spacing: -0.4px;
  margin: 0 0 8px;
}
.page-head p:last-child {
  color: var(--muted);
  margin: 0;
}
.date-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  margin-bottom: 22px;
}
.date-arrow {
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border: none;
  border-radius: 50%;
  background: var(--bg-soft);
  color: var(--ink);
  font-size: 24px;
  line-height: 1;
  cursor: pointer;
}
.date-arrow:hover {
  background: var(--line);
}
.date-center {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 12px;
}
.date-center strong {
  font-size: 16px;
  white-space: nowrap;
}
.date-center input {
  width: min(180px, 100%);
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 14px;
}
.today-btn {
  flex: 0 0 auto;
  padding: 8px 16px;
}
.hint {
  color: var(--muted);
}
.hint.small {
  margin: 6px 0;
  font-size: 13px;
}
.error {
  color: var(--danger);
  font-size: 14px;
}
.notice {
  color: var(--link);
  font-size: 14px;
}
.profile-needed {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 18px 22px;
  margin-bottom: 20px;
}
.profile-needed p {
  margin: 0;
  color: var(--muted);
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.summary-card {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
}
.summary-card span,
.summary-card small {
  color: var(--muted);
  font-size: 13px;
}
.summary-card strong {
  font-size: 30px;
  line-height: 1.2;
  margin: 6px 0 2px;
}
.summary-card.accent {
  border-color: var(--link);
}
.summary-card.accent strong {
  color: var(--link);
}
.summary-card.accent.over {
  border-color: var(--danger);
}
.summary-card.accent.over strong {
  color: var(--danger);
}
.macro-card {
  padding: 20px 22px;
  margin-bottom: 24px;
}
.macro-card h2 {
  font-size: 20px;
  margin: 0 0 14px;
}
.macro-row + .macro-row {
  margin-top: 14px;
}
.macro-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  color: var(--muted);
  font-size: 13px;
  margin-bottom: 6px;
}
.macro-head span:last-child {
  text-align: right;
}
.macro-track {
  height: 8px;
  border-radius: 999px;
  background: var(--bg-soft);
  overflow: hidden;
}
.macro-track span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--link);
  transition: width 0.4s ease;
}
.meals {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.meal-group {
  padding: 18px 20px;
}
.meal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.meal-head h2 {
  font-size: 19px;
  margin: 0 0 2px;
}
.meal-head span {
  color: var(--muted);
  font-size: 13px;
}
.meal-head .btn-tonal {
  padding: 7px 16px;
  font-size: 14px;
}
.empty {
  color: var(--muted);
  font-size: 14px;
  margin: 8px 0 4px;
}
.log-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.log-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
.log-item:first-child {
  border-top: none;
}
.log-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.log-name {
  font-size: 15px;
  font-weight: 500;
  color: var(--ink);
  text-align: left;
}
.log-name.link {
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
}
.log-name.link:hover {
  color: var(--link);
}
.log-meta {
  color: var(--muted);
  font-size: 13px;
}
.delete-btn {
  flex: 0 0 auto;
  border: none;
  background: none;
  color: var(--danger);
  font-size: 13px;
  padding: 8px 4px;
  cursor: pointer;
}
.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(0, 0, 0, 0.42);
  -webkit-backdrop-filter: blur(4px);
  backdrop-filter: blur(4px);
}
.modal-card {
  width: min(560px, 100%);
  max-height: calc(100vh - 32px);
  display: flex;
  flex-direction: column;
  background: var(--card-bg);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-lift);
}
.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 22px 12px;
}
.modal-head h2 {
  font-size: 21px;
  margin: 0;
}
.close-btn {
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 50%;
  background: var(--bg-soft);
  color: var(--ink);
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
}
.modal-body {
  padding: 4px 22px 16px;
  overflow-y: auto;
}
.modal-body label {
  display: block;
  color: var(--muted);
  font-size: 13px;
  margin-bottom: 12px;
}
.modal-body input,
.modal-body select {
  display: block;
  width: 100%;
  margin-top: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 15px;
}
.mode-tabs {
  display: flex;
  gap: 6px;
  padding: 4px;
  margin-bottom: 14px;
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
}
.mode-tabs button {
  flex: 1;
  padding: 8px 12px;
  border: none;
  border-radius: var(--radius-pill);
  background: none;
  color: var(--muted);
  font: inherit;
  font-size: 14px;
  cursor: pointer;
}
.mode-tabs button.active {
  background: var(--card-bg);
  color: var(--ink);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}
.search-results {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  overflow: hidden;
}
.search-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: none;
  border-top: 1px solid var(--line);
  background: var(--card-bg);
  color: var(--ink);
  font: inherit;
  font-size: 14px;
  text-align: left;
  cursor: pointer;
}
.search-item:first-child {
  border-top: none;
}
.search-item:hover,
.search-item.selected {
  background: var(--bg-soft);
}
.search-name {
  min-width: 0;
}
.search-cal {
  flex: 0 0 auto;
  color: var(--muted);
  font-size: 13px;
}
.selected-tip {
  color: var(--link);
  font-size: 13px;
  margin: 0 0 12px;
}
.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}
.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 22px 20px;
  border-top: 1px solid var(--line);
}
@media (max-width: 700px) {
  .page {
    padding-top: 24px;
  }
  .page-head {
    flex-direction: column;
  }
  .date-bar {
    flex-wrap: wrap;
  }
  .date-center {
    flex: 1 1 160px;
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
  }
  .date-center input {
    width: 100%;
  }
  .summary-grid {
    grid-template-columns: 1fr;
  }
  .meals {
    grid-template-columns: 1fr;
  }
  .today-btn {
    margin-left: 52px;
  }
}
@media (max-width: 420px) {
  .field-grid {
    grid-template-columns: 1fr;
  }
}
</style>