<template>
  <div class="overview">
    <div class="stat-grid">
      <div class="stat-card">
        <div class="stat-label">点播配置</div>
        <div class="stat-value">{{ configs.length }}</div>
        <div class="stat-sub">{{ enabledConfigs }} 个已启用</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">站点</div>
        <div class="stat-value">{{ sites.length }}</div>
        <div class="stat-sub">订阅库全部站点</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">聚合源</div>
        <div class="stat-value">{{ agg.counts?.total ?? '–' }}</div>
        <div class="stat-sub">{{ agg.probe?.playable ?? 0 }} 个优选可播</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">本地视频</div>
        <div class="stat-value">{{ localStats.video_count ?? '–' }}</div>
        <div class="stat-sub">{{ localStats.dir_count ?? 0 }} 个目录</div>
      </div>
    </div>

    <PanelSection title="聚合分类" desc="各分类桶背后的合并源数量，点分类进入聚合影院">
      <div v-if="!agg.buckets?.length" class="empty-line">聚合目录尚未生成</div>
      <div v-else class="bucket-grid">
        <button
          v-for="b in agg.buckets"
          :key="b.name"
          class="bucket-card"
          @click="openAgg(b.name)"
        >
          <span class="bucket-name">{{ b.name }}</span>
          <span class="bucket-count">{{ b.sources }} 源</span>
        </button>
      </div>
      <div class="agg-meta">
        <span v-if="agg.built_at">目录生成于 {{ agg.built_at }}</span>
        <span v-if="agg.probe">播放实测 {{ agg.probe.tested }} 源 / 可播 {{ agg.probe.playable }} 源</span>
      </div>
    </PanelSection>

    <PanelSection title="当前订阅配置" desc="只展示前 6 条，完整管理在「订阅源」">
      <template #actions>
        <button class="btn btn-ghost btn-sm" @click="$emit('navigate', 'sources')">管理订阅源</button>
      </template>
      <div v-if="!configs.length" class="empty-line">还没有导入任何订阅配置</div>
      <div v-else class="mini-list">
        <div v-for="cfg in configs.slice(0, 6)" :key="cfg.id" class="mini-row">
          <span class="mini-name" :title="cfg.name">{{ cfg.name || '未命名配置' }}</span>
          <span class="mini-type">{{ cfg.type === 'live' ? '直播' : '点播' }}</span>
          <span class="mini-state" :class="{ on: cfg.enabled }">{{ cfg.enabled ? '启用' : '禁用' }}</span>
        </div>
      </div>
    </PanelSection>

    <PanelSection title="快捷操作" desc="常用维护动作">
      <div class="quick-actions">
        <button class="btn btn-ghost btn-sm" @click="$emit('navigate', 'sources')">导入订阅</button>
        <button class="btn btn-ghost btn-sm" :disabled="refreshing" @click="doRefresh">
          {{ refreshing ? '重建中…' : '重建聚合目录' }}
        </button>
        <button class="btn btn-ghost btn-sm" :disabled="probing" @click="doProbe">
          {{ probing ? '实测中…' : '播放实测' }}
        </button>
        <button class="btn btn-ghost btn-sm" @click="router.push('/')">回首页看聚合</button>
        <button class="btn btn-ghost btn-sm" @click="$emit('navigate', 'local')">本地视频目录</button>
      </div>
    </PanelSection>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { getConfigs, getSites } from '@/api/config'
import { aggAPI } from '@/api/agg'
import { localAPI } from '@/api/local'
import PanelSection from './PanelSection.vue'

defineEmits<{ navigate: [key: string] }>()

const router = useRouter()
const message = useMessage()
const configs = ref<any[]>([])
const sites = ref<any[]>([])
const agg = ref<any>({ counts: {}, buckets: [], probe: {} })
const localStats = ref<any>({})
const refreshing = ref(false)
const probing = ref(false)

const enabledConfigs = computed(() => configs.value.filter((c) => c.enabled).length)

async function load() {
  const [cfg, site, aggRes, local] = await Promise.allSettled([
    getConfigs(),
    getSites(),
    aggAPI.status(),
    localAPI.stats(),
  ])
  if (cfg.status === 'fulfilled') configs.value = (cfg.value as any)?.data || []
  if (site.status === 'fulfilled') sites.value = (site.value as any)?.data || []
  if (aggRes.status === 'fulfilled') agg.value = aggRes.value
  if (local.status === 'fulfilled') localStats.value = local.value
}

function openAgg(bucket: string) {
  router.push({ path: '/', query: { bucket } })
}

async function doRefresh() {
  refreshing.value = true
  try {
    const res: any = await aggAPI.refresh(true)
    message.success(`目录已重建：${res?.counts?.total ?? 0} 个源`)
    await load()
  } catch {
    message.error('重建目录失败，稍后再试')
  } finally {
    refreshing.value = false
  }
}

async function doProbe() {
  probing.value = true
  try {
    const res: any = await aggAPI.probe(12, 2)
    if (res?.skipped) message.info('所有源都已有播放实测记录')
    else message.success(`实测 ${res?.tested ?? 0} 个源，${res?.ok ?? 0} 个可播`)
    await load()
  } catch {
    message.error('播放实测失败')
  } finally {
    probing.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: var(--r-l, 16px);
  background: var(--surface);
}

.stat-label {
  font-size: 12px;
  color: var(--text-3);
}

.stat-value {
  margin-top: 6px;
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text);
}

.stat-sub {
  margin-top: 2px;
  font-size: 11.5px;
  color: var(--text-3);
}

.bucket-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.bucket-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
  background: var(--surface-2);
  color: var(--text);
  font-size: 13px;
  cursor: pointer;
  transition: border-color var(--t-fast) var(--ease), transform var(--t-fast) var(--ease);
}

.bucket-card:hover {
  border-color: var(--line-strong);
  transform: translateY(-1px);
}

.bucket-count {
  font-size: 11.5px;
  color: var(--text-3);
}

.agg-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 14px;
  font-size: 11.5px;
  color: var(--text-3);
}

.mini-list {
  display: flex;
  flex-direction: column;
}

.mini-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 0;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
}

.mini-row:last-child {
  border-bottom: 0;
}

.mini-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text);
}

.mini-type,
.mini-state {
  font-size: 11.5px;
  color: var(--text-3);
}

.mini-state.on {
  color: var(--ok, #4ade80);
}

.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.empty-line {
  padding: 10px 0;
  font-size: 13px;
  color: var(--text-3);
}

@media (max-width: 900px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
