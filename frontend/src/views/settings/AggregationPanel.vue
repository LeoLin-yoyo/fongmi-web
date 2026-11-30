<template>
  <div class="aggregation">
    <PanelSection title="聚合概览" desc="参考项目精选源 + 全量测活池 + 本项目订阅库合并成的源目录">
      <template #actions>
        <button class="btn btn-ghost btn-sm" :disabled="refreshing" @click="doRefresh">
          {{ refreshing ? '重建中…' : '重建目录' }}
        </button>
        <button class="btn btn-ghost btn-sm" :disabled="probing" @click="doProbe">
          {{ probing ? '实测中…' : '播放实测' }}
        </button>
      </template>
      <div class="agg-stats">
        <div class="agg-stat">
          <span class="num">{{ counts.total ?? '–' }}</span>
          <span class="lbl">源总数</span>
        </div>
        <div class="agg-stat">
          <span class="num">{{ counts.agg ?? 0 }}</span>
          <span class="lbl">参考精选</span>
        </div>
        <div class="agg-stat">
          <span class="num">{{ counts.agg_pool ?? 0 }}</span>
          <span class="lbl">参考池</span>
        </div>
        <div class="agg-stat">
          <span class="num">{{ counts.db ?? 0 }}</span>
          <span class="lbl">本项目</span>
        </div>
        <div class="agg-stat">
          <span class="num">{{ probe.tested ?? 0 }}</span>
          <span class="lbl">已实测</span>
        </div>
        <div class="agg-stat">
          <span class="num ok">{{ probe.playable ?? 0 }}</span>
          <span class="lbl">优选可播</span>
        </div>
      </div>
      <div v-if="builtAt" class="agg-built">目录生成于 {{ builtAt }}</div>
    </PanelSection>

    <PanelSection
      title="直播聚合"
      desc="导入订阅 → 合并频道 → 线路测活 → 分组（央视/卫视/港澳台/国际/其他）；使用端只展示实测可播的频道"
    >
      <template #actions>
        <button class="btn btn-ghost btn-sm" :disabled="liveRefreshing" @click="doLiveRefresh">
          {{ liveRefreshing ? '重建中…' : '重建直播目录' }}
        </button>
        <button class="btn btn-ghost btn-sm" :disabled="liveProbing" @click="doLiveProbe">
          {{ liveProbing ? '测活中…' : '直播线路测活' }}
        </button>
      </template>
      <div class="agg-stats live-stats">
        <div class="agg-stat"><span class="num">{{ live.channels ?? '–' }}</span><span class="lbl">频道</span></div>
        <div class="agg-stat"><span class="num">{{ live.routes ?? 0 }}</span><span class="lbl">候选线路</span></div>
        <div class="agg-stat"><span class="num">{{ live.tested ?? 0 }}</span><span class="lbl">已测线路</span></div>
        <div class="agg-stat"><span class="num ok">{{ live.ok ?? 0 }}</span><span class="lbl">可用线路</span></div>
        <div class="agg-stat"><span class="num ok">{{ live.playable_channels ?? 0 }}</span><span class="lbl">可用频道</span></div>
      </div>
      <div v-if="live.groups" class="live-groups">
        <span v-for="(n, g) in live.groups" :key="g" class="kw">{{ g }} {{ n }}</span>
      </div>
      <p class="cat-note">
        <template v-if="live.built_at">目录生成于 {{ live.built_at }}。 </template>
        测活可多次点击，直到「已测线路」覆盖全部候选；未通过测活的线路不会出现在直播页。
      </p>
    </PanelSection>

    <PanelSection title="分类桶" desc="按源站分类名归桶；列表顺序即匹配优先级（越靠前越优先）">
      <template #actions>
        <button class="btn btn-ghost btn-sm" @click="openCatModal()">新增分类</button>
      </template>
      <div v-if="!categories.length" class="empty-line">分类配置加载中…</div>
      <div v-else class="bucket-list">
        <div v-for="b in categories" :key="b.name" class="bucket-row">
          <div class="bucket-head">
            <button class="bucket-name" @click="openAgg(b.name)">{{ b.name }}</button>
            <span class="bucket-count">{{ b.sources }} 个源</span>
          </div>
          <div class="bucket-kws">
            <span v-for="k in b.kws.slice(0, 8)" :key="k" class="kw">{{ k }}</span>
            <span v-if="b.xkws.length" class="kw kw-x">排除 {{ b.xkws.slice(0, 3).join('/') }}</span>
            <span v-if="!b.kws.length && !b.xkws.length" class="kw">兜底分类</span>
          </div>
          <div class="bucket-actions">
            <button class="btn btn-ghost btn-sm" @click="openCatModal(b)">编辑</button>
            <button
              v-if="b.deletable"
              class="btn btn-ghost btn-sm danger"
              @click="removeCategory(b)"
            >
              删除
            </button>
            <span v-else class="bucket-lock">不可删除</span>
          </div>
        </div>
      </div>
    </PanelSection>

    <PanelSection title="源目录" :desc="`共 ${sources.length} 个源，可按来源筛选、按可播率排序`">
      <template #actions>
        <button class="btn btn-ghost btn-sm" @click="load">刷新</button>
      </template>
      <div class="filters">
        <div class="chip-row filter-chips">
          <button
            v-for="f in originFilters"
            :key="f.value"
            class="chip"
            :class="{ active: origin === f.value }"
            @click="origin = f.value; page = 1"
          >
            {{ f.label }}
          </button>
        </div>
        <label class="only-playable">
          <input v-model="onlyPlayable" type="checkbox" @change="page = 1" />
          仅看优选可播
        </label>
        <input v-model.trim="kw" class="filter-input" placeholder="搜索源名 / API" />
      </div>

      <div v-if="loading" class="empty-line">加载中…</div>
      <div v-else-if="!filtered.length" class="empty-line">没有符合条件的源</div>
      <template v-else>
        <div class="table-wrap">
          <table class="src-table">
            <thead>
              <tr>
                <th>源名称</th>
                <th>来源</th>
                <th>分类桶</th>
                <th class="num-col">片库量</th>
                <th class="num-col">可播率</th>
                <th>站点 key</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in paged" :key="s.api">
                <td class="name-cell">
                  <span class="src-name" :title="s.api">{{ s.name }}</span>
                  <span class="src-api" :title="s.api">{{ shortApi(s.api) }}</span>
                </td>
                <td><span class="tag" :class="originClass(s.origin)">{{ originLabel(s.origin) }}</span></td>
                <td class="bucket-cell">{{ s.bucket_names.join(' / ') || '—' }}</td>
                <td class="num-col">{{ s.total ? s.total.toLocaleString() : '—' }}</td>
                <td class="num-col">
                  <span class="rate" :class="{ good: s.play_rate >= 0.5 }">
                    {{ Math.round((s.play_rate || 0) * 100) }}%
                  </span>
                  <span class="rate-samples" v-if="s.play_samples">/{{ s.play_samples }}</span>
                </td>
                <td class="key-cell">{{ s.site_key || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="pager">
          <button class="btn btn-ghost btn-sm" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="pager-info">{{ page }} / {{ totalPages }}</span>
          <button class="btn btn-ghost btn-sm" :disabled="page >= totalPages" @click="page += 1">下一页</button>
        </div>
      </template>
    </PanelSection>

    <n-modal
      v-model:show="showCatModal"
      preset="card"
      class="cat-modal"
      :title="catForm.original ? `编辑分类 · ${catForm.original}` : '新增分类'"
    >
      <div class="cat-form">
        <div class="cat-field">
          <label>分类名称</label>
          <n-input
            v-model:value="catForm.name"
            :disabled="catForm.original === '其它'"
            placeholder="例如：短剧"
          />
        </div>
        <div class="cat-field">
          <label>
            正向关键词
            <span class="cat-hint">分类名包含任一关键词即归入该分类，逗号分隔</span>
          </label>
          <n-input
            v-model:value="catForm.kwsText"
            :disabled="catForm.original === '其它'"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="例如：短剧, 微短剧"
          />
        </div>
        <div class="cat-field">
          <label>
            排除关键词
            <span class="cat-hint">分类名包含任一排除词则不归入该分类，逗号分隔</span>
          </label>
          <n-input
            v-model:value="catForm.xkwsText"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="例如：动漫"
          />
        </div>
        <p v-if="catForm.original === '其它'" class="cat-note">
          「其它」是兜底分类：不能删除或改名；正向关键词由被删除分类自动继承。
        </p>
        <p v-else class="cat-note">
          分类按列表顺序匹配，越靠前优先级越高；新增分类会排在最前。删除分类后，其内容归入「其它」。
        </p>
        <div class="cat-actions">
          <n-button @click="showCatModal = false">取消</n-button>
          <n-button type="primary" :loading="catSaving" @click="saveCategory">保存</n-button>
        </div>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NInput, NModal, useMessage } from 'naive-ui'
import { aggAPI } from '@/api/agg'
import { liveAggAPI } from '@/api/liveAgg'
import PanelSection from './PanelSection.vue'

const PAGE_SIZE = 20
const router = useRouter()
const message = useMessage()

const loading = ref(false)
const refreshing = ref(false)
const probing = ref(false)
const counts = ref<any>({})
const probe = ref<any>({})
const builtAt = ref('')
const categories = ref<any[]>([])
const sources = ref<any[]>([])
const origin = ref('all')
const onlyPlayable = ref(false)
const kw = ref('')
const page = ref(1)
const showCatModal = ref(false)
const catSaving = ref(false)
const catForm = reactive({ original: '', name: '', kwsText: '', xkwsText: '' })
const live = ref<any>({})
const liveRefreshing = ref(false)
const liveProbing = ref(false)

const originFilters = [
  { value: 'all', label: '全部' },
  { value: 'agg', label: '参考精选' },
  { value: 'agg_pool', label: '参考池' },
  { value: 'db', label: '本项目' },
]

const filtered = computed(() => {
  let rows = sources.value
  if (origin.value !== 'all') rows = rows.filter((r) => r.origin === origin.value)
  if (onlyPlayable.value) rows = rows.filter((r) => (r.play_rate || 0) >= 0.5)
  if (kw.value) {
    const k = kw.value.toLowerCase()
    rows = rows.filter((r) => `${r.name} ${r.api}`.toLowerCase().includes(k))
  }
  return rows
})

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
const paged = computed(() =>
  filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE),
)

