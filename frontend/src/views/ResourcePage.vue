<template>
  <div class="res-page container page">
    <BackTop />
    <header class="page-head">
      <div>
        <div class="eyebrow">资源</div>
        <h1 class="page-title">资源详情</h1>
      </div>
      <div class="head-actions">
        <button class="btn btn-ghost btn-sm" @click="$router.back()">
          <AppIcon name="arrowLeft" :size="15" />
          返回
        </button>
      </div>
    </header>

    <div v-if="loading" class="loading-area"><n-spin size="large" /></div>

    <div v-else-if="!entry" class="empty-block">
      <AppIcon name="film" :size="38" />
      <div class="empty-title">资源不存在或已失效</div>
    </div>

    <div v-else class="res-card">
      <div class="res-main">
        <div class="res-badge">{{ entry.kind === 'tg' ? 'TG' : '网盘' }}</div>
        <div class="res-name" :title="entry.name">{{ entry.name }}</div>
        <div class="res-meta">
          <span v-if="entry.size">{{ formatSize(entry.size) }}</span>
          <span class="res-site">{{ entry.site_key }}</span>
        </div>
      </div>
      <div class="res-actions">
        <n-button type="primary" :loading="playing" @click="play">播放</n-button>
        <n-button ghost :loading="downloading" @click="download">下载</n-button>
      </div>
      <n-alert v-if="notice" :type="noticeType" class="res-notice">{{ notice }}</n-alert>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useMessage, NButton, NSpin, NAlert } from 'naive-ui'
import { resourceAPI, type ResourceEntry } from '@/api/resources'
import { downloadAPI } from '@/api/downloads'
import { formatSize } from '@/utils/format'
import BackTop from '@/components/BackTop.vue'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const message = useMessage()

const entry = ref<ResourceEntry | null>(null)
const loading = ref(true)
const playing = ref(false)
const downloading = ref(false)
const notice = ref('')
const noticeType = ref<'warning' | 'error' | 'info'>('warning')

async function load() {
  loading.value = true
  try {
    const res: any = await resourceAPI.detail(route.params.id as string)
    entry.value = res.data
  } catch (e: any) {
    if (e?.response?.status === 404) entry.value = null
    else message.error(e?.response?.data?.detail || '加载失败')
  } finally {
    loading.value = false
  }
}

async function resolveUrl(): Promise<{ url: string; name: string; playable: boolean } | null> {
  try {
    const res: any = await resourceAPI.play(entry.value!.id)
    return res.data
  } catch (e: any) {
    const detail = e?.response?.data?.detail || '获取播放地址失败'
    notice.value = detail
    noticeType.value = e?.response?.status === 410 ? 'warning' : 'error'
    message.error(detail)
    return null
  }
}

async function play() {
  if (!entry.value) return
  playing.value = true
  try {
    const info = await resolveUrl()
    if (!info) return
    if (!info.playable) notice.value = '该文件浏览器无法直接播放，建议下载后用本地播放器'
    window.open(`/play?url=${encodeURIComponent(info.url)}&title=${encodeURIComponent(info.name)}`, '_blank')
  } finally {
    playing.value = false
  }
}

async function download() {
  if (!entry.value) return
  downloading.value = true
  try {
    const info = await resolveUrl()
    if (!info) return
    if (entry.value.kind === 'tg') {
      // TG：直接用统一引擎下载（url 为 /api/tg/stream 相对路径，需补全主机）
      const abs = info.url.startsWith('http') ? info.url : window.location.origin + info.url
      await downloadAPI.add({ url: abs, name: info.name, source: 'tg' })
    } else {
      // 网盘：走 pan 下载入队（复用 token）
      const token = info.url.split('/').pop() || ''
      await (await import('@/api/pan')).panAPI.download(token)
    }
    message.success(`已加入下载队列：${info.name}`)
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '下载失败')
  } finally {
    downloading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.res-page { max-width: 900px; }
.loading-area { display: flex; justify-content: center; padding: 80px 0; }
.res-card {
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  padding: clamp(20px, 2.6vw, 32px);
  background: var(--surface);
}
.res-main { margin-bottom: 22px; }
.res-badge {
  display: inline-block;
  font-size: 11.5px;
  padding: 3px 10px;
  border-radius: var(--r-pill);
  background: rgba(128, 128, 128, 0.14);
  color: var(--text-2);
  margin-bottom: 12px;
}
.res-name { font-size: clamp(18px, 2vw, 22px); font-weight: 700; line-height: 1.4; word-break: break-all; }
.res-meta { display: flex; gap: 14px; font-size: 13px; color: var(--text-3); margin-top: 10px; }
.res-site { color: var(--text-3); }
.res-actions { display: flex; gap: 12px; }
.res-notice { margin-top: 16px; }
</style>
