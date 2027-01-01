<script setup>
import { onMounted, ref } from 'vue'
import { apiFetch } from '../auth'

const user = ref(null)
const families = ref([])
const error = ref('')

const emit = defineEmits(['logout'])

onMounted(async () => {
  try {
    const [meRes, famRes] = await Promise.all([
      apiFetch('/api/auth/me'),
      apiFetch('/api/families/mine'),
    ])
    const me = await meRes.json()
    if (!meRes.ok) throw new Error(me.detail || `HTTP ${meRes.status}`)
    user.value = me.user
    const fam = await famRes.json()
    if (famRes.ok) families.value = fam.families
  } catch (e) {
    error.value = `加载失败：${e.message}`
  }
})
</script>

<template>
  <div class="page">
    <h1 v-reveal class="page-title">我的账户</h1>
    <p v-if="error" class="error">{{ error }}</p>

    <section v-if="user" v-reveal class="panel card">
      <h2>账户信息</h2>
      <dl class="info">
        <dt>用户名</dt><dd>{{ user.username }}</dd>
        <dt>备用邮箱</dt><dd>{{ user.backup_email || '未填写' }}</dd>
      </dl>
    </section>

    <section v-if="user" v-reveal class="panel card">
      <h2>我加入的家庭</h2>
      <p v-if="!families.length" class="hint">还没有加入任何家庭</p>
      <ul v-else class="fam-list">
        <li v-for="f in families" :key="f.id">
          <span>{{ f.name }}</span>
          <span class="role">{{ f.my_role === 'creator' ? '创建者' : '成员' }}</span>
        </li>
      </ul>
    </section>

    <button v-if="user" class="btn-tonal logout" @click="emit('logout')">退出登录</button>
  </div>
</template>

<style scoped>
.page {
  max-width: 760px;
  padding-top: 40px;
}
.page-title {
  font-size: 28px;
  letter-spacing: -0.4px;
  margin: 0 0 24px;
}
.panel {
  padding: 18px 22px;
  margin-bottom: 32px;
}
.panel h2 {
  font-size: 22px;
  margin: 0 0 12px;
}
.info {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 8px 12px;
  margin: 0;
}
.info dt {
  color: var(--muted);
}
.info dd {
  margin: 0;
}
.fam-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.fam-list li {
  display: flex;
  justify-content: space-between;
  padding: 9px 0;
  border-top: 1px solid var(--line);
}
.fam-list li:first-child {
  border-top: none;
}
.role {
  color: var(--muted);
  font-size: 13px;
}
.logout {
  margin-top: 8px;
}
.hint {
  color: var(--muted);
}
.error {
  color: var(--danger);
  font-size: 14px;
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