function originLabel(o: string) {
  return o === 'agg' ? '精选' : o === 'agg_pool' ? '池' : o === 'db' ? '本项目' : o
}

function originClass(o: string) {
  return o === 'agg' ? 'tag-agg' : o === 'agg_pool' ? 'tag-pool' : 'tag-db'
}

function shortApi(api: string) {
  try {
    const u = new URL(api)
    return u.host + u.pathname
  } catch {
    return api
  }
}

function openAgg(bucket: string) {
  router.push({ path: '/', query: { bucket } })
}

function splitKws(text: string) {
  return text.split(/[,，\n]/).map((s) => s.trim()).filter(Boolean)
}

function openCatModal(b?: any) {
  catForm.original = b?.name || ''
  catForm.name = b?.name || ''
  catForm.kwsText = (b?.kws || []).join(', ')
  catForm.xkwsText = (b?.xkws || []).join(', ')
  showCatModal.value = true
}

async function saveCategory() {
  const name = catForm.name.trim()
  if (!name) return message.warning('分类名称不能为空')
  const payload = {
    name,
    kws: splitKws(catForm.kwsText),
    xkws: splitKws(catForm.xkwsText),
  }
  if (catForm.original !== '其它' && !payload.kws.length) {
    return message.warning('至少填写一个正向关键词，否则分类匹配不到内容')
  }
  catSaving.value = true
  try {
    if (catForm.original) {
      await aggAPI.updateCategory(catForm.original, payload)
      message.success('分类已保存，目录已按新规则重建')
    } else {
      await aggAPI.addCategory(payload)
      message.success('分类已新增，目录已按新规则重建')
    }
    showCatModal.value = false
    await load()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '保存失败')
  } finally {
    catSaving.value = false
  }
}

