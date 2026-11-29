<template>
  <div class="home-page container page">
    <BackTop />

    <div v-if="initLoading" class="init-loading">
      <n-spin size="large" />
      <p>正在加载站点…</p>
    </div>

    <div v-else-if="!hasSite" class="empty-state">
      <div class="welcome">
        <div class="eyebrow">FONGMI TV WEB</div>
        <h1 class="welcome-title">把订阅放进来，<br />大屏小屏都能看</h1>
        <p class="welcome-desc">
          导入 FongMi 订阅链接，站点与直播源原样搬进浏览器。无需安装 App，一个地址全家设备共用。
        </p>
        <div class="welcome-actions">
          <button class="btn btn-primary" @click="showGuide = true">
            快速开始
            <AppIcon name="arrowRight" :size="16" />
          </button>
          <button class="btn btn-ghost" @click="$router.push('/setting')">前往设置手动导入</button>
        </div>
        <div class="welcome-points">
          <span>点播聚合</span><i></i><span>IPTV 直播</span><i></i><span>本地媒体库</span>
        </div>
      </div>

      <n-modal v-model:show="showGuide" preset="card" class="guide-modal" title="三步开始观看">
        <div class="guide-steps">
          <div class="guide-step">
            <div class="step-num">1</div>
            <div class="step-content">
              <div class="step-title">导入订阅</div>
              <div class="step-desc">一键载入公开测试源，或粘贴自己的 FongMi 订阅链接</div>
            </div>
          </div>
          <div class="guide-step">
            <div class="step-num">2</div>
            <div class="step-content">
              <div class="step-title">浏览聚合</div>
              <div class="step-desc">首页按分类浏览全部优选源，点开即播</div>
            </div>
          </div>
          <div class="guide-step">
            <div class="step-num">3</div>
            <div class="step-content">
              <div class="step-title">开始观看</div>
              <div class="step-desc">点开任意影片，选集即播，进度自动保存</div>
            </div>
          </div>
        </div>
        <button class="btn btn-primary guide-import" :disabled="importingDemo" @click="importDemoSource">
          {{ importingDemo ? '正在导入…' : '一键导入示例源' }}
        </button>
      </n-modal>
    </div>

    <template v-else>
      <header class="page-head">
        <div>
          <div class="eyebrow">发现</div>
          <h1 class="page-title">今天看点什么</h1>
          <p class="page-sub">{{ aggTotal }} 个聚合源 · {{ playableCount }} 个优选可播 · 分类合并浏览</p>
        </div>
        <div class="head-actions">
          <router-link to="/search" class="btn btn-ghost btn-sm">
            <AppIcon name="search" :size="15" />
            搜索
          </router-link>
        </div>
      </header>

      <!-- 精选 Hero -->
      <section v-if="heroVideo" class="hero" @click="goDetail(heroVideo.vod_id, heroVideo._site_key)">
        <div class="hero-bg" :style="{ backgroundImage: `url(${heroPic})` }" />
        <div class="hero-shade" />
        <div class="hero-inner">
          <div class="hero-text">
            <div class="hero-eyebrow">
              <span class="dot-live" />
              {{ heroVideo._site_name || '聚合优选' }} · 今日精选
            </div>
            <h2 class="hero-title">{{ heroVideo.vod_name }}</h2>
            <div class="hero-meta">
              <span v-if="heroVideo.vod_year">{{ heroVideo.vod_year }}</span>
              <span v-if="heroVideo.vod_area">{{ heroVideo.vod_area }}</span>
              <span v-if="heroVideo.vod_type">{{ heroVideo.vod_type }}</span>
              <span v-if="heroVideo.vod_remarks" class="hero-badge">{{ heroVideo.vod_remarks }}</span>
            </div>
            <div class="hero-actions" @click.stop>
              <button class="btn btn-primary" @click="goDetail(heroVideo.vod_id, heroVideo._site_key)">
                <AppIcon name="play" :size="16" />
                立即观看
              </button>
              <button class="btn btn-ghost" @click="goDetail(heroVideo.vod_id, heroVideo._site_key)">查看详情</button>
            </div>
          </div>
          <div class="hero-poster">
            <img :src="heroPic" :alt="heroVideo.vod_name" />
          </div>
        </div>
      </section>

      <!-- 继续观看 -->
      <section v-if="continueList.length" class="section home-section">
        <div class="section-head">
          <h2 class="section-title">继续观看</h2>
          <router-link to="/history" class="section-link">
            查看全部
            <AppIcon name="arrowRight" :size="14" />
          </router-link>
        </div>
        <div class="rail-wrap">
          <button class="rail-arrow left" aria-label="向左滚动" @click="scrollRail($event, -1)">
            <AppIcon name="chevronLeft" :size="16" />
          </button>
          <div class="rail-scroll" @wheel="onRailWheel">
            <div class="rail-track continue-track">
              <div v-for="item in continueList" :key="item.id" class="rail-item continue-item" @click="goContinue(item)">
                <MediaCard
                  variant="wide"
                  :name="item.name"
                  :pic="imgUrl(item.pic, item.name)"
                  :meta="episodeLabel(item.episode)"
                  :progress="progressOf(item)"
                />
              </div>
            </div>
          </div>
          <button class="rail-arrow right" aria-label="向右滚动" @click="scrollRail($event, 1)">
            <AppIcon name="chevronRight" :size="16" />
          </button>
        </div>
      </section>

      <!-- 冷启动兴趣选择 -->
      <section v-if="showColdStart" class="section home-section">
        <div class="cold-card">
          <div class="cold-head">
            <div>
              <div class="eyebrow">个性化推荐</div>
              <h2 class="section-title">选择你感兴趣的类型</h2>
            </div>
            <button class="section-link" @click="showColdStart = false">跳过</button>
          </div>
          <div class="chip-row">
            <button
              v-for="t in interestTypes"
              :key="t.key"
              :class="['chip', { active: selectedInterests.includes(t.key) }]"
              @click="toggleInterest(t.key)"
            >
              {{ t.name }}
            </button>
          </div>
          <button class="btn btn-primary btn-sm cold-submit" :disabled="!selectedInterests.length" @click="applyInterests">
            开始浏览{{ selectedInterests.length ? `（已选 ${selectedInterests.length}）` : '' }}
          </button>
        </div>
      </section>


      <!-- 猜你喜欢 -->
      <section v-if="recommendedVideos.length" class="section home-section">
        <div class="section-head">
          <h2 class="section-title">猜你喜欢</h2>
          <span class="section-link">根据观看记录生成</span>
        </div>
        <div class="rail-wrap">
          <button class="rail-arrow left" aria-label="向左滚动" @click="scrollRail($event, -1)">
            <AppIcon name="chevronLeft" :size="16" />
          </button>
          <div class="rail-scroll" @wheel="onRailWheel">
            <div class="rail-track">
              <div v-for="video in recommendedVideos" :key="video.vod_id + video._site_key" class="rail-item">
                <MediaCard
                  :name="video.vod_name"
                  :pic="imgUrl(video.vod_pic, video.vod_name)"
                  :remarks="video.vod_remarks"
                  :year="video.vod_year"
                  :area="video.vod_area"
                  :site-name="video._site_name || video._site_key"
                  @click="goDetail(video.vod_id, video._site_key)"
                />
              </div>
            </div>
          </div>
          <button class="rail-arrow right" aria-label="向右滚动" @click="scrollRail($event, 1)">
            <AppIcon name="chevronRight" :size="16" />
          </button>
        </div>
      </section>

      <!-- 聚合分类 + 影片网格 -->
      <section class="section home-section">
        <div class="section-head">
          <h2 class="section-title">{{ bucket === '全部' ? '全部影片' : bucket }}</h2>
          <span v-if="videos.length" class="result-hint">{{ videos.length }} 部</span>
        </div>

        <div v-if="aggClasses.length > 1" class="chip-row class-chips">
          <button :class="['chip', { active: bucket === '全部' }]" @click="switchBucket('全部')">全部</button>
          <button
            v-for="cls in aggClasses.filter(c => c.type_id !== '全部')"
            :key="cls.type_id"
            :class="['chip', { active: bucket === cls.type_id }]"
            @click="switchBucket(cls.type_id)"
          >
            {{ cls.type_name }}
          </button>
        </div>

        <div v-if="loading" class="media-grid">
          <div v-for="i in 12" :key="i" class="skeleton-card">
            <div class="skeleton-poster" />
            <div class="skeleton-line" />
          </div>
        </div>

        <template v-else>
          <div v-if="homeError && !videos.length" class="empty-block">
            <AppIcon name="refresh" :size="36" />
            <div class="empty-title">聚合源暂时没有内容</div>
            <div class="empty-desc">可能是源站超时或目录未生成，去管理中心重建目录试试</div>
            <button class="btn btn-ghost btn-sm" @click="loadAggList(true)">重试</button>
          </div>
          <div v-else-if="!videos.length" class="empty-block">
            <AppIcon name="film" :size="40" />
            <div class="empty-title">这个分类暂时没有内容</div>
            <div class="empty-desc">换个分类看看，或去管理中心重建聚合目录</div>
          </div>
          <div v-else class="media-grid">
            <MediaCard
              v-for="video in videos"
              :key="video._site_key + '|' + video.vod_id"
              :name="video.vod_name"
              :pic="imgUrl(video.vod_pic, video.vod_name)"
              :remarks="video.vod_remarks"
              :year="video.vod_year"
              :area="video.vod_area"
              :site-name="video._site_name"
              @click="goDetail(video.vod_id, video._site_key)"
            />
          </div>
        </template>

        <div v-if="videos.length && hasMore" ref="gridSentinel" class="load-more-sentinel">
          <n-spin v-if="loadingMore" size="small" />
        </div>
        <div v-if="videos.length && !hasMore && pagecount > 1" class="no-more-tip">已加载全部</div>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { NSpin, NModal } from 'naive-ui'
