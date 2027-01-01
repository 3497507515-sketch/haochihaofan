const EMOJI_PATTERN = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/u

export function isDirtyIngredientName(name) {
  return !name
    || /[\[\]`]/.test(name)
    || /\bor\b/i.test(name)
    || name.includes('+')
    || name.includes('＋')
    || EMOJI_PATTERN.test(name)
}

export function cleanIngredientCategories(categories) {
  return (categories || [])
    .map(category => ({
      ...category,
      items: (category.items || []).filter(item => !isDirtyIngredientName(item.name)),
    }))
    .filter(category => category.items.length)
}
