<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { Observation, Plot, Project, Tree } from '@/types'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const trees = ref<Tree[]>([])
const ledgerTotal = ref(0)
const ledgerTreeCount = ref(0)
const projectId = ref('')
const plotId = ref('')
const treeSearch = ref('')
const speciesFilter = ref('')
const speciesOptions = ref<string[]>([])
const sortBy = ref<'record_number' | 'tree_code' | 'survey_date'>('tree_code')
const sortOrder = ref<'asc' | 'desc'>('asc')
const selected = ref<Tree[]>([])
const batchDateDialog = ref(false)
const batchDate = ref(new Date().toISOString().slice(0, 10))
const batchDateSaving = ref(false)
const batchNumberDialog = ref(false)
const batchNumberSaving = ref(false)
const batchNumberStart = ref(1)
const batchNumberStep = ref(1)
// Keep the full result for filtering/export, but only render a bounded page
// so large multi-year imports stay responsive in the browser.
const ledgerPage = ref(1)
const ledgerPageSize = ref(200)
const visibleTrees = computed(() => trees.value)
const treeCount = computed(() => ledgerTreeCount.value || new Set(trees.value.map((row) => row.id)).size)
const treeDialog = ref(false)
const observationDialog = ref(false)
const editingTree = ref(false)
const observationTree = ref<Tree | null>(null)
const tableRef = ref<{ $el?: HTMLElement; setCurrentRow?: (row: Tree | null) => void } | null>(null)
const targetTreeId = ref('')
const targetLookupDone = ref(false)
const jumpInfo = computed(() => {
  const row = String(route.query.row || '')
  const column = String(route.query.column || '')
  const field = String(route.query.field || '')
  if (!row && !column && !field) return ''
  return `已定位到导入台账第 ${row || '—'} 行，第 ${column || '—'} 列${field ? `（${field}）` : ''}`
})
const extraColumns = computed(() => {
  const names = new Set<string>()
  for (const tree of trees.value) {
    for (const key of Object.keys(tree.extra_data || {})) if (!isYearlyExtra(key)) names.add(key)
    for (const key of Object.keys(latest(tree)?.extra_data || {})) if (!isYearlyExtra(key)) names.add(key)
  }
  return [...names]
})

const treeForm = reactive({ id: '', record_number: '', tree_code: '', species_name: '', species_code: '', tag_code: '', position_x: null as number | null, position_y: null as number | null, current_status: '活立木' })
const observationForm = reactive({ id: '', survey_date: new Date().toISOString().slice(0, 10), diameter_at_breast_height: null as number | null, tree_height: null as number | null, crown_base_height: null as number | null, crown_width_east_west: null as number | null, crown_width_north_south: null as number | null, crown_width: null as number | null, stand_volume: null as number | null, tree_age: null as number | null, health_status: '健康', tree_status: '活立木', harvest_status: '', disaster_type: '', disaster_degree: '', disaster_part: '', measurement_method: '地面实测', anomaly_reason: '', notes: '', source_type: 'manual' })
const autoCrownWidth = ref(true)

function deriveCrownWidth(eastWest: number | null, northSouth: number | null) {
  if (eastWest == null || northSouth == null || !Number.isFinite(Number(eastWest)) || !Number.isFinite(Number(northSouth))) return null
  return Number(((Number(eastWest) + Number(northSouth)) / 2).toFixed(3))
}
watch([() => observationForm.crown_width_east_west, () => observationForm.crown_width_north_south, autoCrownWidth], ([eastWest, northSouth, autoMode]) => {
  if (autoMode) observationForm.crown_width = deriveCrownWidth(eastWest, northSouth)
}, { immediate: true })
function setAutoCrownWidth(enabled: boolean) {
  autoCrownWidth.value = enabled
  if (enabled) observationForm.crown_width = deriveCrownWidth(observationForm.crown_width_east_west, observationForm.crown_width_north_south)
}