import { imgUrl } from '@/api/img'
import { openPlayPage } from '@/utils/navigation'
import { aggAPI } from '@/api/agg'
import BackTop from '@/components/BackTop.vue'
import MediaCard from '@/components/MediaCard.vue'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()

const initLoading = ref(true)
const loading = ref(false)
const aggClasses = ref<any[]>([{ type_id: '全部', type_name: '全部' }])
const videos = ref<any[]>([])
const hotVideos = ref<any[]>([])
const recommendedVideos = ref<any[]>([])
const bucket = ref('全部')
const currentPage = ref(1)
const pagecount = ref(1)
const gridSentinel = ref<HTMLElement | null>(null)
const loadingMore = ref(false)
const homeError = ref(false)
const aggTotal = ref(0)
const playableCount = ref(0)
const continueList = ref<any[]>([])
const showColdStart = ref(false)
const showGuide = ref(false)
const importingDemo = ref(false)
const selectedInterests = ref<string[]>([])
const defaultPic = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><rect fill="%23333" width="100" height="140"/></svg>'

const hasSite = computed(() => aggTotal.value > 0)

const heroVideo = computed<any>(() => hotVideos.value[0] || videos.value[0] || null)
const heroPic = computed(() =>
  heroVideo.value ? imgUrl(heroVideo.value.vod_pic, heroVideo.value.vod_name) || defaultPic : defaultPic,
)

