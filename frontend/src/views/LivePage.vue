<template>
  <div class="live-page">
    <header class="page-head live-head">
      <div>
        <div class="eyebrow">直播</div>
        <h1 class="page-title">IPTV 电视直播</h1>
        <p class="page-sub" v-if="aggChannelCount">{{ aggChannelCount }} 个实测可用频道 · 按分组选择即可播放</p>
        <p class="page-sub" v-else>直播目录为空 · 请到「管理中心 → 聚合中心」重建并测活</p>
      </div>
    </header>

    <!-- Source selector -->
    <div v-if="sources.length" class="source-bar chip-row">
      <button
        v-for="(src, idx) in sources"
        :key="src.key ?? idx"
        :class="['chip', { active: currentSource === src.key }]"
        @click="switchSource(src.key)"
      >
        <span class="tag-name">{{ src.name }}</span>
        <span v-if="loadingSource === src.key" class="tag-loading"></span>
      </button>
    </div>

    <div class="live-content">
      <!-- Left: Channel list -->
      <div class="groups-panel">
        <div v-if="loading" class="loading-area">
          <n-skeleton width="100%" :height="40" v-for="i in 6" :key="i" style="margin-bottom:8px" />
        </div>

        <template v-if="!loading">
          <div class="channel-search" v-if="flatChannels.length > 0">
            <span class="search-icon">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
              </svg>
            </span>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索频道..."
              class="search-input"
            />
          </div>

          <div class="groups-control" v-if="filteredChannels.length > 0">
            <button
              class="collapse-all-btn"
              @click="allCollapsed ? expandAll() : collapseAll()"
            >
              {{ allCollapsed ? '全部展开' : '全部折叠' }}
            </button>
          </div>

          <template v-for="group in filteredChannels" :key="group.name">
            <div class="group-section">
              <div class="group-title" @click="toggleGroup(group.name)">
                <span class="group-arrow">{{ collapsedGroups[group.name] ? '▶' : '▼' }}</span>
                <span class="group-name">{{ group.name }}</span>
                <span class="group-count" v-if="group.channels.length">{{ group.channels.length }}</span>
              </div>
              <div class="channels-list" v-if="!collapsedGroups[group.name]">
                <div
                  v-for="(ch, idx) in group.channels"
                  :key="idx"
                  :class="['channel-item', { active: currentChannel?.name === ch.name }]"
                  @click="playChannel(ch)"
                >
                  <button class="ch-fav" @click.stop="toggleFavorite(ch.name)" :title="isFavorite(ch.name) ? '取消收藏' : '收藏'">
                    {{ isFavorite(ch.name) ? '★' : '☆' }}
                  </button>
                  <span class="ch-name">{{ ch.name }}</span>
                  <span class="ch-lines-badge" v-if="ch.urls && ch.urls.length > 1">{{ ch.urls.length }}路</span>
                  <span v-if="currentChannel?.name === ch.name && isPlaying" class="ch-live">● LIVE</span>
                </div>
              </div>
            </div>
          </template>

          <div v-if="!flatChannels.length" class="no-channels">
            <p v-if="!sources.length">聚合直播目录为空：请到「管理中心 → 聚合中心」重建直播目录并执行线路测活</p>
            <p v-else>暂无可用频道，可到管理中心重新测活后再试</p>
          </div>
          <div v-if="searchQuery && filteredChannels.length === 0 && flatChannels.length > 0" class="no-channels">
            <p>未找到匹配的频道</p>
          </div>
        </template>
      </div>

      <!-- Right: Player -->
      <div class="player-panel">
        <div v-if="currentUrl" class="player-wrapper">
          <video ref="videoRef" controls autoplay preload="auto" style="width:100%;height:100%;background:#000;border-radius:8px"></video>
          <div class="player-overlay">
            <div class="player-info">
              <span class="player-ch-name">{{ currentChannel?.name }}</span>
              <span class="player-line-info" v-if="currentChannel && currentChannel.urls && currentChannel.urls.length > 1">
                线路 {{ currentLineIndex + 1 }} / {{ currentChannel.urls.length }}
              </span>
              <span class="player-resolution" v-if="videoResolution">{{ videoResolution }}</span>
            </div>
            <div class="player-actions">
              <button class="proxy-toggle" @click="toggleProxy" :title="useProxy ? '当前：代理模式（点击切换直连）' : '当前：直连模式（点击切换代理）'">
                {{ useProxy ? '代理' : '直连' }}
              </button>
              <button
                v-if="currentChannel && currentChannel.urls && currentChannel.urls.length > 1"
                class="line-switch-btn"
                @click="switchLine"
                title="切换线路"
              >
                换线
              </button>
            </div>
          </div>
          <div class="player-buffer-bar" v-if="bufferPercent > 0">
            <div class="buffer-fill" :style="{ width: bufferPercent + '%' }"></div>
          </div>
          <div v-if="isBuffering" class="buffering-indicator">
            <div class="buffering-spinner"></div>
            <span class="buffering-text" v-if="downloadSpeed">{{ downloadSpeed }}</span>
          </div>
          <div class="epg-panel">
            <div v-if="epgLoading" class="epg-loading">加载节目单...</div>
            <template v-else-if="epgPrograms.length > 0">
              <div class="epg-now" v-if="nowProgram">
                <span class="epg-label">现在</span>
                <span class="epg-title">{{ nowProgram.title }}</span>
                <span class="epg-time">{{ formatEpgTime(nowProgram.start) }} - {{ formatEpgTime(nowProgram.stop) }}</span>
              </div>
              <div class="epg-next" v-if="nextProgram">
                <span class="epg-label">接下来</span>
                <span class="epg-title">{{ nextProgram.title }}</span>
                <span class="epg-time">{{ formatEpgTime(nextProgram.start) }}</span>
              </div>
            </template>
            <div v-else class="epg-empty">暂无节目信息</div>
          </div>
        </div>
        <div v-else class="player-placeholder">
          <p>选择左侧频道开始播放</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue'
