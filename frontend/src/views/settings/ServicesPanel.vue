<template>
  <div class="services">
    <PanelSection title="网盘与下载" desc="下载目录与网盘账号状态；网盘 / TG 下载会落盘到指定目录">
      <div class="field-block">
        <div class="field-label">下载目录</div>
        <div class="dir-form">
          <n-input
            v-model:value="downloadDir"
            placeholder="例如：D:\Downloads 或 /mnt/media"
            @keyup.enter="saveDownloadDir"
            clearable
          />
          <n-button type="primary" :loading="savingDlDir" @click="saveDownloadDir">保存</n-button>
        </div>
        <p class="hint">绝对路径，目录需可写；下载完成后若该目录已加入「本地视频」，会自动并入片库。</p>
      </div>

      <div class="field-block">
        <div class="field-label">网盘账号</div>
        <div v-for="a in panAccounts" :key="a.platform" class="pan-row">
          <span class="pan-name">{{ a.label }}</span>
          <span class="tag" :class="a.has_cookie && a.valid ? 'tag-ok' : a.has_cookie ? 'tag-warn' : 'tag-mute'">
            {{ a.has_cookie ? (a.valid ? `已登录${a.nickname ? '：' + a.nickname : ''}` : '失效') : '未登录' }}
          </span>
          <n-button size="tiny" ghost @click="router.push('/pan')">
            {{ a.has_cookie ? '管理' : '去登录' }}
          </n-button>
        </div>
        <n-button size="small" quaternary @click="router.push('/pan')">打开网盘解析页 →</n-button>
      </div>
    </PanelSection>

    <PanelSection title="资源索引" desc="把 TG 频道 / 网盘分享目录建成可搜索的本地索引，供搜索页跨源检索">
      <div class="field-block">
        <div class="field-label">索引 TG 频道</div>
        <div class="dir-form">
          <n-input v-model:value="tgPeer" placeholder="@channel 或 频道 id" />
          <n-button type="primary" :loading="indexingTg" @click="doIndexTg">索引</n-button>
        </div>
      </div>
      <div class="field-block">
        <div class="field-label">索引网盘分享目录</div>
        <div class="dir-form">
          <n-input v-model:value="panLink" placeholder="粘贴网盘分享链接（含提取码）" />
          <n-button type="primary" :loading="indexingPan" @click="doIndexPan">索引</n-button>
        </div>
      </div>
      <div v-if="indexStats.length" class="idx-stats">
        <div v-for="s in indexStats" :key="s.site_key" class="idx-item">
          <span class="idx-name">{{ s.site_name || s.site_key }}</span>
          <span class="idx-count">{{ s.count }} 条</span>
        </div>
      </div>
      <div v-else class="empty-line">尚未建立索引</div>
      <div class="btn-row">
        <n-button size="small" :loading="loadingStats" @click="loadIndexStats">刷新统计</n-button>
        <n-button size="small" type="error" ghost :disabled="!indexStats.length" @click="clearIndex">清空索引</n-button>
      </div>
    </PanelSection>

    <PanelSection title="登录管控" desc="开启后所有页面与接口都需要登录；密码保存在 data/auth.json，密码留空即关闭。账号可留空，留空后登录页只要求输入密码">
      <div class="auth-status">
        <span class="tag" :class="authRequired ? 'tag-ok' : 'tag-mute'">
          {{ authRequired ? '已开启登录' : '未开启（无需登录）' }}
        </span>
        <span v-if="authRequired && authUsername" class="auth-user">当前账号：{{ authUsername }}</span>
      </div>
      <div class="dir-form auth-form">
        <n-input v-model:value="authUser" placeholder="账号（可留空，留空则只需密码）" />
        <n-input v-model:value="authPass" type="password" show-password-on="click" placeholder="密码" />
      </div>
      <div class="btn-row">
        <n-button type="primary" :loading="savingAuth" @click="saveAuth">保存</n-button>
        <n-button v-if="authRequired" type="warning" ghost @click="logout">退出登录</n-button>
      </div>
    </PanelSection>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NInput, useMessage } from 'naive-ui'
import { downloadAPI } from '@/api/downloads'
import { panAPI } from '@/api/pan'
import { resourceAPI } from '@/api/resources'
import { authAPI } from '@/api/auth'
import PanelSection from './PanelSection.vue'

const router = useRouter()
const message = useMessage()

const downloadDir = ref('')
const savingDlDir = ref(false)
const panAccounts = ref<any[]>([])
const tgPeer = ref('')
const panLink = ref('')
const indexingTg = ref(false)
const indexingPan = ref(false)
const indexStats = ref<any[]>([])
const loadingStats = ref(false)
const authRequired = ref(false)
const authUsername = ref('')
const authUser = ref('')
const authPass = ref('')
const savingAuth = ref(false)

