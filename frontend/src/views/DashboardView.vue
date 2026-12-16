<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { DashboardStats, Severity } from '@/types'
import MetricItem from '@/components/MetricItem.vue'
import SeverityBadge from '@/components/SeverityBadge.vue'

const loading = ref(true)
const error = ref('')
const stats = ref<DashboardStats | null>(null)
const maxIssue = computed(() => Math.max(1, ...(stats.value?.issue_ranking.map((item) => item.count) || [1])))
const labels: Record<Severity, string> = { ERROR: '阻断错误', HIGH_RISK: '高风险异常', WARNING: '普通提醒', INFO: '辅助信息' }

onMounted(async () => {
  try { stats.value = (await api.get<ApiEnvelope<DashboardStats>>('/dashboard')).data.data }
  catch (reason) { error.value = errorMessage(reason) }
  finally { loading.value = false }
})
</script>

<template>
  <div class="page">
    <div class="page-heading"><div><p class="eyebrow">QUALITY OVERVIEW</p><h1>调查数据质量总览</h1><p class="subtle">当前项目数据、待处理异常和审核进度的实时快照。</p></div><el-button type="primary" @click="$router.push('/entry')">开始连续录入</el-button></div>
    <el-skeleton v-if="loading" :rows="8" animated />
    <el-alert v-else-if="error" :title="error" type="error" show-icon :closable="false" />
    <template v-else-if="stats">
      <section class="metrics">
        <MetricItem label="在管项目" :value="stats.project_count" note="当前可访问" />
        <MetricItem label="固定样地" :value="stats.plot_count" note="已建立档案" />
        <MetricItem label="单木档案" :value="stats.tree_count" note="稳定标识" />
        <MetricItem label="历次观测" :value="stats.observation_count" note="历史不覆盖" />
        <MetricItem label="数据通过率" :value="`${stats.pass_rate}%`" note="审核通过占比" tone="success" />
      </section>
      <section class="attention-strip">
        <div><span>需要立即处理</span><strong>{{ stats.pending_error_count }}</strong><small>红色阻断错误</small></div>
        <div><span>等待现场确认</span><strong>{{ stats.pending_high_risk_count }}</strong><small>橙色高风险异常</small></div>
        <div><span>进入审核队列</span><strong>{{ stats.pending_review_count }}</strong><small>待审核记录</small></div>
        <div><span>本月新录入</span><strong>{{ stats.month_entry_count }}</strong><small>条观测记录</small></div>
      </section>
      <div class="dashboard-grid">
        <section class="surface section-pad issue-chart">
          <div class="section-title"><h2>待处理问题结构</h2><router-link to="/issues">进入异常工作台</router-link></div>
          <div v-if="!stats.issue_ranking.length" class="empty-state">当前没有待处理问题</div>
          <div v-for="item in stats.issue_ranking" :key="item.severity" class="bar-row">
            <SeverityBadge :severity="item.severity" /><span>{{ labels[item.severity] }}</span><div class="bar"><i :class="item.severity.toLowerCase().replace('_','-')" :style="{ transform: `scaleX(${item.count / maxIssue})` }" /></div><strong>{{ item.count }}</strong>
          </div>
        </section>
        <section class="surface section-pad">
          <div class="section-title"><h2>最近导入任务</h2><router-link to="/imports">新建导入</router-link></div>
          <div v-if="!stats.recent_imports.length" class="empty-state">尚无导入任务</div>
          <div v-for="item in stats.recent_imports" :key="item.id" class="import-row"><div><strong>{{ item.total_rows }} 行数据</strong><small>{{ new Date(item.created_at).toLocaleString('zh-CN') }}</small></div><el-tag effect="plain">{{ item.status }}</el-tag></div>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.metrics { display:grid;grid-template-columns:repeat(5,1fr);gap:18px;margin-bottom:26px }.attention-strip{display:grid;grid-template-columns:repeat(4,1fr);margin-bottom:24px;color:#eaf2ed;background:linear-gradient(120deg, rgba(12,45,32,.82), rgba(23,75,54,.72));backdrop-filter: blur(18px) saturate(1.4);-webkit-backdrop-filter: blur(18px) saturate(1.4);border:1px solid rgba(255,255,255,.14);box-shadow:var(--glass-shadow);border-radius:16px;overflow:hidden}.attention-strip>div{padding:22px 24px;border-right:1px solid rgba(255,255,255,.12)}.attention-strip>div:last-child{border:0}.attention-strip span,.attention-strip small{display:block;color:#96b1a1;font-size:12px}.attention-strip strong{display:block;margin:9px 0 6px;font-size:30px}.dashboard-grid{display:grid;grid-template-columns:1.2fr .8fr;gap:20px}.section-title a{color:var(--forest-700);font-size:12px;font-weight:700}.bar-row{display:grid;grid-template-columns:72px 92px 1fr 30px;align-items:center;gap:12px;padding:14px 0;border-bottom:1px solid var(--line);font-size:13px}.bar{height:7px;overflow:hidden;background:rgba(23,75,54,.10);border-radius:10px}.bar i{display:block;width:100%;height:100%;transform-origin:left;border-radius:10px;background:var(--info)}.bar i.error{background:var(--error)}.bar i.high-risk{background:var(--high-risk)}.bar i.warning{background:var(--warning)}.import-row{display:flex;align-items:center;justify-content:space-between;padding:15px 0;border-bottom:1px solid var(--line)}.import-row strong,.import-row small{display:block}.import-row small{margin-top:5px;color:var(--muted);font-size:11px}@media(max-width:1100px){.metrics{grid-template-columns:repeat(3,1fr)}.attention-strip{grid-template-columns:repeat(2,1fr)}.dashboard-grid{grid-template-columns:1fr}}@media(max-width:650px){.metrics{grid-template-columns:repeat(2,1fr)}.attention-strip{grid-template-columns:1fr 1fr}.bar-row{grid-template-columns:70px 1fr 25px}.bar-row>span{display:none}}
</style>