import { NSkeleton } from 'naive-ui'
import { usePlayer } from '@/composables/usePlayer'

const sources = ref<any[]>([])
const channelsMap = ref<Record<number, any[]>>({})
const currentSource = ref(0)
const aggChannelCount = ref(0)
const currentChannel = ref<any>(null)
const currentLineIndex = ref(0)
const isPlaying = ref(false)
const loading = ref(false)
const loadingSource = ref(-1)
const searchQuery = ref('')
const collapsedGroups = ref<Record<string, boolean>>({})

const allEpgData = ref<{ channel: string; start: string; stop: string; title: string; desc: string }[]>([])
const epgLoading = ref(false)
const epgFetched = ref(false)
const favoriteChannels = ref<string[]>([])

const { videoRef, videoResolution, bufferPercent, isBuffering, downloadSpeed, initPlayer, setupVideoEvents, resetVideoInfo, useProxy, playErrorCallback } = usePlayer()
let liveRetry = 0

/** 直播播放失败：自动切下一条线路（最多 2 次），避免直接黑屏 */
function onLiveError() {
  const ch = currentChannel.value
  if (!ch?.urls || ch.urls.length <= 1 || liveRetry >= 2) {
    window.$message?.warning('该频道线路暂时不可用，稍后重试或换一个频道')
    return
  }
  liveRetry += 1
  switchLine()
}
playErrorCallback.value = onLiveError

const currentUrl = computed(() => {
  const ch = currentChannel.value
  if (!ch || !ch.urls || ch.urls.length === 0) return ''
  return ch.urls[currentLineIndex.value] || ch.urls[0]
})

const currentHeaders = computed(() => {
  const ch = currentChannel.value
  if (!ch || !ch.headers || ch.headers.length === 0) return null
  return ch.headers[currentLineIndex.value] || null
})

const currentChannels = computed(() => channelsMap.value[currentSource.value] || [])

const flatChannels = computed(() => {
  const result: { name: string; urls: string[] }[] = []
  for (const group of currentChannels.value) {
    if (group.channels) {
      for (const ch of group.channels) {
        result.push(ch)
      }
    }
  }
  return result
})

const filteredChannels = computed(() => {
  const q = searchQuery.value.toLowerCase().trim()
  if (!q) return currentChannels.value

  return currentChannels.value
    .map(group => ({
      ...group,
      channels: group.channels.filter((ch: any) =>
        ch.name.toLowerCase().includes(q)
      )
    }))
    .filter(group => group.channels.length > 0)
})

const currentChannelPrograms = computed(() => {
  if (!currentChannel.value || !allEpgData.value.length) return []
  return allEpgData.value.filter(p => {
    const chName = currentChannel.value.name.toLowerCase()
    return p.channel.toLowerCase().includes(chName) || chName.includes(p.channel.toLowerCase())
  })
})

