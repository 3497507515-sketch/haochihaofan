<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiFetch } from '../auth'

const form = reactive({
  sex: '男',
  birth_year: '',
  height_cm: '',
  weight_kg: '',
  activity_level: '久坐',
  body_fat_pct: '',
  waist_cm: '',
  goal: '减脂',
  target_weight_kg: '',
  target_date: '',
})
const calc = ref(null)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const notice = ref('')

const records = ref([])
const weightInput = ref('')
const savingRecord = ref(false)
const recordError = ref('')
const recordNotice = ref('')

function localToday() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const date = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${date}`
}

const todayDate = localToday()
const weightDate = ref(todayDate)
const latestRecord = computed(() => records.value[0] || null)

function formatChange(value) {
  if (value == null) return ''
  if (value === 0) return '0kg'
  return `${value > 0 ? '+' : ''}${value}kg`
}

function weightText(value) {
  return value == null ? '—' : Number(value).toFixed(1)
}

const chart = computed(() => {
  const points = [...records.value].reverse()
  if (!points.length) return null
  const width = 640
  const height = 220
  const left = 46
  const right = 18
  const top = 20
  const bottom = 34
  const innerWidth = width - left - right
  const innerHeight = height - top - bottom
  const values = points.map(p => Number(p.weight_kg))
  let min = Math.min(...values)
  let max = Math.max(...values)
  if (min === max) {
    min -= 0.5
    max += 0.5
  }
  const span = max - min
  const coords = points.map((point, index) => ({
    x: points.length === 1
      ? left + innerWidth / 2
      : left + (index * innerWidth) / (points.length - 1),
    y: top + ((max - Number(point.weight_kg)) / span) * innerHeight,
    date: point.date,
    weight: Number(point.weight_kg),
  }))
  const line = coords.map(c => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ')
  const area = `${coords[0].x.toFixed(1)},${(top + innerHeight).toFixed(1)} ${line} `
    + `${coords[coords.length - 1].x.toFixed(1)},${(top + innerHeight).toFixed(1)}`
  const grid = [0, 0.5, 1].map(ratio => ({
    y: top + ratio * innerHeight,
    label: (max - ratio * span).toFixed(1),
  }))
  return { width, height, left, right, top, bottom, innerHeight, coords, line, area, grid }
})

function fillForm(profile) {
  if (!profile) return
  for (const key of Object.keys(form)) {
    form[key] = profile[key] ?? ''
  }
}

async function loadCalc() {
  const res = await apiFetch('/api/health/calc')
  const data = await res.json()
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
  calc.value = data
}

async function loadProfile() {
  try {
    const res = await apiFetch('/api/health/profile')
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    fillForm(data.profile)
    if (data.profile) await loadCalc()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function loadRecords() {
  try {
    const res = await apiFetch('/api/health/records?days=30')
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    records.value = data.records
  } catch (e) {
    recordError.value = e.message
  }
}

onMounted(() => {
  loadProfile()
  loadRecords()
})

async function saveRecord() {
  recordError.value = ''
  recordNotice.value = ''
  if (weightInput.value === '') {
    recordError.value = '请填写体重'
    return
  }
  if (!weightDate.value) {
    recordError.value = '请选择日期'
    return
  }
  if (weightDate.value > todayDate) {
    recordError.value = '不能选择未来日期'
    return
  }
  const weight = Number(weightInput.value)
  if (!Number.isFinite(weight) || weight < 30 || weight > 200) {
    recordError.value = '体重需在 30-200kg 之间'
    return
  }
  savingRecord.value = true
  try {
    const res = await apiFetch('/api/health/records', {
      method: 'POST',
      body: JSON.stringify({ date: weightDate.value, weight_kg: weight }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    weightInput.value = ''
    await loadRecords()
    recordNotice.value = '体重已保存'
  } catch (e) {
    recordError.value = e.message
  } finally {
    savingRecord.value = false
  }
}

function validate() {
  if (!form.birth_year || !form.height_cm || !form.weight_kg) return '请填写出生年份、身高和体重'
  const age = new Date().getFullYear() - Number(form.birth_year)
  if (age < 10 || age > 100) return '年龄需在 10-100 岁之间'
  if (Number(form.height_cm) < 100 || Number(form.height_cm) > 220) return '身高需在 100-220cm 之间'
  if (Number(form.weight_kg) < 30 || Number(form.weight_kg) > 200) return '体重需在 30-200kg 之间'
  return ''
}

async function save() {
  error.value = ''
  notice.value = ''
  const validationError = validate()
  if (validationError) {
    error.value = validationError
    return
  }
  saving.value = true
  try {
    const payload = {
      ...form,
      birth_year: Number(form.birth_year),
      height_cm: Number(form.height_cm),
      weight_kg: Number(form.weight_kg),
      body_fat_pct: form.body_fat_pct === '' ? null : Number(form.body_fat_pct),
      waist_cm: form.waist_cm === '' ? null : Number(form.waist_cm),
      target_weight_kg: form.target_weight_kg === '' ? null : Number(form.target_weight_kg),
      target_date: form.target_date || null,
    }
    const res = await apiFetch('/api/health/profile', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    fillForm(data.profile)
    await loadCalc()
    await loadRecords()
    notice.value = '身体档案已保存'
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="health-page">
    <header v-reveal class="health-head">
      <p class="eyebrow">健康</p>
      <h1>我的身体</h1>
      <p>记录身体数据，计算每日热量和三大营养素目标。</p>
    </header>

    <p v-if="loading" class="hint">加载中…</p>
    <template v-else>
      <form v-reveal class="profile-form card" @submit.prevent="save">
        <label>
          性别
          <select v-model="form.sex"><option>男</option><option>女</option></select>
        </label>
        <label>
          出生年份
          <input v-model="form.birth_year" type="number" placeholder="如 2001" />
        </label>
        <label>
          身高（cm）
          <input v-model="form.height_cm" type="number" step="0.1" placeholder="100-220" />
        </label>
        <label>
          体重（kg）
          <input v-model="form.weight_kg" type="number" step="0.1" placeholder="30-200" />
        </label>
        <label>
          活动量
          <select v-model="form.activity_level">
            <option>久坐</option><option>轻度</option><option>中度</option><option>高度</option>
          </select>
        </label>
        <label>
          体脂率（%，选填）
          <input v-model="form.body_fat_pct" type="number" step="0.1" placeholder="不填也可以" />
        </label>
        <label>
          腰围（cm，选填）
          <input v-model="form.waist_cm" type="number" step="0.1" placeholder="不填也可以" />
        </label>
        <label>
          目标
          <select v-model="form.goal"><option>减脂</option><option>增肌</option><option>保持</option></select>
        </label>
        <label>
          目标体重（kg，选填）
          <input v-model="form.target_weight_kg" type="number" step="0.1" />
        </label>
        <label>
          目标日期（选填）
          <input v-model="form.target_date" type="date" />
        </label>
        <div class="form-actions">
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <p v-if="notice" class="success" role="status">{{ notice }}</p>
          <button class="btn-primary" type="submit" :disabled="saving">
            {{ saving ? '保存中…' : '保存并计算' }}
          </button>
        </div>
      </form>

      <section v-reveal class="weight-section">
        <div class="weight-title">
          <h2>体重记录</h2>
          <span>最近 30 天</span>
        </div>
        <div class="weight-grid">
          <form class="weight-form card" @submit.prevent="saveRecord">
            <h3>记录体重</h3>
            <label>
              日期
              <input v-model="weightDate" type="date" :max="todayDate" />
            </label>
            <label>
              体重（kg）
              <input
                v-model="weightInput"
                type="number"
                step="0.1"
                min="30"
                max="200"
                placeholder="如 70.0"
              />
            </label>
            <p v-if="recordError" class="error" role="alert">{{ recordError }}</p>
            <p v-if="recordNotice" class="success" role="status">{{ recordNotice }}</p>
            <button class="btn-primary" type="submit" :disabled="savingRecord">
              {{ savingRecord ? '保存中…' : '保存体重' }}
            </button>
          </form>

          <div class="chart-card card">
            <div class="latest-row">
              <div class="latest-weight">
                <span>最新体重</span>
                <div>
                  <strong>{{ latestRecord ? weightText(latestRecord.weight_kg) : '—' }}</strong>
                  <small>kg</small>
                </div>
              </div>
              <span
                v-if="latestRecord"
                class="change"
                :class="{ down: latestRecord.change_kg < 0, up: latestRecord.change_kg > 0 }"
              >{{ latestRecord.change_kg == null ? '首次记录' : `较上次 ${formatChange(latestRecord.change_kg)}` }}</span>
              <span v-else class="change">暂无记录</span>
            </div>
            <div v-if="chart" class="chart-wrap">
              <svg
                class="chart"
                :viewBox="`0 0 ${chart.width} ${chart.height}`"
                role="img"
                aria-label="最近 30 天体重折线图"
              >
                <line
                  v-for="(g, index) in chart.grid"
                  :key="`grid-${index}`"
                  :x1="chart.left"
                  :x2="chart.width - chart.right"
                  :y1="g.y"
                  :y2="g.y"
                  class="chart-grid"
                />
                <text
                  v-for="(g, index) in chart.grid"
                  :key="`grid-label-${index}`"
                  :x="chart.left - 8"
                  :y="g.y + 4"
                  text-anchor="end"
                >{{ g.label }}</text>
                <polygon :points="chart.area" class="chart-area" />
                <polyline :points="chart.line" class="chart-line" />
                <circle
                  v-for="(point, index) in chart.coords"
                  :key="`dot-${index}`"
                  :cx="point.x"
                  :cy="point.y"
                  r="4"
                  class="chart-dot"
                >
                  <title>{{ point.date }} {{ weightText(point.weight) }}kg</title>
                </circle>
                <template v-if="chart.coords.length > 1">
                  <text
                    :x="chart.coords[0].x"
                    :y="chart.height - 10"
                    text-anchor="start"
                  >{{ chart.coords[0].date.slice(5) }}</text>
                  <text
                    :x="chart.coords[chart.coords.length - 1].x"
                    :y="chart.height - 10"
                    text-anchor="end"
                  >{{ chart.coords[chart.coords.length - 1].date.slice(5) }}</text>
                </template>
                <text
                  v-else
                  :x="chart.coords[0].x"
                  :y="chart.height - 10"
                  text-anchor="middle"
                >{{ chart.coords[0].date.slice(5) }}</text>
              </svg>
            </div>
            <p v-else class="hint">还没有体重记录，先记录今天的体重吧。</p>
          </div>
        </div>

        <div v-if="records.length" class="history-card card">
          <h3>历史记录</h3>
          <ul class="history-list">
            <li v-for="record in records" :key="record.id">
              <span class="history-date">{{ record.date }}</span>
              <strong>{{ weightText(record.weight_kg) }} kg</strong>
              <span
                class="history-change"
                :class="{ down: record.change_kg < 0, up: record.change_kg > 0 }"
              >{{ record.change_kg == null ? '首次记录' : formatChange(record.change_kg) }}</span>
            </li>
          </ul>
        </div>
      </section>

      <section v-if="calc" v-reveal class="metrics-section">
        <h2>每日目标</h2>
        <p v-if="calc.adjustment_note" class="adjustment">{{ calc.adjustment_note }}</p>
        <div class="metric-grid">
          <article class="metric card">
            <span>BMI</span><strong>{{ calc.bmi }}</strong><small>{{ calc.bmi_category }}</small>
          </article>
          <article class="metric card">
            <span>基础代谢 BMR</span><strong>{{ calc.bmr }}</strong><small>大卡 / 日</small>
          </article>
          <article class="metric card">
            <span>每日消耗 TDEE</span><strong>{{ calc.tdee }}</strong><small>大卡 / 日</small>
          </article>
          <article class="metric card accent">
            <span>目标热量</span><strong>{{ calc.target_calories }}</strong><small>大卡 / 日</small>
          </article>
          <article class="metric card">
            <span>蛋白质</span><strong>{{ calc.protein_g }}</strong><small>克 / 日</small>
          </article>
          <article class="metric card">
            <span>碳水化合物</span><strong>{{ calc.carbs_g }}</strong><small>克 / 日</small>
          </article>
          <article class="metric card">
            <span>脂肪</span><strong>{{ calc.fat_g }}</strong><small>克 / 日</small>
          </article>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.health-page {
  max-width: 960px;
  padding: 40px 0 24px;
}
.health-head {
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
.profile-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
  padding: 24px;
}
.profile-form label {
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
input:focus,
select:focus {
  outline: none;
  border-color: var(--link);
  box-shadow: 0 0 0 4px rgba(0, 113, 227, 0.15);
}
.form-actions {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 4px;
}
.form-actions .btn-primary {
  margin-left: auto;
}
.error,
.success {
  font-size: 14px;
  margin: 0;
}
.error {
  color: var(--danger);
}
.success {
  color: var(--link);
}
.weight-section {
  margin-top: 32px;
}
.weight-title {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.weight-title h2 {
  font-size: 24px;
  margin: 0;
}
.weight-title > span {
  color: var(--muted);
  font-size: 13px;
}
.weight-grid {
  display: grid;
  grid-template-columns: minmax(0, 300px) minmax(0, 1fr);
  gap: 16px;
}
.weight-form {
  padding: 20px;
}
.weight-form h3 {
  font-size: 19px;
  margin: 0;
}
.weight-date {
  color: var(--muted);
  font-size: 13px;
  margin: 4px 0 14px;
}
.weight-form label {
  color: var(--muted);
  font-size: 13px;
}
.weight-form label + label {
  display: block;
  margin-top: 12px;
}
.weight-form .btn-primary {
  width: 100%;
  margin-top: 4px;
}
.weight-form .error,
.weight-form .success {
  margin: 8px 0 10px;
}
.chart-card {
  min-width: 0;
  padding: 18px 20px;
}
.latest-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.latest-weight > span {
  color: var(--muted);
  font-size: 13px;
}
.latest-weight div {
  display: flex;
  align-items: baseline;
  gap: 5px;
}
.latest-weight strong {
  font-size: 30px;
  line-height: 1.2;
}
.latest-weight small {
  color: var(--muted);
  font-size: 13px;
}
.change {
  color: var(--muted);
  font-size: 14px;
  padding-bottom: 4px;
}
.change.down,
.history-change.down {
  color: var(--link);
}
.change.up,
.history-change.up {
  color: var(--danger);
}
.chart-wrap {
  width: 100%;
}
.chart {
  display: block;
  width: 100%;
  height: auto;
}
.chart-grid {
  stroke: var(--line);
  stroke-width: 1;
}
.chart text {
  fill: var(--muted);
  font-size: 12px;
}
.chart-area {
  fill: rgba(0, 113, 227, 0.1);
}
.chart-line {
  fill: none;
  stroke: var(--link);
  stroke-width: 2.5;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.chart-dot {
  fill: var(--link);
  stroke: var(--card-bg);
  stroke-width: 2;
}
.history-card {
  margin-top: 16px;
  padding: 18px 22px;
}
.history-card h3 {
  font-size: 18px;
  margin: 0 0 10px;
}
.history-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 24px;
}
.history-list li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: baseline;
  gap: 12px;
  padding: 9px 0;
  border-top: 1px solid var(--line);
  font-size: 14px;
}
.history-list li:nth-child(-n + 2) {
  border-top: none;
}
.history-date {
  color: var(--muted);
}
.history-change {
  color: var(--muted);
  font-size: 13px;
  min-width: 64px;
  text-align: right;
}
.metrics-section {
  margin-top: 32px;
}
.metrics-section h2 {
  font-size: 24px;
  margin: 0 0 14px;
}
.adjustment {
  color: var(--muted);
  font-size: 13px;
  margin: -6px 0 12px;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.metric {
  padding: 18px;
  display: flex;
  flex-direction: column;
  min-height: 126px;
}
.metric span,
.metric small {
  color: var(--muted);
  font-size: 13px;
}
.metric strong {
  font-size: 30px;
  line-height: 1.2;
  margin: 8px 0 4px;
}
.metric.accent {
  border-color: var(--link);
}
.metric.accent strong {
  color: var(--link);
}
@media (max-width: 800px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .weight-grid {
    grid-template-columns: 1fr;
  }
  .history-list {
    grid-template-columns: 1fr;
  }
  .history-list li:nth-child(2) {
    border-top: 1px solid var(--line);
  }
}
@media (max-width: 560px) {
  .health-page {
    padding-top: 24px;
  }
  .profile-form {
    grid-template-columns: 1fr;
    padding: 18px;
  }
  .form-actions .btn-primary {
    width: 100%;
    margin-left: 0;
  }
}
</style>
