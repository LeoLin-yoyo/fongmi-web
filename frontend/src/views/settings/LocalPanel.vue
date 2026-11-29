<template>
  <div class="local">
    <div class="stats-row">
      <div class="stat-card">
        <div class="num">{{ stats.video_count ?? '–' }}</div>
        <div class="label">视频总数</div>
      </div>
      <div class="stat-card">
        <div class="num">{{ stats.dir_count ?? '–' }}</div>
        <div class="label">媒体目录</div>
      </div>
      <div class="stat-card">
        <div class="num">{{ formatSize(stats.total_size) }}</div>
        <div class="label">总容量</div>
      </div>
    </div>

    <PanelSection title="外部播放器" desc="本机播放器程序完整路径（如 PotPlayer），用于片库页视频卡片角标一键调用">
      <div class="ext-player-section">
        <div class="dir-form">
          <n-input
            v-model:value="externalPlayer"
            placeholder="例如：D:\Program Files\DAUM\PotPlayer\PotPlayerMini64.exe"
            @keyup.enter="saveExternalPlayer"
            clearable
          />
          <n-button type="primary" :loading="savingPlayer" @click="saveExternalPlayer">保存</n-button>
        </div>
        <p class="hint">
          路径持久化保存，应用重启不丢失；留空则片库页不显示外部播放按钮。调用入口仅桌面端浏览器显示。
        </p>
      </div>
    </PanelSection>

    <PanelSection title="媒体目录" :desc="`共 ${dirs.length} 个目录；↑↓ 调整顺序，「隐藏」只影响片库页选项卡`">
      <template #actions>
        <button class="btn btn-ghost btn-sm" :disabled="scanning" @click="scanAll">
          {{ scanning ? '扫描中…' : '扫描全部' }}
        </button>
      </template>
      <div class="dir-form">
        <n-input v-model:value="newDir" placeholder="例如：F:\telegram" @keyup.enter="addDir" />
        <n-button type="primary" :loading="adding" :disabled="!newDir.trim()" @click="addDir">添加目录</n-button>
      </div>
      <div v-if="!dirs.length" class="empty-line">尚未添加任何目录</div>
      <div
        v-for="(d, idx) in dirs"
        :key="d.id"
        class="dir-item"
        :class="{ 'dir-hidden': !isDirVisible(d) }"
      >
        <div class="dir-info">
          <div class="dir-path" :title="d.path">{{ d.path }}</div>
          <div class="dir-meta">
            <span>{{ d.video_count }} 个视频</span>
            <span v-if="d.last_scan">上次扫描：{{ d.last_scan }}</span>
            <span v-else>尚未扫描</span>
            <span v-if="!isDirVisible(d)" class="dir-off-tag">片库页隐藏</span>
          </div>
        </div>
        <div class="dir-actions">
          <n-switch
            size="small"
            :value="isDirVisible(d)"
            :loading="visibilitySaving.has(d.id)"
            @update:value="(v: boolean) => toggleDirVisible(d, v)"
          >
            <template #checked>显示</template>
            <template #unchecked>隐藏</template>
          </n-switch>
          <n-button size="small" quaternary circle :disabled="idx === 0" title="上移" aria-label="上移" @click="moveDir(idx, -1)">↑</n-button>
          <n-button size="small" quaternary circle :disabled="idx === dirs.length - 1" title="下移" aria-label="下移" @click="moveDir(idx, 1)">↓</n-button>
          <n-button size="small" :loading="scanning" @click="scanDir(d)">扫描</n-button>
          <n-button size="small" type="error" ghost @click="removeDir(d)">删除</n-button>
        </div>
      </div>
      <p v-if="dirs.length > 1" class="hint">
        用 ↑↓ 调整目录顺序；「隐藏」的目录不在片库页选项卡中显示，但仍会扫描并参与聚合选项卡。
      </p>

      <div class="group-section">
        <div class="group-title">
          聚合选项卡
          <span class="group-hint">把多个目录合并成一个选项卡在片库页展示（至少选 2 个目录）</span>
        </div>
        <div class="group-form">
          <n-input v-model:value="groupName" placeholder="聚合选项卡名称，例如：电影" @keyup.enter="saveGroup" />
          <n-select v-model:value="groupDirIds" multiple clearable :options="dirOptions" placeholder="选择要合并的目录（至少 2 个）" />
          <div class="group-actions">
            <n-button type="primary" size="small" :disabled="!canSaveGroup" :loading="savingGroup" @click="saveGroup">
              {{ editingGroupId ? '保存修改' : '创建聚合选项卡' }}
            </n-button>
            <n-button v-if="editingGroupId" size="small" @click="cancelEditGroup">取消</n-button>
          </div>
        </div>
        <div v-if="!groups.length" class="no-group">尚未创建聚合选项卡</div>
        <div v-for="g in groups" :key="g.id" class="group-item">
          <div class="dir-info">
            <div class="dir-path" :title="groupDirsLabel(g)">{{ g.name }}</div>
            <div class="dir-meta">{{ groupDirsLabel(g) }}</div>
          </div>
          <div class="dir-actions">
            <n-button size="small" @click="startEditGroup(g)">编辑</n-button>
            <n-button size="small" type="error" ghost @click="removeGroup(g)">删除</n-button>
          </div>
        </div>
      </div>
    </PanelSection>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { NButton, NInput, NSelect, NSwitch, useMessage } from 'naive-ui'
