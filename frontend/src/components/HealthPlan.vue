<script setup>
import { computed, onMounted, ref } from 'vue'
import { API, apiFetch } from '../auth'
import RecipeDetail from './RecipeDetail.vue'

const emit = defineEmits(['go-profile', 'go-family'])

const plan = ref(null)
const loading = ref(true)
const generating = ref(false)
const error = ref('')
const hasProfile = ref(false)
const goalType = ref('减脂')
const targetWeight = ref('')
const weeks = ref(1)
const selectedId = ref(null)
const wantStates = ref({})

const planDayCount = computed(() => plan.value?.days?.length || 0)

const dateLabels = computed(() => {
  if (!plan.value?.start_date) return []
  const start = new Date(`${plan.value.start_date}T00:00:00`)
  return Array.from({ length: planDayCount.value }, (_, index) => {
    const day = new Date(start)
    day.setDate(start.getDate() + index)
    return `${day.getMonth() + 1}月${day.getDate()}日`
  })
})

const planDateRange = computed(() => {
  if (!plan.value?.start_date || !planDayCount.value) return ''
  const start = new Date(`${plan.value.start_date}T00:00:00`)
  const end = new Date(start)
  end.setDate(start.getDate() + planDayCount.value - 1)
  const fmt = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  return `${fmt(start)} 至 ${fmt(end)}`
})

function dayCalories(day) {
  return Math.round(day.meals.reduce((sum, meal) => sum + (meal.calories || 0), 0))
}

async function parseResponse(res) {
  const data = await res.json()
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
  return data
}

