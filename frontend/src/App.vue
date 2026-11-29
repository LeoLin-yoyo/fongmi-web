<template>
  <n-config-provider :theme="currentTheme" :theme-overrides="themeOverrides">
    <n-message-provider>
      <n-layout position="absolute">
        <n-layout-header v-if="!isLoginPage" class="app-header">
          <div class="header-inner">
            <div class="logo" role="button" tabindex="0" @click="$router.push('/')" @keyup.enter="$router.push('/')">
              <span class="logo-mark">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <path d="M8 5.5v13l11-6.5Z" />
                </svg>
              </span>
              <span class="logo-word">FongMi<em>TV</em></span>
            </div>

            <nav class="nav-links" aria-label="主导航">
              <router-link v-for="item in navItems" :key="item.path" :to="item.path" :class="{ active: isActive(item.path) }">
                {{ item.label }}
              </router-link>
            </nav>

            <div class="header-actions">
              <div class="header-search">
                <n-input
                  v-model:value="searchKeyword"
                  placeholder="搜索视频、演员、站点"
                  size="small"
                  round
                  clearable
                  @keyup.enter="doSearch"
                >
                  <template #prefix>
                    <AppIcon name="search" :size="15" />
                  </template>
                </n-input>
              </div>
              <button class="icon-btn mobile-search" aria-label="搜索" @click="$router.push('/search')">
                <AppIcon name="search" :size="20" />
              </button>
              <button class="icon-btn theme-toggle" :aria-label="isDark ? '切换亮色模式' : '切换暗色模式'" @click="toggleTheme">
                <AppIcon :name="isDark ? 'sun' : 'moon'" :size="19" />
              </button>
            </div>
          </div>
        </n-layout-header>

        <n-layout-content content-style="padding: 0;">
          <router-view v-slot="{ Component }">
            <!-- :duration 让过渡按定时器收尾，窗口被遮挡/帧冻结时导航不再卡死 -->
            <transition name="page-fade" mode="out-in" :duration="{ enter: 220, leave: 220 }">
              <component :is="Component" />
            </transition>
          </router-view>
        </n-layout-content>
      </n-layout>

      <nav v-if="!isLoginPage" class="bottom-nav" aria-label="移动端导航">
        <router-link
          v-for="item in bottomNav"
          :key="item.path"
          :to="item.path"
          class="bn-item"
          :class="{ active: isActive(item.path) }"
        >
          <AppIcon :name="item.icon" :size="22" />
          <span>{{ item.label }}</span>
        </router-link>
        <button class="bn-item" :class="{ active: moreActive }" @click="moreOpen = true">
          <AppIcon name="more" :size="21" />
          <span>更多</span>
        </button>
      </nav>

      <Teleport to="body">
        <transition name="sheet">
          <div v-if="moreOpen" class="sheet-mask" @click.self="moreOpen = false">
            <div class="more-sheet" role="dialog" aria-label="更多入口">
              <div class="sheet-handle" />
              <div class="sheet-title">更多</div>
              <div class="sheet-grid">
                <button v-for="item in moreItems" :key="item.path" class="sheet-item" @click="go(item.path)">
                  <span class="sheet-icon"><AppIcon :name="item.icon" :size="22" /></span>
                  <span>{{ item.label }}</span>
                </button>
              </div>
              <button class="sheet-close" @click="moreOpen = false">关闭</button>
            </div>
          </div>
        </transition>
      </Teleport>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NConfigProvider, NMessageProvider, NLayout, NLayoutHeader, NLayoutContent, NInput, darkTheme } from 'naive-ui'
import AppIcon from '@/components/AppIcon.vue'
import { getThemeOverrides } from '@/styles/naive-theme'

const router = useRouter()
const route = useRoute()
const searchKeyword = ref('')
const moreOpen = ref(false)
const THEME_KEY = 'fongmi_theme'