const nowProgram = computed(() => {
  const now = new Date()
  return currentChannelPrograms.value.find(p => {
    const start = parseEpgTime(p.start)
    const stop = parseEpgTime(p.stop)
    return start <= now && stop >= now
  })
})

const nextProgram = computed(() => {
  const now = new Date()
  const upcoming = currentChannelPrograms.value
    .filter(p => parseEpgTime(p.start) > now)
    .sort((a, b) => parseEpgTime(a.start).getTime() - parseEpgTime(b.start).getTime())
  return upcoming[0] || null
})

const epgPrograms = computed(() => currentChannelPrograms.value)

function parseEpgTime(t: string): Date {
  if (!t) return new Date(0)
  const y = t.substring(0, 4)
  const m = t.substring(4, 6)
  const d = t.substring(6, 8)
  const hh = t.substring(8, 10)
  const mm = t.substring(10, 12)
  const ss = t.substring(12, 14)
  return new Date(`${y}-${m}-${d}T${hh}:${mm}:${ss}`)
}

function formatEpgTime(t: string): string {
  try {
    const d = parseEpgTime(t)
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  } catch { return t }
}

async function loadEpg() {
  if (epgFetched.value) return
  // 聚合直播源没有 EPG
  if (currentSource.value < 0) {
    allEpgData.value = []
    epgFetched.value = true
    return
  }
  epgLoading.value = true
  try {
    const { liveAPI } = await import('@/api/vod')
    const res: any = await liveAPI.epg(currentSource.value)
    allEpgData.value = res?.epg || []
    epgFetched.value = true
  } catch { allEpgData.value = [] }
  finally { epgLoading.value = false }
}

function loadFavorites() {
  try {
    const saved = localStorage.getItem('fongmi_live_favorites')
    favoriteChannels.value = saved ? JSON.parse(saved) : []
  } catch { favoriteChannels.value = [] }
}

function saveFavorites() {
  localStorage.setItem('fongmi_live_favorites', JSON.stringify(favoriteChannels.value))
}

function toggleFavorite(chName: string) {
  const idx = favoriteChannels.value.indexOf(chName)
  if (idx >= 0) favoriteChannels.value.splice(idx, 1)
  else favoriteChannels.value.push(chName)
  saveFavorites()
}

function isFavorite(chName: string) {
  return favoriteChannels.value.includes(chName)
}

const allCollapsed = computed(() => {
  const groups = filteredChannels.value
  if (!groups.length) return false
  return groups.every(g => collapsedGroups.value[g.name])
})

function toggleGroup(name: string) {
  collapsedGroups.value[name] = !collapsedGroups.value[name]
}

function collapseAll() {
  for (const g of filteredChannels.value) {
    collapsedGroups.value[g.name] = true
  }
}

function expandAll() {
  for (const g of filteredChannels.value) {
    collapsedGroups.value[g.name] = false
  }
}

function playChannel(ch: any) {
  if (currentChannel.value?.name === ch.name && isPlaying.value) {
    switchLine()
    return
  }
  resetVideoInfo()
  currentChannel.value = ch
  currentLineIndex.value = 0
  liveRetry = 0
  isPlaying.value = true
  nextTick(() => {
    setupVideoEvents()
    initPlayer(ch.urls[0], currentHeaders.value)
  })
  if (!epgFetched.value) setTimeout(() => loadEpg(), 1000)
}

function switchLine() {
  const ch = currentChannel.value
  if (!ch || !ch.urls || ch.urls.length <= 1) return
  const next = (currentLineIndex.value + 1) % ch.urls.length
  currentLineIndex.value = next
  resetVideoInfo()
  nextTick(() => {
    setupVideoEvents()
    initPlayer(ch.urls[next], currentHeaders.value)
  })
}

function toggleProxy() {
  useProxy.value = !useProxy.value
  if (currentChannel.value) {
    const ch = currentChannel.value
    resetVideoInfo()
    nextTick(() => {
      setupVideoEvents()
      initPlayer(ch.urls[currentLineIndex.value], currentHeaders.value)
    })
  }
  window.$message?.info(useProxy.value ? '已切换为代理模式' : '已切换为直连模式')
}

onMounted(async () => {
  loadFavorites()
  await loadSources()
  if (sources.value.length > 0) {
    await switchSource(sources.value[0].key)
  }
})

