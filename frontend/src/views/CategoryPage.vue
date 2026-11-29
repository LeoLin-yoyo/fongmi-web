<template>
  <div class="category-page container page">
    <div class="page-head">
      <div>
        <button class="back-link" @click="$router.back()">
          <AppIcon name="arrowLeft" :size="15" />
          返回
        </button>
        <h1 class="page-title">{{ typeName || '全部分类' }}</h1>
        <p class="page-sub">
          共 {{ videos.length }} 部
          <template v-if="pagecount > 1"> · 第 {{ currentPg }} / {{ pagecount }} 页</template>
        </p>
      </div>
    </div>

    <n-spin :show="loading">
      <div v-if="!loading && !videos.length" class="empty-block">
        <AppIcon name="film" :size="40" />
        <div class="empty-title">这个分类暂时没有内容</div>
        <div class="empty-desc">返回换一个分类看看</div>
      </div>

      <div v-else class="media-grid">
        <MediaCard
          v-for="video in videos"
          :key="video.vod_id"
          :name="video.vod_name"
          :pic="imgUrl(video.vod_pic, video.vod_name)"
          :remarks="video.vod_remarks"
          :year="video.vod_year"
          :area="video.vod_area"
          @click="goDetail(video.vod_id)"
        />
      </div>
    </n-spin>

    <div v-if="pagecount > 1" class="pagination">
      <n-pagination v-model:page="currentPg" :page-count="pagecount" @update:page="loadPage" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { NSpin, NPagination } from 'naive-ui'
import { imgUrl } from '@/api/img'
import { openPlayPage } from '@/utils/navigation'
import MediaCard from '@/components/MediaCard.vue'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const siteKey = ref('')
const tid = ref('')
const typeName = ref('')
const loading = ref(false)
const videos = ref<any[]>([])
const currentPg = ref(1)
const pagecount = ref(1)

onMounted(async () => {
  siteKey.value = route.params.site as string
  tid.value = (route.query.tid as string) || ''
  typeName.value = (route.query.name as string) || ''
  await loadPage(1)
})

async function loadPage(pg: number) {
  currentPg.value = pg
  loading.value = true
  try {
    const { vodAPI } = await import('@/api/vod')
    const res: any = await vodAPI.category(siteKey.value, tid.value, pg)
    videos.value = res.list || []
    pagecount.value = res.pagecount || 1
  } finally {
    loading.value = false
  }
}

function goDetail(id: string) {
  openPlayPage({ path: `/detail/${siteKey.value}/${id}`, query: { autoplay: '1' } }, 'vod')
}
</script>

<style scoped>
.back-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 14px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--text-3);
  font-size: 13px;
  cursor: pointer;
  transition: color var(--t-fast) var(--ease);
}
.back-link:hover {
  color: var(--text);
}

.pagination {
  display: flex;
  justify-content: center;
  margin-top: 32px;
}
</style>