const interestTypes = [
  { key: 'dianshiju', name: '电视剧' },
  { key: 'dianying', name: '电影' },
  { key: 'zongyi', name: '综艺' },
  { key: 'donghua', name: '动漫' },
  { key: 'jilu', name: '纪录片' },
  { key: 'tiyu', name: '体育' },
]

function progressOf(item: any): number | undefined {
  if (!item?.duration || item.duration <= 0) return undefined
  return Math.min(100, (item.position / item.duration) * 100)
}

function toggleInterest(key: string) {
  const idx = selectedInterests.value.indexOf(key)
  if (idx >= 0) selectedInterests.value.splice(idx, 1)
  else selectedInterests.value.push(key)
}

function applyInterests() {
  showColdStart.value = false
  localStorage.setItem('fongmi_interests', JSON.stringify(selectedInterests.value))
  const map: Record<string, string> = {
    dianying: '电影', dianshiju: '电视剧', zongyi: '综艺',
    donghua: '动漫', jilu: '纪录片',
  }
  const first = selectedInterests.value.map(k => map[k]).find(Boolean)
  if (first) switchBucket(first)
}

async function loadAggStatus() {
  try {
    const res: any = await aggAPI.status()
    aggTotal.value = res?.counts?.total ?? 0
    playableCount.value = res?.probe?.playable ?? 0
    showGuide.value = aggTotal.value === 0
  } catch {
    showGuide.value = true
  }
}

