<script setup>
import { onMounted, ref } from 'vue'
import { API, apiFetch } from '../auth'
import RecipeDetail from './RecipeDetail.vue'

const MEALS = ['早餐', '午餐', '晚餐', '加餐']
const TASTES = ['辣', '酸', '甜', '咸鲜', '清淡', '重口']
const emit = defineEmits(['go-food-log', 'go-profile'])

const meal = ref('午餐')
const taste = ref('')
const data = ref(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const selectedId = ref(null)
const addingId = ref(null)

function fmtNumber(value) {
  if (value == null) return '—'
  const number = Number(value)
  if (Number.isInteger(number)) return String(number)
  return String(Math.round(number * 10) / 10)
}

function caloriesText(value) {
  return value == null ? '暂无营养数据' : `${Math.round(value)} 大卡`
}

function hasMacros(item) {
  return item.protein_g != null || item.carbs_g != null || item.fat_g != null
}

async function load() {
  error.value = ''
  loading.value = true
  try {
    const params = new URLSearchParams({ meal: meal.value, count: '5' })
    if (taste.value) params.set('taste', taste.value)
    const res = await apiFetch(`/api/health/recommend?${params.toString()}`)
    const body = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`)
    data.value = body
  } catch (e) {
    error.value = e.message
    data.value = null
  } finally {
    loading.value = false
  }
}

async function addToLog(item) {
  error.value = ''
  notice.value = ''
  addingId.value = item.id
  try {
    const res = await apiFetch('/api/health/food-logs', {
      method: 'POST',
      body: JSON.stringify({
        meal_type: meal.value,
        recipe_id: item.id,
        servings: 1,
      }),
    })
    const body = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`)
    notice.value = `已把“${body.log.food_name}”加入今日${meal.value}`
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    addingId.value = null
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
      <header v-reveal class="page-head">
        <div>
          <p class="eyebrow">健康</p>
          <h1>AI 推荐</h1>
          <p>按你的目标、今日剩余热量和口味，从有营养数据的菜里挑出合适的菜。</p>
        </div>
        <button class="btn-tonal" @click="emit('go-food-log')">去饮食记录</button>
      </header>

      <form v-reveal class="filters card" @submit.prevent="load">
        <label>
          餐次
          <select v-model="meal" @change="load">
            <option v-for="item in MEALS" :key="item">{{ item }}</option>
          </select>
        </label>
        <label>
          口味
          <select v-model="taste" @change="load">
            <option value="">全部口味</option>
            <option v-for="item in TASTES" :key="item">{{ item }}</option>
          </select>
        </label>
        <button class="btn-primary" type="submit" :disabled="loading">
          {{ loading ? '推荐中…' : '刷新推荐' }}
        </button>
      </form>

      <p v-if="loading" class="hint">加载中…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
      <button
        v-if="error === '请先填写身体档案'"
        class="btn-primary profile-btn"
        @click="emit('go-profile')"
      >去填写身体档案</button>

      <template v-if="data">
        <section v-reveal class="today-strip">
          <div class="today-item card">
            <span>今日目标</span>
            <strong>{{ fmtNumber(data.target_calories) }}</strong>
            <small>大卡</small>
          </div>
          <div class="today-item card accent" :class="{ over: data.remaining_calories < 0 }">
            <span>今日剩余</span>
            <strong>{{ fmtNumber(data.remaining_calories) }}</strong>
            <small>大卡</small>
          </div>
          <div class="today-note card">
            <p v-if="data.remaining_calories < 0">今天已经超过目标，推荐会优先低热量菜。</p>
            <p v-else>推荐只统计有真实营养数据的菜，不会编造营养值。</p>
          </div>
        </section>

        <p v-if="!data.items.length" class="hint">没有符合条件的菜，换个口味试试。</p>

        <section v-else class="recommend-grid" aria-label="推荐菜谱">
          <article
            v-for="(item, index) in data.items"
            :key="item.id"
            v-reveal="index"
            class="recommend-card card"
          >
            <header class="card-head">
              <div>
                <h2>{{ item.name }}</h2>
                <span
                  v-if="item.in_meal_range"
                  class="range-badge in"
                >在{{ data.meal }}建议区间</span>
                <span v-else-if="item.meal_range" class="range-badge near">
                  最接近{{ data.meal }}建议区间 {{ item.meal_range[0] }}–{{ item.meal_range[1] }} 大卡
                </span>
              </div>
              <strong class="calories">{{ caloriesText(item.calories) }}</strong>
            </header>

            <dl v-if="hasMacros(item)" class="macros">
              <div><dt>蛋白质</dt><dd>{{ fmtNumber(item.protein_g) }} 克</dd></div>
              <div><dt>碳水</dt><dd>{{ fmtNumber(item.carbs_g) }} 克</dd></div>
              <div><dt>脂肪</dt><dd>{{ fmtNumber(item.fat_g) }} 克</dd></div>
            </dl>

            <p class="reason">{{ item.reason }}</p>

            <div class="card-actions">
              <button class="btn-tonal" @click="openDetail(item.id)">查看做法</button>
              <button
                class="btn-primary add-btn"
                :disabled="addingId === item.id"
                @click="addToLog(item)"
              >{{ addingId === item.id ? '加入中…' : '加入今日饮食' }}</button>
            </div>
          </article>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 1080px;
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
.filters {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 14px;
  padding: 18px 20px;
  margin-bottom: 20px;
}
.filters label {
  color: var(--muted);
  font-size: 13px;
}
.filters select {
  display: block;
  min-width: 130px;
  margin-top: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 15px;
}
.filters .btn-primary {
  margin-left: auto;
  padding: 11px 24px;
}
.hint {
  color: var(--muted);
}
.error {
  color: var(--danger);
  font-size: 14px;
}
.notice {
  color: var(--link);
  font-size: 14px;
}
.profile-btn {
  margin: 4px 0 16px;
}
.today-strip {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr)) minmax(0, 1.5fr);
  gap: 14px;
  margin-bottom: 22px;
}
.today-item {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
}
.today-item span,
.today-item small {
  color: var(--muted);
  font-size: 13px;
}
.today-item strong {
  font-size: 28px;
  line-height: 1.2;
  margin: 6px 0 2px;
}
.today-item.accent {
  border-color: var(--link);
}
.today-item.accent strong {
  color: var(--link);
}
.today-item.accent.over {
  border-color: var(--danger);
}
.today-item.accent.over strong {
  color: var(--danger);
}
.today-note {
  display: flex;
  align-items: center;
  padding: 16px 20px;
}
.today-note p {
  margin: 0;
  color: var(--muted);
  font-size: 14px;
}
.recommend-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}
.recommend-card {
  display: flex;
  flex-direction: column;
  padding: 20px;
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.card-head h2 {
  font-size: 20px;
  margin: 0 0 6px;
}
.range-badge {
  display: inline-block;
  font-size: 12px;
  border-radius: var(--radius-pill);
  padding: 2px 9px;
}
.range-badge.in {
  color: var(--link);
  background: var(--bg-soft);
}
.range-badge.near {
  color: var(--muted);
  background: var(--bg-soft);
}
.calories {
  flex: 0 0 auto;
  color: var(--link);
  font-size: 15px;
  white-space: nowrap;
}
.macros {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 0 0 12px;
  padding: 10px 12px;
  border-radius: var(--radius-field);
  background: var(--bg-soft);
}
.macros div {
  min-width: 0;
}
.macros dt {
  color: var(--muted);
  font-size: 12px;
}
.macros dd {
  margin: 2px 0 0;
  font-size: 14px;
}
.reason {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
  margin: 0 0 16px;
}
.card-actions {
  display: flex;
  gap: 10px;
  margin-top: auto;
}
.card-actions .btn-primary,
.card-actions .btn-tonal {
  flex: 1;
  padding: 9px 14px;
  font-size: 14px;
}
@media (max-width: 900px) {
  .today-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .today-note {
    grid-column: 1 / -1;
  }
}
@media (max-width: 700px) {
  .page {
    padding-top: 24px;
  }
  .page-head {
    flex-direction: column;
  }
  .filters {
    align-items: stretch;
  }
  .filters label {
    flex: 1 1 130px;
  }
  .filters .btn-primary {
    flex: 1 1 100%;
    margin-left: 0;
  }
  .recommend-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 440px) {
  .today-strip {
    grid-template-columns: 1fr;
  }
  .today-note {
    grid-column: auto;
  }
  .card-actions {
    flex-direction: column;
  }
}
</style>