const activePlot = () => plots.value.find((plot) => plot.id === plotId.value)
function formatDate(value?: string | null) { return value ? value.slice(0, 10) : '—' }
function formatObservationDate(observation?: Observation) {
  if (!observation?.survey_date) return '—'
  if (observation.survey_date_precision === 'year') return observation.survey_date.slice(0, 4)
  if (observation.survey_date_precision === 'month') return observation.survey_date.slice(0, 7)
  return formatDate(observation.survey_date)
}
function formatValue(value?: string | number | null) { return value === null || value === undefined || value === '' ? '—' : String(value) }
function formatAreaMu(value?: string | number | null) { const squareMeters = Number(value); return Number.isFinite(squareMeters) ? (squareMeters / 666.6666667).toFixed(4) : '—' }
function latest(row: Tree): Observation | undefined { return row.latest_observation }
function isYearlyExtra(value: string) { return /20\d{2}/.test(value) && /(胸径|树高|枝下高|活枝下高|冠幅|东西冠径|南北冠径|蓄积)/.test(value) }
function extraValue(row: Tree, column: string) { return (latest(row)?.extra_data?.[column] ?? row.extra_data?.[column]) as string | number | null | undefined }

async function loadProjects() {
  projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
  projectId.value = String(route.query.project || localStorage.getItem('forestry:last-project') || projects.value[0]?.id || '')
  await loadPlots()
}
async function loadPlots() {
  if (!projectId.value) { plots.value = []; trees.value = []; return }
  localStorage.setItem('forestry:last-project', projectId.value)
  plots.value = (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data
  speciesFilter.value = ''
  speciesOptions.value = []
  plotId.value = String(route.query.plot || localStorage.getItem('forestry:last-plot') || plots.value[0]?.id || '')
  await loadTrees()
}
async function loadTrees(resetPage = true) {
  if (!plotId.value) { trees.value = []; return }
  localStorage.setItem('forestry:last-plot', plotId.value)
  loading.value = true
  try {
    if (resetPage) ledgerPage.value = 1
    const requestedTreeId = String(route.query.tree || '')
    const requestedPlotId = String(route.query.plot || '')
    if (resetPage && requestedTreeId && requestedPlotId === plotId.value && !targetLookupDone.value) {
      targetLookupDone.value = true
      try {
        const locator = (await api.get<ApiEnvelope<{ page: number }>>(`/plots/${plotId.value}/observation-rows/locator?tree_id=${encodeURIComponent(requestedTreeId)}&sort_by=${sortBy.value}&sort_order=${sortOrder.value}&per_page=${ledgerPageSize.value}`, { timeout: 60000 })).data.data
        ledgerPage.value = locator.page
      } catch {
        // The normal first-page load remains available if an old server does not expose the locator yet.
      }
    }
    const params = new URLSearchParams({ sort_by: sortBy.value, sort_order: sortOrder.value })
    if (treeSearch.value.trim()) params.set('search', treeSearch.value.trim())
    if (speciesFilter.value) params.set('species_name', speciesFilter.value)
    // Large plots can contain several observations per tree. Give the ledger
    // a longer response window while the table itself remains paged.
    params.set('page', String(ledgerPage.value))
    params.set('per_page', String(ledgerPageSize.value))
    const response = (await api.get<ApiEnvelope<{ items: Tree[]; total: number; row_total?: number; tree_count?: number }>>(`/plots/${plotId.value}/observation-rows?${params.toString()}`, { timeout: 60000 })).data.data
    trees.value = response.items
    ledgerTotal.value = response.row_total ?? response.total
    ledgerTreeCount.value = response.tree_count ?? response.total
    if (!speciesFilter.value) speciesOptions.value = [...new Set(trees.value.map((row) => row.species_name).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN'))
    selected.value = []
    await nextTick()
    focusTarget()
  }
  catch (reason) { ElMessage.error(errorMessage(reason)) } finally { loading.value = false }
}

function clearTreeSearch() {
  treeSearch.value = ''
  void loadTrees()
}
function clearSpeciesFilter() {
  speciesFilter.value = ''
  void loadTrees()
}
function clearFilters() {
  treeSearch.value = ''
  speciesFilter.value = ''
  void loadTrees()
}

function changeLedgerPage(page: number) {
  ledgerPage.value = page
  void loadTrees(false)
}

function changeLedgerPageSize(size: number) {
  ledgerPageSize.value = size
  ledgerPage.value = 1
  void loadTrees()
}

function focusTarget() {
  const requestedTreeId = String(route.query.tree || '')
  const requestedRow = Number(String(route.query.row || ''))
  const targetIndex = requestedTreeId
    ? trees.value.findIndex((item) => item.id === requestedTreeId)
    : Number.isFinite(requestedRow) && requestedRow >= 2 ? requestedRow - 2 : -1
  if (targetIndex < 0 || !trees.value[targetIndex]) return
  const target = trees.value[targetIndex]
  targetTreeId.value = target.id
  tableRef.value?.setCurrentRow?.(target)
  const tableEl = tableRef.value?.$el
  const bodyRows = tableEl?.querySelectorAll('.el-table__body-wrapper tbody tr')
  bodyRows?.[targetIndex]?.scrollIntoView({ block: 'center' })
  const field = String(route.query.field || '')
  const ledgerFields = ['record_number', 'tree_code', 'species_name', 'survey_date', 'diameter_at_breast_height', 'tree_height', 'crown_base_height', 'crown_width_east_west', 'crown_width_north_south', 'crown_width', 'position_x', 'position_y', 'tree_status', 'stand_volume', 'harvest_status', 'disaster_degree', 'disaster_type', 'disaster_part', 'health_status', 'review_status']
  const columnIndex = ledgerFields.indexOf(field)
  const bodyWrapper = tableEl?.querySelector('.el-table__body-wrapper') as HTMLElement | null
  if (bodyWrapper && columnIndex >= 0) bodyWrapper.scrollLeft = Math.max(0, columnIndex * 105 - 170)
}

function tableRowClassName({ row }: { row: Tree }) {
  return row.id === targetTreeId.value ? 'target-row' : ''
}
function openNewTree() {
  Object.assign(treeForm, { id: '', record_number: '', tree_code: '', species_name: '', species_code: '', tag_code: '', position_x: null, position_y: null, current_status: '活立木' })
  editingTree.value = false
  treeDialog.value = true
}
function openEditTree(row: Tree) {
  Object.assign(treeForm, { id: row.id, record_number: row.record_number || '', tree_code: row.tree_code, species_name: row.species_name, species_code: row.species_code, tag_code: row.tag_code || '', position_x: row.position_x == null ? null : Number(row.position_x), position_y: row.position_y == null ? null : Number(row.position_y), current_status: row.current_status || '活立木' })
  editingTree.value = true
  treeDialog.value = true
}
async function saveTree() {
  if (!treeForm.tree_code.trim() || !treeForm.species_name.trim()) { ElMessage.warning('请填写单木号和树种'); return }
  try {
    if (editingTree.value) await api.put(`/trees/${treeForm.id}`, { ...treeForm, change_reason: '数据台账修改' })
    else await api.post(`/plots/${plotId.value}/trees`, { ...treeForm, id: undefined })
    treeDialog.value = false
    ElMessage.success(editingTree.value ? '单木信息已保存' : '单木已新增')
    await loadTrees()
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
}
function openObservation(row: Tree, createNew = false) {
  const current = row.latest_observation
  observationTree.value = row
  const pending = Boolean(current && !current.id)
  Object.assign(observationForm, { id: createNew || pending ? '' : current?.id || '', survey_date: createNew || pending || formatDate(current?.survey_date) === '—' ? new Date().toISOString().slice(0, 10) : formatDate(current?.survey_date), diameter_at_breast_height: current?.diameter_at_breast_height == null ? null : Number(current.diameter_at_breast_height), tree_height: current?.tree_height == null ? null : Number(current.tree_height), crown_base_height: current?.crown_base_height == null ? null : Number(current.crown_base_height), crown_width_east_west: current?.crown_width_east_west == null ? null : Number(current.crown_width_east_west), crown_width_north_south: current?.crown_width_north_south == null ? null : Number(current.crown_width_north_south), crown_width: current?.crown_width == null ? null : Number(current.crown_width), stand_volume: current?.stand_volume == null ? null : Number(current.stand_volume), tree_age: current?.tree_age == null ? null : Number(current.tree_age), health_status: current?.health_status || '健康', tree_status: current?.tree_status || row.current_status || '活立木', harvest_status: current?.harvest_status || '', disaster_type: current?.disaster_type || '', disaster_degree: current?.disaster_degree || '', disaster_part: current?.disaster_part || '', measurement_method: current?.measurement_method || '地面实测', anomaly_reason: current?.anomaly_reason || '', notes: createNew ? '' : current?.notes || '', source_type: 'manual' })
  const derivedCrownWidth = deriveCrownWidth(observationForm.crown_width_east_west, observationForm.crown_width_north_south)
  const savedCrownWidth = observationForm.crown_width
  autoCrownWidth.value = createNew || savedCrownWidth == null || (derivedCrownWidth != null && Math.abs(savedCrownWidth - derivedCrownWidth) < 0.0005)
  if (autoCrownWidth.value) observationForm.crown_width = deriveCrownWidth(observationForm.crown_width_east_west, observationForm.crown_width_north_south)
  observationDialog.value = true
}
async function saveObservation() {
  if (!observationTree.value || !observationForm.survey_date || observationForm.diameter_at_breast_height == null || observationForm.tree_height == null) { ElMessage.warning('请至少填写调查日期、胸径和树高'); return }
  const payload = { survey_date: observationForm.survey_date, diameter_at_breast_height: observationForm.diameter_at_breast_height, tree_height: observationForm.tree_height, crown_base_height: observationForm.crown_base_height, crown_width_east_west: observationForm.crown_width_east_west, crown_width_north_south: observationForm.crown_width_north_south, crown_width: autoCrownWidth.value ? deriveCrownWidth(observationForm.crown_width_east_west, observationForm.crown_width_north_south) : observationForm.crown_width, stand_volume: observationForm.stand_volume, tree_age: observationForm.tree_age, health_status: observationForm.health_status, tree_status: observationForm.tree_status, harvest_status: observationForm.harvest_status, disaster_type: observationForm.disaster_type, disaster_degree: observationForm.disaster_degree, disaster_part: observationForm.disaster_part, measurement_method: observationForm.measurement_method, anomaly_reason: observationForm.anomaly_reason, notes: observationForm.notes, source_type: observationForm.source_type }
  try { if (observationForm.id) await api.put(`/observations/${observationForm.id}`, { ...payload, change_reason: '数据台账修改' }); else await api.post(`/trees/${observationTree.value.id}/observations`, payload); observationDialog.value = false; ElMessage.success(observationForm.id ? '观测已修改' : '观测已新增'); await loadTrees() }
  catch (reason) { ElMessage.error(errorMessage(reason)) }
}
function openBatchDateDialog() {
  if (!selected.value.length) return
  const selectedDates = selected.value.map((row) => latest(row)?.survey_date).filter(Boolean) as string[]
  batchDate.value = selectedDates[0]?.slice(0, 10) || new Date().toISOString().slice(0, 10)
  batchDateDialog.value = true
}
async function saveBatchDate() {
  if (!batchDate.value || !selected.value.length) return
  const observationIds = selected.value.map((row) => latest(row)?.id).filter((id): id is string => Boolean(id))
  const pendingTreeIds = selected.value.filter((row) => !latest(row)?.id).map((row) => row.id)
  batchDateSaving.value = true
  try {
    const response = await api.post<ApiEnvelope<{ updated: number; created: number; skipped: number }>>('/observations/batch-date', {
      observation_ids: observationIds,
      pending_tree_ids: pendingTreeIds,
      survey_date: batchDate.value,
      change_reason: '数据台账批量设置调查日期',
    })
    batchDateDialog.value = false
    selected.value = []
    await loadTrees()
    const result = response.data.data
    ElMessage.success(`已设置 ${result.updated + result.created} 条日期${result.skipped ? `，跳过 ${result.skipped} 条空记录` : ''}`)
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    batchDateSaving.value = false
  }
}
function openBatchNumberDialog() {
  batchNumberStart.value = 1
  batchNumberStep.value = 1
  batchNumberDialog.value = true
}
async function saveBatchNumbers() {
  if (!plotId.value) return
  const treeIds = selected.value.map((row) => row.id)
  batchNumberSaving.value = true
  try {
    const response = await api.post<ApiEnvelope<{ updated: number; total: number; start_number: number; step: number }>>('/trees/batch-number', {
      tree_ids: treeIds,
      plot_id: treeIds.length ? undefined : plotId.value,
      start_number: batchNumberStart.value,
      step: batchNumberStep.value,
      change_reason: '数据台账批量设置编号',
    })
    batchNumberDialog.value = false
    selected.value = []
    await loadTrees()
    ElMessage.success(`已为 ${response.data.data.total} 棵单木设置编号，修改 ${response.data.data.updated} 条`)
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    batchNumberSaving.value = false
  }
}
async function deleteSelected() {
  if (!selected.value.length) return
  const selectedTreeIds = [...new Set(selected.value.map((row) => row.id))]
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${selectedTreeIds.length} 棵树吗？删除后可用相同单木号重新录入。`, '批量删除单木', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    const response = await api.post<ApiEnvelope<{ deleted: number }>>('/trees/batch-delete', { tree_ids: selectedTreeIds })
    selectedTreeIds.forEach((treeId) => localStorage.removeItem(`forestry-draft:${treeId}`))
    ElMessage.success(`已彻底删除 ${response.data.data.deleted} 棵单木及其观测`)
    await loadTrees()
  }
  catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
async function download(kind: 'xlsx' | 'csv') {
  if (!plotId.value) return
  try { const response = await api.get(`/exports/plots/${plotId.value}.${kind}`, { responseType: 'blob', timeout: 120000 }); const url = URL.createObjectURL(response.data); const link = document.createElement('a'); link.href = url; link.download = `${activePlot()?.plot_code || '单木台账'}.${kind}`; link.click(); URL.revokeObjectURL(url); ElMessage.success(`已导出 ${kind.toUpperCase()} 文件`) }
  catch (reason) { ElMessage.error(errorMessage(reason)) }
}
onMounted(async () => { try { await loadProjects() } catch (reason) { ElMessage.error(errorMessage(reason)) } })
</script>

<template>
  <div class="page">
    <section class="ledger-tools surface"><label>查找单木号<el-input v-model="treeSearch" clearable placeholder="输入树木号后回车" @keyup.enter="loadTrees" @clear="clearTreeSearch" /></label><label>按树种分类<el-select v-model="speciesFilter" clearable filterable placeholder="全部树种" @change="loadTrees" @clear="clearSpeciesFilter"><el-option v-for="species in speciesOptions" :key="species" :label="species" :value="species" /></el-select></label><label>排序字段<el-select v-model="sortBy" @change="loadTrees"><el-option label="编号（数字顺序）" value="record_number" /><el-option label="单木号" value="tree_code" /><el-option label="调查日期" value="survey_date" /></el-select></label><label>排序方向<el-select v-model="sortOrder" @change="loadTrees"><el-option label="升序" value="asc" /><el-option label="降序" value="desc" /></el-select></label><el-button type="primary" plain @click="loadTrees">查找 / 刷新</el-button><el-button v-if="treeSearch || speciesFilter" plain @click="clearFilters">清空筛选</el-button></section>
    <div class="page-heading"><div><p class="eyebrow">DATA LEDGER</p><h1>单木数据台账</h1><p class="subtle">像 Excel 一样查看全部录入结果，坐标和日期会直接显示在表格中。</p></div><div class="heading-actions"><el-button plain @click="router.push({ path: '/entry', query: { project: projectId, plot: plotId } })">快速连续录入</el-button><el-button type="primary" @click="openNewTree">新增单木</el-button></div></div>
    <section class="context-bar surface"><label>项目<el-select v-model="projectId" filterable @change="loadPlots"><el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id" /></el-select></label><label>样地<el-select v-model="plotId" filterable @change="loadTrees"><el-option v-for="item in plots" :key="item.id" :label="`${item.plot_code} · ${item.forest_farm || '未填写林场'}`" :value="item.id" /></el-select></label><div class="context-tip">{{ treeCount }} 棵单木 · {{ ledgerTotal }} 条年份观测 · 样地 {{ activePlot()?.plot_area ?? '—' }}㎡ / {{ formatAreaMu(activePlot()?.plot_area) }}亩</div></section>
    <section class="toolbar surface"><div class="toolbar-left"><el-button type="danger" plain :disabled="!selected.length" @click="deleteSelected">删除选中 {{ selected.length || '' }}</el-button><el-button type="warning" plain :disabled="!selected.length" @click="openBatchDateDialog">批量设置日期 {{ selected.length || '' }}</el-button><el-button type="primary" plain :disabled="!plotId" @click="openBatchNumberDialog">批量设置编号{{ selected.length ? `（已选 ${selected.length}）` : '（当前样地）' }}</el-button><el-button plain @click="openNewTree">新增单木</el-button></div><div class="toolbar-right"><el-button plain :disabled="!plotId" @click="download('csv')">导出 CSV</el-button><el-button type="success" plain :disabled="!plotId" @click="download('xlsx')">导出 Excel</el-button></div></section>
    <section class="surface table-shell"><el-alert v-if="jumpInfo" class="jump-info" type="warning" :closable="false" :title="jumpInfo" description="已高亮对应单木；如当前导入行未生成单木，请先完成导入后再定位。" /><el-table ref="tableRef" v-loading="loading" :data="visibleTrees" stripe border height="calc(100vh - 290px)" :row-class-name="tableRowClassName" @selection-change="selected = $event"><el-table-column type="selection" width="46" fixed="left" /><el-table-column prop="record_number" label="编号" width="80" fixed="left" /><el-table-column prop="tree_code" label="单木号" width="105" fixed="left" /><el-table-column prop="species_name" label="树种" width="100" fixed="left" /><el-table-column label="调查日期" width="115"><template #default="scope">{{ formatObservationDate(latest(scope.row)) }}</template></el-table-column><el-table-column label="胸径(cm)" width="105"><template #default="scope">{{ formatValue(latest(scope.row)?.diameter_at_breast_height) }}</template></el-table-column><el-table-column label="树高(m)" width="95"><template #default="scope">{{ formatValue(latest(scope.row)?.tree_height) }}</template></el-table-column><el-table-column label="枝下高(m)" width="105"><template #default="scope">{{ formatValue(latest(scope.row)?.crown_base_height) }}</template></el-table-column><el-table-column label="东西冠径(m)" width="115"><template #default="scope">{{ formatValue(latest(scope.row)?.crown_width_east_west) }}</template></el-table-column><el-table-column label="南北冠径(m)" width="115"><template #default="scope">{{ formatValue(latest(scope.row)?.crown_width_north_south) }}</template></el-table-column><el-table-column label="冠幅(m)" width="100"><template #default="scope">{{ formatValue(latest(scope.row)?.crown_width) }}</template></el-table-column><el-table-column label="X坐标" width="95"><template #default="scope">{{ formatValue(scope.row.position_x) }}</template></el-table-column><el-table-column label="Y坐标" width="95"><template #default="scope">{{ formatValue(scope.row.position_y) }}</template></el-table-column><el-table-column prop="current_status" label="林木状态" width="100" /><el-table-column label="蓄积量" width="100"><template #default="scope">{{ formatValue(latest(scope.row)?.stand_volume) }}</template></el-table-column><el-table-column label="是否采伐" width="100"><template #default="scope">{{ formatValue(latest(scope.row)?.harvest_status) }}</template></el-table-column><el-table-column label="受灾害程度" width="125"><template #default="scope">{{ formatValue(latest(scope.row)?.disaster_degree) }}</template></el-table-column><el-table-column label="灾害种类" width="115"><template #default="scope">{{ formatValue(latest(scope.row)?.disaster_type) }}</template></el-table-column><el-table-column label="灾害部位" width="115"><template #default="scope">{{ formatValue(latest(scope.row)?.disaster_part) }}</template></el-table-column><el-table-column label="健康状态" width="105"><template #default="scope">{{ formatValue(latest(scope.row)?.health_status) }}</template></el-table-column><el-table-column v-for="column in extraColumns" :key="column" :label="column" min-width="120"><template #default="scope">{{ formatValue(extraValue(scope.row, column)) }}</template></el-table-column><el-table-column label="操作" width="275" fixed="right"><template #default="scope"><el-button link type="primary" @click="openEditTree(scope.row)">编辑单木</el-button><el-button v-if="latest(scope.row)" link type="warning" @click="openObservation(scope.row)">{{ latest(scope.row)?.id ? '编辑观测' : '完善导入观测' }}</el-button><el-button link type="success" @click="openObservation(scope.row, true)">新增观测</el-button></template></el-table-column><template #empty><div class="empty-state">当前样地还没有单木，点击“新增单木”开始。</div></template></el-table><div v-if="trees.length" class="ledger-pagination"><span class="subtle">显示第 {{ (ledgerPage - 1) * ledgerPageSize + 1 }}-{{ Math.min(ledgerPage * ledgerPageSize, ledgerTotal) }} 行，共 {{ ledgerTotal }} 行</span><el-pagination v-model:current-page="ledgerPage" v-model:page-size="ledgerPageSize" :page-sizes="[100, 200, 500]" :total="ledgerTotal" layout="sizes, prev, pager, next, total" background @current-change="changeLedgerPage" @size-change="changeLedgerPageSize" /></div></section>
    <el-dialog v-model="treeDialog" :title="editingTree ? '编辑单木信息' : '新增单木'" width="min(620px, 92vw)"><el-form label-position="top"><div class="form-grid"><el-form-item label="编号"><el-input v-model="treeForm.record_number" /></el-form-item><el-form-item label="单木号"><el-input v-model="treeForm.tree_code" /></el-form-item><el-form-item label="树种"><el-input v-model="treeForm.species_name" /></el-form-item><el-form-item label="树种代码"><el-input v-model="treeForm.species_code" /></el-form-item><el-form-item label="挂牌号"><el-input v-model="treeForm.tag_code" /></el-form-item><el-form-item label="X 坐标"><el-input-number v-model="treeForm.position_x" :controls="false" :precision="3" /></el-form-item><el-form-item label="Y 坐标"><el-input-number v-model="treeForm.position_y" :controls="false" :precision="3" /></el-form-item><el-form-item label="林木状态"><el-select v-model="treeForm.current_status"><el-option v-for="item in ['活立木','枯立木','倒木','风折','采伐']" :key="item" :label="item" :value="item" /></el-select></el-form-item></div></el-form><template #footer><el-button @click="treeDialog=false">取消</el-button><el-button type="primary" @click="saveTree">保存</el-button></template></el-dialog>
    <el-dialog v-model="observationDialog" :title="`${observationTree?.tree_code || ''} 的观测记录`" width="min(720px, 94vw)"><el-form label-position="top"><div class="form-grid"><el-form-item label="调查日期"><el-date-picker v-model="observationForm.survey_date" type="date" value-format="YYYY-MM-DD" /></el-form-item><el-form-item label="胸径（cm）"><el-input-number v-model="observationForm.diameter_at_breast_height" :controls="false" :precision="1" /></el-form-item><el-form-item label="树高（m）"><el-input-number v-model="observationForm.tree_height" :controls="false" :precision="1" /></el-form-item><el-form-item label="枝下高（m）"><el-input-number v-model="observationForm.crown_base_height" :controls="false" :precision="1" /></el-form-item><el-form-item label="东西冠径（m）"><el-input-number v-model="observationForm.crown_width_east_west" :controls="false" :precision="1" /></el-form-item><el-form-item label="南北冠径（m）"><el-input-number v-model="observationForm.crown_width_north_south" :controls="false" :precision="1" /></el-form-item><el-form-item label="冠幅（m）"><el-input-number v-model="observationForm.crown_width" :controls="false" :precision="3" :disabled="autoCrownWidth" /><el-switch v-model="autoCrownWidth" active-text="自动计算" inactive-text="手工输入" @change="setAutoCrownWidth" /></el-form-item><el-form-item label="蓄积量"><el-input-number v-model="observationForm.stand_volume" :controls="false" :precision="3" /></el-form-item><el-form-item label="是否采伐"><el-input v-model="observationForm.harvest_status" placeholder="是/否或具体说明" /></el-form-item><el-form-item label="灾害种类"><el-input v-model="observationForm.disaster_type" /></el-form-item><el-form-item label="灾害程度"><el-input v-model="observationForm.disaster_degree" /></el-form-item><el-form-item label="灾害部位"><el-input v-model="observationForm.disaster_part" /></el-form-item><el-form-item label="健康状态"><el-select v-model="observationForm.health_status"><el-option v-for="item in ['健康','轻度受损','重度受损','病害','虫害']" :key="item" :label="item" :value="item" /></el-select></el-form-item><el-form-item label="林木状态"><el-select v-model="observationForm.tree_status"><el-option v-for="item in ['活立木','死亡','枯立木','倒木','风折','采伐']" :key="item" :label="item" :value="item" /></el-select></el-form-item></div><el-form-item label="现场备注"><el-input v-model="observationForm.notes" type="textarea" :rows="3" /></el-form-item></el-form><template #footer><el-button @click="observationDialog=false">取消</el-button><el-button type="primary" @click="saveObservation">保存观测</el-button></template></el-dialog>
    <el-dialog v-model="batchDateDialog" title="批量设置调查日期" width="min(430px, 92vw)"><el-alert type="info" :closable="false" title="已勾选的台账行将统一使用这个日期。编号按数字自然顺序显示（1、2、10）。" /><el-form label-position="top" class="batch-date-form"><el-form-item label="调查日期"><el-date-picker v-model="batchDate" type="date" value-format="YYYY-MM-DD" placeholder="选择调查日期" /></el-form-item></el-form><template #footer><el-button @click="batchDateDialog=false">取消</el-button><el-button type="primary" :loading="batchDateSaving" @click="saveBatchDate">保存日期</el-button></template></el-dialog>
    <el-dialog v-model="batchNumberDialog" title="批量设置编号" width="min(460px, 92vw)"><el-alert type="info" :closable="false" :title="selected.length ? `将按当前台账顺序设置已选 ${selected.length} 棵单木` : '将按当前台账顺序设置当前样地全部单木'" /><el-form label-position="top" class="batch-date-form"><el-form-item label="起始编号"><el-input-number v-model="batchNumberStart" :controls="false" :precision="0" :min="0" /></el-form-item><el-form-item label="步长"><el-input-number v-model="batchNumberStep" :controls="false" :precision="0" :min="1" /></el-form-item><p class="subtle">例如起始编号 1、步长 1，将写入 1、2、3……；起始编号 100、步长 10，将写入 100、110、120……。</p></el-form><template #footer><el-button @click="batchNumberDialog=false">取消</el-button><el-button type="primary" :loading="batchNumberSaving" @click="saveBatchNumbers">写入编号</el-button></template></el-dialog>
  </div>
</template>

<style scoped>
.heading-actions,.toolbar,.toolbar-left,.toolbar-right{display:flex;gap:10px}.ledger-tools{display:flex;align-items:end;gap:14px;padding:14px 18px;margin-bottom:14px;flex-wrap:wrap}.ledger-tools label{display:grid;gap:7px;min-width:180px;color:var(--muted);font-size:11px;font-weight:700}.ledger-tools label:first-child{min-width:260px}.context-bar{display:grid;grid-template-columns:1fr 1fr 1fr;gap:18px;align-items:end;padding:15px 18px;margin-bottom:14px}.context-bar label{display:grid;gap:7px;color:var(--muted);font-size:11px;font-weight:700}.context-tip{color:var(--forest-700);font-size:12px}.toolbar{justify-content:space-between;padding:12px 14px;margin-bottom:14px}.table-shell{padding:10px;overflow:hidden}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}.form-grid :deep(.el-input-number),.form-grid :deep(.el-select),.form-grid :deep(.el-date-editor){width:100%}@media(max-width:760px){.heading-actions{flex-wrap:wrap}.ledger-tools{align-items:stretch;flex-direction:column}.ledger-tools label,.ledger-tools label:first-child{width:100%;min-width:0}.context-bar{grid-template-columns:1fr}.toolbar{align-items:stretch;flex-direction:column}.toolbar-left,.toolbar-right{justify-content:space-between}.form-grid{grid-template-columns:1fr}}
 .jump-info{margin:0 0 10px}.table-shell :deep(.target-row td){background:#fff2c2 !important}.table-shell :deep(.target-row:hover td){background:#ffe8a3 !important}.ledger-pagination{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 4px 2px;flex-wrap:wrap}.ledger-pagination :deep(.el-pagination){margin-left:auto}
</style>
