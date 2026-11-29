<template>
  <div class="search-page container page">
    <header class="search-head">
      <div class="eyebrow">搜索</div>
      <h1 class="page-title">找点想看的</h1>
      <p class="page-sub">输入片名、演员或关键词，一次搜索聚合全部站点</p>
    </header>

    <div class="search-bar">
      <n-input
        v-model:value="keyword"
        placeholder="搜索片名、演员、关键词…"
        class="search-input"
        size="large"
        round
        autofocus
        clearable
        @keyup.enter="doSearch"
      >
        <template #prefix>
          <AppIcon name="search" :size="18" />
        </template>
      </n-input>
      <button class="btn btn-primary search-submit" @click="doSearch">搜索</button>
    </div>

    <div v-if="!searched" class="search-hints">
      <div v-if="searchHistory.length" class="hint-section">
        <div class="hint-header">
          <span>搜索历史</span>
          <button class="hint-clear" @click="clearHistory">清空</button>
        </div>
        <div class="chip-row">
          <button v-for="h in searchHistory" :key="h" class="chip" @click="clickHistory(h)">{{ h }}</button>
        </div>
      </div>
      <div class="hint-section">
        <div class="hint-header"><span>热门搜索</span></div>
        <div class="chip-row">
          <button v-for="h in hotSearches" :key="h" class="chip" @click="clickHistory(h)">{{ h }}</button>
        </div>
      </div>
    </div>

    <div v-if="loading" class="loading-area">
      <n-spin size="large" />
    </div>

    <template v-else-if="searched && hasData">
      <div class="result-head">
        <div class="chip-row site-tabs">
          <button :class="['chip', { active: activeTab === '__all__' }]" @click="activeTab = '__all__'">
            全部
            <span class="chip-count">{{ filteredResults.length }}</span>
          </button>
          <button
            v-for="(info, sKey) in visibleSites"
            :key="sKey"
            :class="['chip', { active: activeTab === sKey }]"
            @click="activeTab = sKey"
          >
            {{ info.name }}
            <span class="chip-count">{{ info.results.length }}</span>
          </button>
        </div>

        <div class="filter-bar">
          <n-select v-model:value="filterType" :options="typeOptions" placeholder="类型" clearable size="small" class="filter-select" />
          <n-input v-model:value="filterYear" placeholder="年份" size="small" clearable class="filter-year" />
          <n-select v-model:value="filterArea" :options="areaOptions" placeholder="地区" clearable size="small" class="filter-select" />
          <n-select v-model:value="sortBy" :options="sortOptions" placeholder="排序" size="small" class="filter-select" />
          <div class="view-toggle">
            <button :class="['chip', 'chip-sm', { active: viewMode === 'merged' }]" @click="viewMode = 'merged'">合并</button>
            <button :class="['chip', 'chip-sm', { active: viewMode === 'expanded' }]" @click="viewMode = 'expanded'">展开</button>
          </div>
          <span class="result-count">
            共
            {{ activeTab === '__all__' ? (viewMode === 'merged' ? mergedGroups.length : filteredResults.length) : (perSite[activeTab]?.results.length || 0) }}
            个结果
          </span>
        </div>
      </div>

      <div class="search-layout">
        <div class="tab-content">
          <!-- 全部 tab：合并视图按片名聚合，展开视图平铺 -->
          <div v-if="activeTab === '__all__' && viewMode === 'merged'" class="media-grid">
            <MediaCard
              v-for="g in mergedGroups"
              :key="'grp_' + g.key"
              :name="g.name"
              :pic="imgUrl(g.items[0].vod_pic, g.items[0].vod_name)"
              :remarks="g.items[0].vod_remarks"
              :year="g.items[0].vod_year"
              :area="g.items[0].vod_area"
              :site-name="g.sites.slice(0, 2).join(' / ')"
              :badge="g.items.length > 1 ? g.items.length + ' 源' : ''"
              @click="goDetail(g.items[0])"
            />
          </div>
          <div v-else-if="activeTab === '__all__'" class="media-grid">
            <MediaCard
              v-for="v in filteredResults"
              :key="'all_' + v._site_key + '_' + v.vod_id"
              :name="v.vod_name"
              :pic="imgUrl(v.vod_pic, v.vod_name)"
              :remarks="v.vod_remarks"
              :year="v.vod_year"
              :area="v.vod_area"
              :site-name="v._site_name"
              @click="goDetail(v)"
            />
          </div>
          <div v-else class="media-grid">
            <MediaCard
              v-for="v in (perSite[activeTab]?.results || [])"
              :key="activeTab + '_' + v.vod_id"
              :name="v.vod_name"
              :pic="imgUrl(v.vod_pic, v.vod_name)"
              :remarks="v.vod_remarks"
              :year="v.vod_year"
              :area="v.vod_area"
              :site-name="v._site_name"
              @click="goDetail(v)"
            />
          </div>
        </div>
      </div>
    </template>

    <div v-else-if="searched" class="no-result empty-block">
      <AppIcon name="search" :size="38" />
      <div class="empty-title">没有找到「{{ keyword }}」</div>
      <div class="empty-desc">换个关键词，或减少筛选条件试试</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NInput, NSpin, NSelect } from 'naive-ui'
