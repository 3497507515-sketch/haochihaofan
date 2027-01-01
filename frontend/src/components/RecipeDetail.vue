<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch, auth, IS_STATIC } from '../auth'
import { loadEngine } from '../localEngine'
import { navigateTo } from '../navigation'
import { favoriteIds, toggleFavorite } from '../userData'

const props = defineProps({
  id: { type: String, required: true },
  api: { type: String, required: true },
})
const emit = defineEmits(['back', 'require-login'])

const recipe = ref(null)
const loading = ref(true)
const error = ref('')
const servings = ref(1)
const servingOptions = [1, 2, 4]

const favorited = computed(() => recipe.value && favoriteIds.value.has(recipe.value.id))

async function toggleFav() {
  if (!auth.token) {
    emit('require-login')
    return
  }
  if (!recipe.value) return
  try {
    await toggleFavorite(recipe.value.id)
    if (recipe.value.favorited !== undefined) {
      recipe.value.favorited = favoriteIds.value.has(recipe.value.id)
    }
  } catch (e) {
    error.value = `操作失败：${e.message}`
  }
}

const wantState = ref('idle') // idle | sending | sent
const wantMessage = ref('')
const needFamily = ref(false)

const isVideo = computed(() => recipe.value?.source === 'cook')

onMounted(async () => {
  try {
    if (IS_STATIC) {
      const engine = await loadEngine()
      const found = engine.getRecipe(props.id)
      if (!found) throw new Error('HTTP 404')
      recipe.value = found
    } else {
      const res = await fetch(`${props.api}/api/recipes/${encodeURIComponent(props.id)}`, {
        headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {},
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      recipe.value = await res.json()
      if (recipe.value.favorited !== undefined) {
        const next = new Set(favoriteIds.value)
        if (recipe.value.favorited) next.add(recipe.value.id)
        else next.delete(recipe.value.id)
        favoriteIds.value = next
      }
    }
  } catch (e) {
    error.value = `加载失败：${e.message}`
  } finally {
    loading.value = false
  }
})

async function wantToEat() {
  wantMessage.value = ''
  needFamily.value = false
  if (!auth.token) {
    wantMessage.value = '请先登录，再加入一个家庭'
    return
  }
  wantState.value = 'sending'
  try {
    const mineRes = await apiFetch('/api/families/mine')
    const mine = await mineRes.json()
    const savedId = Number(localStorage.getItem('selected_family_id'))
    const family = mine.families.find(f => f.id === savedId) || mine.families[0]
    if (!family) {
      wantMessage.value = '你还没有加入任何家庭，先去家庭页创建或加入一个'
      needFamily.value = true
      wantState.value = 'idle'
      return
    }
    const res = await apiFetch(`/api/families/${family.id}/want-to-eat`, {
      method: 'POST',
      body: JSON.stringify({ recipe_id: recipe.value.id }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    wantState.value = 'sent'
    wantMessage.value = `已发给家人（${family.name}），去家庭页看看吧`
  } catch (e) {
    wantMessage.value = `发送失败：${e.message}`
    wantState.value = 'idle'
  }
}

function navigateToFamily() {
  navigateTo('family')
}

function scaled(amount) {
  if (amount === null || amount === undefined) return ''
  const v = amount * servings.value
  return Number.isInteger(v) ? v : Math.round(v * 100) / 100
}

function formatAmount(ing) {
  if (ing.amount_per_serving === null || ing.amount_per_serving === undefined) {
    return '适量'
  }
  return `${scaled(ing.amount_per_serving)}${ing.unit || ''}`
}

function difficultyText(d) {
  return d ? '★'.repeat(d) : '未知'
}

function isUnpriced(name) {
  return (recipe.value?.cost?.unpriced || []).includes(name)
}

const costTotal = computed(() => {
  if (!recipe.value?.cost) return 0
  return Math.round(recipe.value.cost.cost_per_serving * servings.value * 100) / 100
})

const allUnpriced = computed(() => {
  const cost = recipe.value?.cost
  return Boolean(cost && cost.unpriced.length && cost.cost_per_serving === 0)
})

function cleanStep(step) {
  return (step || '').replace(/`/g, '').replace(/\*\*/g, '')
}

function formatNutrient(value) {
  return value == null ? '暂无' : `${Math.round(value * 10) / 10} 克`
}
</script>

<template>
  <div class="detail">
    <button class="btn-back" @click="emit('back')">← 返回搜索结果</button>

    <p v-if="loading" class="hint">加载中…</p>
    <p v-else-if="error" class="hint error">{{ error }}</p>

    <template v-else-if="recipe">
      <header v-reveal class="head">
        <div class="title-row">
          <h1 class="detail-title">
            {{ recipe.name }}
            <span v-if="isVideo" class="video-badge">视频菜谱</span>
          </h1>
          <button class="fav-btn" :class="{ on: favorited }"
                  :aria-label="favorited ? '取消收藏' : '收藏'"
                  @click="toggleFav">
            {{ favorited ? '♥' : '♡' }}
          </button>
        </div>
        <p class="meta">
          <span>{{ recipe.category }}</span>
          <span>{{ recipe.cuisine }}</span>
          <span class="difficulty">难度 {{ difficultyText(recipe.difficulty) }}</span>
          <span v-if="recipe.time_minutes">{{ recipe.time_minutes }} 分钟</span>
          <span v-if="recipe.calories">{{ recipe.calories }} 大卡</span>
        </p>
        <div v-if="!IS_STATIC" class="want-row">
          <button class="btn-want" :disabled="wantState === 'sending' || wantState === 'sent'"
                  @click="wantToEat">
            {{ wantState === 'sent' ? '已发给家人' : '我要吃这个' }}
          </button>
          <span v-if="wantMessage" class="want-msg">
            {{ wantMessage }}
            <button v-if="needFamily" class="want-family-link" @click="navigateToFamily">
              去家庭页
            </button>
          </span>
        </div>
      </header>

      <section v-reveal class="block nutrition-block">
        <h2>营养成分</h2>
        <div v-if="recipe.nutrition" class="nutrition-grid">
          <div><span>热量</span><strong>{{ recipe.nutrition.calories == null ? '暂无' : `${Math.round(recipe.nutrition.calories)} 大卡` }}</strong></div>
          <div><span>蛋白质</span><strong>{{ formatNutrient(recipe.nutrition.protein_g) }}</strong></div>
          <div><span>碳水化合物</span><strong>{{ formatNutrient(recipe.nutrition.carbs_g) }}</strong></div>
          <div><span>脂肪</span><strong>{{ formatNutrient(recipe.nutrition.fat_g) }}</strong></div>
        </div>
        <p v-else class="video-note">暂无营养数据</p>
      </section>

      <section v-reveal class="block">
        <div class="block-title">
          <h2>{{ isVideo ? '食材' : '食材（每份用量）' }}</h2>
          <div v-if="!isVideo" class="servings">
            <button
              v-for="n in servingOptions"
              :key="n"
              :class="{ active: servings === n }"
              @click="servings = n"
            >
              {{ n }} 份
            </button>
          </div>
        </div>
        <p v-if="isVideo" class="video-note">视频菜谱暂无用量，无法估算成本</p>
        <div v-else-if="recipe.cost" v-reveal class="cost-box glass">
          <p v-if="allUnpriced" class="cost-line">暂无法估算成本</p>
          <p v-else class="cost-line">
            预计成本 <b>{{ recipe.cost.cost_per_serving.toFixed(2) }}</b> 元/份（{{ servings }} 份共
            <b>{{ costTotal.toFixed(2) }}</b> 元）
          </p>
          <p v-if="!allUnpriced && recipe.cost.unpriced.length" class="cost-note partial">
            其中 {{ recipe.cost.unpriced.length }} 种食材未计价，成本为已计价部分合计
          </p>
          <p class="cost-note">按基准价估算，仅供参考，价格日期：{{ recipe.cost.as_of }}</p>
        </div>
        <table class="ing-table">
          <thead>
            <tr v-if="isVideo"><th>食材</th><th>备注</th><th>挑法</th></tr>
            <tr v-else><th>食材</th><th>用量（{{ servings }} 份）</th><th>备注</th><th>挑法</th></tr>
          </thead>
          <tbody>
            <tr v-for="ing in recipe.ingredients" :key="ing.name">
              <td>{{ ing.name }}</td>
              <td v-if="!isVideo">
                {{ formatAmount(ing) }}
                <span v-if="isUnpriced(ing.name)" class="unpriced-tag">未计价</span>
              </td>
              <td>
                <span v-if="ing.optional" class="tag">可选</span>
                <span v-if="ing.is_main" class="tag main">主料</span>
              </td>
              <td class="tip-cell">{{ cleanStep(recipe.pick_tips[ing.name] || '') }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-reveal class="block">
        <h2>步骤</h2>
        <template v-if="isVideo">
          <p class="video-note">暂无文字步骤，请看视频。</p>
          <p v-if="recipe.video_url">
            <a class="video-link" :href="recipe.video_url" target="_blank" rel="noopener">
              去 B 站看视频教程 →
            </a>
          </p>
          <p v-else-if="recipe.source_url">
            <a class="video-link" :href="recipe.source_url" target="_blank" rel="noopener">
              去原网站看做法 →
            </a>
          </p>
        </template>
        <ol v-else class="steps">
          <li v-for="(step, i) in recipe.steps" :key="i">{{ cleanStep(step) }}</li>
        </ol>
      </section>

      <section v-if="recipe.tips.length" v-reveal class="block">
        <h2>小贴士</h2>
        <ul class="tips">
          <li v-for="(tip, i) in recipe.tips" :key="i">{{ cleanStep(tip) }}</li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.detail {
  max-width: 760px;
  margin: 0 auto;
  padding-top: 40px;
}
.btn-back {
  background: none;
  border: none;
  color: var(--link);
  font-size: 15px;
  cursor: pointer;
  padding: 0;
  margin-bottom: 22px;
  min-height: 44px;
}
.hint {
  color: var(--muted);
  text-align: center;
}
.error {
  color: var(--danger);
}
.detail-title {
  font-size: 28px;
  line-height: 1.15;
  letter-spacing: -0.4px;
  margin: 0 0 10px;
}
.title-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.fav-btn {
  flex: 0 0 auto;
  background: none;
  border: none;
  font-size: 28px;
  line-height: 1;
  color: var(--muted);
  cursor: pointer;
  padding: 4px 6px;
  min-height: 44px;
  transition: color 0.15s ease, transform 0.15s ease;
}
.fav-btn:hover {
  color: var(--link);
}
.fav-btn.on {
  color: var(--link);
}
.fav-btn:active {
  transform: scale(0.9);
}
.video-badge {
  display: inline-block;
  vertical-align: middle;
  font-size: 13px;
  color: var(--ink);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 3px 12px;
  margin-left: 10px;
  font-weight: 500;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  color: var(--muted);
  margin: 0 0 18px;
}
.difficulty {
  color: var(--ink);
  font-weight: 500;
}
.want-row {
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 0 0 28px;
}
.btn-want {
  padding: 12px 28px;
  background: var(--link);
  color: #fff;
  border: none;
  border-radius: var(--radius-pill);
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.2s ease, transform 0.15s ease;
}
.btn-want:hover {
  background: var(--link-hover);
}
.btn-want:active {
  transform: scale(0.98);
}
.btn-want:disabled {
  opacity: 0.55;
  cursor: default;
}
.want-msg {
  color: var(--muted);
  font-size: 14px;
}
.want-family-link {
  background: none;
  border: none;
  color: var(--link);
  font: inherit;
  cursor: pointer;
  padding: 0;
  margin-left: 4px;
  text-decoration: underline;
}
.block {
  margin-bottom: 48px;
}
.block-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.block h2 {
  font-size: 28px;
  letter-spacing: -0.3px;
  margin: 0 0 16px;
}
.block-title h2 {
  margin-bottom: 16px;
}
.nutrition-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.nutrition-grid > div {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--card-bg);
}
.nutrition-grid span {
  color: var(--muted);
  font-size: 12px;
}
.nutrition-grid strong {
  font-size: 17px;
}
.servings {
  display: inline-flex;
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 3px;
  margin-bottom: 16px;
}
.servings button {
  border: none;
  background: transparent;
  color: var(--muted);
  padding: 6px 18px;
  border-radius: var(--radius-pill);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.2s ease, color 0.2s ease;
}
.servings button.active {
  background: var(--card-bg);
  color: var(--ink);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12);
}
.video-note {
  color: var(--muted);
  font-size: 15px;
}
.video-link {
  color: var(--link);
  font-weight: 500;
}
.cost-box {
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
  padding: 14px 18px;
  margin-bottom: 14px;
}
.cost-line {
  margin: 0;
  font-size: 15px;
}
.cost-line b {
  color: var(--ink);
}
.cost-note {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: 12px;
}
.cost-note.partial {
  color: var(--ink);
  font-size: 13px;
}
.unpriced-tag {
  font-size: 12px;
  color: var(--muted);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 1px 8px;
  margin-left: 6px;
  white-space: nowrap;
}
.ing-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  overflow: hidden;
  background: var(--card-bg);
}
.ing-table th,
.ing-table td {
  padding: 11px 14px;
  text-align: left;
  font-size: 14px;
  border-bottom: 1px solid var(--line);
}
.ing-table th {
  background: var(--bg-soft);
  color: var(--muted);
  font-weight: 500;
}
.ing-table tr:last-child td {
  border-bottom: none;
}
.tag {
  font-size: 12px;
  color: var(--muted);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 1px 8px;
  margin-right: 4px;
}
.tag.main {
  color: var(--ink);
  font-weight: 500;
}
.tip-cell {
  color: var(--muted);
  font-size: 13px;
  max-width: 260px;
}
.steps li {
  margin-bottom: 12px;
  line-height: 1.7;
}
.tips li {
  margin-bottom: 8px;
  color: var(--muted);
  line-height: 1.6;
}
@media (max-width: 640px) {
  .detail {
    padding-top: 28px;
  }
  .detail-title {
    font-size: 28px;
  }
  .nutrition-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .ing-table th,
  .ing-table td {
    padding: 9px 10px;
    font-size: 13px;
  }
  .tip-cell {
    max-width: 150px;
  }
}
</style>
