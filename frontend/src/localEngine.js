// 静态浏览版本地引擎：搜索 / 随机 / 详情计价，逻辑与 backend/functions 一致。
const STAPLES = new Set([
  '油', '食用油', '植物油', '花生油', '菜籽油', '盐', '食盐', '糖', '白糖',
  '白砂糖', '冰糖', '生抽', '老抽', '酱油', '醋', '白醋', '陈醋', '香醋',
  '料酒', '黄酒', '蚝油', '香油', '芝麻油', '味精', '鸡精', '味素',
  '胡椒粉', '黑胡椒粉', '白胡椒粉', '花椒', '花椒粉', '八角', '桂皮', '香叶',
  '淀粉', '生粉', '面粉', '水', '开水', '温水', '清水', '纯净水', '葱', '姜', '蒜', '大葱',
  '小葱', '葱花', '葱段', '姜片', '蒜瓣', '蒜蓉', '姜蒜', '葱姜蒜', '调味品',
  '豆瓣酱', '辣椒', '干辣椒',
])
const TOOL_KEYWORDS = ['锅', '刀', '碗', '盘', '筷', '勺', '铲', '案板', '砧板', '油刷',
  '烤箱', '微波炉', '电饭煲', '空气炸锅', '榨汁机', '料理机', '滤网',
  '称', '量杯', '冰箱', '燃气灶', '高压锅']
const WEIGHT_UNITS = { g: 1, 克: 1, 千克: 1000, kg: 1000, 公斤: 1000, 斤: 500, 两: 50 }
const VOLUME_UNITS = { ml: 1, 毫升: 1, L: 1000, 升: 1000 }
const PRICE_NAME_ALIASES = { 番茄: '西红柿', 五花肉: '猪五花肉', 糖: '白糖', 白砂糖: '白糖' }
const VALID_TASTES = ['辣', '酸', '甜', '咸鲜', '清淡', '重口']

function round2(x) { return Math.round((x + Number.EPSILON) * 100) / 100 }
function fenFromThousandths(T) {
  const whole = Math.trunc(T / 10)
  const rem = T - whole * 10
  let fen = whole
  if (rem > 5 || (rem === 5 && whole % 2 !== 0)) fen += 1
  return fen / 100
}
function costFromIngredientCosts(costs) {
  let T = 0
  for (const c of costs) T += Math.round(c * 1000)
  return fenFromThousandths(T)
}