async function loadDownloadSettings() {
  try {
    const res = await downloadAPI.config()
    downloadDir.value = res.dir || ''
  } catch {
    /* 未配置时留空 */
  }
  try {
    const res: any = await panAPI.accounts()
    panAccounts.value = res.data || []
  } catch {
    /* 网盘服务未启用时忽略 */
  }
}

async function saveDownloadDir() {
  savingDlDir.value = true
  try {
    const res = await downloadAPI.setConfig(downloadDir.value.trim())
    downloadDir.value = res.dir
    message.success('下载目录已保存')
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '保存失败')
  } finally {
    savingDlDir.value = false
  }
}

async function loadIndexStats() {
  loadingStats.value = true
  try {
    const res: any = await resourceAPI.stats()
    indexStats.value = res.data || []
  } catch {
    /* 忽略 */
  } finally {
    loadingStats.value = false
  }
}

async function doIndexTg() {
  if (!tgPeer.value.trim()) return message.warning('请填写 TG 频道')
  indexingTg.value = true
  try {
    const res: any = await resourceAPI.indexTg(tgPeer.value.trim())
    message.success(`已索引 ${res.data?.added ?? 0} 条（共 ${res.data?.total ?? 0}）`)
    await loadIndexStats()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '索引失败')
  } finally {
    indexingTg.value = false
  }
}

async function doIndexPan() {
  const text = panLink.value.trim()
  if (!text) return message.warning('请粘贴网盘分享链接')
  indexingPan.value = true
  try {
    const { parseShareLinkClient } = await import('@/utils/panLink')
    const parsed = parseShareLinkClient(text)
    if (!parsed) return message.error('无法识别分享链接')
    const res: any = await resourceAPI.indexPan({
      platform: parsed.platform,
      share_id: parsed.share_id,
      passcode: parsed.passcode,
    })
    message.success(`已索引 ${res.data?.added ?? 0} 条（共 ${res.data?.total ?? 0}）`)
    await loadIndexStats()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '索引失败')
  } finally {
    indexingPan.value = false
  }
}

async function clearIndex() {
  try {
    await resourceAPI.clear()
    message.success('索引已清空')
    await loadIndexStats()
  } catch {
    message.error('清空失败')
  }
}

async function loadAuth() {
  try {
    const res: any = await authAPI.getConfig()
    authRequired.value = !!res.data?.required
    authUser.value = res.data?.username || ''
    authPass.value = ''
    const st: any = await authAPI.status()
    authUsername.value = st.data?.username || ''
  } catch {
    /* 忽略 */
  }
}

async function saveAuth() {
  const u = authUser.value.trim()
  const p = authPass.value
  if (!p && u) {
    return message.warning('密码留空将关闭登录，请同时清空账号')
  }
  savingAuth.value = true
  try {
    await authAPI.setConfig(p ? u : '', p)
    message.success(p ? '登录管控已开启' : '登录管控已关闭')
    await loadAuth()
  } catch (e: any) {
    message.error(e?.response?.data?.detail || '保存失败')
  } finally {
    savingAuth.value = false
  }
}

async function logout() {
  try {
    await authAPI.logout()
    window.location.href = '/login'
  } catch {
    message.error('退出失败')
  }
}

onMounted(() => {
  loadDownloadSettings()
  loadIndexStats()
  loadAuth()
})
</script>

<style scoped>
.field-block + .field-block {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.field-label {
  margin-bottom: 9px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-2);
}

.dir-form {
  display: flex;
  gap: 10px;
}

.pan-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  font-size: 13px;
  border-bottom: 1px solid var(--line);
}
.pan-row:last-of-type { border-bottom: 0; }
.pan-name { flex: 1; color: var(--text); }

.tag {
  padding: 1px 8px;
  border-radius: var(--r-pill);
  font-size: 11px;
}
.tag-ok { background: rgba(74, 222, 128, 0.14); color: var(--ok, #4ade80); }
.tag-warn { background: rgba(240, 160, 32, 0.14); color: #f0a020; }
.tag-mute { background: rgba(128, 128, 128, 0.14); color: var(--text-3); }

.idx-stats {
  margin: 12px 0;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
}

.idx-item {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  padding: 5px 0;
  font-size: 12.5px;
}
.idx-name { color: var(--text); }
.idx-count { color: var(--text-3); }

.auth-status {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 12.5px;
  color: var(--text-3);
}

.auth-form { margin-bottom: 12px; }

.btn-row {
  display: flex;
  gap: 10px;
}

.hint {
  margin: 8px 0 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-3);
}

.empty-line {
  padding: 10px 0;
  font-size: 13px;
  color: var(--text-3);
}

@media (max-width: 640px) {
  .dir-form { flex-direction: column; }
}
</style>
