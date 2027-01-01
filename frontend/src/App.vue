<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import SearchPage from './components/SearchPage.vue'
import RandomPage from './components/RandomPage.vue'
import FavoritesPage from './components/FavoritesPage.vue'
import HistoryPage from './components/HistoryPage.vue'
import PantryPage from './components/PantryPage.vue'
import FamilyPage from './components/FamilyPage.vue'
import HealthProfile from './components/HealthProfile.vue'
import FoodLog from './components/FoodLog.vue'
import HealthPlan from './components/HealthPlan.vue'
import HealthRecommend from './components/HealthRecommend.vue'
import AccountPage from './components/AccountPage.vue'
import SettingsPage from './components/SettingsPage.vue'
import AuthPage from './components/AuthPage.vue'
import { auth, clearAuth } from './auth'
import { NAVIGATE_EVENT } from './navigation'

const NAV_ITEMS = [
  { id: 'search', label: '搜菜' },
  { id: 'random', label: '随机菜谱' },
  { id: 'favorites', label: '我的收藏' },
  { id: 'history', label: '历史记录' },
  { id: 'pantry', label: '食材与厨具' },
  { id: 'family', label: '家庭' },
  { id: 'health-profile', label: '我的身体' },
  { id: 'food-log', label: '饮食记录' },
  { id: 'health-plan', label: '我的计划' },
  { id: 'health-recommend', label: 'AI 推荐' },
  { id: 'account', label: '我的账户' },
  { id: 'settings', label: '设置' },
]
const PROTECTED = new Set(['favorites', 'history', 'pantry', 'family', 'health-profile', 'food-log', 'health-plan', 'health-recommend', 'account'])

const saved = localStorage.getItem('app_view') || 'search'
const hashView = window.location.hash.slice(1)
const initialSaved = NAV_ITEMS.some(n => n.id === hashView) ? hashView : saved
const initial = PROTECTED.has(initialSaved) && !auth.token ? 'auth' : initialSaved
const view = ref(initial)
const pendingView = ref(initial === 'auth' && PROTECTED.has(initialSaved) ? initialSaved : '')

function setView(v) {
  view.value = v
  localStorage.setItem('app_view', v)
}

function go(id) {
  if (PROTECTED.has(id) && !auth.token) {
    pendingView.value = id
    setView('auth')
    return
  }
  setView(id)
}

function onAuthDone(result) {
  const target = result?.registered
    ? 'account'
    : (pendingView.value && pendingView.value !== 'auth' ? pendingView.value : 'search')
  pendingView.value = ''
  setView(target)
}

function onNavigate(event) {
  if (NAV_ITEMS.some(item => item.id === event.detail)) go(event.detail)
}

onMounted(() => window.addEventListener(NAVIGATE_EVENT, onNavigate))
onUnmounted(() => window.removeEventListener(NAVIGATE_EVENT, onNavigate))

function logout() {
  clearAuth()
  setView('search')
}

function currentLabel(id) {
  return (NAV_ITEMS.find(n => n.id === id) || {}).label || ''
}
</script>

