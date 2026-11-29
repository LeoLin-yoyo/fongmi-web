<template>
  <div class="manage-page container page">
    <BackTop />

    <header class="page-head manage-head">
      <div>
        <div class="eyebrow">MANAGEMENT</div>
        <h1 class="page-title">管理中心</h1>
        <p class="page-sub">订阅资源、聚合目录、播放偏好与系统服务，按模块分开管理</p>
      </div>
      <div v-if="badge" class="manage-badge">
        <span class="badge-dot" />
        {{ badge }}
      </div>
    </header>

    <div class="manage-layout">
      <nav class="manage-nav" aria-label="管理模块">
        <button
          v-for="p in panels"
          :key="p.key"
          class="manage-nav-item"
          :class="{ active: active === p.key }"
          @click="select(p.key)"
        >
          <AppIcon :name="p.icon" :size="17" />
          <span class="nav-label">{{ p.label }}</span>
          <span v-if="p.key === 'aggregation' && aggTotal" class="nav-badge">{{ aggTotal }}</span>
        </button>
      </nav>

      <div class="manage-content">
        <component :is="currentPanel" v-if="currentPanel" @navigate="select" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import BackTop from '@/components/BackTop.vue'
import AppIcon from '@/components/AppIcon.vue'
import { aggAPI } from '@/api/agg'
import OverviewPanel from './settings/OverviewPanel.vue'
import SourcesPanel from './settings/SourcesPanel.vue'
import AggregationPanel from './settings/AggregationPanel.vue'
import PlaybackPanel from './settings/PlaybackPanel.vue'
import LocalPanel from './settings/LocalPanel.vue'
import ServicesPanel from './settings/ServicesPanel.vue'

const panels = [
  { key: 'overview', label: '概览', icon: 'home', component: OverviewPanel },
  { key: 'sources', label: '订阅源', icon: 'tv', component: SourcesPanel },
  { key: 'aggregation', label: '聚合中心', icon: 'film', component: AggregationPanel },
  { key: 'playback', label: '播放与代理', icon: 'play', component: PlaybackPanel },
  { key: 'local', label: '本地视频', icon: 'folder', component: LocalPanel },
  { key: 'services', label: '服务与集成', icon: 'settings', component: ServicesPanel },
]

const KEYS = panels.map((p) => p.key)
const active = ref(readHash())
const aggTotal = ref(0)
const aggPlayable = ref(0)
const badge = computed(() =>
  aggTotal.value
    ? `${aggTotal.value} 个聚合源 · ${aggPlayable.value} 个优选可播`
    : '',
)

const currentPanel = computed(() => panels.find((p) => p.key === active.value)?.component)

function readHash(): string {
  const h = window.location.hash.replace(/^#/, '')
  return KEYS.includes(h) ? h : 'overview'
}

function scrollContainer() {
  return document.querySelector<HTMLElement>('.n-layout--absolute-positioned > .n-layout-scroll-container')
}

function select(key: string) {
  if (!KEYS.includes(key)) return
  active.value = key
  try {
    history.replaceState(null, '', `#${key}`)
  } catch {
    /* 忽略 hash 写入失败 */
  }
  scrollContainer()?.scrollTo({ top: 0 })
}

function onHashChange() {
  active.value = readHash()
}

async function loadBadge() {
  try {
    const res: any = await aggAPI.status()
    aggTotal.value = res?.counts?.total ?? 0
    aggPlayable.value = res?.probe?.playable ?? 0
  } catch {
    /* 徽标非关键 */
  }
}

onMounted(() => {
  window.addEventListener('hashchange', onHashChange)
  loadBadge()
})

onBeforeUnmount(() => {
  window.removeEventListener('hashchange', onHashChange)
})
</script>

<style scoped>
.manage-page {
  max-width: 1240px;
}

.manage-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.manage-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 7px 14px;
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
  background: var(--surface);
  font-size: 12px;
  color: var(--text-2);
  white-space: nowrap;
}

.badge-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ok, #4ade80);
}

.manage-layout {
  display: grid;
  grid-template-columns: 210px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
  margin-top: 20px;
}

.manage-nav {
  position: sticky;
  top: calc(var(--header-h) + 16px);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.manage-nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--text-3);
  font-size: 13px;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: background var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.manage-nav-item:hover {
  background: rgba(128, 128, 128, 0.08);
  color: var(--text);
}

.manage-nav-item.active {
  background: var(--text);
  color: var(--bg);
  font-weight: 600;
}

.nav-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-badge {
  flex-shrink: 0;
  padding: 1px 7px;
  border-radius: var(--r-pill);
  background: rgba(128, 128, 128, 0.18);
  font-size: 10.5px;
}

.manage-nav-item.active .nav-badge {
  background: rgba(0, 0, 0, 0.16);
}

.manage-content {
  min-width: 0;
}

@media (max-width: 900px) {
  .manage-layout {
    grid-template-columns: 1fr;
    gap: 14px;
    margin-top: 14px;
  }

  .manage-nav {
    position: sticky;
    top: var(--header-h);
    z-index: 10;
    flex-direction: row;
    gap: 6px;
    overflow-x: auto;
    padding: 8px 0;
    background: var(--bg);
    border-bottom: 1px solid var(--line);
    scrollbar-width: none;
  }

  .manage-nav::-webkit-scrollbar {
    display: none;
  }

  .manage-nav-item {
    width: auto;
    flex-shrink: 0;
    padding: 7px 12px;
    border-radius: var(--r-pill);
  }

  .manage-nav-item .nav-badge {
    display: none;
  }
}
</style>
