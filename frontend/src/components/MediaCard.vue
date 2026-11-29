<template>
  <article class="media-card" :class="{ 'is-wide': variant === 'wide' }" role="button" tabindex="0" @click="$emit('click')" @keyup.enter="$emit('click')">
    <div class="mc-cover">
      <img :src="src" :alt="name || '封面'" :loading="lazy ? 'lazy' : 'eager'" @error="onError" />
      <span v-if="remarks" class="mc-remarks">{{ remarks }}</span>
      <span v-if="badge" class="mc-badge">{{ badge }}</span>
      <span v-if="rating" class="mc-rating">
        <AppIcon name="star" :size="12" :stroke-width="0" class="star" />
        {{ rating }}
      </span>
      <span v-if="showPlay" class="mc-play" aria-hidden="true">
        <AppIcon name="play" :size="18" />
      </span>
      <span v-if="progress !== undefined && progress !== null" class="mc-progress">
        <i :style="{ width: Math.min(100, Math.max(0, progress)) + '%' }" />
      </span>
    </div>
    <div class="mc-body">
      <div class="mc-title">{{ name || '未命名' }}</div>
      <div class="mc-meta">
        <template v-if="meta">{{ meta }}</template>
        <template v-else>
          <span v-if="year">{{ year }}</span>
          <span v-if="year && area" class="dot">·</span>
          <span v-if="area">{{ area }}</span>
          <span v-if="(year || area) && siteName" class="dot">·</span>
          <span v-if="siteName" class="mc-site">{{ siteName }}</span>
        </template>
      </div>
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

const props = withDefaults(
  defineProps<{
    name?: string
    pic?: string
    remarks?: string
    year?: string | number
    area?: string
    rating?: string | number
    siteName?: string
    /** 自定义副标题，优先于 year/area/siteName */
    meta?: string
    /** 观看进度 0-100 */
    progress?: number
    /** 右上角额外徽标，如「3源」 */
    badge?: string
    showPlay?: boolean
    lazy?: boolean
    variant?: 'poster' | 'wide'
  }>(),
  { showPlay: true, lazy: true, variant: 'poster' },
)

defineEmits<{ click: [] }>()

/** 无封面时的占位图：深色渐变 + 极简播放器轮廓 */
const DEFAULT_POSTER =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 450">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="#1e1e25"/><stop offset="1" stop-color="#101014"/>' +
      '</linearGradient></defs>' +
      '<rect width="300" height="450" fill="url(#g)"/>' +
      '<rect x="96" y="176" width="108" height="76" rx="12" fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="6"/>' +
      '<path d="M141 203v24l20-12z" fill="rgba(255,255,255,0.2)"/>' +
      '<text x="150" y="300" text-anchor="middle" font-family="sans-serif" font-size="14" fill="rgba(255,255,255,0.22)">FongMi TV</text>' +
      '</svg>',
  )

const failed = ref(false)
watch(
  () => props.pic,
  () => {
    failed.value = false
  },
)

const src = computed(() => (failed.value || !props.pic ? DEFAULT_POSTER : props.pic))

function onError() {
  failed.value = true
}
</script>

<style scoped>
.media-card {
  position: relative;
  min-width: 0;
  cursor: pointer;
  border-radius: var(--r-m);
  transition: transform var(--t-med) var(--ease);
}

.media-card:hover {
  transform: translateY(-3px);
}

.mc-cover {
  position: relative;
  aspect-ratio: 2 / 3;
  overflow: hidden;
  border-radius: var(--r-m);
  background: var(--surface-2);
  border: 1px solid var(--line);
}

.mc-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 500ms var(--ease), opacity var(--t-med) var(--ease);
}

.media-card:hover .mc-cover img {
  transform: scale(1.045);
}

.mc-cover::after {
  content: '';
  position: absolute;
  inset: auto 0 0 0;
  height: 42%;
  background: linear-gradient(to top, rgba(0, 0, 0, 0.55), transparent);
  opacity: 0;
  transition: opacity var(--t-med) var(--ease);
  pointer-events: none;
}

.media-card:hover .mc-cover::after {
  opacity: 1;
}

.mc-remarks {
  position: absolute;
  top: 8px;
  left: 8px;
  max-width: calc(100% - 16px);
  padding: 3px 8px;
  border-radius: var(--r-pill);
  background: rgba(10, 10, 12, 0.62);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  color: rgba(255, 255, 255, 0.9);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mc-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 3px 8px;
  border-radius: var(--r-pill);
  background: rgba(10, 10, 12, 0.62);
  backdrop-filter: blur(8px);
  color: var(--gold);
  font-size: 10.5px;
  font-weight: 650;
}

.mc-rating {
  position: absolute;
  right: 8px;
  bottom: 8px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  color: var(--gold);
  font-size: 12px;
  font-weight: 700;
  text-shadow: 0 1px 6px rgba(0, 0, 0, 0.7);
}
.mc-rating .star {
  fill: var(--gold);
}

.mc-play {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  opacity: 0;
  transition: opacity var(--t-med) var(--ease);
  pointer-events: none;
}
.mc-play :deep(svg) {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  padding: 12px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.92);
  color: #0a0a0c;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}
.media-card:hover .mc-play {
  opacity: 1;
}

.mc-progress {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: rgba(255, 255, 255, 0.22);
}
.mc-progress i {
  display: block;
  height: 100%;
  background: var(--brand);
}

.mc-body {
  padding: 9px 2px 0;
  min-width: 0;
}

.mc-title {
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: color var(--t-fast) var(--ease);
}

.mc-meta {
  margin-top: 3px;
  font-size: 11.5px;
  color: var(--text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.mc-meta .dot {
  margin: 0 4px;
}
.mc-site {
  color: var(--text-3);
}

/* 横版（继续观看等场景） */
.media-card.is-wide .mc-cover {
  aspect-ratio: 16 / 10;
}
</style>
