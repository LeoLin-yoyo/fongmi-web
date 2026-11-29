<template>
  <div class="sources">
    <PanelSection title="导入订阅" desc="点播配置支持 URL 批量导入 / JSON 文件上传；直播源支持 m3u / txt">
      <n-tabs type="line" animated>
        <n-tab-pane name="url" tab="点播源 URL">
          <n-space vertical :size="12">
            <n-input
              v-model:value="url"
              type="textarea"
              placeholder="请输入订阅 URL（每行一个，支持批量导入）"
              :autosize="{ minRows: 3, maxRows: 8 }"
            />
            <div class="btn-row">
              <n-button :loading="checking" @click="checkUrls">检测可用性</n-button>
              <n-button type="primary" :loading="importing" @click="importUrl">导入</n-button>
            </div>
            <div v-if="checkResults.length" class="check-results">
              <div
                v-for="r in checkResults"
                :key="r.url"
                class="check-item"
                :class="{ ok: r.available, fail: !r.available }"
              >
                <span class="check-icon">{{ r.available ? '✓' : '✗' }}</span>
                <span class="check-url" :title="r.url">{{ shortUrl(r.url) }}</span>
                <span class="check-detail">{{ r.detail }}</span>
                <span v-if="r.site_count" class="check-count">{{ r.site_count }} 站点</span>
              </div>
            </div>
          </n-space>
        </n-tab-pane>

        <n-tab-pane name="live" tab="直播源 URL">
          <n-space vertical :size="12">
            <n-input
              v-model:value="liveUrl"
              type="textarea"
              placeholder="请输入直播源 URL（m3u / txt，每行一个）"
              :autosize="{ minRows: 3, maxRows: 8 }"
            />
            <div class="btn-row">
              <n-button :loading="liveChecking" @click="checkLiveUrls">检测</n-button>
              <n-button type="primary" :loading="liveImporting" @click="importLiveUrls">导入直播源</n-button>
            </div>
            <div v-if="liveCheckResults.length" class="check-results">
              <div
                v-for="r in liveCheckResults"
                :key="r.url"
                class="check-item"
                :class="{ ok: r.available, fail: !r.available }"
              >
                <span class="check-icon">{{ r.available ? '✓' : '✗' }}</span>
                <span class="check-url" :title="r.url">{{ shortUrl(r.url) }}</span>
                <span class="check-detail">{{ r.detail }}</span>
              </div>
            </div>
          </n-space>
        </n-tab-pane>

        <n-tab-pane name="file" tab="文件上传">
          <n-upload :custom-request="onUpload" :show-file-list="false" accept=".json">
            <n-upload-dragger>
              <div class="upload-hint">
                <AppIcon name="folder" :size="40" />
                <span>点击或拖拽 JSON 配置文件到此处</span>
              </div>
            </n-upload-dragger>
          </n-upload>
        </n-tab-pane>
      </n-tabs>
    </PanelSection>

    <PanelSection title="点播配置" :desc="`共 ${configs.length} 个配置，启用 ${enabledCount} 个`">
      <template #actions>
        <button class="btn btn-ghost btn-sm" @click="loadConfigs">刷新</button>
      </template>
      <div v-if="!configs.length" class="empty-line">暂无配置，先在上方导入订阅</div>
      <div v-else class="config-list">
        <div v-for="cfg in configs" :key="cfg.id" class="config-item">
          <div class="config-info">
            <span class="config-name">{{ cfg.name || '未命名配置' }}</span>
            <span class="tag" :class="cfg.enabled ? 'tag-ok' : 'tag-mute'">
              {{ cfg.enabled ? '已启用' : '已禁用' }}
            </span>
            <span class="config-type">{{ cfg.type === 'live' ? '直播' : '点播' }}</span>
            <span v-if="cfg.url" class="config-url" :title="cfg.url">{{ cfg.url }}</span>
          </div>
          <div class="config-actions">
            <n-switch size="small" :value="!!cfg.enabled" @update:value="() => toggle(cfg.id)" />
            <n-button size="tiny" ghost @click="startRename(cfg)">重命名</n-button>
            <n-button size="tiny" type="error" ghost @click="remove(cfg.id)">删除</n-button>
          </div>
        </div>
      </div>
    </PanelSection>

    <PanelSection title="直播源" desc="直接导入的 m3u / txt 直播源">
      <template #actions>
        <button class="btn btn-ghost btn-sm" @click="loadLiveSources">刷新</button>
      </template>
      <div v-if="!liveSources.length" class="empty-line">暂无直接导入的直播源</div>
      <div v-else class="config-list">
        <div v-for="src in liveSources" :key="src.id" class="config-item">
          <div class="config-info">
            <span class="config-name">{{ src.name }}</span>
            <span class="tag tag-mute">{{ src.type }}</span>
            <span class="config-type">{{ src.group_count }} 组 {{ src.channel_count }} 频道</span>
          </div>
          <div class="config-actions">
            <n-switch size="small" :value="!!src.enabled" @update:value="() => toggleLive(src.id)" />
            <n-button size="tiny" type="error" ghost @click="removeLive(src.id)">删除</n-button>
          </div>
        </div>
      </div>
    </PanelSection>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  NButton, NInput, NSpace, NSwitch, NTabs, NTabPane, NUpload, NUploadDragger, useMessage,
} from 'naive-ui'
import {
  checkBatch, deleteConfig, deleteLiveSource, getConfigs, getLiveSources,
  importBatch, importConfig, importLiveBatch, renameConfig, toggleConfig, toggleLiveSource,
} from '@/api/config'
import AppIcon from '@/components/AppIcon.vue'
import PanelSection from './PanelSection.vue'

