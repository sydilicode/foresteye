<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { useRoute, useRouter } from 'vue-router'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { ImportBatch, Plot, Project, ValidationIssue } from '@/types'
import SeverityBadge from '@/components/SeverityBadge.vue'

interface ImportRow { id: string; source_row_number: number; raw_data: Record<string, unknown>; normalized_data: Record<string, unknown>; status: string; issue_count: number }
const route = useRoute()
const router = useRouter()
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const allRows = ref<ImportRow[]>([])
const previewTotal = ref(0)
const rows = computed(() => allRows.value)
const issues = ref<ValidationIssue[]>([])
const issueTotal = ref(0)
const issuePage = ref(1)
const issuePageSize = ref(50)
const projectId = ref('')
const plotId = ref('')
const batch = ref<ImportBatch | null>(null)
const uploading = ref(false)
const validating = ref(false)
const severity = ref('')
const mapping = ref<Record<string, string>>({})
const mappingDialog = ref(false)
const batchDialog = ref(false)
const pasteDialog = ref(false)
const pasteText = ref('')
const pasting = ref(false)
const previewPage = ref(1)
const previewPageSize = ref(200)
const batchForm = reactive({ field_name: 'diameter_at_breast_height', operation: 'divide', value: 10, reason: '统一原文件胸径单位' })
const headers = computed(() => rows.value[0] ? Object.keys(rows.value[0].raw_data) : [])
const extraHeaders = computed(() => {
  const names = new Set<string>()
  for (const row of allRows.value) {
    for (const key of Object.keys((row.normalized_data.extra_data as Record<string, unknown> | undefined) || {})) names.add(key)
  }
  return [...names]
})
const importableRecognized = computed(() => Object.values(mapping.value).some((field) => [
  'tree_code', 'species_name', 'survey_date', 'diameter_at_breast_height', 'tree_height',
  'position_x', 'position_y', 'crown_width', 'crown_width_east_west', 'crown_width_north_south',
].includes(field)))
const fieldOptions = [
  ['record_number', '编号'], ['tree_code', '单木号'], ['species_name', '树种'], ['survey_date', '调查日期/年份'], ['diameter_at_breast_height', '胸径'], ['tree_height', '树高'], ['crown_base_height', '枝下高'],
  ['crown_width_east_west', '东西冠径'], ['crown_width_north_south', '南北冠径'], ['crown_width', '冠幅'], ['position_x', 'X 坐标'], ['position_y', 'Y 坐标'],
  ['tree_status', '林木状态/是否死亡'], ['stand_volume', '蓄积量'], ['harvest_status', '是否采伐'], ['disaster_degree', '受灾害程度'],
  ['plot_code', '样地号'], ['species_code', '树种代码'], ['tag_code', '挂牌号'], ['health_status', '健康状态'],
  ['disaster_type', '灾害种类/情况'], ['disaster_part', '灾害部位'], ['notes', '备注'],
]
const issuesByRow = computed(() => {
  const result = new Map<number, ValidationIssue[]>()
  for (const issue of issues.value) {
    if (issue.source_row_number === undefined) continue
    const rowIssues = result.get(issue.source_row_number) || []
    rowIssues.push(issue)
    result.set(issue.source_row_number, rowIssues)
  }
  return result
})
const diffsByRow = computed(() => {
  const result = new Map<number, string[]>()
  for (const row of allRows.value) {
    const diffs: string[] = []
    for (const [source, target] of Object.entries(mapping.value)) {
      const raw = row.raw_data[source]
      const normalized = row.normalized_data[target]
      if (raw !== undefined && normalized !== undefined && String(raw) !== String(normalized)) {
        diffs.push(`${source}: ${String(raw)} 鈫?${target}=${String(normalized)}`)
      }
    }
    result.set(row.source_row_number, diffs)
  }
  return result
})

