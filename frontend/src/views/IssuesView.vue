<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { Project, ValidationIssue } from '@/types'
import SeverityBadge from '@/components/SeverityBadge.vue'

const router = useRouter()
const loading = ref(false)
const issues = ref<ValidationIssue[]>([])
const issueTotal = ref(0)
const issuePage = ref(1)
const issuePageSize = ref(50)
const projects = ref<Project[]>([])
const severity = ref('')
const projectId = ref('')
const selected = ref<ValidationIssue[]>([])

async function load() {
  loading.value = true
  try {
    const params = new URLSearchParams({ status: 'pending', page: String(issuePage.value), per_page: String(issuePageSize.value) })
    if (severity.value) params.set('severity', severity.value)
    if (projectId.value) params.set('project_id', projectId.value)
    const data = (await api.get<ApiEnvelope<ValidationIssue[] | { items: ValidationIssue[]; total: number; page: number; per_page: number }>>(`/validation/issues?${params}`)).data.data
    if (Array.isArray(data)) {
      issues.value = data
      issueTotal.value = data.length
    } else {
      issues.value = data.items
      issueTotal.value = data.total
      if (issuePage.value > Math.max(1, Math.ceil(data.total / issuePageSize.value))) issuePage.value = 1
    }
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    loading.value = false
  }
}

async function resolve(issue: ValidationIssue) {
  try {
    const { value } = await ElMessageBox.prompt('请填写处理原因或现场复核说明', '处理异常', {
      inputPlaceholder: '例如：现场复核无误，挂牌号已确认',
      inputValidator: (value) => value.length >= 2 || '至少填写 2 个字',
    })
    await api.post(`/validation/issues/${issue.id}/resolve`, { resolution_type: 'confirmed_correct', resolution_reason: value })
    ElMessage.success('问题已处理')
    await load()
  } catch (reason) {
    if (reason !== 'cancel') ElMessage.error(errorMessage(reason))
  }
}

async function batchResolve() {
  if (!selected.value.length) return
  try {
    const { value } = await ElMessageBox.prompt(`将处理选中的 ${selected.value.length} 条问题，请填写统一原因`, '批量确认', {
      inputValidator: (value) => value.length >= 2 || '至少填写 2 个字',
    })
    await api.post('/validation/issues/batch-resolve', {
      issue_ids: selected.value.map((item) => item.id),
      resolution_type: 'confirmed_correct',
      resolution_reason: value,
    })
    ElMessage.success('批量处理完成')
    selected.value = []
    await load()
  } catch (reason) {
    if (reason !== 'cancel') ElMessage.error(errorMessage(reason))
  }
}