async function loadAggClasses() {
  try {
    const res: any = await aggAPI.classes()
    aggClasses.value = Array.isArray(res?.class) && res.class.length
      ? res.class
      : [{ type_id: '全部', type_name: '全部' }]
  } catch {
    aggClasses.value = [{ type_id: '全部', type_name: '全部' }]
  }
}

async function loadContinueWatching() {
  try {
    const { historyAPI } = await import('@/api/vod')
    const res: any = await historyAPI.list(1, 20)
    // 空名字的条目渲染成空白卡（历史进度上报曾把元数据抹空），且无 site_key/vod_id/episode 时点击是死路径，一律不展示
    continueList.value = (res?.items || []).filter((h: any) =>
      h.name && ((h.site_key && h.vod_id) || h.episode))
    if (continueList.value.length === 0) {
      const saved = localStorage.getItem('fongmi_interests')
      showColdStart.value = !saved
    }
  } catch { continueList.value = [] } finally {
    nextTick().then(updateRailArrows)
  }
}

async function loadRecommendations() {
  try {
    const { historyAPI } = await import('@/api/vod')
    const res: any = await historyAPI.list(1, 10)
    const items = res?.items || []
    if (!items.length) return
    const siteKeys = [...new Set<string>(items.map((h: any) => h.site_key))].filter(Boolean)
    if (!siteKeys.length) return
    const result: any[] = []
    for (const sk of siteKeys.slice(0, 3)) {
      try {
        const { vodAPI } = await import('@/api/vod')
        const homeRes: any = await vodAPI.home(sk, true)
        const list = homeRes.list || []
        const siteName = sk
        list.slice(0, 12).forEach((v: any) => {
          v._site_key = sk
          v._site_name = siteName
          result.push(v)
        })
      } catch {}
    }
    recommendedVideos.value = result.slice(0, 18)
  } catch { recommendedVideos.value = [] } finally {
    nextTick().then(updateRailArrows)
  }
}

async function loadAggList(reset = false) {
  if (reset) {
    currentPage.value = 1
    pagecount.value = 1
    videos.value = []
  }
  loading.value = true
  homeError.value = false
  try {
    const res: any = await aggAPI.list(bucket.value, currentPage.value)
    const list = Array.isArray(res?.list) ? res.list : []
    videos.value = list
    pagecount.value = Number(res?.pagecount) || 1
    if (currentPage.value === 1) hotVideos.value = list.slice(0, 5)
    if (!list.length) homeError.value = true
  } catch {
    homeError.value = true
  } finally {
    loading.value = false
    nextTick().then(updateRailArrows)
  }
}

async function switchBucket(tid: string) {
  if (bucket.value === tid) return
  bucket.value = tid
  await loadAggList(true)
}

const hasMore = computed(() => currentPage.value < pagecount.value)

let loadMoreObserver: IntersectionObserver | null = null
let lastFailAt = 0