export function createEngine(recipes, pricesTable, pickTips, aliases) {
  const RECIPE_BY_ID = new Map(recipes.map(r => [r.id, r]))
  const ALIASES = aliases

  function expandTerms(term) {
    const t = (term || '').trim()
    const terms = new Set([t])
    for (const [a, b] of Object.entries(ALIASES)) {
      if (t === a) terms.add(b)
      else if (t === b) terms.add(a)
    }
    terms.delete('')
    return terms
  }
  function termMatches(term, ingredientName) {
    const name = (ingredientName || '').trim()
    for (const t of expandTerms(term)) {
      if (t === name) return true
      if (t.length >= 2 && name.includes(t)) return true
      if (name.length >= 2 && t.includes(name)) return true
    }
    return false
  }
  const isStaple = name => STAPLES.has((name || '').trim())
  const isTool = name => TOOL_KEYWORDS.some(k => (name || '').includes(k))

  function matchRecipe(recipe, haveTerms, excludeTerms) {
    const ingredients = recipe.ingredients || []
    for (const exc of excludeTerms) {
      for (const ing of ingredients) {
        if (termMatches(exc, ing.name)) return null
      }
    }
    const mains = ingredients.filter(i => i.is_main)
    if (!haveTerms.some(h => mains.some(m => termMatches(h, m.name)))) return null
    const missing = []
    for (const ing of ingredients) {
      if (ing.is_main) continue
      if (isStaple(ing.name) || isTool(ing.name)) continue
      if (haveTerms.some(h => termMatches(h, ing.name))) continue
      missing.push(ing.name)
    }
    if (missing.length === 0) return { match_type: 'can_make', missing_ingredients: [] }
    if (missing.length <= 2) return { match_type: 'almost', missing_ingredients: missing }
    return null
  }

  function search(haveTerms, excludeTerms, taste, difficulty, maxTime) {
    const results = []
    for (const recipe of recipes) {
      if (difficulty != null && recipe.difficulty !== difficulty) continue
      if (maxTime != null && recipe.time_minutes != null && recipe.time_minutes > maxTime) continue
      if (taste && !(recipe.taste_tags || []).includes(taste)) continue
      const matched = matchRecipe(recipe, haveTerms, excludeTerms)
      if (!matched) continue
      const summary = {}
      for (const k of ['id', 'name', 'category', 'cuisine', 'difficulty',
        'time_minutes', 'calories', 'taste_tags', 'source']) summary[k] = recipe[k] ?? null
      Object.assign(summary, matched)
      results.push(summary)
    }
    const order = { can_make: 0, almost: 1 }
    results.sort((a, b) => (order[a.match_type] - order[b.match_type])
      || (a.missing_ingredients.length - b.missing_ingredients.length))
    return results
  }

  function priceEntry(name) {
    return pricesTable.prices[name] ?? pricesTable.prices[PRICE_NAME_ALIASES[name] ?? ''] ?? null
  }
  function ingredientCost(name, amount, unit) {
    if (amount == null) return null
    const entry = priceEntry(name)
    if (!entry) return null
    const pUnit = entry.unit, pPrice = entry.price
    if (unit in WEIGHT_UNITS && pUnit in WEIGHT_UNITS) {
      return amount * WEIGHT_UNITS[unit] / WEIGHT_UNITS[pUnit] * pPrice
    }
    if (unit in VOLUME_UNITS && pUnit in VOLUME_UNITS) {
      return amount * VOLUME_UNITS[unit] / VOLUME_UNITS[pUnit] * pPrice
    }
    if (unit === pUnit) return amount * pPrice
    return null
  }
  function computeCost(ingredients) {
    const costs = []
    const unpriced = []
    for (const ing of ingredients) {
      const c = ingredientCost(ing.name, ing.amount_per_serving ?? null, ing.unit ?? null)
      if (c == null) unpriced.push(ing.name)
      else costs.push(c)
    }
    return {
      cost_per_serving: costFromIngredientCosts(costs),
      total_cost: costFromIngredientCosts(costs),
      unpriced,
      as_of: pricesTable.as_of,
      note: pricesTable.note,
    }
  }

  function getRecipe(id) {
    const recipe = RECIPE_BY_ID.get(id)
    if (!recipe) return null
    const out = { ...recipe }
    const hasAmounts = (recipe.ingredients || []).some(i => i.amount_per_serving != null)
    out.cost = hasAmounts ? computeCost(recipe.ingredients) : null
    out.pick_tips = {}
    for (const ing of recipe.ingredients || []) {
      if (pickTips[ing.name]) out.pick_tips[ing.name] = pickTips[ing.name]
    }
    return out
  }

  function random(taste, count) {
    let pool = recipes
    if (taste) {
      if (!VALID_TASTES.includes(taste)) return null
      pool = pool.filter(r => (r.taste_tags || []).includes(taste))
    }
    const shuffled = [...pool]
    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]]
    }
    const picked = shuffled.slice(0, Math.min(count, shuffled.length))
    return {
      taste, count, total_matched: pool.length,
      recipes: picked.map(r => ({
        id: r.id, name: r.name, category: r.category, difficulty: r.difficulty,
        time_minutes: r.time_minutes, taste_tags: r.taste_tags, source: r.source,
      })),
    }
  }

  return { search, getRecipe, random, pricesTable, recipeCount: recipes.length }
}

let enginePromise = null
export function loadEngine() {
  if (!enginePromise) {
    enginePromise = Promise.all([
      fetch('/data/recipes.json').then(r => r.json()),
      fetch('/data/prices.json').then(r => r.json()),
      fetch('/data/pick_tips.json').then(r => r.json()),
      fetch('/data/aliases.json').then(r => r.json()),
    ]).then(([recipes, prices, tips, aliases]) => createEngine(recipes, prices, tips, aliases))
  }
  return enginePromise
}
