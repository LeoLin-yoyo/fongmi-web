<template>
  <div class="history-page container page">
    <header class="page-head">
      <div>
        <div class="eyebrow">我的</div>
        <h1 class="page-title">观看历史</h1>
        <p class="page-sub">看到哪、看到第几集，都替你记着</p>
      </div>
      <div class="head-actions">
        <button v-if="list.length" class="btn btn-ghost btn-sm" @click="clearAll">清空记录</button>
      </div>
    </header>

    <div class="chip-row my-tabs">
      <router-link to="/history" class="chip active">观看历史</router-link>
      <router-link to="/keep" class="chip">我的收藏</router-link>
    </div>

    <div v-if="loading" class="loading"><n-spin size="large" /></div>

    <div v-else-if="!list.length" class="empty-block">
      <AppIcon name="clock" :size="38" />
      <div class="empty-title">还没有观看记录</div>
      <div class="empty-desc">随便点开一部，进度会自动保存</div>
      <router-link to="/" class="btn btn-ghost btn-sm">去首页看看</router-link>
    </div>

    <div v-else class="history-list">
      <div v-for="item in list" :key="item.id" class="history-card" @click="goPlay(item)">
        <div class="h-cover">
          <img :src="imgUrl(item.pic, item.name) || defaultPic" :alt="item.name" loading="lazy" />
        </div>
        <div class="h-info">
          <div class="h-name">{{ item.name }}</div>
          <div class="h-meta">
            <span v-if="item.episode && !/^https?:/i.test(item.episode)" class="h-episode">{{ item.episode }}</span>
            <span>{{ formatTime(item.time) }}</span>
          </div>
        </div>
        <button class="h-remove" aria-label="删除记录" @click.stop="remove(item.id)">
          <AppIcon name="close" :size="16" />
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { NSpin } from 'naive-ui'
import { historyAPI } from '@/api/vod'
import { imgUrl } from '@/api/img'
import { openPlayPage } from '@/utils/navigation'
import AppIcon from '@/components/AppIcon.vue'

const list = ref<any[]>([])
const loading = ref(false)
const defaultPic = imgUrl('')

onMounted(loadList)

async function loadList() {
  loading.value = true
  try {
    const res: any = await historyAPI.list(1, 500)
    // 历史脏数据可能没有片名（早期进度上报把元数据抹空），空白行没有展示与续看价值
    list.value = (res?.items || (Array.isArray(res) ? res : [])).filter((h: any) => h.name)
  } finally {
    loading.value = false
  }
}

function formatTime(t: string) {
  if (!t) return ''
  try { return new Date(t).toLocaleString('zh-CN') } catch { return t }
}

function goPlay(item: any) {
  // 优先进详情页续看（可换源/选集），老数据没有站点信息时回退直连播放
  if (item.site_key && item.vod_id) {
    openPlayPage({ path: `/detail/${item.site_key}/${item.vod_id}`, query: { autoplay: '1' } }, 'vod')
  } else if (item.episode) {
    openPlayPage({ path: '/play', query: { url: item.episode } }, 'vod')
  }
}

async function remove(id: number) {
  await historyAPI.delete(id)
  await loadList()
}

async function clearAll() {
  await historyAPI.clear()
  list.value = []
}
</script>

<style scoped>
.my-tabs {
  margin-bottom: 20px;
}

.loading {
  display: flex;
  justify-content: center;
  padding: 80px 0;
}

.history-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 10px;
}

.history-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
  cursor: pointer;
  transition: background var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
}

.history-card:hover {
  background: var(--surface-2);
  border-color: var(--line-strong);
}

.h-cover {
  width: 52px;
  flex: 0 0 auto;
  aspect-ratio: 2 / 3;
  border-radius: 8px;
  overflow: hidden;
  background: var(--surface-2);
}
.h-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.h-info {
  flex: 1;
  min-width: 0;
}

.h-name {
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-bottom: 4px;
}

.h-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: var(--text-3);
}

.h-episode {
  padding: 1px 7px;
  border-radius: var(--r-pill);
  background: rgba(128, 128, 128, 0.14);
  color: var(--text-2);
  font-size: 11px;
}

.h-remove {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  border: 0;
  border-radius: 50%;
  background: none;
  color: var(--text-3);
  cursor: pointer;
  opacity: 0;
  transition: opacity var(--t-fast) var(--ease), background var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}
.history-card:hover .h-remove {
  opacity: 1;
}
.h-remove:hover {
  background: rgba(255, 69, 58, 0.14);
  color: var(--new);
}

@media (hover: none) {
  .h-remove {
    opacity: 1;
  }
}
</style>
