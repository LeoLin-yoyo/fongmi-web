<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <span class="logo-mark">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M8 5.5v13l11-6.5Z" />
          </svg>
        </span>
        <span class="login-logo">FongMi<em>TV</em></span>
      </div>
      <h1 class="login-title">欢迎回来</h1>
      <p class="login-sub">登录后继续你的观影进度</p>
      <n-form @submit.prevent="doLogin">
        <n-input
          v-if="!passwordOnly"
          v-model:value="username"
          placeholder="账号"
          size="large"
          class="login-input"
          @keyup.enter="doLogin"
        >
          <template #prefix>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 12 0v1"/></svg>
          </template>
        </n-input>
        <n-input
          v-model:value="password"
          type="password"
          show-password-on="click"
          placeholder="密码"
          size="large"
          class="login-input"
          @keyup.enter="doLogin"
        >
          <template #prefix>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          </template>
        </n-input>
        <n-button
          type="primary"
          size="large"
          block
          :loading="loading"
          :disabled="(!passwordOnly && !username.trim()) || !password"
          @click="doLogin"
        >
          登录
        </n-button>
      </n-form>
      <div v-if="error" class="login-error">{{ error }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NInput, NButton, NForm } from 'naive-ui'
import { authAPI } from '@/api/auth'

const router = useRouter()
const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')
// 仅密码模式：data/auth.json 里没有账号时，登录页不显示账号输入框
const passwordOnly = ref(false)

async function doLogin() {
  if ((!passwordOnly.value && !username.value.trim()) || !password.value) return
  loading.value = true
  error.value = ''
  try {
    await authAPI.login(passwordOnly.value ? '' : username.value.trim(), password.value)
    const redirect = new URLSearchParams(window.location.search).get('redirect')
    router.replace(redirect && redirect.startsWith('/') ? redirect : '/')
  } catch (e: any) {
    const status = e?.response?.status
    if (status === 429) error.value = e?.response?.data?.detail || '尝试过于频繁，请稍后重试'
    else error.value = e?.response?.data?.detail || (passwordOnly.value ? '密码错误' : '账号或密码错误')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  // 已登录或无需登录时，直接放行
  try {
    const res: any = await authAPI.status()
    if (!res.data?.required || res.data?.authenticated) router.replace('/')
    else passwordOnly.value = !res.data?.configured_username
  } catch { /* ignore */ }
})
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--bg);
}
.login-card {
  width: 100%;
  max-width: 380px;
  padding: clamp(28px, 4vw, 40px);
  border-radius: var(--r-xl);
  background: var(--surface);
  border: 1px solid var(--line);
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.45);
}
.login-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 28px;
}
.logo-mark {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--text);
  color: var(--bg);
}
.login-logo {
  font-size: 17px;
  font-weight: 750;
  letter-spacing: -0.02em;
}
.login-logo em {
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
.login-title {
  font-size: 26px;
  font-weight: 750;
  letter-spacing: -0.02em;
  line-height: 1.2;
}
.login-sub {
  font-size: 13px;
  color: var(--text-3);
  margin: 6px 0 24px;
}
.login-input {
  margin-bottom: 12px;
}
.login-error {
  margin-top: 14px;
  font-size: 13px;
  color: #e88080;
  text-align: center;
}
</style>