<template>
  <a class="skip-link" href="#main">跳到主要内容</a>

  <aside class="sidebar">
    <button class="brand" @click="go('search')">好好吃饭</button>
    <nav class="side-nav">
      <template v-for="item in NAV_ITEMS" :key="item.id">
        <div v-if="item.id === 'health-profile'" class="nav-group-label">健康</div>
        <button
          class="side-link"
          :class="{ active: view === item.id }"
          @click="go(item.id)"
        >{{ item.label }}</button>
      </template>
    </nav>
    <div class="side-foot">
      <template v-if="auth.user">
        <button class="side-link" @click="go('account')">{{ auth.user.username }}</button>
        <button class="side-link" @click="logout">退出</button>
      </template>
      <button v-else class="side-link" :class="{ active: view === 'auth' }"
              @click="go('account')">登录 / 注册</button>
    </div>
  </aside>

  <main id="main" class="content">
    <header class="mobile-head glass">
      <span class="mobile-title">{{ currentLabel(view) || '好好吃饭' }}</span>
    </header>

    <SearchPage v-if="view === 'search'" @require-login="go('account')" />
    <RandomPage v-else-if="view === 'random'" @require-login="go('account')" />
    <FavoritesPage v-else-if="view === 'favorites'" />
    <HistoryPage v-else-if="view === 'history'" />
    <PantryPage v-else-if="view === 'pantry'" />
    <FamilyPage
      v-else-if="view === 'family' && auth.token"
      @go-plan="setView('health-plan')"
    />
    <HealthProfile v-else-if="view === 'health-profile' && auth.token" />
    <FoodLog
      v-else-if="view === 'food-log' && auth.token"
      @go-profile="setView('health-profile')"
    />
    <HealthPlan
      v-else-if="view === 'health-plan' && auth.token"
      @go-profile="setView('health-profile')"
      @go-family="setView('family')"
    />
    <HealthRecommend
      v-else-if="view === 'health-recommend' && auth.token"
      @go-food-log="setView('food-log')"
      @go-profile="setView('health-profile')"
    />
    <AccountPage v-else-if="view === 'account' && auth.token" @logout="logout" />
    <SettingsPage v-else-if="view === 'settings'" />
    <AuthPage v-else @done="onAuthDone" />
  </main>

  <nav class="bottom-nav">
    <button
      v-for="item in NAV_ITEMS"
      :key="item.id"
      class="bottom-link"
      :class="{ active: view === item.id }"
      @click="go(item.id)"
    >{{ item.label }}</button>
  </nav>
</template>

<style scoped>
.sidebar {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 220px;
  display: flex;
  flex-direction: column;
  padding: 12px 10px;
  background: #67714b;
  border-right: 1px solid rgba(245, 241, 230, 0.2);
  z-index: 50;
}
.brand {
  background: none;
  border: none;
  padding: 4px 8px 12px;
  text-align: left;
  font-size: 19px;
  font-weight: 600;
  color: #f5f1e6;
  cursor: pointer;
  line-height: 1.3;
}
.side-nav {
  display: flex;
  flex-direction: column;
  gap: 1px;
  flex: 1;
  overflow-y: auto;
}
.nav-group-label {
  color: rgba(245, 241, 230, 0.5);
  font-size: 12px;
  padding: 8px 8px 2px;
}
.side-link {
  display: block;
  width: 100%;
  text-align: left;
  background: none;
  border: none;
  border-radius: 8px;
  padding: 5px 10px;
  font-size: 14px;
  line-height: 1.35;
  color: rgba(245, 241, 230, 0.75);
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
  min-height: 34px;
}
.side-link:hover {
  background: rgba(255, 255, 255, 0.08);
  color: #ffffff;
}
.side-link.active {
  color: #ffffff;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.16);
}
html.dark .sidebar {
  background: #333829;
}
.side-foot {
  border-top: 1px solid rgba(245, 241, 230, 0.2);
  padding-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.content {
  margin-left: 220px;
  padding: 0 48px 72px;
  max-width: 1420px;
}
.mobile-head {
  display: none;
}
.bottom-nav {
  display: none;
}
@media (max-width: 1023px) {
  .sidebar {
    display: none;
  }
  .content {
    margin-left: 0;
    padding: 0 16px 96px;
  }
  .mobile-head {
    position: sticky;
    top: 0;
    z-index: 40;
    display: flex;
    align-items: center;
    margin: 0 -16px 8px;
    padding: 0 16px;
    height: 52px;
    border-bottom: 1px solid var(--line);
  }
  .mobile-title {
    font-size: 17px;
    font-weight: 600;
  }
  .bottom-nav {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 50;
    display: flex;
    gap: 2px;
    overflow-x: auto;
    scrollbar-width: none;
    padding: 8px 8px calc(8px + env(safe-area-inset-bottom));
    background: #67714b;
    border-top: 1px solid rgba(245, 241, 230, 0.2);
  }
  .bottom-nav::-webkit-scrollbar {
    display: none;
  }
  .bottom-link {
    flex: 0 0 auto;
    background: none;
    border: none;
    border-radius: 999px;
    padding: 8px 10px;
    font-size: 13px;
    color: rgba(245, 241, 230, 0.75);
    cursor: pointer;
    min-height: 44px;
    white-space: nowrap;
  }
  .bottom-link.active {
    color: #ffffff;
    font-weight: 600;
    background: rgba(255, 255, 255, 0.16);
  }
  html.dark .bottom-nav {
    background: #333829;
  }
}
</style>
