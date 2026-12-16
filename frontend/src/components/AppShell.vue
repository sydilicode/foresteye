<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import {
  Camera,
  DataAnalysis,
  DataBoard,
  DataLine,
  DocumentChecked,
  Files,
  MapLocation,
  Operation,
  PictureFilled,
  Promotion,
  Setting,
  Tickets,
  User,
} from '@element-plus/icons-vue'
import BrandMark from '@/components/BrandMark.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const groups = [
  {
    key: 'drone',
    label: '无人机调查',
    icon: Promotion,
    children: [
      { path: '/drone-logs', label: '无人机外业记录', icon: Promotion },
      { path: '/geo', label: '遥感影像查看', icon: Camera },
      { path: '/plot-map', label: '样地分布图', icon: MapLocation },
    ],
  },
  {
    key: 'collect',
    label: '数据采集',
    icon: DocumentChecked,
    children: [
      { path: '/entry', label: '单木连续录入', icon: DocumentChecked },
      { path: '/recognition', label: '调查表智能识别', icon: PictureFilled },
      { path: '/imports', label: 'Excel/CSV 批量导入', icon: Tickets },
      { path: '/data', label: '数据台账', icon: DataBoard },
    ],
  },
  {
    key: 'quality',
    label: '质检审核',
    icon: DataAnalysis,
    children: [
      { path: '/', label: '质量总览', icon: DataAnalysis },
      { path: '/issues', label: '异常工作台', icon: Operation },
      { path: '/rules', label: '质检规则', icon: Setting },
    ],
  },
  {
    key: 'tools',
    label: '分析工具',
    icon: DataLine,
    children: [
      { path: '/formulas', label: '材积公式中心', icon: DataLine },
      { path: '/basic-calculations', label: '林业基础计算', icon: DataAnalysis },
    ],
  },
  {
    key: 'project',
    label: '项目管理',
    icon: Files,
    children: [{ path: '/projects', label: '项目与样地', icon: Files }],
  },
]

const activeGroup = computed(() => groups.find((group) => group.children.some((item) => item.path === route.path))?.key ?? '')

function go(path: string) {
  if (route.path !== path) router.push(path)
}

async function logout() {
  await auth.logout()
  await router.push('/login')
}
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <div class="brand" @click="go('/')">
        <BrandMark :size="30" class="brand-svg" />
        <div class="brand-text"><strong>智林经纬</strong><small>ZHILIN JINGWEI · DATA QA</small></div>
      </div>
      <nav aria-label="主导航">
        <el-dropdown v-for="group in groups" :key="group.key" trigger="click" popper-class="nav-dropdown">
          <button class="nav-group" :class="{ active: activeGroup === group.key }">
            <el-icon><component :is="group.icon" /></el-icon>
            <span>{{ group.label }}</span>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item
                v-for="item in group.children"
                :key="item.path"
                :class="{ 'is-current': route.path === item.path }"
                @click="go(item.path)"
              >
                <el-icon><component :is="item.icon" /></el-icon>
                {{ item.label }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </nav>
      <div class="topbar-right">
        <div class="status"><span class="status-dot" />在线</div>
        <el-dropdown trigger="click">
          <button class="profile-button"><el-icon><User /></el-icon><span>{{ auth.user?.real_name }}</span><small>{{ auth.user?.role_name }}</small></button>
          <template #dropdown><el-dropdown-menu><el-dropdown-item @click="logout">退出登录</el-dropdown-item></el-dropdown-menu></template>
        </el-dropdown>
      </div>
    </header>
    <main class="main">
      <router-view v-slot="{ Component }">
        <transition name="page" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.shell { display: flex; flex-direction: column; min-height: 100dvh; }
.topbar {
  position: sticky;
  top: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: 14px;
  height: 64px;
  padding: 0 clamp(14px, 2.4vw, 30px);
  color: #eaf3ed;
  background: linear-gradient(120deg, rgba(12, 45, 32, .80), rgba(23, 75, 54, .66));
  backdrop-filter: blur(18px) saturate(1.4);
  -webkit-backdrop-filter: blur(18px) saturate(1.4);
  box-shadow: 0 10px 30px rgba(12, 45, 32, .18);
  border-bottom: 1px solid rgba(255, 255, 255, .10);
}
.brand { display: flex; align-items: center; gap: 10px; flex: 0 0 auto; cursor: pointer; }
.brand-svg { color: #cfe3d6; }
.brand-text strong { display: block; font-size: 18px; letter-spacing: .12em; line-height: 1.1; }
.brand-text small { display: block; margin-top: 3px; color: #91aa9b; font-size: 8px; letter-spacing: .18em; white-space: nowrap; }

nav {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1 1 auto;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 0 4px;
}
nav::-webkit-scrollbar { display: none; }
.nav-group {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
  padding: 9px 14px;
  border: 0;
  border-radius: 10px;
  color: #a9c0b2;
  font-size: 14px;
  background: transparent;
  cursor: pointer;
  white-space: nowrap;
  transition: background .18s, color .18s, transform .18s;
}
.nav-group:hover { color: #fff; background: rgba(255, 255, 255, .10); transform: translateY(-1px); }
.nav-group.active { color: #fff; background: rgba(255, 255, 255, .18); box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .16); }
.nav-group .el-icon { font-size: 17px; }

.topbar-right { display: flex; align-items: center; gap: 16px; flex: 0 0 auto; margin-left: auto; }
.status { display: flex; align-items: center; color: #91aa9b; font-size: 12px; white-space: nowrap; }
.status-dot { display: inline-block; width: 7px; height: 7px; margin-right: 6px; border-radius: 50%; background: #4fd694; box-shadow: 0 0 0 4px rgba(79, 214, 148, .16); }
.profile-button { display: grid; grid-template-columns: 30px auto; grid-template-rows: 16px 14px; column-gap: 8px; text-align: left; border: 0; background: transparent; cursor: pointer; }
.profile-button .el-icon { grid-row: 1/3; align-self: center; display: grid; place-items: center; width: 30px; height: 30px; color: var(--forest-100); background: rgba(255, 255, 255, .14); border-radius: 50%; }
.profile-button span { color: #fff; font-size: 12px; font-weight: 700; line-height: 16px; }
.profile-button small { color: #91aa9b; font-size: 10px; line-height: 14px; }
.main { min-width: 0; flex: 1; }

@media (max-width: 1080px) {
  .nav-group span { display: none; }
  .nav-group { padding: 9px 11px; }
  .brand-text small { display: none; }
  .status { display: none; }
  .profile-button span, .profile-button small { display: none; }
}
@media (max-width: 640px) {
  .topbar { height: 58px; }
  .brand-text { display: none; }
}
</style>

<style>
/* 分组下拉菜单（全局样式，配合 popper-class） */
.nav-dropdown {
  background: rgba(255, 255, 255, .92) !important;
  border: 1px solid rgba(255, 255, 255, .6) !important;
  border-radius: 14px !important;
  backdrop-filter: blur(22px) saturate(1.5);
  -webkit-backdrop-filter: blur(22px) saturate(1.5);
  box-shadow: 0 16px 44px rgba(12, 45, 32, .22) !important;
  overflow: hidden;
}
.nav-dropdown .el-dropdown-menu__item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 18px;
  font-size: 13.5px;
}
.nav-dropdown .el-dropdown-menu__item .el-icon { color: var(--forest-700); }
.nav-dropdown .el-dropdown-menu__item.is-current {
  color: var(--forest-800);
  font-weight: 700;
  background: rgba(34, 98, 71, .12);
}
</style>
