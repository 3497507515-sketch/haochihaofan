<script setup>
import { computed, onMounted, ref } from 'vue'
import { API, apiFetch } from '../auth'
import { cleanIngredientCategories } from '../ingredientDisplay'

const ingredients = ref([]) // [{name, count}]
const tools = ref([])
const hiddenIng = ref(new Set())
const hiddenTools = ref(new Set())
const ingQuery = ref('')
const toolQuery = ref('')
const error = ref('')
const loading = ref(true)

async function load() {
  error.value = ''
  loading.value = true
  try {
    const [ingRes, toolRes, hiddenRes] = await Promise.all([
      fetch(`${API}/api/ingredients`),
      fetch(`${API}/api/tools`),
      apiFetch('/api/hidden-items'),
    ])
    if (!ingRes.ok) throw new Error(`HTTP ${ingRes.status}`)
    if (!toolRes.ok) throw new Error(`HTTP ${toolRes.status}`)
    const [ingCats, toolData] = await Promise.all([ingRes.json(), toolRes.json()])
    const byCount = items => [...items]
      .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh'))
    ingredients.value = byCount(
      cleanIngredientCategories(ingCats).flatMap(category => category.items))
    tools.value = byCount(toolData.items || [])

    const hidden = await hiddenRes.json()
    if (!hiddenRes.ok) throw new Error(hidden.detail || `HTTP ${hiddenRes.status}`)
    hiddenIng.value = new Set(hidden.ingredients)
    hiddenTools.value = new Set(hidden.tools)
  } catch (e) {
    error.value = `加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}

async function toggle(kind, name) {
  error.value = ''
  const isHidden = (kind === 'ingredient' ? hiddenIng : hiddenTools).value.has(name)
  try {
    const res = await apiFetch('/api/hidden-items', {
      method: isHidden ? 'DELETE' : 'POST',
      body: JSON.stringify({ kind, name }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    const next = new Set((kind === 'ingredient' ? hiddenIng : hiddenTools).value)
    if (isHidden) next.delete(name)
    else next.add(name)
    if (kind === 'ingredient') hiddenIng.value = next
    else hiddenTools.value = next
  } catch (e) {
    error.value = e.message
  }
}

const filteredIngredients = computed(() => {
  const q = ingQuery.value.trim()
  return q ? ingredients.value.filter(i => i.name.includes(q)) : ingredients.value
})
const filteredTools = computed(() => {
  const q = toolQuery.value.trim()
  return q ? tools.value.filter(i => i.name.includes(q)) : tools.value
})

onMounted(load)
</script>

<template>
  <div class="page">
    <h1 v-reveal class="page-title">食材与厨具</h1>
    <p class="note">隐藏后，含有该食材或需要该厨具的菜谱将不再出现在搜菜和随机菜谱里。</p>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loading" class="hint">加载中…</p>

    <div v-else class="columns">
      <section class="panel card">
        <h2>食材</h2>
        <input v-model="ingQuery" class="search-input" placeholder="搜索食材"
               aria-label="搜索食材" />
        <ul class="rows">
          <li v-for="item in filteredIngredients" :key="item.name">
            <span class="row-name">{{ item.name }}<span class="count">{{ item.count }}</span></span>
            <button class="switch" :class="{ on: hiddenIng.has(item.name) }"
                    role="switch" :aria-checked="hiddenIng.has(item.name)"
                    :aria-label="`${item.name} 隐藏`"
                    @click="toggle('ingredient', item.name)">
              <span class="knob"></span>
            </button>
          </li>
        </ul>
      </section>

      <section class="panel card">
        <h2>厨具</h2>
        <input v-model="toolQuery" class="search-input" placeholder="搜索厨具"
               aria-label="搜索厨具" />
        <ul class="rows">
          <li v-for="item in filteredTools" :key="item.name">
            <span class="row-name">{{ item.name }}<span class="count">{{ item.count }}</span></span>
            <button class="switch" :class="{ on: hiddenTools.has(item.name) }"
                    role="switch" :aria-checked="hiddenTools.has(item.name)"
                    :aria-label="`${item.name} 隐藏`"
                    @click="toggle('tool', item.name)">
              <span class="knob"></span>
            </button>
          </li>
        </ul>
      </section>
    </div>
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
  margin: 0 0 10px;
}
.note {
  color: var(--muted);
  font-size: 14px;
  margin: 0 0 24px;
}
.columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
  align-items: start;
}
.panel {
  padding: 18px 20px;
}
.panel h2 {
  font-size: 22px;
  margin: 0 0 12px;
}
.search-input {
  width: 100%;
  padding: 10px 14px;
  margin-bottom: 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 14px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
}
.search-input:focus {
  outline: none;
  border-color: var(--link);
  box-shadow: 0 0 0 4px rgba(10, 132, 255, 0.15);
}
.rows {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 560px;
  overflow-y: auto;
}
.rows li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 8px 2px;
  border-top: 1px solid var(--line);
  font-size: 14px;
}
.rows li:first-child {
  border-top: none;
}
.count {
  color: var(--muted);
  font-size: 12px;
  margin-left: 8px;
}
.switch {
  flex: 0 0 auto;
  width: 44px;
  height: 26px;
  border: none;
  border-radius: var(--radius-pill);
  background: var(--line);
  position: relative;
  cursor: pointer;
  transition: background 0.2s ease;
}
.switch .knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.2s ease;
}
.switch.on {
  background: var(--link);
}
.switch.on .knob {
  transform: translateX(18px);
}
.hint {
  color: var(--muted);
}
.error {
  color: var(--danger);
  font-size: 14px;
}
@media (max-width: 860px) {
  .columns {
    grid-template-columns: 1fr;
  }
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
