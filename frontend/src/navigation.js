export const NAVIGATE_EVENT = 'app:navigate'

export function navigateTo(view) {
  window.dispatchEvent(new CustomEvent(NAVIGATE_EVENT, { detail: view }))
}
