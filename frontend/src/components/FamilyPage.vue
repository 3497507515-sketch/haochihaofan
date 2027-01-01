<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch, auth } from '../auth'

const emit = defineEmits(['go-plan'])

const families = ref([])
const joinCode = ref('')
const familyName = ref('')
const error = ref('')
const notice = ref('')
const loading = ref(false)

const activeFamily = computed(() => {
  const picked = families.value.find(f => f.id === selectedFamilyId.value)
  return picked || families.value[0] || null
})
const isCreator = computed(() =>
  activeFamily.value && activeFamily.value.my_role === 'creator')

const selectedFamilyId = ref(Number(localStorage.getItem('selected_family_id')) || null)

function setSelectedFamily(id) {
  selectedFamilyId.value = id
  if (id) localStorage.setItem('selected_family_id', String(id))
  else localStorage.removeItem('selected_family_id')
}

function switchFamily() {
  setSelectedFamily(selectedFamilyId.value)
  shopping.value = null
  loadWantItems()
  loadWeek()
}

// 我想吃
const wantItems = ref([])
const wantError = ref('')
const deadlineDrafts = ref({})

// 菜单
const weekStart = ref(startOfWeek(new Date()))
const days = ref([])
const menuError = ref('')
const scheduleDrafts = ref({})

// 采购清单
const shoppingDate = ref('')
const shopping = ref(null)
const shoppingError = ref('')

function startOfWeek(d) {
  const x = new Date(d)
  const day = (x.getDay() + 6) % 7
  x.setDate(x.getDate() - day)
  return x
}