async function loadSources() {
  // 使用端只暴露聚合优选后的直播目录：原始直播源（配置 lives / 直接导入）
  // 只在管理中心管理，经过「聚合 → 线路测活 → 分类」后才会出现在这里。
  // 否则会把 189 个未经验证的源原样列出，点到坏源就是「该源无频道数据」。
  try {
    const { liveAggAPI } = await import('@/api/liveAgg')
    const agg: any = await liveAggAPI.channels()
    const groups = (agg?.groups || [])
      .filter((g: any) => g.count > 0)
      .map((g: any) => ({
        name: g.name,
        channels: (g.channels || []).map((ch: any) => ({
          name: ch.name,
          urls: (ch.routes || []).map((r: any) => r.url),
          headers: [],
        })),
      }))
    if (groups.length) {
      channelsMap.value[-1] = groups
      aggChannelCount.value = agg?.counts?.channels || 0
      sources.value = [{ key: -1, name: `聚合直播（${aggChannelCount.value}）` }]
    } else {
      sources.value = []
    }
  } catch {
    sources.value = []
  }
}

async function switchSource(idx: number) {
  currentSource.value = idx
  currentChannel.value = null
  currentLineIndex.value = 0
  isPlaying.value = false
  searchQuery.value = ''
  collapsedGroups.value = {}

  if (channelsMap.value[idx]) {
    channelsMap.value[idx] = [...channelsMap.value[idx]]
    return
  }
  await loadChannels(idx)
}

async function loadChannels(idx: number) {
  // 聚合直播源在 loadSources 时已就绪
  if (idx < 0) return
  if (channelsMap.value[idx]) return
  loading.value = true
  loadingSource.value = idx
  try {
    const { liveAPI } = await import('@/api/vod')
    const res = await liveAPI.channels(idx)
    const data = Array.isArray(res) ? res : (Array.isArray(res?.data) ? res.data : [])
    channelsMap.value[idx] = data
  } catch (e: any) {
    window.$message?.error('加载频道列表失败')
    channelsMap.value[idx] = []
  } finally {
    loading.value = false
    loadingSource.value = -1
  }
}
</script>

<style scoped>
.live-page { padding: 20px var(--gutter) 48px; max-width: var(--container); margin: 0 auto; }
.live-head { margin-bottom: 18px; }
.source-bar { margin-bottom: 18px; }
.tag-name { white-space: nowrap; }
.tag-loading { width: 12px; height: 12px; border: 2px solid currentColor; border-top-color: transparent; border-radius: 50%; animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.live-content {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}

.groups-panel {
  position: sticky;
  top: calc(var(--header-h) + 16px);
  max-height: calc(100vh - var(--header-h) - 90px);
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  padding: 10px;
}
.loading-area { padding: 12px 0; }

.channel-search {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 12px; margin-bottom: 10px;
  background: rgba(128, 128, 128, 0.1); border-radius: var(--r-pill);
}
.search-icon { font-size: 13px; flex-shrink: 0; display:flex; align-items:center; color: var(--text-3); }
.search-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--text); font-size: 13px; width: 100%;
}
.search-input::placeholder { color: var(--text-3); }

.groups-control { display: flex; justify-content: flex-end; margin-bottom: 6px; }
.collapse-all-btn {
  padding: 3px 12px; font-size: 11px; border: 1px solid var(--line);
  border-radius: var(--r-pill); background: transparent; color: var(--text-3);
  cursor: pointer; transition: all 0.15s;
}
.collapse-all-btn:hover { color: var(--text); border-color: var(--line-strong); }

