<template>
  <div class="keep-page container page">
    <header class="page-head">
      <div>
        <div class="eyebrow">我的</div>
        <h1 class="page-title">我的收藏</h1>
        <p class="page-sub">{{ list.length ? `已收藏 ${list.length} 部影片` : '收藏喜欢的影片，更新了会提醒你' }}</p>
      </div>
      <div class="head-actions">
        <button v-if="list.length" class="btn btn-ghost btn-sm" :disabled="checkingUpdates" @click="checkAllUpdates">
          <AppIcon name="refresh" :size="15" />
          {{ checkingUpdates ? '检查中…' : updatedCount > 0 ? `有 ${updatedCount} 个更新` : '检查更新' }}
        </button>
      </div>
    </header>

    <div class="chip-row my-tabs">
      <router-link to="/history" class="chip">观看历史</router-link>
      <router-link to="/keep" class="chip active">我的收藏</router-link>
    </div>

    <div v-if="loading" class="loading"><n-spin size="large" /></div>

    <div v-else-if="!list.length" class="empty-block">
      <AppIcon name="heart" :size="38" />
      <div class="empty-title">还没有收藏</div>
      <div class="empty-desc">在详情页点「收藏」，想看的片子就不会丢</div>
      <router-link to="/" class="btn btn-ghost btn-sm">去首页看看</router-link>
    </div>

    <div v-else class="media-grid">
      <MediaCard
        v-for="item in list"
        :key="item.id"
        :name="item.name"
        :pic="imgUrl(item.pic, item.name)"
        :meta="item._episodeCount ? `共 ${item._episodeCount} 集` : ''"
        :badge="item._hasUpdate ? '有更新' : ''"
        @click="goDetail(item)"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { NSpin } from 'naive-ui'
import { keepAPI, vodAPI } from '@/api/vod'
import { imgUrl } from '@/api/img'
import { openPlayPage } from '@/utils/navigation'
import MediaCard from '@/components/MediaCard.vue'
import AppIcon from '@/components/AppIcon.vue'

const list = ref<any[]>([])
const loading = ref(false)
const checkingUpdates = ref(false)

const updatedCount = computed(() => list.value.filter(i => i._hasUpdate).length)

onMounted(async () => {
  await loadList()
  if (list.value.length > 0) {
    setTimeout(() => checkAllUpdates(), 2000)
  }
})

async function loadList() {
  loading.value = true
  try {
    const res: any = await keepAPI.list(1, 500)
    list.value = res?.items || (Array.isArray(res) ? res : [])
  } catch (e) {
    console.error(e)
    list.value = []
  } finally {
    loading.value = false
  }
}

async function checkAllUpdates() {
  checkingUpdates.value = true
  let count = 0
  for (const item of list.value) {
    try {
      const res: any = await vodAPI.detail(item.site_key, item.vod_id)
      if (res?.list?.[0]) {
        const detail = res.list[0]
        const epCount = (detail.vod_play_url || '').split('$$$').filter(Boolean).length
        item._episodeCount = epCount
        const oldEpCount = (item as any)._oldEpCount || 0
        if (oldEpCount > 0 && epCount > oldEpCount) {
          item._hasUpdate = true
          count++
        }
        item._oldEpCount = epCount
      }
    } catch { /* ignore */ }
  }
  checkingUpdates.value = false
  if (count > 0 && document.visibilityState === 'visible') {
    window.$message?.success(`有 ${count} 个收藏剧集更新了`)
  }
}

function goDetail(item: any) {
  openPlayPage({ path: `/detail/${item.site_key}/${item.vod_id}`, query: { autoplay: '1' } }, 'vod')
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
</style>