async function removeCategory(b: any) {
  if (!b?.deletable) return
  if (!confirm(`删除分类「${b.name}」？该分类下的内容会归入「其它」。`)) return
  try {
    await aggAPI.deleteCategory(b.name)
    message.success('分类已删除，内容归入「其它」')
    await load()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '删除失败')
  }
}

async function loadLiveStatus() {
  try {
    const res: any = await liveAggAPI.status()
    live.value = res?.counts || {}
  } catch {
    live.value = {}
  }
}

async function doLiveRefresh() {
  liveRefreshing.value = true
  try {
    const res: any = await liveAggAPI.refresh(true)
    const c = res?.counts || {}
    message.success(`直播目录已重建：${c.channels ?? 0} 个频道 / ${c.routes ?? 0} 条线路`)
    await loadLiveStatus()
  } catch {
    message.error('重建直播目录失败，稍后再试')
  } finally {
    liveRefreshing.value = false
  }
}

async function doLiveProbe() {
  liveProbing.value = true
  try {
    const res: any = await liveAggAPI.probe(30, 12)
    if (res?.skipped) {
      message.info('所有候选线路都已有测活记录')
    } else {
      message.success(
        `测活 ${res?.tested ?? 0} 条线路，${res?.ok ?? 0} 条可用；当前可用频道 ${res?.status?.playable_channels ?? 0} 个`,
      )
    }
    await loadLiveStatus()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '直播线路测活失败')
  } finally {
    liveProbing.value = false
  }
}

