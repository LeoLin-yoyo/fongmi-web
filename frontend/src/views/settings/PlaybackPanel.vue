<template>
  <div class="playback">
    <PanelSection title="播放打开方式" desc="两项互相独立：点播与本地视频可以分别选择新标签页或当前页">
      <div class="pref-list">
        <div class="pref-item">
          <div class="pref-info">
            <div class="pref-name">点播视频：新标签页播放</div>
            <div class="pref-desc">开启后点击点播视频在浏览器新标签页打开；关闭则在当前页跳转</div>
          </div>
          <n-switch v-model:value="playOpenPrefs.vod" />
        </div>
        <div class="pref-item">
          <div class="pref-info">
            <div class="pref-name">本地视频：新标签页播放</div>
            <div class="pref-desc">开启后点击本地视频在浏览器新标签页播放；关闭则在当前页跳转</div>
          </div>
          <n-switch v-model:value="playOpenPrefs.local" />
        </div>
      </div>
    </PanelSection>

    <PanelSection title="网络代理" desc="用于点播详情/分类/搜索、直播源拉取、封面图片与播放地址代理；留空则自动尝试系统代理">
      <div class="field-row">
        <n-input
          v-model:value="proxy"
          placeholder="http://127.0.0.1:7890"
          @keyup.enter="saveProxy"
          clearable
        />
        <n-button type="primary" :loading="saving" @click="saveProxy">保存</n-button>
      </div>
      <p class="hint">
        优先级：此处配置 → 环境变量 → Windows 系统代理 → 直连。保存后请刷新页面；点播源直连被重置时，
        这里没配代理会表现为「列表有数据、点进去详情为空」。
      </p>
    </PanelSection>

    <PanelSection title="播放行为" desc="当前生效的播放器策略（只读说明）">
      <ul class="behavior-list">
        <li>点播默认走服务端流代理（设置页关闭代理开关时回退直连）。</li>
        <li>播放失败会自动切同片其它线路，仍失败则跨站换源，整链最多 3 次。</li>
        <li>HLS 分片、AES-128 密钥与 fMP4 初始化段都经代理重写，加密流可正常解密。</li>
      </ul>
    </PanelSection>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NButton, NInput, NSwitch, useMessage } from 'naive-ui'
import { playOpenPrefs } from '@/utils/playPrefs'
import PanelSection from './PanelSection.vue'

const message = useMessage()
const proxy = ref('')
const saving = ref(false)

async function loadProxy() {
  try {
    const res = await fetch('/api/system/config')
    const data = await res.json()
    proxy.value = data?.data?.proxy || ''
  } catch {
    /* 读取失败保留空值，用户可重新填写 */
  }
}

async function saveProxy() {
  saving.value = true
  try {
    const res = await fetch('/api/system/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ proxy: proxy.value.trim() }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    message.success('保存成功，请刷新页面生效')
  } catch (e: any) {
    message.error('保存失败：' + (e?.message || ''))
  } finally {
    saving.value = false
  }
}

onMounted(loadProxy)
</script>

<style scoped>
.pref-list {
  display: flex;
  flex-direction: column;
}

.pref-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.pref-item:last-child { border-bottom: 0; }

.pref-name {
  font-size: 13.5px;
  font-weight: 550;
  color: var(--text);
}

.pref-desc {
  margin-top: 3px;
  font-size: 12px;
  color: var(--text-3);
}

.field-row {
  display: flex;
  gap: 10px;
}

.hint {
  margin: 10px 0 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-3);
}

.behavior-list {
  margin: 0;
  padding-left: 18px;
  font-size: 12.5px;
  line-height: 1.8;
  color: var(--text-2);
}

@media (max-width: 640px) {
  .field-row { flex-direction: column; }
}
</style>