const navItems = [
  { path: '/', label: '首页' },
  { path: '/live', label: '直播' },
  { path: '/pan', label: '网盘' },
  { path: '/douyin', label: '抖音' },
  { path: '/tg', label: 'TG' },
  { path: '/downloads', label: '下载' },
  { path: '/local', label: '本地' },
  { path: '/history', label: '我的' },
  { path: '/setting', label: '设置' },
]

const bottomNav = [
  { path: '/', label: '首页', icon: 'home' },
  { path: '/live', label: '直播', icon: 'tv' },
  { path: '/pan', label: '网盘', icon: 'cloud' },
  { path: '/history', label: '我的', icon: 'user' },
]

const moreItems = [
  { path: '/search', label: '搜索', icon: 'search' },
  { path: '/douyin', label: '抖音', icon: 'music' },
  { path: '/tg', label: 'TG', icon: 'send' },
  { path: '/downloads', label: '下载', icon: 'download' },
  { path: '/local', label: '本地', icon: 'folder' },
  { path: '/setting', label: '设置', icon: 'settings' },
]

const isLoginPage = computed(() => route.path === '/login')

const isDark = ref(true)
try {
  const saved = localStorage.getItem(THEME_KEY)
  if (saved === 'light') isDark.value = false
  else if (saved === 'dark') isDark.value = true
} catch {
  isDark.value = true
}

const currentTheme = computed(() => (isDark.value ? darkTheme : null))
const themeOverrides = computed(() => getThemeOverrides(isDark.value))

const moreActive = computed(() => moreItems.some((i) => isActive(i.path)))

function isActive(path: string) {
  if (path === '/') return route.path === '/'
  return route.path === path || route.path.startsWith(path + '/')
}

function toggleTheme() {
  isDark.value = !isDark.value
  try {
    localStorage.setItem(THEME_KEY, isDark.value ? 'dark' : 'light')
  } catch {}
  applyTheme()
}

function applyTheme() {
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
  document.documentElement.style.colorScheme = isDark.value ? 'dark' : 'light'
}

function doSearch() {
  const wd = searchKeyword.value.trim()
  if (!wd) return
  router.push({ path: '/search', query: { wd } })
}

function go(path: string) {
  moreOpen.value = false
  router.push(path)
}

watch(
  () => route.fullPath,
  () => {
    moreOpen.value = false
  },
)

applyTheme()
</script>

<style scoped>
.app-header {
  position: sticky;
  top: 0;
  z-index: 60;
  height: var(--header-h);
  display: flex;
  align-items: center;
  background: var(--header-bg);
  backdrop-filter: blur(20px) saturate(140%);
  -webkit-backdrop-filter: blur(20px) saturate(140%);
  border-bottom: 1px solid var(--line);
}

.header-inner {
  width: 100%;
  max-width: var(--container);
  margin-inline: auto;
  padding-inline: var(--gutter);
  display: flex;
  align-items: center;
  gap: 28px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
  cursor: pointer;
  user-select: none;
}

.logo-mark {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--text);
  color: var(--bg);
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
}

.logo-word {
  font-size: 17px;
  font-weight: 750;
  letter-spacing: -0.02em;
  color: var(--text);
}

.logo-word em {
  font-style: normal;
  font-weight: 600;
  font-size: 11px;
  letter-spacing: 0.06em;
  color: var(--text-3);
  margin-left: 5px;
  padding: 2px 6px;
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
  vertical-align: 2px;
}

.nav-links {
  display: flex;
  align-items: center;
  gap: 2px;
  overflow-x: auto;
  scrollbar-width: none;
}
.nav-links::-webkit-scrollbar {
  display: none;
}

.nav-links a {
  padding: 7px 13px;
  border-radius: var(--r-pill);
  font-size: 13.5px;
  font-weight: 550;
  color: var(--text-3);
  white-space: nowrap;
  transition: color var(--t-fast) var(--ease), background var(--t-fast) var(--ease);
}

.nav-links a:hover {
  color: var(--text);
  background: rgba(128, 128, 128, 0.12);
}

.nav-links a.active {
  color: var(--bg);
  background: var(--text);
}