onMounted(async () => {
  try {
    const [plansData, profileData] = await Promise.all([
      parseResponse(await apiFetch('/api/health/plans')),
      parseResponse(await apiFetch('/api/health/profile')),
    ])
    hasProfile.value = Boolean(profileData.profile)
    if (hasProfile.value && plansData.plans.length) {
      const detail = await parseResponse(await apiFetch(`/api/health/plans/${plansData.plans[0].id}`))
      plan.value = detail.plan
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})

async function sendWant(meal) {
  const recipeId = meal.recipe_id
  const current = wantStates.value[recipeId]
  if (current?.state === 'sending' || current?.state === 'sent') return
  wantStates.value[recipeId] = { state: 'sending', message: '' }
  try {
    const mine = await parseResponse(await apiFetch('/api/families/mine'))
    const families = mine.families || []
    const savedId = Number(localStorage.getItem('selected_family_id'))
    const family = families.find(f => f.id === savedId)
    if (!family) {
      wantStates.value[recipeId] = {
        state: 'no-family',
        message: families.length
          ? '请先在家庭页选择一个家庭'
          : '你还没有加入任何家庭，请先去家庭页创建或加入',
      }
      return
    }
    await parseResponse(await apiFetch(`/api/families/${family.id}/want-to-eat`, {
      method: 'POST',
      body: JSON.stringify({ recipe_id: recipeId }),
    }))
    wantStates.value[recipeId] = {
      state: 'sent',
      message: `已发给家庭（${family.name}）`,
    }
  } catch (e) {
    wantStates.value[recipeId] = {
      state: 'error',
      message: `发送失败：${e.message}`,
    }
  }
}

async function generate() {
  error.value = ''
  generating.value = true
  try {
    const data = await parseResponse(await apiFetch('/api/health/plans', {
      method: 'POST',
      body: JSON.stringify({
        goal_type: goalType.value,
        target_weight_kg: targetWeight.value === '' ? null : Number(targetWeight.value),
        weeks: Number(weeks.value),
      }),
    }))
    plan.value = data.plan
  } catch (e) {
    error.value = e.message
  } finally {
    generating.value = false
  }
}

async function regenerate() {
  if (!window.confirm('确定重新生成 7 天配餐吗？当前配餐会被替换，热量目标不变。')) return
  error.value = ''
  generating.value = true
  try {
    const data = await parseResponse(await apiFetch(`/api/health/plans/${plan.value.id}/regenerate`, {
      method: 'POST',
      body: '{}',
    }))
    plan.value = data.plan
  } catch (e) {
    error.value = e.message
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <div class="health-page">
    <RecipeDetail v-if="selectedId" :id="selectedId" :api="API" @back="selectedId = null" />
    <template v-else>
      <header v-reveal class="health-head">
        <div>
          <p class="eyebrow">健康</p>
          <h1>我的计划</h1>
          <p>按身体目标安排 {{ planDayCount || 7 }} 天早、午、晚三餐。</p>
        </div>
        <button v-if="plan" class="btn-tonal" :disabled="generating" @click="regenerate">
          {{ generating ? '生成中…' : '重新生成配餐' }}
        </button>
      </header>

      <p v-if="loading" class="hint">加载中…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>

      <section v-if="!loading && !error && !hasProfile" v-reveal class="profile-guide card">
        <h2>先填写身体档案</h2>
        <p>“我的计划”会按你的身高、体重和目标计算每天该吃多少。还没有你的身体档案，填好后再来生成计划。</p>
        <button class="btn-primary" @click="emit('go-profile')">去填写身体档案</button>
      </section>

      <form v-if="!loading && !error && hasProfile && !plan" v-reveal class="generate-card card" @submit.prevent="generate">
        <h2>生成计划</h2>
        <p>会先在“我的身体”读取档案，再计算目标并挑选菜谱。</p>
        <div class="generate-fields">
          <label>
            目标
            <select v-model="goalType"><option>减脂</option><option>增肌</option><option>保持</option></select>
          </label>
          <label>
            目标体重（kg，选填）
            <input v-model="targetWeight" type="number" step="0.1" min="30" max="200" />
          </label>
          <label>
            周数
            <input v-model="weeks" type="number" min="1" max="52" />
          </label>
        </div>
        <button class="btn-primary" type="submit" :disabled="generating">
          {{ generating ? '生成中…' : '生成 7 天配餐' }}
        </button>
      </form>

      <template v-if="hasProfile && plan">
        <section v-reveal class="plan-summary">
          <div class="plan-meta">
            <strong>{{ plan.goal_type }}</strong>
            <span>{{ planDateRange }}</span>
            <span class="status">{{ plan.status }}</span>
            <span v-if="plan.target_weight_kg">目标 {{ plan.target_weight_kg }} kg</span>
          </div>
          <div class="target-grid">
            <article class="target card accent"><span>每日热量</span><strong>{{ plan.daily_calories }}</strong><small>大卡</small></article>
            <article class="target card"><span>蛋白质</span><strong>{{ plan.protein_g }}</strong><small>克 / 日</small></article>
            <article class="target card"><span>碳水化合物</span><strong>{{ plan.carbs_g }}</strong><small>克 / 日</small></article>
            <article class="target card"><span>脂肪</span><strong>{{ plan.fat_g }}</strong><small>克 / 日</small></article>
          </div>
        </section>

        <section v-reveal class="meal-plan" :aria-label="`${planDayCount} 天配餐表`">
          <div class="plan-row plan-header">
            <span>日期</span><span>早餐</span><span>午餐</span><span>晚餐</span>
          </div>
          <div v-for="day in plan.days" :key="day.day_index" class="plan-row day-row">
            <div class="day-label">
              <strong>第 {{ day.day_index + 1 }} 天</strong>
              <span>{{ dateLabels[day.day_index] }}</span>
            </div>
            <div
              v-for="meal in day.meals"
              :key="meal.meal_type"
              class="meal-cell"
            >
              <button class="meal-open" @click="selectedId = meal.recipe_id">
                <span class="mobile-meal-type">{{ meal.meal_type }}</span>
                <strong>{{ meal.recipe_name }}</strong>
                <span v-if="meal.calories != null">约 {{ Math.round(meal.calories) }} 大卡</span>
                <span v-else class="no-nutrition">{{ meal.nutrition_note }}</span>
              </button>
              <div class="meal-want">
                <button
                  class="want-btn"
                  :disabled="['sending', 'sent'].includes(wantStates[meal.recipe_id]?.state)"
                  @click="sendWant(meal)"
                >
                  {{ wantStates[meal.recipe_id]?.state === 'sending' ? '发送中…'
                    : wantStates[meal.recipe_id]?.state === 'sent' ? '已发送' : '想吃' }}
                </button>
                <button
                  v-if="wantStates[meal.recipe_id]?.state === 'no-family'"
                  class="want-link"
                  @click="emit('go-family')"
                >去选家庭</button>
              </div>
              <p
                v-if="wantStates[meal.recipe_id]?.message"
                class="want-msg"
                :class="{ error: wantStates[meal.recipe_id]?.state === 'error' }"
              >{{ wantStates[meal.recipe_id].message }}</p>
            </div>
            <p class="day-foot">
              本日合计 {{ dayCalories(day) }} 大卡（目标 {{ plan.daily_calories }} 大卡）
            </p>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.health-page {
  max-width: 1080px;
  padding: 40px 0 24px;
}
.health-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20px;
  margin-bottom: 24px;
}
.eyebrow {
  color: var(--link);
  font-size: 13px;
  font-weight: 600;
  margin: 0 0 6px;
}
.health-head h1 {
  font-size: 32px;
  letter-spacing: -0.4px;
  margin: 0 0 8px;
}
.health-head p:last-child {
  color: var(--muted);
  margin: 0;
}
.hint {
  color: var(--muted);
}
.error {
  color: var(--danger);
  font-size: 14px;
}
.profile-guide {
  max-width: 720px;
  padding: 24px;
}
.profile-guide h2 {
  margin: 0 0 6px;
  font-size: 24px;
}
.profile-guide p {
  max-width: 560px;
  color: var(--muted);
  margin: 0 0 20px;
}
.generate-card {
  max-width: 720px;
  padding: 24px;
}
.generate-card h2 {
  margin: 0 0 6px;
  font-size: 24px;
}
.generate-card > p {
  color: var(--muted);
  margin: 0 0 20px;
}
.generate-fields {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 20px;
}
.generate-fields label {
  color: var(--muted);
  font-size: 13px;
}
input,
select {
  display: block;
  width: 100%;
  margin-top: 6px;
  padding: 11px 13px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 15px;
}
.plan-summary {
  margin-bottom: 24px;
}
.plan-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  color: var(--muted);
  font-size: 14px;
  margin-bottom: 14px;
}
.plan-meta strong {
  color: var(--ink);
  font-size: 20px;
}
.status {
  color: var(--link);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 2px 10px;
}
.target-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.target {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
}
.target span,
.target small {
  color: var(--muted);
  font-size: 13px;
}
.target strong {
  font-size: 28px;
  line-height: 1.2;
  margin: 6px 0 2px;
}
.target.accent {
  border-color: var(--link);
}
.target.accent strong {
  color: var(--link);
}
.meal-plan {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--card-bg);
  box-shadow: var(--shadow-card);
}
.plan-row {
  display: grid;
  grid-template-columns: 110px repeat(3, minmax(0, 1fr));
}
.plan-header {
  background: var(--bg-soft);
  color: var(--muted);
  font-size: 13px;
}
.plan-header span {
  padding: 11px 14px;
}
.day-row {
  border-top: 1px solid var(--line);
}
.day-label {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 14px;
  border-right: 1px solid var(--line);
}
.day-label strong {
  font-size: 14px;
}
.day-label span {
  color: var(--muted);
  font-size: 12px;
}
.meal-cell {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
  min-width: 0;
  min-height: 82px;
  padding: 12px 14px;
  border-right: 1px solid var(--line);
  text-align: left;
}
.meal-cell:last-of-type {
  border-right: none;
}
.meal-cell:hover {
  background: var(--bg-soft);
}
.meal-open {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.meal-open strong {
  font-size: 14px;
  line-height: 1.45;
}
.meal-open > span:not(.mobile-meal-type) {
  color: var(--muted);
  font-size: 12px;
}
.meal-want {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 2px;
}
.want-btn {
  min-height: 28px;
  padding: 3px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--card-bg);
  color: var(--link);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.want-btn:hover:not(:disabled) {
  border-color: var(--link);
}
.want-btn:disabled {
  opacity: 0.65;
  cursor: default;
}
.want-link {
  padding: 0;
  border: none;
  background: none;
  color: var(--link);
  font: inherit;
  font-size: 12px;
  text-decoration: underline;
  cursor: pointer;
}
.want-msg {
  margin: 0;
  color: var(--link);
  font-size: 12px;
  line-height: 1.5;
}
.want-msg.error {
  color: var(--danger);
}
.day-foot {
  grid-column: 1 / -1;
  margin: 0;
  padding: 8px 14px 10px;
  border-top: 1px dashed var(--line);
  color: var(--muted);
  font-size: 13px;
}
.meal-cell .no-nutrition {
  color: var(--muted);
}
.mobile-meal-type {
  display: none;
}
@media (max-width: 760px) {
  .target-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .generate-fields {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 640px) {
  .health-page {
    padding-top: 24px;
  }
  .health-head {
    flex-direction: column;
  }
  .plan-header {
    display: none;
  }
  .day-row {
    grid-template-columns: 1fr;
    padding: 12px;
  }
  .day-label {
    padding: 2px 4px 10px;
    border-right: none;
  }
  .meal-cell {
    min-height: 64px;
    border-right: none;
    border-top: 1px solid var(--line);
    padding: 10px 4px;
  }
  .mobile-meal-type {
    display: block;
    color: var(--link);
    font-size: 12px;
  }
}
</style>
