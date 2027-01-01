import { ref } from 'vue'

export const THEME_KEY = 'haochi_theme'
export const themeMode = ref(localStorage.getItem(THEME_KEY) || 'system')

// 支持 /?theme=dark 直达（截图与演示用）
const qTheme = new URLSearchParams(window.location.search).get('theme')
if (qTheme && ['light', 'dark', 'system'].includes(qTheme)) {
  themeMode.value = qTheme
}

const media = window.matchMedia('(prefers-color-scheme: dark)')

function apply() {
  const dark = themeMode.value === 'dark'
    || (themeMode.value === 'system' && media.matches)
  document.documentElement.classList.toggle('dark', dark)
}

export function setTheme(mode) {
  themeMode.value = mode
  localStorage.setItem(THEME_KEY, mode)
  apply()
}

media.addEventListener('change', () => {
  if (themeMode.value === 'system') apply()
})

apply()