async function load() {
  loading.value = true
  const [catalogRes, catsRes, liveRes] = await Promise.allSettled([
    aggAPI.catalog(),
    aggAPI.categories(),
    liveAggAPI.status(),
  ])
  if (catalogRes.status === 'fulfilled') {
    const res: any = catalogRes.value
    counts.value = res?.counts || {}
    probe.value = res?.probe || {}
    builtAt.value = res?.built_at || ''
    sources.value = res?.sources || []
    page.value = 1
  } else {
    message.error('聚合目录加载失败')
  }
  if (catsRes.status === 'fulfilled') {
    categories.value = (catsRes.value as any)?.buckets || []
  }
  if (liveRes.status === 'fulfilled') {
    live.value = (liveRes.value as any)?.counts || {}
  }
  loading.value = false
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
.agg-stats {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
}

.agg-stat {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface-2);
}

.agg-stat .num {
  font-size: 20px;
  font-weight: 700;
  color: var(--text);
}
.agg-stat .num.ok { color: var(--ok, #4ade80); }
.agg-stat .lbl { font-size: 11.5px; color: var(--text-3); }

.agg-built {
  margin-top: 12px;
  font-size: 11.5px;
  color: var(--text-3);
}

.bucket-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}

.bucket-row {
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface-2);
}

.bucket-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.bucket-name {
  border: 0;
  background: transparent;
  padding: 0;
  color: var(--text);
  font-size: 14px;
  font-weight: 650;
  cursor: pointer;
}
.bucket-name:hover { text-decoration: underline; }

.bucket-count { font-size: 11.5px; color: var(--text-3); }

.bucket-kws {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}

.kw {
  padding: 1px 7px;
  border-radius: var(--r-pill);
  background: rgba(128, 128, 128, 0.14);
  color: var(--text-3);
  font-size: 10.5px;
}
.kw-x { color: #ff8f8f; }

.bucket-srcs {
  margin-top: 8px;
  font-size: 11.5px;
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 14px;
}

.filter-chips { margin: 0; }

.only-playable {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: var(--text-2);
  cursor: pointer;
}

.filter-input {
  margin-left: auto;
  width: 220px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
  background: var(--surface-2);
  color: var(--text);
  font-size: 12.5px;
  outline: 0;
}
.filter-input:focus { border-color: var(--line-strong); }

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--line);
  border-radius: 12px;
}

.src-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

.src-table th {
  padding: 10px 12px;
  text-align: left;
  font-weight: 600;
  font-size: 11.5px;
  color: var(--text-3);
  background: var(--surface-2);
  border-bottom: 1px solid var(--line);
  white-space: nowrap;
}

.src-table td {
  padding: 9px 12px;
  border-bottom: 1px solid var(--line);
  color: var(--text-2);
  vertical-align: middle;
}

.src-table tbody tr:last-child td { border-bottom: 0; }
.src-table tbody tr:hover td { background: rgba(128, 128, 128, 0.05); }

.name-cell { min-width: 200px; }
.src-name {
  display: block;
  color: var(--text);
  font-weight: 550;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 240px;
}
.src-api {
  display: block;
  margin-top: 2px;
  font-size: 10.5px;
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 240px;
}

.num-col { text-align: right; white-space: nowrap; }
.bucket-cell { color: var(--text-3); white-space: nowrap; }
.key-cell { font-size: 11px; color: var(--text-3); white-space: nowrap; }

.tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: var(--r-pill);
  font-size: 10.5px;
  white-space: nowrap;
}
.tag-agg { background: rgba(255, 255, 255, 0.12); color: var(--text); }
.tag-pool { background: rgba(128, 128, 128, 0.16); color: var(--text-2); }
.tag-db { background: rgba(96, 165, 250, 0.14); color: #93c5fd; }

.rate { color: var(--text-3); font-weight: 600; }
.rate.good { color: var(--ok, #4ade80); }
.rate-samples { font-size: 10.5px; color: var(--text-3); }

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  margin-top: 14px;
}

.pager-info { font-size: 12px; color: var(--text-3); }

.empty-line {
  padding: 10px 0;
  font-size: 13px;
  color: var(--text-3);
}

.bucket-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}

.bucket-actions .danger {
  color: #ff8f8f;
}

.bucket-lock {
  font-size: 11px;
  color: var(--text-3);
}

.cat-modal {
  width: min(520px, calc(100vw - 32px));
}

.cat-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.cat-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.cat-field label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-2);
}

.cat-hint {
  margin-left: 6px;
  font-size: 11px;
  font-weight: 400;
  color: var(--text-3);
}

.cat-note {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-3);
}

.cat-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 4px;
}

.live-stats {
  grid-template-columns: repeat(5, minmax(0, 1fr));
}

.live-groups {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

@media (max-width: 900px) {
  .agg-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .live-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .filter-input { margin-left: 0; width: 100%; }
}
</style>
