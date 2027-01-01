<script setup>
import { themeMode, setTheme } from '../theme'

const options = [
  { id: 'light', label: '浅色' },
  { id: 'dark', label: '深色' },
  { id: 'system', label: '跟随系统' },
]
</script>

<template>
  <div class="page">
    <h1 v-reveal class="page-title">设置</h1>
    <section class="panel card">
      <h2>暗色模式</h2>
      <div class="theme-options" role="radiogroup" aria-label="暗色模式">
        <label v-for="opt in options" :key="opt.id" class="theme-option"
               :class="{ active: themeMode === opt.id }">
          <input type="radio" name="theme" :value="opt.id"
                 :checked="themeMode === opt.id"
                 @change="setTheme(opt.id)" />
          <span>{{ opt.label }}</span>
        </label>
      </div>
    </section>
    <section class="panel card about-panel">
      <h2>关于本站</h2>
      <p class="about-text">好好吃饭是给中国家庭用的菜谱网站，输入一种食材就能找菜，全家人投票定菜、按采购清单买菜；</p>
      <p class="about-text">菜谱数据来自 HowToCook 开源项目，价格来自农业农村部每日公告。</p>
      <p class="about-text">版本说明：2026-11-23 更新，菜价随每日公告变化。</p>
    </section>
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
}
.panel h2 {
  font-size: 22px;
  margin: 0 0 14px;
}
.theme-options {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.theme-option {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 18px;
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  cursor: pointer;
  font-size: 15px;
  color: var(--ink);
  background: var(--card-bg);
  transition: border-color 0.2s ease, background 0.2s ease;
}
.theme-option input {
  accent-color: var(--link);
}
.theme-option.active {
  border-color: var(--link);
  color: var(--link);
}
.about-panel {
  margin-top: 16px;
}
.about-text {
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
  margin: 0 0 6px;
}
.about-text:last-child {
  margin-bottom: 0;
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
