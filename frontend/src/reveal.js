let observer
let motionQuery
const active = new Map()

function finish(el) {
  const cleanup = active.get(el)
  observer?.unobserve(el)
  el.classList.remove('reveal-pending', 'reveal-entering')
  cleanup?.()
  active.delete(el)
}

function observe() {
  if (!motionQuery) {
    motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    motionQuery.addEventListener('change', event => {
      if (event.matches) [...active.keys()].forEach(finish)
    })
  }
  if (motionQuery.matches || !window.IntersectionObserver) return false
  if (!observer) {
    observer = new window.IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting || !active.has(entry.target)) continue
        const el = entry.target
        el.classList.remove('reveal-pending')
        el.classList.add('reveal-entering')
        observer.unobserve(el)
      }
    }, { threshold: 0 })
  }
  return true
}

export const vReveal = {
  mounted(el, binding) {
    el.classList.add('reveal')
    el.style.setProperty('--reveal-delay', `${Math.min(5, Math.max(0, Number(binding.value) || 0)) * 60}ms`)
    try {
      if (!observe()) return
      const onEnd = event => {
        if (event.target === el && event.animationName === 'reveal-in') finish(el)
      }
      const onFocus = () => finish(el)
      el.addEventListener('animationend', onEnd)
      el.addEventListener('focusin', onFocus)
      active.set(el, () => {
        el.removeEventListener('animationend', onEnd)
        el.removeEventListener('focusin', onFocus)
      })
      observer.observe(el)
      el.classList.add('reveal-pending')
    } catch {
      finish(el)
    }
  },
  beforeUnmount: finish,
}
