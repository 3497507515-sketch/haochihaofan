<script setup>
import { ref } from 'vue'
import { API, setAuth } from '../auth'

const mode = ref('login')
const username = ref('')
const password = ref('')
const backupEmail = ref('')
const error = ref('')
const success = ref('')
const loading = ref(false)

const emit = defineEmits(['done', 'cancel'])

async function submit() {
  error.value = ''
  success.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请填写用户名和密码'
    return
  }
  loading.value = true
  try {
    if (mode.value === 'register') {
      const res = await fetch(`${API}/api/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username.value.trim(),
          password: password.value,
          backup_email: backupEmail.value.trim() || null,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    }
    const res = await fetch(`${API}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username.value.trim(), password: password.value }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(res.status === 401 ? '用户名或密码不对' : (data.detail || `HTTP ${res.status}`))
    setAuth(data.token, data.user)
    if (mode.value === 'register') {
      success.value = '注册成功'
      await new Promise(resolve => setTimeout(resolve, 1000))
      emit('done', { registered: true })
      return
    }
    emit('done')
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-wrap">
    <section class="auth-box">
      <h1 v-reveal class="auth-title">{{ mode === 'login' ? '登录' : '注册' }}</h1>
      <p class="hint">不用手机号，用户名 + 密码就能用</p>
      <p v-if="success" class="success" role="status">{{ success }}</p>

      <label>
        用户名
        <input v-model="username" placeholder="给自己起个名字" @keyup.enter="submit" />
      </label>
      <label>
        密码
        <input v-model="password" type="password" placeholder="至少 6 位" @keyup.enter="submit" />
      </label>
      <label v-if="mode === 'register'">
        备用邮箱（选填，用于找回账号）
        <input v-model="backupEmail" type="email" placeholder="不填也能注册" @keyup.enter="submit" />
      </label>

      <p v-if="error" class="error" role="alert">{{ error }}</p>

      <button class="btn-primary submit-btn" :disabled="loading" @click="submit">
        {{ loading ? '请稍候…' : (mode === 'login' ? '登录' : '注册并登录') }}
      </button>

      <p class="switch">
        <template v-if="mode === 'login'">
          还没有账号？
          <a @click="mode = 'register'; error = ''">去注册</a>
        </template>
        <template v-else>
          已有账号？
          <a @click="mode = 'login'; error = ''">去登录</a>
        </template>
      </p>
    </section>
  </div>
</template>

<style scoped>
.auth-wrap {
  min-height: calc(100vh - 52px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 0;
}
.auth-box {
  width: min(420px, 100%);
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid var(--glass-border);
  border-radius: 22px;
  box-shadow: var(--shadow-lift);
  padding: 32px 30px;
}
.auth-title {
  font-size: 28px;
  letter-spacing: -0.3px;
  margin: 0 0 6px;
}
.hint {
  color: var(--muted);
  font-size: 14px;
  margin: 0 0 22px;
}
label {
  display: block;
  font-size: 14px;
  color: var(--muted);
  margin-bottom: 16px;
}
input {
  display: block;
  width: 100%;
  margin-top: 6px;
  padding: 13px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-field);
  font-size: 16px;
  font-family: inherit;
  background: var(--input-bg);
  color: var(--ink);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
input:focus {
  outline: none;
  border-color: var(--link);
  box-shadow: 0 0 0 4px rgba(0, 113, 227, 0.15);
}
.submit-btn {
  width: 100%;
  margin-top: 6px;
  padding: 13px;
}
.error {
  color: var(--danger);
  font-size: 14px;
  margin: 0 0 10px;
}
.success {
  color: #2e7d32;
  font-size: 15px;
  font-weight: 500;
  margin: 0 0 14px;
}
.switch {
  text-align: center;
  font-size: 14px;
  color: var(--muted);
  margin: 18px 0 0;
}
.switch a {
  color: var(--link);
  cursor: pointer;
}
</style>