watch(gridSentinel, (el) => {
  loadMoreObserver?.disconnect()
  loadMoreObserver = null
  if (el) {
    loadMoreObserver = new IntersectionObserver((entries) => {
      if (entries.some(e => e.isIntersecting)) loadMore()
    }, { rootMargin: '600px' })
    loadMoreObserver.observe(el)
  }
})

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  // 失败后 5 秒冷却，避免哨兵在视口内时密集重试
  if (Date.now() - lastFailAt < 5000) return
  loadingMore.value = true
  const reqBucket = bucket.value
  try {
    const next = currentPage.value + 1
    const res: any = await aggAPI.list(reqBucket, next)
    // 请求期间已切换分类：丢弃过期响应
    if (bucket.value !== reqBucket) return
    const list: any[] = Array.isArray(res?.list) ? res.list : []
    if (!list.length) {
      pagecount.value = Math.min(pagecount.value, currentPage.value)
      return
    }
    pagecount.value = Number(res?.pagecount) || pagecount.value
    const seen = new Set(videos.value.map(v => `${v._site_key}|${v.vod_id}`))
    const fresh = list.filter((v: any) => {
      const key = `${v._site_key}|${v.vod_id}`
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
    currentPage.value = next
    if (fresh.length) videos.value = [...videos.value, ...fresh]
  } catch {
    lastFailAt = Date.now()
  } finally {
    loadingMore.value = false
    // 哨兵仍在视口内（内容未铺满一屏）时继续补载下一页
    await nextTick()
    if (hasMore.value && gridSentinel.value && loadMoreObserver) {
      loadMoreObserver.unobserve(gridSentinel.value)
      loadMoreObserver.observe(gridSentinel.value)
    }
  }
}

function goDetail(id: string, siteKey?: string) {
  if (!siteKey) return
  openPlayPage({ path: `/detail/${siteKey}/${id}`, query: { autoplay: '1' } }, 'vod')
}

function goContinue(item: any) {
  if (item.site_key && item.vod_id) {
    openPlayPage({ path: `/detail/${item.site_key}/${item.vod_id}`, query: { autoplay: '1' } }, 'vod')
  } else if (item.episode) {
    openPlayPage({ path: '/play', query: { url: item.episode } }, 'vod')
  }
}

/** 历史里的 episode 可能是「第01集」这类名称，也可能是播放地址（老数据），地址不展示 */
function episodeLabel(ep?: string): string {
  if (!ep) return ''
  if (/^https?:\/\//i.test(ep)) return ''
  return ep
}

// ---------- 横向 Rail 交互（滚轮转换 + 箭头） ----------
/** 鼠标滚轮默认只能纵向滚页面；悬停在横条上时把纵向滚轮转成横向滚动，
 *  到达边界时不拦截，页面继续正常纵向滚动 */
function onRailWheel(e: WheelEvent) {
  const el = e.currentTarget as HTMLElement
  const max = el.scrollWidth - el.clientWidth
  if (max <= 0) return
  const delta = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX
  if ((delta > 0 && el.scrollLeft >= max - 1) || (delta < 0 && el.scrollLeft <= 1)) return
  e.preventDefault()
  el.scrollLeft += delta
}

function scrollRail(e: MouseEvent, dir: number) {
  const wrap = (e.currentTarget as HTMLElement).closest('.rail-wrap')
  const sc = wrap?.querySelector('.rail-scroll') as HTMLElement | null
  if (!sc) return
  sc.scrollLeft += dir * sc.clientWidth * 0.8
}

/** 内容不足以横向滚动时隐藏箭头 */
function updateRailArrows() {
  document.querySelectorAll('.rail-wrap').forEach(w => {
    const sc = w.querySelector('.rail-scroll')
    if (sc) w.toggleAttribute('data-scrollable', sc.scrollWidth > sc.clientWidth + 4)
  })
}

onMounted(async () => {
  window.addEventListener('resize', updateRailArrows)
  const wanted = String(route.query.bucket || '')
  await Promise.all([loadAggStatus(), loadAggClasses()])
  if (wanted && aggClasses.value.some((c: any) => c.type_id === wanted)) {
    bucket.value = wanted
  }
  initLoading.value = false
  await loadContinueWatching()
  await loadAggList(true)
  loadRecommendations()
  nextTick().then(updateRailArrows)
})

async function importDemoSource() {
  importingDemo.value = true
  try {
    const { importConfig } = await import('@/api/config')
    await importConfig({ url: 'https://raw.githubusercontent.com/fongmi/sub/main/demo.json', type: 'vod' })
    window.$message?.success('示例源导入成功，请刷新页面')
    showGuide.value = false
    setTimeout(() => location.reload(), 1500)
  } catch (e: any) {
    window.$message?.error('导入失败: ' + (e?.message || ''))
  } finally {
    importingDemo.value = false
  }
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateRailArrows)
  loadMoreObserver?.disconnect()
  loadMoreObserver = null
})
</script>