async function init() {
  try {
    projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
    const requested = typeof route.query.batch === 'string' ? route.query.batch : ''
    if (requested) {
      batch.value = (await api.get<ApiEnvelope<ImportBatch>>(`/imports/${requested}`)).data.data
      projectId.value = batch.value.project_id
      await loadPlots()
      plotId.value = batch.value.plot_id
      mapping.value = { ...batch.value.mapping }
      await Promise.all([loadPreview(), loadIssues()])
      return
    }
    projectId.value = projects.value[0]?.id || ''
    await loadPlots()
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
}
async function loadPlots() {
  if (!projectId.value) return
  plots.value = (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data
  plotId.value = plots.value[0]?.id || ''
}
async function chooseFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file || !projectId.value || !plotId.value) return
  uploading.value = true
  try {
    const data = new FormData()
    data.append('project_id', projectId.value); data.append('plot_id', plotId.value); data.append('file', file)
    batch.value = (await api.post<ApiEnvelope<ImportBatch>>('/imports', data, { timeout: 120000 })).data.data
    mapping.value = { ...batch.value.mapping }
    await loadPreview()
    if (importableRecognized.value) await validateBatch()
    else mappingDialog.value = true
    ElMessage.success('文件已加载；缺失字段保留为空，异常仅在异常工作台提示')
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { uploading.value = false; (event.target as HTMLInputElement).value = '' }
}
function openPasteDialog() {
  if (!plotId.value || uploading.value) return
  pasteText.value = ''
  pasteDialog.value = true
}
async function submitPaste() {
  if (!projectId.value || !plotId.value || !pasteText.value.trim()) {
    ElMessage.warning('请先粘贴表格内容')
    return
  }
  pasting.value = true
  try {
    const form = new FormData()
    form.append('project_id', projectId.value)
    form.append('plot_id', plotId.value)
    form.append('text', pasteText.value)
    batch.value = (await api.post<ApiEnvelope<ImportBatch>>('/imports/paste', form, { timeout: 120000 })).data.data
    mapping.value = { ...batch.value.mapping }
    pasteDialog.value = false
    await loadPreview()
    if (importableRecognized.value) await validateBatch()
    else mappingDialog.value = true
    ElMessage.success('粘贴数据已加载；可以直接导入，缺失字段保留为空')
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { pasting.value = false }
}
async function loadPreview() {
  if (!batch.value) return
  const response = (await api.get<ApiEnvelope<{ items: ImportRow[]; total: number }>>(`/imports/${batch.value.id}/preview?page=${previewPage.value}&per_page=${previewPageSize.value}`)).data.data
  allRows.value = response.items
  previewTotal.value = response.total
  const maxPreviewPage = Math.max(1, Math.ceil(previewTotal.value / previewPageSize.value))
  if (previewPage.value > maxPreviewPage) {
    previewPage.value = 1
    if (response.total > 0) await loadPreview()
  }
}
async function loadIssues() {
  if (!batch.value) return
  const params = new URLSearchParams({ page: String(issuePage.value), per_page: String(issuePageSize.value) })
  if (severity.value) params.set('severity', severity.value)
  const data = (await api.get<ApiEnvelope<ValidationIssue[] | { items: ValidationIssue[]; total: number; page: number; per_page: number }>>(`/imports/${batch.value.id}/issues?${params}`)).data.data
  if (Array.isArray(data)) {
    issues.value = data
    issueTotal.value = data.length
  } else {
    issues.value = data.items
    issueTotal.value = data.total
    const maxIssuePage = Math.max(1, Math.ceil(data.total / issuePageSize.value))
    if (issuePage.value > maxIssuePage) {
      issuePage.value = 1
      if (data.total > 0) await loadIssues()
    }
  }
}
async function saveMapping() {
  if (!batch.value) return
  try { batch.value = (await api.post<ApiEnvelope<ImportBatch>>(`/imports/${batch.value.id}/mapping`, { mapping: mapping.value })).data.data; mappingDialog.value = false; await validateBatch() }
  catch (reason) { ElMessage.error(errorMessage(reason)) }
}
async function validateBatch() {
  if (!batch.value) return
  validating.value = true
  try { batch.value = (await api.post<ApiEnvelope<ImportBatch>>(`/imports/${batch.value.id}/validate`, undefined, { timeout: 120000 })).data.data; issuePage.value = 1; await Promise.all([loadPreview(), loadIssues()]); ElMessage.success('逐行检查完成：全部原始数据都可直接导入，异常仅作提醒') }
  catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { validating.value = false }
}
function rowIssues(row: ImportRow) { return issuesByRow.value.get(row.source_row_number) || [] }
function extraValue(row: ImportRow, column: string) { return (row.normalized_data.extra_data as Record<string, unknown> | undefined)?.[column] ?? '—' }
function rowDiffs(row: ImportRow) { return diffsByRow.value.get(row.source_row_number) || [] }
async function batchUpdate() {
  if (!batch.value) return
  try { await ElMessageBox.confirm(`将对当前批次 ${batch.value.total_rows} 行执行批量修改，修改后需要重新检查。`, '确认批量修改', { type: 'warning', confirmButtonText: '确认执行' }); await api.post(`/imports/${batch.value.id}/batch-update`, { row_ids: [], ...batchForm }, { timeout: 120000 }); batchDialog.value = false; await validateBatch(); ElMessage.success('批量修改完成') }
  catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
async function commit() {
  if (!batch.value) return
  try {
    await ElMessageBox.confirm(`将导入 ${batch.value.success_rows + batch.value.warning_rows} 行可用数据；${batch.value.error_rows} 行问题数据会继续保留待修改。`, '确认导入', { type: 'warning', confirmButtonText: '导入可用数据' })
    batch.value = (await api.post<ApiEnvelope<ImportBatch>>(`/imports/${batch.value.id}/commit`, undefined, { timeout: 120000 })).data.data
    await Promise.all([loadPreview(), loadIssues()])
    const importedMessage = batch.value.status === 'committed_with_errors' ? '可用数据已导入，问题行仍可修改后再次导入' : '批次已全部导入'
    ElMessage.success(`${importedMessage}，正在打开本次导入台账`)
    localStorage.setItem('forestry:last-project', batch.value.project_id)
    localStorage.setItem('forestry:last-plot', batch.value.plot_id)
    await router.push({ path: '/data', query: { project: batch.value.project_id, plot: batch.value.plot_id } })
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
function changeIssuePage(page: number) {
  issuePage.value = page
  void loadIssues()
}
function changeIssuePageSize(size: number) {
  issuePageSize.value = size
  issuePage.value = 1
  void loadIssues()
}
function changeIssueFilter() {
  issuePage.value = 1
  void loadIssues()
}
function canCommit() { return Boolean(batch.value && ['validated', 'committed_with_errors'].includes(batch.value.status)) }
onMounted(init)
</script>

<template>
  <div class="page">
    <div class="page-heading"><div><p class="eyebrow">BATCH INGESTION</p><h1>Excel / CSV 批量导入</h1><p class="subtle">先加载、再检查、后修正；原始值、系统识别值和问题原因都会保留。</p></div></div>
    <section v-if="!batch" class="upload-stage surface"><div class="upload-context"><label>目标项目<el-select v-model="projectId" @change="loadPlots"><el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id" /></el-select></label><label>目标样地<el-select v-model="plotId"><el-option v-for="item in plots" :key="item.id" :label="`${item.plot_code} · ${item.forest_farm || '未填写林场'}`" :value="item.id" /></el-select></label></div><label class="dropzone" :class="{ disabled: !plotId }"><el-icon><UploadFilled /></el-icon><strong>{{ uploading ? '正在加载文件' : '选择 Excel 或 CSV 文件' }}</strong><span>支持 .xlsx / .csv，单文件不超过 10 MB；500 棵以上可一次处理</span><input type="file" accept=".xlsx,.csv" :disabled="!plotId || uploading" @change="chooseFile" /></label><div class="paste-entry"><span>也可以直接粘贴 Excel 表格或制表符文本，缺失列留空即可。</span><el-button type="primary" plain :disabled="!plotId || uploading" @click="openPasteDialog">粘贴表格数据</el-button></div></section>
    <template v-else>
      <el-alert class="import-help" type="info" :closable="false" show-icon title="直接导入模式" description="原始数据会直接进入正式台账；缺失字段保持为空，识别差异和逻辑问题只在异常工作台提示。标记为 NA、死亡、枯死的单木允许没有后续测量数据。" />
      <section class="batch-head surface"><div><span>导入批次</span><strong>{{ batch.id.slice(0, 8).toUpperCase() }}</strong><small>{{ batch.total_rows }} 行 · {{ batch.status }}</small></div><div class="batch-metrics"><p><span>已识别</span><strong>{{ batch.success_rows }}</strong></p><p class="warning"><span>异常提醒</span><strong>{{ batch.warning_rows }}</strong></p><p class="error"><span>逻辑错误</span><strong>{{ batch.error_rows }}</strong></p></div><div class="batch-actions"><el-button @click="mappingDialog = true">检查字段映射</el-button><el-button :loading="validating" @click="validateBatch">重新检查</el-button><el-button @click="batchDialog = true">批量修改</el-button><el-button type="primary" :disabled="!canCommit()" @click="commit">直接导入台账</el-button></div></section>
      <div class="import-grid"><section class="surface section-pad preview"><div class="section-title"><h2>逐行预览</h2><span class="subtle">已加载 {{ rows.length }} 行；每行显示原始值和识别差异</span></div><el-table :data="rows" height="560" stripe border><el-table-column prop="source_row_number" label="源行" width="70" fixed /><el-table-column prop="status" label="状态" width="125" fixed="left"><template #default="scope"><el-tag :type="scope.row.status === 'error' || scope.row.status === 'needs_fix' ? 'danger' : scope.row.status === 'warning' ? 'warning' : 'success'" effect="plain">{{ scope.row.status }}</el-tag></template></el-table-column><el-table-column prop="issue_count" label="问题数" width="75" /><el-table-column label="编号" width="75"><template #default="scope">{{ scope.row.normalized_data.record_number ?? '—' }}</template></el-table-column><el-table-column label="单木号" width="105"><template #default="scope">{{ scope.row.normalized_data.tree_code ?? '—' }}</template></el-table-column><el-table-column label="树种" width="100"><template #default="scope">{{ scope.row.normalized_data.species_name ?? '—' }}</template></el-table-column><el-table-column label="调查日期" width="115"><template #default="scope">{{ scope.row.normalized_data.survey_date ?? '—' }}</template></el-table-column><el-table-column label="胸径" width="90"><template #default="scope">{{ scope.row.normalized_data.diameter_at_breast_height ?? '—' }}</template></el-table-column><el-table-column label="树高" width="90"><template #default="scope">{{ scope.row.normalized_data.tree_height ?? '—' }}</template></el-table-column><el-table-column label="枝下高" width="90"><template #default="scope">{{ scope.row.normalized_data.crown_base_height ?? '—' }}</template></el-table-column><el-table-column label="东西冠径" width="100"><template #default="scope">{{ scope.row.normalized_data.crown_width_east_west ?? '—' }}</template></el-table-column><el-table-column label="南北冠径" width="100"><template #default="scope">{{ scope.row.normalized_data.crown_width_north_south ?? '—' }}</template></el-table-column><el-table-column label="冠幅" width="90"><template #default="scope">{{ scope.row.normalized_data.crown_width ?? '—' }}</template></el-table-column><el-table-column label="X坐标" width="95"><template #default="scope">{{ scope.row.normalized_data.position_x ?? '—' }}</template></el-table-column><el-table-column label="Y坐标" width="95"><template #default="scope">{{ scope.row.normalized_data.position_y ?? '—' }}</template></el-table-column><el-table-column label="林木状态" width="105"><template #default="scope">{{ scope.row.normalized_data.tree_status ?? '—' }}</template></el-table-column><el-table-column label="蓄积量" width="95"><template #default="scope">{{ scope.row.normalized_data.stand_volume ?? '—' }}</template></el-table-column><el-table-column label="是否采伐" width="100"><template #default="scope">{{ scope.row.normalized_data.harvest_status ?? '—' }}</template></el-table-column><el-table-column label="受灾害程度" width="120"><template #default="scope">{{ scope.row.normalized_data.disaster_degree ?? '—' }}</template></el-table-column><el-table-column v-for="column in extraHeaders" :key="column" :label="column" min-width="120"><template #default="scope">{{ extraValue(scope.row, column) }}</template></el-table-column><el-table-column label="原始值 → 识别值" min-width="250"><template #default="scope"><div v-for="item in rowDiffs(scope.row)" :key="item" class="diff-line">{{ item }}</div><span v-if="!rowDiffs(scope.row).length" class="muted">无变化</span></template></el-table-column><el-table-column label="问题提示" min-width="280"><template #default="scope"><div v-for="issue in rowIssues(scope.row)" :key="issue.id" class="row-issue"><SeverityBadge :severity="issue.severity" /><span>{{ issue.field_name }}：{{ issue.issue_message }}</span></div><span v-if="!rowIssues(scope.row).length" class="muted">无</span></template></el-table-column></el-table></section><section class="surface section-pad issue-list"><div class="section-title"><h2>批次问题</h2><el-select v-model="severity" clearable placeholder="全部等级" size="small" @change="changeIssueFilter"><el-option label="红色错误" value="ERROR" /><el-option label="橙色高风险" value="HIGH_RISK" /><el-option label="黄色提醒" value="WARNING" /></el-select></div><div v-if="!issues.length" class="empty-state">当前没有问题</div><div v-for="issue in issues" :key="issue.id" class="issue-item"><div><SeverityBadge :severity="issue.severity" /><span>源行 {{ issue.source_row_number || '—' }} · {{ issue.field_name }}</span></div><p>{{ issue.issue_message }}</p><small v-if="issue.suggestion">建议：{{ issue.suggestion }}</small></div><div v-if="issueTotal" class="issue-pagination"><span>共 {{ issueTotal }} 条</span><el-pagination background layout="total, sizes, prev, pager, next, jumper" :page-sizes="[50, 100, 200]" :page-size="issuePageSize" :current-page="issuePage" :total="issueTotal" @size-change="changeIssuePageSize" @current-change="changeIssuePage" /></div></section></div>
      <div class="preview-pagination"><span>共 {{ previewTotal }} 行</span><el-pagination background layout="total, sizes, prev, pager, next, jumper" :page-sizes="[100, 200, 500]" :page-size="previewPageSize" :current-page="previewPage" :total="previewTotal" @size-change="(size: number) => { previewPageSize = size; previewPage = 1; void loadPreview() }" @current-change="(page: number) => { previewPage = page; void loadPreview() }" /></div>
    </template>
    <el-dialog v-model="mappingDialog" title="检查字段映射" width="min(760px, 94vw)"><p class="subtle">系统会自动识别常见列名；没有对应字段可以留空，原始数据仍会直接导入台账，异常仅作提醒。</p><div class="mapping-list"><div v-for="header in headers" :key="header"><span>{{ header }}</span><i>映射为</i><el-select v-model="mapping[header]" clearable placeholder="不导入"><el-option v-for="option in fieldOptions" :key="option[0]" :label="option[1]" :value="option[0]" /></el-select></div></div><template #footer><el-button @click="mappingDialog = false">稍后处理</el-button><el-button type="primary" @click="saveMapping">保存并检查</el-button></template></el-dialog>
    <el-dialog v-model="pasteDialog" title="粘贴表格数据" width="min(820px, 94vw)"><el-alert title="支持直接从 Excel 复制后粘贴" type="info" :closable="false" show-icon description="首行为表头时会自动识别列名；只有胸径、只有 X/Y 坐标或部分字段也可以先导入，空缺字段保持为空。" /><el-input v-model="pasteText" class="paste-textarea" type="textarea" :rows="14" autofocus placeholder="例如：单木号\t树种\t胸径\tX坐标\tY坐标\n63001\t油松\t26.6\t12.5\t24.0" /><template #footer><el-button @click="pasteDialog = false">取消</el-button><el-button type="primary" :loading="pasting" @click="submitPaste">加载并检查</el-button></template></el-dialog>
    <el-dialog v-model="batchDialog" title="批量修改数据" width="min(520px, 92vw)"><el-alert title="批量操作会记录修改前后值和修改原因，执行后会重新检查。" type="warning" :closable="false" /><el-form label-position="top" class="batch-form"><el-form-item label="目标字段"><el-select v-model="batchForm.field_name"><el-option v-for="option in fieldOptions.slice(4, 11)" :key="option[0]" :label="option[1]" :value="option[0]" /></el-select></el-form-item><el-form-item label="操作"><el-select v-model="batchForm.operation"><el-option label="除以（单位换算）" value="divide" /><el-option label="乘以（单位换算）" value="multiply" /><el-option label="设置固定值" value="set" /><el-option label="采用建议值" value="apply_suggestion" /></el-select></el-form-item><el-form-item v-if="batchForm.operation !== 'apply_suggestion'" label="数值"><el-input-number v-model="batchForm.value" :min="0.001" /></el-form-item><el-form-item label="修改原因"><el-input v-model="batchForm.reason" type="textarea" :rows="3" /></el-form-item></el-form><template #footer><el-button @click="batchDialog = false">取消</el-button><el-button type="primary" @click="batchUpdate">重新检查并执行</el-button></template></el-dialog>
  </div>
</template>

<style scoped>
.upload-stage{padding:26px}.upload-context{display:grid;grid-template-columns:1fr 1fr;gap:18px;max-width:800px;margin:0 auto 24px}.upload-context label{display:grid;gap:7px;color:var(--muted);font-size:12px}.dropzone{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:300px;border:1px dashed #8fa59a;border-radius:13px;background:#f8faf8;cursor:pointer}.dropzone.disabled{opacity:.5;cursor:not-allowed}.dropzone .el-icon{margin-bottom:18px;color:var(--forest-700);font-size:42px}.dropzone strong{font-size:18px}.dropzone span{margin-top:8px;color:var(--muted);font-size:12px}.dropzone input{position:absolute;width:1px;height:1px;opacity:0}.paste-entry{display:flex;align-items:center;justify-content:center;gap:14px;margin-top:14px;color:var(--muted);font-size:12px}.paste-textarea{margin-top:18px;font-family:Consolas,"Microsoft YaHei",monospace}.import-help{margin-bottom:14px}.batch-head{display:grid;grid-template-columns:1fr auto auto;align-items:center;gap:30px;padding:18px 22px;margin-bottom:20px}.batch-head>div:first-child span,.batch-head>div:first-child strong,.batch-head>div:first-child small{display:block}.batch-head>div:first-child span{color:var(--muted);font-size:10px}.batch-head>div:first-child strong{margin:4px 0}.batch-head>div:first-child small{color:var(--forest-700)}.batch-metrics{display:flex;gap:24px}.batch-metrics p{margin:0}.batch-metrics span,.batch-metrics strong{display:block;text-align:right}.batch-metrics span{color:var(--muted);font-size:10px}.batch-metrics strong{font-size:24px}.batch-metrics .warning strong{color:var(--high-risk)}.batch-metrics .error strong{color:var(--error)}.batch-actions{display:flex;gap:7px}.import-grid{display:grid;grid-template-columns:minmax(0,1fr) 350px;gap:20px}.issue-list{max-height:630px;overflow:auto}.issue-item{padding:14px 0;border-top:1px solid var(--line)}.issue-item>div{display:flex;align-items:center;justify-content:space-between}.issue-item p{margin:8px 0 5px;font-size:12px;line-height:1.6}.issue-item small{color:var(--muted);line-height:1.5}.row-issue{display:flex;gap:6px;align-items:flex-start;margin:3px 0;line-height:1.45}.diff-line{color:#8a5a10;line-height:1.45}.muted{color:var(--muted)}.mapping-list>div{display:grid;grid-template-columns:1fr 70px 1fr;align-items:center;padding:9px 0;border-bottom:1px solid var(--line)}.mapping-list i{text-align:center;color:var(--muted);font-size:11px;font-style:normal}.batch-form{margin-top:20px}@media(max-width:1100px){.batch-head{grid-template-columns:1fr auto}.batch-actions{grid-column:1/-1}.import-grid{grid-template-columns:1fr}}@media(max-width:650px){.upload-context{grid-template-columns:1fr}.batch-head{grid-template-columns:1fr}.batch-metrics{justify-content:flex-start}.batch-metrics span,.batch-metrics strong{text-align:left}.batch-actions{display:grid;grid-template-columns:1fr 1fr}.mapping-list>div{grid-template-columns:1fr}.mapping-list i{text-align:left;margin:4px 0}.paste-entry{flex-direction:column;align-items:flex-start}}
 .issue-pagination{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:14px;flex-wrap:wrap}.issue-pagination>span{color:var(--muted);font-size:12px}.preview-pagination{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-top:14px;flex-wrap:wrap}.preview-pagination>span{color:var(--muted);font-size:12px}
</style>