.group-section { margin-bottom: 4px; }
.group-title {
  display: flex; align-items: center; gap: 8px;
  padding: 9px 10px; border-radius: 10px; margin-bottom: 2px;
  cursor: pointer; user-select: none; transition: background 0.15s;
}
.group-title:hover { background: rgba(128, 128, 128, 0.1); }
.group-arrow { font-size: 9px; color: var(--text-3); width: 10px; flex-shrink: 0; }
.group-name { flex: 1; font-size: 13px; font-weight: 650; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.group-count { font-size: 11px; color: var(--text-3); background: rgba(128, 128, 128, 0.12); padding: 1px 8px; border-radius: var(--r-pill); }

.channels-list { display: flex; flex-direction: column; gap: 2px; padding-left: 20px; }
.channel-item { display: flex; align-items: center; gap: 6px; padding: 8px 10px; border-radius: 8px; cursor: pointer; transition: all 0.15s; font-size: 13px; color: var(--text-2); }
.channel-item:hover { background: rgba(128, 128, 128, 0.1); color: var(--text); }
.channel-item.active { background: var(--text); color: var(--bg); font-weight: 600; }
.ch-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ch-lines-badge { font-size: 10px; color: var(--text-3); background: rgba(128, 128, 128, 0.14); padding: 1px 6px; border-radius: var(--r-pill); flex-shrink: 0; }
.channel-item.active .ch-lines-badge { color: var(--bg); background: rgba(0, 0, 0, 0.12); }
.ch-fav { background: none; border: none; cursor: pointer; font-size: 14px; color: var(--text-3); padding: 0 2px; flex-shrink: 0; line-height: 1; }
.ch-fav:hover { color: var(--gold); }
.channel-item.active .ch-fav { color: var(--bg); }
.ch-live { font-size: 10px; color: var(--brand); animation: blink 1.5s infinite; flex-shrink: 0; }
@keyframes blink { 50% { opacity: 0.3; } }

.epg-panel { position: absolute; bottom: 0; left: 0; right: 0; padding: 10px 14px; background: linear-gradient(to top, rgba(0,0,0,0.8), transparent); pointer-events: none; }
.epg-loading { font-size: 12px; color: #888; }
.epg-now, .epg-next { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 2px; }
.epg-label { font-size: 10px; padding: 1px 6px; border-radius: 4px; flex-shrink: 0; }
.epg-now .epg-label { background: rgba(255,80,80,0.8); color: #fff; }
.epg-next .epg-label { background: rgba(255,255,255,0.15); color: #aaa; }
.epg-title { color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.epg-time { font-size: 11px; color: #888; flex-shrink: 0; }
.epg-empty { font-size: 12px; color: #555; }

.no-channels { padding: 40px 0; text-align: center; }
.no-channels p { color: #888; }

.player-panel {
  background: #000;
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  overflow: hidden;
  aspect-ratio: 16 / 9;
  position: relative;
}
.player-wrapper { width: 100%; height: 100%; position: relative; }
.player-overlay {
  position: absolute; top: 0; left: 0; right: 0;
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 16px;
  background: linear-gradient(to bottom, rgba(0,0,0,0.7), transparent);
  pointer-events: none;
}
.player-overlay > * { pointer-events: auto; }
.player-info { display: flex; align-items: center; gap: 8px; }
.player-actions { display: flex; align-items: center; gap: 6px; }
.proxy-toggle {
  padding: 4px 12px; font-size: 11px; border: 1px solid rgba(255,255,255,0.25);
  border-radius: 12px; background: rgba(0,0,0,0.4); color: #ccc;
  cursor: pointer; transition: all 0.15s;
}
.proxy-toggle:hover { background: rgba(255,255,255,0.12); color: #fff; border-color: var(--n-primary-color); }
.player-ch-name { font-size: 14px; font-weight: 600; text-shadow: 0 1px 3px rgba(0,0,0,0.8); }
.player-line-info { font-size: 11px; color: #aaa; background: rgba(0,0,0,0.5); padding: 2px 8px; border-radius: 8px; }
.player-resolution { font-size: 11px; color: #aaa; background: rgba(0,0,0,0.5); padding: 2px 8px; border-radius: 8px; }
.player-buffer-bar {
  position: absolute; bottom: 0; left: 0; right: 0; height: 3px; background: rgba(255,255,255,0.15); z-index: 10;
}
.buffer-fill { height: 100%; background: rgba(255,255,255,0.45); transition: width 0.3s; border-radius: 0 2px 2px 0; }
.buffering-indicator {
  position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
  display: flex; flex-direction: column; align-items: center; gap: 8px; z-index: 10;
}
.buffering-spinner { width: 36px; height: 36px; border: 3px solid rgba(255,255,255,0.2); border-top-color: #fff; border-radius: 50%; animation: spin 0.8s linear infinite; }
.buffering-text { font-size: 11px; color: #aaa; }
.line-switch-btn {
  padding: 6px 14px; font-size: 12px; border: 1px solid rgba(255,255,255,0.3);
  border-radius: 16px; background: rgba(0,0,0,0.5); color: #fff;
  cursor: pointer; transition: all 0.15s;
}
.line-switch-btn:hover { background: rgba(255,255,255,0.15); }
.player-placeholder { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; text-align: center; color: var(--text-3); }

@media (max-width: 899px) {
  .live-page { padding-top: 18px; }
  .live-content { grid-template-columns: 1fr; }
  .player-panel { order: -1; }
  .groups-panel { position: static; max-height: 46vh; }
}
</style>