const message = useMessage()
const url = ref('')
const importing = ref(false)
const checking = ref(false)
const checkResults = ref<any[]>([])
const configs = ref<any[]>([])
const liveUrl = ref('')
const liveImporting = ref(false)
const liveChecking = ref(false)
const liveCheckResults = ref<any[]>([])
const liveSources = ref<any[]>([])

const enabledCount = computed(() => configs.value.filter((c) => c.enabled).length)

function shortUrl(u: string) {
  return u.length <= 50 ? u : u.substring(0, 47) + '...'
}

async function loadConfigs() {
  try {
    const res: any = await getConfigs()
    configs.value = res.data || []
  } catch {
    message.error('配置列表加载失败')
  }
}

async function loadLiveSources() {
  try {
    const res: any = await getLiveSources()
    liveSources.value = res.data || []
  } catch {
    message.error('直播源列表加载失败')
  }
}

async function checkUrls() {
  if (!url.value.trim()) return
  checking.value = true
  checkResults.value = []
  try {
    const urls = url.value.split('\n').map((u) => u.trim()).filter(Boolean)
    const res: any = await checkBatch(urls)
    checkResults.value = res.results || []
    const ok = checkResults.value.filter((r) => r.available).length
    message.success(`检测完成：${ok}/${urls.length} 可用`)
  } catch {
    message.error('检测失败')
  } finally {
    checking.value = false
  }
}

async function importUrl() {
  if (!url.value.trim()) return message.warning('请输入 URL')
  importing.value = true
  try {
    const urls = url.value.split('\n').map((u) => u.trim()).filter(Boolean)
    if (urls.length === 1) {
      await importConfig({ url: urls[0], type: 'url' })
      message.success('导入成功')
    } else {
      const res: any = await importBatch(urls)
      const success = res.results?.filter((r: any) => r.status === 'success').length || 0
      const errors = res.results?.filter((r: any) => r.status === 'error').length || 0
      const skipped = res.results?.filter((r: any) => r.status === 'skipped').length || 0
      message.success(`导入完成：${success} 成功，${skipped} 跳过，${errors} 失败`)
    }
    url.value = ''
    checkResults.value = []
    await loadConfigs()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '导入失败')
  } finally {
    importing.value = false
  }
}

async function checkLiveUrls() {
  if (!liveUrl.value.trim()) return
  liveChecking.value = true
  liveCheckResults.value = []
  try {
    const urls = liveUrl.value.split('\n').map((u) => u.trim()).filter(Boolean)
    const res: any = await checkBatch(urls)
    liveCheckResults.value = res.results || []
    const ok = liveCheckResults.value.filter((r) => r.available).length
    message.success(`检测完成：${ok}/${urls.length} 可用`)
  } catch {
    message.error('检测失败')
  } finally {
    liveChecking.value = false
  }
}