import { localAPI } from '@/api/local'
import PanelSection from './PanelSection.vue'

const message = useMessage()
const dirs = ref<any[]>([])
const stats = ref<any>({})
const newDir = ref('')
const adding = ref(false)
const scanning = ref(false)
const groups = ref<any[]>([])
const groupName = ref('')
const groupDirIds = ref<number[]>([])
const editingGroupId = ref<number | null>(null)
const savingGroup = ref(false)
const externalPlayer = ref('')
const savingPlayer = ref(false)
const visibilitySaving = reactive(new Set<number>())
let pollTimer: number | undefined

const dirOptions = computed(() => dirs.value.map((d) => ({ label: d.path, value: d.id })))
const canSaveGroup = computed(() => !!groupName.value.trim() && groupDirIds.value.length >= 2)

function formatSize(bytes: number) {
  if (bytes === null || bytes === undefined) return '–'
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let v = bytes / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} ${units[i]}`
}

function isDirVisible(d: any) {
  return d.visible === undefined ? true : !!d.visible
}

async function refreshLocal() {
  dirs.value = await localAPI.dirs().catch(() => [])
  stats.value = await localAPI.stats().catch(() => ({}))
}

async function refreshGroups() {
  groups.value = await localAPI.groups().catch(() => groups.value)
}

async function toggleDirVisible(d: any, visible: boolean) {
  visibilitySaving.add(d.id)
  const prev = d.visible
  d.visible = visible ? 1 : 0
  try {
    await localAPI.setDirVisible(d.id, visible)
  } catch (e: any) {
    d.visible = prev
    message.error(`设置失败：${e?.response?.data?.detail || e.message}`)
  } finally {
    visibilitySaving.delete(d.id)
  }
}

async function addDir() {
  const path = newDir.value.trim()
  if (!path) return
  adding.value = true
  try {
    await localAPI.addDir(path)
    message.success('添加成功')
    newDir.value = ''
    await refreshLocal()
    localAPI.scanAll().catch(() => {})
  } catch (e: any) {
    message.error(`添加失败：${e.message}`)
  } finally {
    adding.value = false
  }
}

async function removeDir(d: any) {
  if (!confirm(`确定移除目录「${d.path}」？`)) return
  try {
    await localAPI.deleteDir(d.id)
    message.success('已移除')
    await refreshLocal()
  } catch (e: any) {
    message.error(`删除失败：${e.message}`)
  }
}

async function moveDir(idx: number, delta: number) {
  const target = idx + delta
  if (target < 0 || target >= dirs.value.length) return
  const prev = dirs.value
  const list = [...prev]
  ;[list[idx], list[target]] = [list[target], list[idx]]
  dirs.value = list
  try {
    await localAPI.reorderDirs(list.map((d) => d.id))
  } catch (e: any) {
    dirs.value = prev
    message.error(`排序失败：${e.message}`)
  }
}

function groupDirsLabel(g: any) {
  return (g.dir_ids || [])
    .map((id: number) => dirs.value.find((d) => d.id === id)?.path || `#${id}`)
    .join(' + ')
}