async function batchDelete() {
  if (!selected.value.length) return
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${selected.value.length} 条异常记录吗？删除后仍可在审计日志中追溯。`, '批量删除异常', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await api.post('/validation/issues/batch-delete', { issue_ids: selected.value.map((item) => item.id) })
    ElMessage.success('异常记录已批量删除')
    selected.value = []
    await load()
  } catch (reason) {
    if (reason !== 'cancel') ElMessage.error(errorMessage(reason))
  }
}

async function deleteAll() {
  if (!issues.value.length) return
  const scope = projectId.value || severity.value ? '当前筛选条件下' : '全部项目中'
  try {
    await ElMessageBox.confirm(`确定删除${scope}的全部待处理异常吗？可能超过当前页面显示数量，此操作会保留审计记录。`, '全部删除异常', {
      type: 'warning',
      confirmButtonText: '全部删除',
      cancelButtonText: '取消',
    })
    const response = await api.post<ApiEnvelope<{ deleted: number }>>('/validation/issues/delete-all', {
      project_id: projectId.value || null,
      severity: severity.value || null,
    })
    ElMessage.success(`已删除 ${response.data.data.deleted} 条异常记录`)
    selected.value = []
    await load()
  } catch (reason) {
    if (reason !== 'cancel') ElMessage.error(errorMessage(reason))
  }
}

function jumpToLedger(issue: ValidationIssue) {
  if (!issue.plot_id) {
    ElMessage.info('该异常没有关联样地，暂时无法定位到台账')
    return
  }
  router.push({
    path: '/data',
    query: {
      project: issue.project_id,
      plot: issue.plot_id,
      tree: issue.tree_id || '',
      row: issue.source_row_number ? String(issue.source_row_number) : '',
      column: issue.source_column_number ? String(issue.source_column_number) : '',
      field: issue.field_name || issue.source_column_name || '',
    },
  })
}

function changePage(page: number) {
  issuePage.value = page
  void load()
}

function changePageSize(size: number) {
  issuePageSize.value = size
  issuePage.value = 1
  void load()
}

function changeFilter() {
  issuePage.value = 1
  void load()
}

function formatDate(value: string) {
  return value ? new Date(value).toLocaleString('zh-CN') : '—'
}

onMounted(async () => {
  try {
    projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
    await load()
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  }
})
</script>

<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <p class="eyebrow">ISSUE DESK</p>
        <h1>异常处理工作台</h1>
        <p class="subtle">按风险等级集中复核，支持批量处理、全部删除，并可跳转到台账对应行列。</p>
      </div>
      <div class="heading-actions">
        <el-button type="primary" :disabled="!selected.length" @click="batchResolve">批量确认 {{ selected.length || '' }}</el-button>
        <el-button type="danger" plain :disabled="!selected.length" @click="batchDelete">批量删除 {{ selected.length || '' }}</el-button>
        <el-button type="danger" :disabled="!issues.length" @click="deleteAll">全部删除</el-button>
      </div>
    </div>

    <section class="filter-bar surface">
      <el-select v-model="projectId" clearable placeholder="全部项目" @change="changeFilter">
        <el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id" />
      </el-select>
      <el-radio-group v-model="severity" @change="changeFilter">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="ERROR">红色错误</el-radio-button>
        <el-radio-button value="HIGH_RISK">橙色异常</el-radio-button>
        <el-radio-button value="WARNING">黄色提醒</el-radio-button>
      </el-radio-group>
    </section>

    <section class="surface section-pad">
      <el-table v-loading="loading" :data="issues" stripe @selection-change="selected = $event">
        <el-table-column type="selection" width="46" />
        <el-table-column label="等级" width="100"><template #default="scope"><SeverityBadge :severity="scope.row.severity" /></template></el-table-column>
        <el-table-column prop="field_name" label="字段" width="150" />
        <el-table-column label="台账位置" width="230">
          <template #default="scope">
            <span v-if="scope.row.source_row_number || scope.row.source_column_number">第 {{ scope.row.source_row_number || '—' }} 行 / 第 {{ scope.row.source_column_number || '—' }} 列</span>
            <small v-if="scope.row.source_column_name" class="location-name">{{ scope.row.source_column_name }}</small>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="问题说明" min-width="340"><template #default="scope"><strong class="issue-message">{{ scope.row.issue_message }}</strong><small v-if="scope.row.suggestion">{{ scope.row.suggestion }}</small></template></el-table-column>
        <el-table-column prop="current_value" label="当前值" width="100" />
        <el-table-column prop="historical_value" label="历史值" width="100" />
        <el-table-column label="发现时间" width="180"><template #default="scope">{{ formatDate(scope.row.created_at) }}</template></el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="scope">
            <el-button v-if="scope.row.plot_id" link type="success" @click="jumpToLedger(scope.row)">定位台账</el-button>
            <el-button link type="primary" @click="resolve(scope.row)">处理并说明</el-button>
          </template>
        </el-table-column>
        <template #empty><div class="empty-state">当前筛选条件下没有待处理问题</div></template>
      </el-table>
      <div v-if="issueTotal" class="issue-pagination">
        <span>共 {{ issueTotal }} 条</span>
        <el-pagination
          background
          layout="total, sizes, prev, pager, next, jumper"
          :page-sizes="[50, 100, 200]"
          :page-size="issuePageSize"
          :current-page="issuePage"
          :total="issueTotal"
          @size-change="changePageSize"
          @current-change="changePage"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.heading-actions{display:flex;gap:10px;flex-wrap:wrap}.filter-bar{display:flex;align-items:center;gap:20px;padding:14px 18px;margin-bottom:20px}.filter-bar>.el-select{width:260px}.issue-message,.issue-message+small,.location-name{display:block}.issue-message{font-size:13px;line-height:1.5}.issue-message+small{margin-top:5px;color:var(--muted);font-size:11px;line-height:1.5}.location-name{margin-top:3px;color:var(--muted);font-size:11px}.issue-pagination{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-top:14px;flex-wrap:wrap}.issue-pagination>span{color:var(--muted);font-size:12px}@media(max-width:760px){.filter-bar{align-items:stretch;flex-direction:column}.filter-bar>.el-select{width:100%}.filter-bar :deep(.el-radio-group){display:grid;grid-template-columns:1fr 1fr}.filter-bar :deep(.el-radio-button__inner){width:100%}}
</style>