import { imgUrl } from '@/api/img'
import { openPlayPage } from '@/utils/navigation'
import MediaCard from '@/components/MediaCard.vue'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const keyword = ref((route.query.wd as string) || '')
const loading = ref(false)
const searched = ref(false)
const searchData = ref<any>({ merged: [], per_site: {} })
const activeTab = ref('__all__')
const searchHistory = ref<string[]>([])
const filterType = ref<string | null>(null)
const filterYear = ref('')
const filterArea = ref<string | null>(null)
const sortBy = ref<string | null>(null)
const viewMode = ref<'merged' | 'expanded'>('merged')

const HOT_SEARCHES = ['最新电影', '热门电视剧', '动漫', '综艺', '纪录片']
const HISTORY_KEY = 'fongmi_search_history'

const typeOptions = [
  { label: '电影', value: '电影' },
  { label: '电视剧', value: '电视剧' },
  { label: '综艺', value: '综艺' },
  { label: '动漫', value: '动漫' },
  { label: '纪录片', value: '纪录片' },
]

const areaOptions = [
  { label: '大陆', value: '大陆' },
  { label: '香港', value: '香港' },
  { label: '台湾', value: '台湾' },
  { label: '美国', value: '美国' },
  { label: '韩国', value: '韩国' },
  { label: '日本', value: '日本' },
  { label: '英国', value: '英国' },
  { label: '泰国', value: '泰国' },
]

const sortOptions = [
  { label: '默认', value: '' },
  { label: '年份 ↑', value: 'year_asc' },
  { label: '年份 ↓', value: 'year_desc' },
  { label: '名称', value: 'name' },
]

const mergedResults = computed(() => searchData.value.merged || [])
const perSite = computed(() => searchData.value.per_site || {})
const hasData = computed(() => mergedResults.value.length > 0 || Object.keys(perSite.value).length > 0)

/** 右侧源列表只显示有命中的站点（全站并发搜索会给 0 结果/失败的站点也建条目，一千多个 0 没有展示意义） */
const visibleSites = computed(() => {
  const out: Record<string, { name: string; results: any[] }> = {}
  for (const [key, info] of Object.entries(perSite.value) as [string, any][]) {
    if (info?.results?.length) out[key] = { name: info.name, results: info.results }
  }
  return out
})

const filteredResults = computed(() => {
  let list = [...mergedResults.value]
  if (filterType.value) {
    list = list.filter(v => (v.vod_type || '').includes(filterType.value!))
  }
  if (filterYear.value) {
    list = list.filter(v => (v.vod_year || '').includes(filterYear.value))
  }
  if (filterArea.value) {
    list = list.filter(v => (v.vod_area || '').includes(filterArea.value!))
  }
  if (sortBy.value) {
    switch (sortBy.value) {
      case 'year_asc':
        list.sort((a, b) => (a.vod_year || '').localeCompare(b.vod_year || ''))
        break
      case 'year_desc':
        list.sort((a, b) => (b.vod_year || '').localeCompare(a.vod_year || ''))
        break
      case 'name':
        list.sort((a, b) => (a.vod_name || '').localeCompare(b.vod_name || ''))
        break
    }
  }
  return list
})