async function importLiveUrls() {
  if (!liveUrl.value.trim()) return message.warning('请输入直播源 URL')
  liveImporting.value = true
  try {
    const urls = liveUrl.value.split('\n').map((u) => u.trim()).filter(Boolean)
    const res: any = await importLiveBatch(urls.map((u) => ({ url: u, name: '' })))
    const success = res.results?.filter((r: any) => r.status === 'success').length || 0
    const skipped = res.results?.filter((r: any) => r.status === 'skipped').length || 0
    message.success(`导入完成：${success} 成功，${skipped} 跳过`)
    liveUrl.value = ''
    liveCheckResults.value = []
    await loadLiveSources()
  } catch {
    message.error('导入失败')
  } finally {
    liveImporting.value = false
  }
}

async function onUpload(options: any) {
  const file = options.file.file as File
  if (!file) return
  const reader = new FileReader()
  reader.onload = async (e) => {
    try {
      await importConfig({ content: e.target?.result as string, type: 'file' })
      message.success('上传成功')
      await loadConfigs()
      options.onFinish()
    } catch (err: any) {
      message.error(err?.response?.data?.detail || '上传失败')
      options.onError()
    }
  }
  reader.readAsText(file)
}

async function toggle(id: number) {
  try {
    await toggleConfig(id)
    await loadConfigs()
  } catch {
    message.error('切换失败')
  }
}

async function remove(id: number) {
  try {
    await deleteConfig(id)
    await loadConfigs()
  } catch {
    message.error('删除失败')
  }
}

function startRename(cfg: any) {
  const input = window.prompt('重命名配置', cfg.name || '')
  if (input === null) return
  const name = input.trim()
  if (!name) return message.warning('名称不能为空')
  if (name === cfg.name) return
  renameConfig(cfg.id, name)
    .then(() => loadConfigs())
    .catch(() => message.error('重命名失败'))
}

async function toggleLive(id: number) {
  try {
    await toggleLiveSource(id)
    await loadLiveSources()
  } catch {
    message.error('切换失败')
  }
}

async function removeLive(id: number) {
  try {
    await deleteLiveSource(id)
    await loadLiveSources()
  } catch {
    message.error('删除失败')
  }
}

onMounted(() => {
  loadConfigs()
  loadLiveSources()
})
</script>

<style scoped>
.btn-row {
  display: flex;
  gap: 10px;
}

.check-results {
  max-height: 300px;
  overflow-y: auto;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
}

.check-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 6px;
  font-size: 12px;
}
.check-item.ok { color: var(--ok, #4ade80); }
.check-item.fail { color: #ff6b6b; }
.check-icon { flex-shrink: 0; width: 16px; text-align: center; font-weight: 700; }
.check-url {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text);
}
.check-detail {
  flex-shrink: 0;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-3);
}
.check-count { flex-shrink: 0; color: var(--text-3); }

.config-list {
  display: flex;
  flex-direction: column;
}

.config-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 0;
  border-bottom: 1px solid var(--line);
}
.config-item:last-child { border-bottom: 0; }

.config-info {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.config-name {
  flex-shrink: 0;
  font-size: 13.5px;
  font-weight: 550;
  color: var(--text);
}

.tag {
  flex-shrink: 0;
  padding: 1px 7px;
  border-radius: var(--r-pill);
  font-size: 11px;
}
.tag-ok { background: rgba(74, 222, 128, 0.14); color: var(--ok, #4ade80); }
.tag-mute { background: rgba(128, 128, 128, 0.14); color: var(--text-3); }

.config-type {
  flex-shrink: 0;
  font-size: 11.5px;
  color: var(--text-3);
}

.config-url {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11.5px;
  color: var(--text-3);
}

.config-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.upload-hint {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 18px 0;
  color: var(--text-3);
  font-size: 13px;
}

.empty-line {
  padding: 10px 0;
  font-size: 13px;
  color: var(--text-3);
}

@media (max-width: 640px) {
  .config-item {
    flex-direction: column;
    align-items: flex-start;
  }
  .config-url { display: none; }
  .config-actions { width: 100%; justify-content: flex-end; }
}
</style>