.header-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}

.header-search {
  width: 260px;
  transition: width var(--t-med) var(--ease);
}
.header-search:focus-within {
  width: 320px;
}

.icon-btn {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid transparent;
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--text-3);
  cursor: pointer;
  transition: color var(--t-fast) var(--ease), background var(--t-fast) var(--ease);
}
.icon-btn:hover {
  color: var(--text);
  background: rgba(128, 128, 128, 0.12);
}

.mobile-search {
  display: none;
}

/* ---------- 移动端底部导航 ---------- */
.bottom-nav {
  display: none;
}

@media (max-width: 1099px) {
  .nav-links a {
    padding: 7px 10px;
    font-size: 13px;
  }
  .header-search {
    width: 200px;
  }
  .header-search:focus-within {
    width: 240px;
  }
}

@media (max-width: 899px) {
  .app-header {
    height: 56px;
  }
  .header-inner {
    gap: 12px;
  }
  .nav-links {
    display: none;
  }
  .header-search {
    display: none;
  }
  .mobile-search {
    display: grid;
  }
  .logo-word {
    font-size: 16px;
  }
  .logo-mark {
    width: 28px;
    height: 28px;
  }

  .bottom-nav {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 70;
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    align-items: center;
    height: var(--bottom-nav-h);
    padding: 4px 6px calc(4px + env(safe-area-inset-bottom, 0px));
    background: var(--nav-bg);
    backdrop-filter: blur(22px) saturate(150%);
    -webkit-backdrop-filter: blur(22px) saturate(150%);
    border-top: 1px solid var(--line);
  }

  .bn-item {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    height: 100%;
    border: 0;
    background: none;
    color: var(--text-3);
    font-size: 10.5px;
    font-weight: 550;
    letter-spacing: 0.02em;
    cursor: pointer;
    border-radius: 12px;
    transition: color var(--t-fast) var(--ease);
  }
  .bn-item.active {
    color: var(--brand);
  }
  .bn-item:active {
    background: rgba(128, 128, 128, 0.1);
  }
}

/* ---------- 更多面板 ---------- */
.sheet-mask {
  position: fixed;
  inset: 0;
  z-index: 200;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgba(0, 0, 0, 0.55);
  backdrop-filter: blur(4px);
}

.more-sheet {
  width: 100%;
  max-width: 560px;
  margin: 0 10px calc(10px + env(safe-area-inset-bottom, 0px));
  padding: 10px 18px 18px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  box-shadow: 0 -20px 60px rgba(0, 0, 0, 0.5);
}

.sheet-handle {
  width: 36px;
  height: 4px;
  margin: 2px auto 14px;
  border-radius: 2px;
  background: var(--line-strong);
}

.sheet-title {
  font-size: 15px;
  font-weight: 650;
  margin-bottom: 12px;
}

.sheet-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.sheet-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 16px 8px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: 13px;
  font-weight: 550;
  cursor: pointer;
  transition: background var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}
.sheet-item:hover {
  background: var(--surface-3);
  color: var(--text);
}

.sheet-icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: rgba(128, 128, 128, 0.12);
  color: var(--text);
}

.sheet-close {
  width: 100%;
  margin-top: 14px;
  padding: 12px;
  border: 0;
  border-radius: var(--r-m);
  background: var(--text);
  color: var(--bg);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.sheet-enter-active,
.sheet-leave-active {
  transition: opacity var(--t-med) var(--ease);
}
.sheet-enter-active .more-sheet,
.sheet-leave-active .more-sheet {
  transition: transform var(--t-med) var(--ease);
}
.sheet-enter-from,
.sheet-leave-to {
  opacity: 0;
}
.sheet-enter-from .more-sheet,
.sheet-leave-to .more-sheet {
  transform: translateY(24px);
}

/* ---------- 页面过渡 ---------- */
.page-fade-enter-active,
.page-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.page-fade-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
.page-fade-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .page-fade-enter-active,
  .page-fade-leave-active {
    transition: none;
  }
}
</style>