<style scoped>
.home-page {
  min-height: 70vh;
}

.init-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 60vh;
  gap: 14px;
  color: var(--text-3);
}

/* ---------- 空状态 / 引导 ---------- */
.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: calc(100vh - 220px);
  padding-block: clamp(40px, 8vw, 100px);
}

.welcome {
  max-width: 720px;
}

.welcome-title {
  font-size: var(--fs-hero);
  font-weight: 750;
  line-height: 1.08;
  letter-spacing: -0.03em;
  margin-bottom: 20px;
}

.welcome-desc {
  font-size: clamp(14px, 0.4vw + 13px, 17px);
  color: var(--text-2);
  max-width: 52ch;
  margin-bottom: 28px;
}

.welcome-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.welcome-points {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 36px;
  font-size: 12.5px;
  color: var(--text-3);
}
.welcome-points i {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: var(--text-3);
}

.guide-steps {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding-block: 4px 20px;
}

.guide-step {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

.step-num {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--text);
  color: var(--bg);
  font-size: 13px;
  font-weight: 700;
}

.step-title {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 2px;
}

.step-desc {
  font-size: 13px;
  color: var(--text-3);
  line-height: 1.55;
}

.guide-import {
  width: 100%;
}

/* ---------- Hero ---------- */
.hero {
  position: relative;
  overflow: hidden;
  border-radius: var(--r-xl);
  border: 1px solid var(--line);
  min-height: clamp(300px, 30vw, 440px);
  cursor: pointer;
  isolation: isolate;
}

.hero-bg {
  position: absolute;
  inset: -40px;
  z-index: -2;
  background-size: cover;
  background-position: center 30%;
  filter: blur(34px) saturate(130%);
  transform: scale(1.12);
  opacity: 0.55;
}

.hero-shade {
  position: absolute;
  inset: 0;
  z-index: -1;
  background:
    linear-gradient(90deg, rgba(8, 8, 10, 0.92) 0%, rgba(8, 8, 10, 0.62) 48%, rgba(8, 8, 10, 0.18) 100%),
    linear-gradient(0deg, rgba(8, 8, 10, 0.75), transparent 55%);
}

.hero-inner {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 32px;
  padding: clamp(24px, 3.4vw, 56px);
  min-height: inherit;
}

.hero-text {
  max-width: 640px;
  min-width: 0;
}

.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  font-weight: 650;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: rgba(255, 255, 255, 0.6);
  margin-bottom: 16px;
}

.dot-live {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand);
  box-shadow: 0 0 0 3px rgba(255, 90, 78, 0.2);
}

.hero-title {
  font-size: clamp(28px, 3.4vw, 52px);
  font-weight: 780;
  line-height: 1.08;
  letter-spacing: -0.03em;
  color: #fff;
  margin-bottom: 16px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.hero-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.62);
  margin-bottom: 26px;
}

.hero-badge {
  padding: 3px 10px;
  border-radius: var(--r-pill);
  background: rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(6px);
  color: rgba(255, 255, 255, 0.9);
  font-size: 11.5px;
  font-weight: 600;
}

.hero-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.hero .btn-primary {
  background: #fff;
  color: #0a0a0c;
}