function startEditGroup(g: any) {
  editingGroupId.value = g.id
  groupName.value = g.name
  groupDirIds.value = [...g.dir_ids]
}

function cancelEditGroup() {
  editingGroupId.value = null
  groupName.value = ''
  groupDirIds.value = []
}

async function saveGroup() {
  if (!canSaveGroup.value) return
  savingGroup.value = true
  try {
    if (editingGroupId.value) {
      await localAPI.updateGroup(editingGroupId.value, groupName.value.trim(), [...groupDirIds.value])
      message.success('聚合选项卡已保存')
    } else {
      await localAPI.createGroup(groupName.value.trim(), [...groupDirIds.value])
      message.success('聚合选项卡已创建')
    }
    cancelEditGroup()
    await refreshGroups()
  } catch (e: any) {
    message.error(`保存失败：${e?.response?.data?.detail || e.message}`)
  } finally {
    savingGroup.value = false
  }
}

async function removeGroup(g: any) {
  if (!confirm(`删除聚合选项卡「${g.name}」？（不影响目录和视频）`)) return
  if (editingGroupId.value === g.id) cancelEditGroup()
  try {
    await localAPI.deleteGroup(g.id)
    message.success('已删除')
    await refreshGroups()
  } catch (e: any) {
    message.error(`删除失败：${e.message}`)
  }
}

async function scanDir(d: any) {
  try {
    await localAPI.scanDir(d.id)
    message.success('扫描已开始')
  } catch (e: any) {
    message.error(`扫描失败：${e.message}`)
  }
}

async function scanAll() {
  try {
    await localAPI.scanAll()
    message.success('扫描已开始')
  } catch (e: any) {
    message.error(`扫描失败：${e.message}`)
  }
}

async function pollLocalStatus() {
  const s = await localAPI.scanStatus().catch(() => ({ scanning: false }))
  scanning.value = s.scanning
}

async function loadExternalPlayer() {
  try {
    const res = await fetch('/api/system/config')
    const data = await res.json()
    externalPlayer.value = data?.data?.external_player_path || ''
  } catch {
    /* 读取失败保留空值 */
  }
}

async function saveExternalPlayer() {
  savingPlayer.value = true
  try {
    const res = await fetch('/api/system/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ external_player_path: externalPlayer.value.trim() }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    message.success('外部播放器路径已保存')
  } catch (e: any) {
    message.error('保存失败：' + (e?.message || ''))
  } finally {
    savingPlayer.value = false
  }
}

onMounted(async () => {
  await loadExternalPlayer()
  await refreshLocal()
  await refreshGroups()
  await pollLocalStatus()
  pollTimer = window.setInterval(async () => {
    await pollLocalStatus()
    if (scanning.value) await refreshLocal()
  }, 2000)
})

onBeforeUnmount(() => {
  clearInterval(pollTimer)
})
</script>

<style scoped>
.stats-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: var(--r-l, 16px);
  background: var(--surface);
}

.stat-card .num {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text);
}

.stat-card .label {
  margin-top: 2px;
  font-size: 11.5px;
  color: var(--text-3);
}

.ext-player-section {
  margin-bottom: 4px;
}

.dir-form {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.dir-item,
.group-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.dir-item:last-child,
.group-item:last-child { border-bottom: 0; }
.dir-item.dir-hidden { opacity: 0.55; }

.dir-info {
  flex: 1;
  min-width: 0;
}

.dir-path {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 550;
  color: var(--text);
}

.dir-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 3px;
  font-size: 11.5px;
  color: var(--text-3);
}

.dir-off-tag { color: #f0a020; }

.dir-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.group-section {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.group-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.group-hint {
  margin-left: 8px;
  font-size: 11.5px;
  font-weight: 400;
  color: var(--text-3);
}

.group-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 12px 0;
}

.group-actions {
  display: flex;
  gap: 8px;
}

.no-group,
.empty-line {
  padding: 10px 0;
  font-size: 13px;
  color: var(--text-3);
}

.hint {
  margin: 8px 0 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-3);
}

@media (max-width: 640px) {
  .stats-row { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .dir-form { flex-direction: column; }
  .dir-item, .group-item { flex-direction: column; align-items: flex-start; }
  .dir-actions { width: 100%; justify-content: flex-end; }
}
</style>
