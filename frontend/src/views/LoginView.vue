<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/client'
import BrandMark from '@/components/BrandMark.vue'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const form = reactive({ username: 'admin', password: '' })
const error = ref('')

async function submit() {
  error.value = ''
  try {
    await auth.login(form.username, form.password)
    ElMessage.success('登录成功')
    await router.replace(String(route.query.redirect || '/'))
  } catch (reason) {
    error.value = errorMessage(reason)
  }
}
</script>

<template>
  <main class="login-page">
    <div class="glow glow-a" aria-hidden="true" />
    <div class="glow glow-b" aria-hidden="true" />
    <section class="login-card">
      <div class="identity">
        <div class="wordmark"><BrandMark :size="34" class="wordmark-svg" /><span>智林经纬</span></div>
        <p class="eyebrow">ZHILIN JINGWEI · FORESTRY FIELD INTELLIGENCE</p>
        <h1>让每一条调查记录，<br />在入库前经得起复核。</h1>
        <p class="intro">面向林场、调查队与科研单位的实时录入、历史比对和质量控制工作台。</p>
        <div class="principle"><span>产品原则</span><p>正常数据快速通过，明显错误立即拦截，可疑数据明确提示。</p></div>
      </div>
      <div class="divider" aria-hidden="true" />
      <form class="login-form" @submit.prevent="submit">
        <p class="eyebrow">受控访问</p>
        <h2>登录工作台</h2>
        <p class="intro">使用已分配的调查或管理账号继续。</p>
        <label>用户名</label><el-input v-model="form.username" size="large" :prefix-icon="User" autocomplete="username" />
        <label>密码</label><el-input v-model="form.password" size="large" :prefix-icon="Lock" type="password" show-password autocomplete="current-password" @keyup.enter="submit" />
        <div v-if="error" class="login-error" role="alert">{{ error }}</div>
        <el-button native-type="submit" type="primary" size="large" :loading="auth.loading">进入数据工作台</el-button>
        <div class="demo-account"><span>演示账号</span><code>admin / tutor（导师）/ student（学生）· Forestry@2026</code></div>
      </form>
    </section>
  </main>
</template>

<style scoped>
.login-page {
  position: relative;
  display: grid;
  place-items: center;
  min-height: 100dvh;
  padding: 32px 18px;
  overflow: hidden;
}
.glow { position: absolute; border-radius: 50%; filter: blur(70px); pointer-events: none; }
.glow-a { width: 34rem; height: 34rem; left: -8rem; top: -10rem; background: rgba(112, 190, 140, .45); }
.glow-b { width: 30rem; height: 30rem; right: -6rem; bottom: -10rem; background: rgba(64, 145, 108, .38); }

.login-card {
  position: relative;
  display: grid;
  grid-template-columns: minmax(340px, 1.15fr) 1px minmax(320px, .85fr);
  width: min(980px, 100%);
  padding: clamp(26px, 4vw, 46px);
  border: 1px solid var(--glass-border);
  border-radius: 26px;
  background: linear-gradient(135deg, rgba(255, 255, 255, .30), rgba(255, 255, 255, .14));
  box-shadow: 0 24px 70px rgba(12, 45, 32, .20);
  backdrop-filter: blur(26px) saturate(1.5);
  -webkit-backdrop-filter: blur(26px) saturate(1.5);
}

.identity { padding-right: clamp(20px, 3vw, 40px); }
.wordmark { display: flex; align-items: center; gap: 12px; margin-bottom: 26px; font-size: 20px; font-weight: 700; letter-spacing: .14em; color: var(--forest-900); }.wordmark-svg { color: var(--forest-800); flex: 0 0 auto; }

.identity h1 { margin: 14px 0 18px; font-size: clamp(28px, 3.4vw, 42px); font-weight: 600; line-height: 1.18; letter-spacing: -.04em; color: var(--forest-950); }
.intro { color: var(--muted); font-size: 14px; line-height: 1.8; }
.principle { max-width: 430px; margin-top: 26px; padding-top: 16px; border-top: 1px solid rgba(23, 75, 54, .16); }
.principle span { color: var(--forest-700); font-size: 11px; letter-spacing: .14em; }
.principle p { margin: 7px 0 0; color: #3d4a42; font-size: 13px; line-height: 1.8; }

.divider { background: linear-gradient(rgba(23, 75, 54, 0), rgba(23, 75, 54, .22), rgba(23, 75, 54, 0)); }

.login-form { padding-left: clamp(20px, 3vw, 40px); }
.login-form h2 { margin: 8px 0 6px; font-size: 26px; letter-spacing: -.03em; }
.login-form label { display: block; margin: 18px 0 8px; font-size: 13px; font-weight: 700; }
.login-form .el-button { width: 100%; margin-top: 24px; }
.login-error { margin-top: 14px; padding: 10px 12px; color: #a72828; background: rgba(196, 50, 50, .10); border-left: 3px solid var(--error); border-radius: 6px; font-size: 13px; }
.demo-account { display: flex; justify-content: space-between; margin-top: 22px; padding-top: 16px; border-top: 1px solid rgba(23, 75, 54, .14); color: var(--muted); font-size: 12px; }
.demo-account code { color: var(--forest-800); }

@media (max-width: 860px) {
  .login-card { grid-template-columns: 1fr; }
  .divider { height: 1px; margin: 22px 0; }
  .identity { padding-right: 0; }
  .identity h1 { font-size: 28px; }
  .principle { display: none; }
  .login-form { padding-left: 0; }
}
</style>
