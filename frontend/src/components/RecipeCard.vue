<script setup>
import { computed } from 'vue'
import { favoriteIds } from '../userData'

const props = defineProps({
  recipe: { type: Object, required: true },
  showTaste: { type: Boolean, default: false },
  contains: { type: String, default: '' },
})
const emit = defineEmits(['open', 'toggle-favorite', 'require-login'])

const favorited = computed(() => favoriteIds.value.has(props.recipe.id))

function difficultyText(d) {
  return d ? '★'.repeat(d) : '未知'
}

function onHeart(e) {
  e.stopPropagation()
  emit('toggle-favorite', props.recipe)
}
</script>

<template>
  <article class="card recipe-card" @click="emit('open', recipe)">
    <div class="card-head">
      <h3>
        {{ recipe.name }}
        <span v-if="recipe.source === 'cook'" class="video-chip">视频菜谱</span>
      </h3>
      <button
        class="heart"
        :class="{ on: favorited }"
        :aria-label="favorited ? '取消收藏' : '收藏'"
        @click="onHeart"
      >{{ favorited ? '♥' : '♡' }}</button>
    </div>
    <p class="meta">
      <span>{{ recipe.category }}</span>
      <span class="difficulty">难度 {{ difficultyText(recipe.difficulty) }}</span>
      <span v-if="recipe.time_minutes">{{ recipe.time_minutes }} 分钟</span>
    </p>
    <p v-if="recipe.calories != null" class="calorie-line">约 {{ Math.round(recipe.calories) }} 大卡 / 份</p>
    <p v-if="contains" class="contains">含{{ contains }}</p>
    <p v-if="showTaste && recipe.taste_tags.length" class="taste-row">
      <span v-for="t in recipe.taste_tags" :key="t" class="taste-chip">{{ t }}</span>
    </p>
    <p v-if="recipe.missing_ingredients && recipe.missing_ingredients.length" class="missing">
      缺：{{ recipe.missing_ingredients.join('、') }}
    </p>
  </article>
</template>

<style scoped>
.recipe-card {
  padding: 18px 20px;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.recipe-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-lift);
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}
.card-head h3 {
  margin: 0 0 8px;
  font-size: 17px;
}
.video-chip {
  display: inline-block;
  vertical-align: middle;
  font-size: 11px;
  font-weight: 500;
  color: var(--ink);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 2px 9px;
  margin-left: 6px;
}
.heart {
  flex: 0 0 auto;
  background: none;
  border: none;
  font-size: 22px;
  line-height: 1;
  color: var(--muted);
  cursor: pointer;
  padding: 2px 4px;
  min-height: 40px;
  transition: color 0.15s ease, transform 0.15s ease;
}
.heart:hover {
  color: var(--link);
}
.heart.on {
  color: var(--link);
}
.heart:active {
  transform: scale(0.9);
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  color: var(--muted);
  font-size: 13px;
  margin: 0;
}
.difficulty {
  color: var(--ink);
  font-weight: 500;
}
.calorie-line {
  color: var(--muted);
  font-size: 13px;
  margin: 8px 0 0;
}
.contains {
  color: var(--link);
  font-size: 13px;
  margin: 6px 0 0;
}
.taste-row {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin: 8px 0 0;
}
.taste-chip {
  font-size: 12px;
  color: var(--muted);
  background: var(--bg-soft);
  border-radius: var(--radius-pill);
  padding: 1px 9px;
}
.missing {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--danger);
}
</style>