function fmtDate(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function shiftWeek(n) {
  const d = new Date(weekStart.value)
  d.setDate(d.getDate() + n * 7)
  weekStart.value = d
  loadWeek()
}

async function loadFamilies() {
  error.value = ''
  try {
    const res = await apiFetch('/api/families/mine')
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    families.value = data.families
    if (!families.value.find(f => f.id === selectedFamilyId.value)) {
      setSelectedFamily(families.value[0]?.id ?? null)
    }
    if (activeFamily.value) {
      await Promise.all([loadWantItems(), loadWeek()])
    }
  } catch (e) {
    error.value = `加载家庭失败：${e.message}`
  }
}

async function createFamily() {
  error.value = ''
  notice.value = ''
  loading.value = true
  try {
    const res = await apiFetch('/api/families', {
      method: 'POST',
      body: JSON.stringify({ name: familyName.value.trim() || null }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    notice.value = `家庭「${data.family.name}」创建成功！邀请码：${data.family.invite_code}（发给家人加入）`
    familyName.value = ''
    await loadFamilies()
  } catch (e) {
    error.value = `创建失败：${e.message}`
  } finally {
    loading.value = false
  }
}

async function joinFamily() {
  error.value = ''
  notice.value = ''
  if (!joinCode.value.trim()) {
    error.value = '请输入邀请码'
    return
  }
  loading.value = true
  try {
    const res = await apiFetch('/api/families/join', {
      method: 'POST',
      body: JSON.stringify({ invite_code: joinCode.value.trim() }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    notice.value = '加入成功！'
    joinCode.value = ''
    await loadFamilies()
  } catch (e) {
    error.value = `加入失败：${e.message}`
  } finally {
    loading.value = false
  }
}

async function removeMember(familyId, member) {
  error.value = ''
  notice.value = ''
  if (!confirm(`确定把 ${member.username} 移出家庭吗？`)) return
  try {
    const res = await apiFetch(`/api/families/${familyId}/members/${member.user_id}`, {
      method: 'DELETE',
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    notice.value = `已移除 ${member.username}`
    await loadFamilies()
  } catch (e) {
    error.value = `移除失败：${e.message}`
  }
}

// ---------- 我想吃 ----------

async function loadWantItems() {
  wantError.value = ''
  if (!activeFamily.value) return
  try {
    const res = await apiFetch(`/api/families/${activeFamily.value.id}/want-to-eat`)
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    wantItems.value = data.items
    const drafts = { ...deadlineDrafts.value }
    for (const item of data.items) {
      if (!drafts[item.id] && item.deadline) {
        drafts[item.id] = item.deadline.replace(' ', 'T').slice(0, 16)
      }
    }
    deadlineDrafts.value = drafts
  } catch (e) {
    wantError.value = `加载失败：${e.message}`
  }
}

async function vote(item) {
  wantError.value = ''
  try {
    const path = `/api/families/${activeFamily.value.id}/want-to-eat/${item.id}/vote`
    const res = await apiFetch(item.my_voted ? `${path}/cancel` : path, { method: 'POST' })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    await loadWantItems()
  } catch (e) {
    wantError.value = e.message
  }
}

async function saveDeadline(item) {
  wantError.value = ''
  const draft = deadlineDrafts.value[item.id]
  if (!draft) return
  try {
    const res = await apiFetch(
      `/api/families/${activeFamily.value.id}/want-to-eat/${item.id}/deadline`,
      { method: 'POST', body: JSON.stringify({ deadline: draft.replace('T', ' ') }) },
    )
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    await loadWantItems()
  } catch (e) {
    wantError.value = e.message
  }
}

function fmtCnDate(d) {
  const [, m, dd] = d.split('-')
  return `${Number(m)}月${Number(dd)}日`
}

function canDelete(item) {
  return item.user_id === auth.user?.id || isCreator.value
}

async function deleteWant(item) {
  wantError.value = ''
  let msg = `确定删除《${item.recipe_name}》吗？已投的 ${item.vote_count} 票会一起删除。`
  if (item.scheduled_dates?.length) {
    msg += `这道菜已排到${item.scheduled_dates.map(fmtCnDate).join('、')}，删除后排期也会取消。`
  }
  if (!confirm(msg)) return
  try {
    const res = await apiFetch(
      `/api/families/${activeFamily.value.id}/want-to-eat/${item.id}`,
      { method: 'DELETE' },
    )
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    await loadWantItems()
    await loadWeek()
    if (shoppingDate.value) await loadShopping(shoppingDate.value)
  } catch (e) {
    wantError.value = `删除失败：${e.message}`
  }
}

// ---------- 一周菜单 ----------

async function loadWeek() {
  menuError.value = ''
  if (!activeFamily.value) return
  try {
    const res = await apiFetch(
      `/api/families/${activeFamily.value.id}/menu?week=${fmtDate(weekStart.value)}`)
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    days.value = data.days
  } catch (e) {
    menuError.value = `加载菜单失败：${e.message}`
  }
}

async function scheduleItem(dayDate) {
  menuError.value = ''
  const itemId = Number(scheduleDrafts.value[dayDate])
  if (!itemId) {
    menuError.value = '先选一道“我想吃”的菜'
    return
  }
  try {
    const res = await apiFetch(`/api/families/${activeFamily.value.id}/menu`, {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId, date: dayDate }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    scheduleDrafts.value[dayDate] = ''
    await loadWeek()
  } catch (e) {
    menuError.value = e.message
  }
}

async function cancelMenu(menuId) {
  menuError.value = ''
  try {
    const res = await apiFetch(`/api/families/${activeFamily.value.id}/menu/${menuId}`,
      { method: 'DELETE' })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    await loadWeek()
  } catch (e) {
    menuError.value = e.message
  }
}

// ---------- 采购清单 ----------

async function loadShopping(date) {
  shoppingError.value = ''
  shopping.value = null
  if (!activeFamily.value) return
  try {
    const res = await apiFetch(
      `/api/families/${activeFamily.value.id}/shopping-list?date=${date}`)
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    shoppingDate.value = date
    shopping.value = data
  } catch (e) {
    shoppingError.value = `加载采购清单失败：${e.message}`
  }
}

onMounted(loadFamilies)
</script>

<template>
  <section class="family-box">
    <div class="page-head">
      <h1 v-reveal class="page-title">我的家庭</h1>
      <button class="btn-tonal" @click="emit('go-plan')">我的健康计划</button>
    </div>

    <div class="actions glass-card">
      <div class="create">
        <input v-model="familyName" placeholder="家庭名（选填）" maxlength="20"
               aria-label="家庭名（选填）" />
        <button class="btn-primary" :disabled="loading" @click="createFamily">创建家庭</button>
      </div>
      <div class="join">
        <input
          v-model="joinCode"
          placeholder="输入 6 位邀请码"
          maxlength="6"
          aria-label="邀请码"
          @keyup.enter="joinFamily"
        />
        <button class="btn-tonal" :disabled="loading" @click="joinFamily">加入家庭</button>
      </div>
    </div>

    <p v-if="notice" class="notice">{{ notice }}</p>
    <p v-if="error" class="error">{{ error }}</p>

    <div v-if="families.length > 1" class="family-switch">
      当前查看：
      <select v-model="selectedFamilyId" @change="switchFamily" aria-label="当前查看的家庭">
        <option v-for="f in families" :key="f.id" :value="f.id">
          {{ f.name }}（ID {{ f.id }}）
        </option>
      </select>
    </div>

    <article v-for="(f, index) in families" v-reveal="index" :key="f.id" class="family-card card">
      <header>
        <h3>{{ f.name }}<span class="family-id">ID {{ f.id }}</span></h3>
        <span class="code">邀请码：<b>{{ f.invite_code }}</b></span>
      </header>
      <ul class="members">
        <li v-for="m in f.members" :key="m.user_id">
          <span class="name">
            {{ m.username }}
            <span v-if="m.role === 'creator'" class="tag creator">创建者</span>
            <span v-else class="tag">成员</span>
          </span>
          <button
            v-if="f.my_role === 'creator' && m.user_id !== f.creator_id"
            class="btn-remove"
            @click="removeMember(f.id, m)"
          >
            移除
          </button>
        </li>
      </ul>
    </article>

    <p v-if="!families.length" class="empty">
      还没有加入任何家庭。创建一个，或者用邀请码加入家人的家庭。
    </p>

    <template v-if="activeFamily">
      <section class="panel card">
        <h2 v-reveal>我想吃</h2>
        <p v-if="wantError" class="error">{{ wantError }}</p>
        <ul v-if="wantItems.length" class="want-list">
          <li v-for="(item, index) in wantItems" v-reveal="index" :key="item.id" class="want-item">
            <div class="want-main">
              <span class="dish">{{ item.recipe_name }}</span>
              <span class="who">发起人：{{ item.username }}</span>
              <span class="votes">{{ item.vote_count }} 票</span>
              <span class="deadline">截止：{{ item.deadline }}（默认 24 小时后截止）</span>
              <span v-if="!item.can_vote" class="closed">投票已截止</span>
            </div>
            <div class="want-ops">
              <button v-if="item.can_vote" class="btn-vote"
                      :class="{ voted: item.my_voted }" @click="vote(item)">
                {{ item.my_voted ? '已投票（点此取消）' : '投票' }}
              </button>
              <div v-if="isCreator" class="deadline-edit">
                <input v-model="deadlineDrafts[item.id]" type="datetime-local"
                       :aria-label="`${item.recipe_name} 的投票截止时间`" />
                <button class="btn-mini" @click="saveDeadline(item)">改截止</button>
              </div>
              <button v-if="canDelete(item)" class="btn-del" @click="deleteWant(item)">
                删除
              </button>
            </div>
          </li>
        </ul>
        <p v-else class="empty">还没有人发“我想吃”。去搜菜页，在菜谱详情里点“我要吃这个”。</p>
      </section>

      <section class="panel card">
        <div class="panel-head">
          <h2 v-reveal>一周菜单</h2>
          <div class="week-nav">
            <button class="btn-mini" @click="shiftWeek(-1)">上一周</button>
            <span class="week-label">{{ fmtDate(weekStart) }} 起</span>
            <button class="btn-mini" @click="shiftWeek(1)">下一周</button>
          </div>
        </div>
        <p v-if="menuError" class="error">{{ menuError }}</p>
        <table v-reveal class="week-table">
          <tbody>
            <tr v-for="day in days" :key="day.date">
              <td class="day-cell">
                <span class="day-date">{{ day.date }}</span>
                <span class="day-weekday">{{ day.weekday }}</span>
              </td>
              <td class="dish-cell">
                <template v-if="day.dishes.length">
                  <span v-for="dish in day.dishes" :key="dish.menu_id" class="dish-chip">
                    {{ dish.recipe_name }}
                    <a v-if="isCreator" class="cancel-link"
                       @click="cancelMenu(dish.menu_id)">取消</a>
                  </span>
                  <a class="shop-link" @click="loadShopping(day.date)">看采购清单</a>
                </template>
                <span v-else class="day-empty">空</span>
              </td>
              <td v-if="isCreator" class="schedule-cell">
                <select v-model="scheduleDrafts[day.date]" :aria-label="`${day.date} 排期选择菜品`">
                  <option value="">选一道菜…</option>
                  <option v-for="item in wantItems" :key="item.id" :value="item.id">
                    {{ item.recipe_name }}（{{ item.vote_count }} 票）
                  </option>
                </select>
                <button class="btn-mini" @click="scheduleItem(day.date)">排期</button>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="panel card">
        <h2 v-reveal>采购清单</h2>
        <div class="day-chips">
          <button v-for="day in days" :key="day.date" class="day-chip"
                  :class="{ active: shoppingDate === day.date, hasdish: day.dishes.length }"
                  @click="loadShopping(day.date)">
            {{ day.date.slice(5) }} {{ day.weekday }}
          </button>
        </div>
        <p v-if="shoppingError" class="error">{{ shoppingError }}</p>
        <template v-if="shopping">
          <h3 class="shop-title">采购清单 · {{ shopping.date }}</h3>
          <template v-if="shopping.items.length">
            <p class="shop-dishes">菜品：{{ shopping.dishes.join('、') }}</p>
            <table v-reveal class="shop-table">
              <thead><tr><th>食材</th><th>用量</th><th>用于</th></tr></thead>
              <tbody>
                <tr v-for="(it, idx) in shopping.items" :key="idx">
                  <td>{{ it.name }}</td>
                  <td>{{ it.amount === null ? (it.video ? '待定' : '适量') : `${it.amount}${it.unit || ''}` }}</td>
                  <td>{{ it.dishes.join('、') }}</td>
                </tr>
              </tbody>
            </table>
          </template>
          <p v-else class="shop-empty">这一天没有排菜，清单为空。</p>
          <div v-if="shopping.items.length && shopping.cost" class="shop-cost">
            <p v-if="shopping.cost.total === 0 && shopping.cost.unpriced.length" class="shop-unpriced">
              暂无法估算成本
            </p>
            <template v-else>
              <p>已计价合计 <b>{{ shopping.cost.total.toFixed(2) }}</b> 元</p>
              <p v-if="shopping.cost.unpriced.length">
                其中 {{ shopping.cost.unpriced.length }} 种食材未计价，成本为已计价部分合计
              </p>
            </template>
            <p v-if="shopping.cost.unpriced.length" class="shop-unpriced">
              未计价食材：{{ shopping.cost.unpriced.join('、') }}
            </p>
          </div>
        </template>
        <p v-else class="shop-empty">点上面某一天，查看那天的合并采购清单。</p>
      </section>
    </template>
  </section>
</template>

<style scoped>
.family-box {
  max-width: 760px;
  margin: 0 auto;
  padding-top: 40px;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 24px;
}
.page-title {
  font-size: 28px;
  letter-spacing: -0.4px;
  margin: 0;
}
.glass-card {
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
  padding: 16px 18px;
  margin-bottom: 18px;
}
.create,
.join {
  display: flex;
  gap: 8px;
  flex: 1 1 300px;
}
.create input,
.join input {
  flex: 1 1 auto;
  min-width: 0;
  padding: 11px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 15px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
}
.create input:focus,
.join input:focus {
  outline: none;
  border-color: var(--link);
  box-shadow: 0 0 0 4px rgba(0, 113, 227, 0.15);
}
.join input {
  text-transform: uppercase;
}
.notice {
  background: var(--bg-soft);
  color: var(--ink);
  padding: 12px 16px;
  border-radius: var(--radius-field);
  font-size: 14px;
}
.error {
  background: #fff2f2;
  color: var(--danger);
  padding: 12px 16px;
  border-radius: var(--radius-field);
  font-size: 14px;
}
.family-switch {
  margin-bottom: 14px;
  font-size: 14px;
  color: var(--muted);
}
.family-switch select {
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 14px;
  font-family: inherit;
  background: var(--card-bg);
  color: var(--ink);
}
.family-card {
  padding: 16px 20px;
  margin-bottom: 16px;
}
.family-card header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.family-card h3 {
  margin: 0;
  font-size: 19px;
}
.family-id {
  font-size: 12px;
  color: var(--muted);
  font-weight: normal;
  margin-left: 8px;
}
.code {
  font-size: 13px;
  color: var(--muted);
}
.code b {
  color: var(--ink);
  letter-spacing: 1px;
}
.members {
  list-style: none;
  padding: 0;
  margin: 12px 0 0;
}
.members li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  border-top: 1px solid var(--line);
  font-size: 15px;
}
.members li:first-child {
  border-top: none;
}
.tag {
  font-size: 12px;
  color: var(--muted);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 1px 9px;
  margin-left: 6px;
}
.tag.creator {
  color: var(--ink);
  font-weight: 500;
}
.btn-remove {
  background: none;
  border: 1px solid var(--line);
  color: var(--danger);
  border-radius: var(--radius-pill);
  padding: 6px 16px;
  cursor: pointer;
  font-size: 13px;
  transition: background 0.2s ease;
}
.btn-remove:hover {
  background: #fff2f2;
}
.empty {
  text-align: center;
  color: var(--muted);
  margin-top: 24px;
}
.panel {
  padding: 24px;
  margin-bottom: 32px;
}
.panel h2 {
  font-size: 28px;
  letter-spacing: -0.3px;
  margin: 0 0 14px;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.week-nav {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 13px;
  color: var(--muted);
}
.btn-mini {
  padding: 7px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  background: var(--card-bg);
  color: var(--ink);
  cursor: pointer;
  font-size: 13px;
  transition: background 0.2s ease;
}
.btn-mini:hover {
  background: var(--bg-soft);
}
.want-list {
  list-style: none;
  padding: 0;
  margin: 0;
}
.want-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 0;
  border-top: 1px solid var(--line);
}
.want-item:first-child {
  border-top: none;
}
.want-main {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 14px;
}
.dish {
  font-weight: 600;
  font-size: 16px;
}
.who,
.deadline {
  color: var(--muted);
  font-size: 13px;
}
.votes {
  color: var(--ink);
  font-weight: 600;
}
.closed {
  color: var(--muted);
  font-size: 13px;
  background: var(--bg-soft);
  padding: 2px 10px;
  border-radius: var(--radius-pill);
}
.want-ops {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.btn-vote {
  padding: 8px 20px;
  border: 1px solid var(--link);
  background: transparent;
  color: var(--link);
  border-radius: var(--radius-pill);
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  transition: background 0.2s ease, color 0.2s ease;
}
.btn-vote:hover {
  background: rgba(0, 113, 227, 0.08);
}
.btn-vote.voted {
  background: var(--link);
  color: #fff;
}
.btn-vote.voted:hover {
  background: var(--link-hover);
}
.btn-del {
  padding: 8px 20px;
  border: 1px solid var(--line);
  background: transparent;
  color: var(--danger);
  border-radius: var(--radius-pill);
  cursor: pointer;
  font-size: 13px;
  transition: background 0.2s ease;
}
.btn-del:hover {
  background: #fff2f2;
}
.deadline-edit {
  display: flex;
  gap: 6px;
  align-items: center;
}
.deadline-edit input {
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 13px;
  font-family: inherit;
  color: var(--ink);
  background: var(--card-bg);
}
.week-table {
  width: 100%;
  border-collapse: collapse;
}
.week-table td {
  border-top: 1px solid var(--line);
  padding: 10px 6px;
  vertical-align: middle;
  font-size: 14px;
}
.day-cell {
  width: 150px;
  white-space: nowrap;
}
.day-date {
  margin-right: 8px;
}
.day-weekday {
  color: var(--muted);
  font-size: 13px;
}
.dish-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.dish-chip {
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 4px 12px;
  font-size: 14px;
}
.cancel-link,
.shop-link {
  color: var(--link);
  cursor: pointer;
  font-size: 12px;
  margin-left: 6px;
}
.day-empty {
  color: var(--muted);
}
.schedule-cell {
  width: 240px;
  white-space: nowrap;
}
.schedule-cell select {
  padding: 7px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 13px;
  font-family: inherit;
  max-width: 150px;
  margin-right: 6px;
  color: var(--ink);
  background: var(--card-bg);
}
.day-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}
.day-chip {
  padding: 7px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  background: var(--card-bg);
  color: var(--muted);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.2s ease, color 0.2s ease;
}
.day-chip.hasdish {
  color: var(--ink);
}
.day-chip.active {
  background: var(--ink);
  border-color: var(--ink);
  color: var(--card-bg);
}
.shop-title {
  margin: 0 0 8px;
  font-size: 17px;
}
.shop-empty {
  color: var(--muted);
  font-size: 14px;
  margin: 10px 0;
}
.shop-dishes {
  color: var(--muted);
  font-size: 13px;
  margin: 0 0 12px;
}
.shop-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  overflow: hidden;
}
.shop-table th,
.shop-table td {
  padding: 10px 14px;
  text-align: left;
  font-size: 14px;
  border-bottom: 1px solid var(--line);
}
.shop-table th {
  background: var(--bg-soft);
  color: var(--muted);
  font-weight: 500;
}
.shop-table tr:last-child td {
  border-bottom: none;
}
.shop-cost {
  margin-top: 14px;
  background: var(--bg-soft);
  border-radius: var(--radius-field);
  padding: 12px 16px;
  font-size: 14px;
}
.shop-cost p {
  margin: 0;
}
.shop-cost b {
  color: var(--ink);
}
.shop-unpriced {
  margin-top: 4px !important;
  color: var(--muted);
  font-size: 13px;
}
@media (max-width: 640px) {
  .family-box {
    padding-top: 28px;
  }
  .page-title {
    font-size: 28px;
  }
  .create,
  .join {
    flex-basis: 100%;
  }
  .create .btn-primary,
  .join .btn-tonal {
    flex: 0 0 auto;
  }
  .week-table td {
    padding: 8px 4px;
  }
  .day-cell {
    width: auto;
  }
  .schedule-cell {
    width: auto;
  }
}
</style>