/** 合并视图：按片名（去标点归一）聚合，同名不同站归为一组，年版/年份不同的仍分开（T5-2） */
const mergedGroups = computed(() => {
  const map = new Map<string, { key: string; name: string; items: any[]; sites: string[] }>()
  for (const v of filteredResults.value) {
    const name = (v.vod_name || '').trim()
    if (!name) continue
    const norm = name.replace(/[\s\W_]+/g, '').toLowerCase() + '|' + (v.vod_year || '')
    let g = map.get(norm)
    if (!g) {
      g = { key: norm, name, items: [], sites: [] }
      map.set(norm, g)
    }
    g.items.push(v)
    if (v._site_name && !g.sites.includes(v._site_name)) g.sites.push(v._site_name)
  }
  return [...map.values()].sort((a, b) => b.items.length - a.items.length)
})

const hotSearches = computed(() => {
  return [...new Set([...HOT_SEARCHES, ...searchHistory.value])].slice(0, 8)
})

function loadHistory() {
  try {
    const saved = localStorage.getItem(HISTORY_KEY)
    searchHistory.value = saved ? JSON.parse(saved) : []
  } catch { searchHistory.value = [] }
}

function saveHistory(kw: string) {
  const list = [kw, ...searchHistory.value.filter(h => h !== kw)].slice(0, 10)
  searchHistory.value = list
  localStorage.setItem(HISTORY_KEY, JSON.stringify(list))
}

function clearHistory() {
  searchHistory.value = []
  localStorage.removeItem(HISTORY_KEY)
}

function clickHistory(kw: string) {
  keyword.value = kw
  doSearch()
}

onMounted(async () => {
  loadHistory()
  if (keyword.value) await doSearch()
})

async function doSearch() {
  if (!keyword.value.trim()) return
  loading.value = true
  searched.value = true
  activeTab.value = '__all__'
  saveHistory(keyword.value.trim())
  // 同步到 URL，热搜/历史点击可跳转分享
  router.replace({ query: { wd: keyword.value.trim() } }).catch(() => {})
  try {
    const { vodAPI } = await import('@/api/vod')
    const res: any = await vodAPI.searchAggregated(keyword.value)
    searchData.value = res || { merged: [], per_site: {} }
  } catch (e: any) {
    window.$message?.error('搜索失败')
    searchData.value = { merged: [], per_site: {} }
  } finally {
    loading.value = false
  }
}

function goDetail(v: any) {
  const siteKey = v._site_key
  const vodId = v.vod_id
  if (!siteKey || !vodId) return
  // 虚拟源（TG 频道 / 网盘资源）走资源详情页
  if (v._kind === 'tg' || v._kind === 'pan' || siteKey.startsWith('tg:') || siteKey.startsWith('pan:')) {
    openPlayPage({ path: `/resource/${vodId}` }, 'vod')
    return
  }
  openPlayPage({ path: `/detail/${siteKey}/${vodId}`, query: { autoplay: '1' } }, 'vod')
}
</script>

<style scoped>
.search-head {
  margin-bottom: 22px;
}

.search-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  max-width: 760px;
  margin-bottom: 28px;
}

.search-input {
  flex: 1;
}

.search-submit {
  flex: 0 0 auto;
  height: 40px;
}

.search-hints {
  max-width: 760px;
}

.hint-section {
  margin-bottom: 22px;
}

.hint-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-3);
}

.hint-clear {
  border: 0;
  background: none;
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
}
.hint-clear:hover {
  color: var(--text);
}

.loading-area {
  display: flex;
  justify-content: center;
  padding: 80px 0;
}

.result-head {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 20px;
}

.site-tabs {
  padding-bottom: 2px;
}

.filter-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.filter-select {
  width: 104px;
}
.filter-year {
  width: 88px;
}

.view-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
}

.chip-sm {
  height: 28px;
  padding: 0 12px;
  font-size: 12px;
}

.result-count {
  margin-left: auto;
  font-size: 12.5px;
  color: var(--text-3);
}

.search-layout {
  min-height: 40vh;
}

.tab-content {
  min-width: 0;
}

.no-result {
  padding-top: 60px;
}

@media (max-width: 899px) {
  .search-bar {
    max-width: none;
  }
  .search-submit {
    height: 40px;
    padding: 0 16px;
  }
  .filter-bar {
    gap: 6px;
  }
  .filter-select {
    width: calc(50% - 3px);
  }
  .filter-year {
    width: calc(50% - 3px);
  }
  .result-count {
    width: 100%;
    margin-left: 0;
  }
}
</style>