.hero .btn-ghost {
  background: rgba(255, 255, 255, 0.12);
  border-color: rgba(255, 255, 255, 0.16);
  color: #fff;
  backdrop-filter: blur(8px);
}
.hero .btn-ghost:hover {
  background: rgba(255, 255, 255, 0.2);
}

.hero-poster {
  flex: 0 0 auto;
  width: clamp(120px, 13vw, 190px);
  aspect-ratio: 2 / 3;
  border-radius: var(--r-m);
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
  border: 1px solid rgba(255, 255, 255, 0.12);
  transition: transform var(--t-med) var(--ease);
}
.hero:hover .hero-poster {
  transform: translateY(-4px) rotate(-1deg);
}
.hero-poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* ---------- 冷启动 ---------- */
.cold-card {
  padding: clamp(18px, 2.2vw, 28px);
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  background: var(--surface);
}

.cold-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.cold-submit {
  margin-top: 16px;
}

/* ---------- 分类 chips ---------- */
.class-chips {
  margin-bottom: 18px;
}

.title-hint {
  margin-left: 8px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-3);
  letter-spacing: 0;
  padding: 2px 8px;
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
  vertical-align: 3px;
}

.result-hint {
  font-size: 12.5px;
  color: var(--text-3);
}

/* ---------- Rail ---------- */
.rail-wrap {
  position: relative;
  margin-inline: calc(var(--gutter) * -0.25);
  padding-inline: calc(var(--gutter) * 0.25);
}

.rail-scroll {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  scrollbar-width: none;
  scroll-snap-type: x proximity;
}
.rail-scroll::-webkit-scrollbar {
  display: none;
}

.rail-track {
  display: flex;
  gap: clamp(10px, 1vw, 16px);
  padding-bottom: 4px;
}

.rail-item {
  flex: 0 0 auto;
  width: clamp(126px, 12.5vw, 178px);
  scroll-snap-align: start;
}

.continue-item {
  width: clamp(210px, 20vw, 280px);
}

.rail-arrow {
  position: absolute;
  top: 38%;
  z-index: 6;
  display: none;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--line);
  border-radius: 50%;
  background: var(--surface-2);
  backdrop-filter: blur(10px);
  color: var(--text);
  cursor: pointer;
  transition: background var(--t-fast) var(--ease);
}
.rail-arrow:hover {
  background: var(--surface-3);
}
.rail-wrap[data-scrollable]:hover .rail-arrow {
  display: flex;
}
.rail-arrow.left {
  left: -8px;
}
.rail-arrow.right {
  right: -8px;
}

/* ---------- 骨架 / 状态 ---------- */
.skeleton-card {
  min-width: 0;
}
.skeleton-line {
  height: 12px;
  width: 72%;
  margin-top: 10px;
  border-radius: 4px;
  background: var(--surface-2);
}

.load-more-sentinel {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 48px;
  padding: 8px 0;
}

.no-more-tip {
  text-align: center;
  color: var(--text-3);
  font-size: 12px;
  padding: 16px 0;
}

/* ---------- 响应式 ---------- */
@media (max-width: 899px) {
  .site-picker {
    width: 100%;
  }
  .head-actions {
    width: 100%;
  }
  .head-actions .site-picker {
    flex: 1;
  }
  .hero-inner {
    padding: 22px;
    align-items: flex-end;
  }
  .hero-poster {
    display: none;
  }
  .hero-shade {
    background:
      linear-gradient(0deg, rgba(8, 8, 10, 0.94) 6%, rgba(8, 8, 10, 0.35) 60%, rgba(8, 8, 10, 0.2) 100%),
      linear-gradient(90deg, rgba(8, 8, 10, 0.6), transparent);
  }
  .hero-title {
    font-size: 30px;
  }
  .hero-meta {
    margin-bottom: 20px;
  }
  .rail-arrow {
    display: none !important;
  }
  .rail-wrap {
    margin-inline: calc(var(--gutter) * -1);
    padding-inline: var(--gutter);
  }
  .rail-item {
    width: 128px;
  }
  .continue-item {
    width: 220px;
  }
}
</style>
