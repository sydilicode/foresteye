<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { Plot, PlotMapData, PlotMapObservation, PlotMapPoint, Project, Tree } from '@/types'

const loading = ref(true)
const mapLoading = ref(false)
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const allTrees = ref<Tree[]>([])
const mapData = ref<PlotMapData | null>(null)
const selectedPoint = ref<PlotMapPoint | null>(null)
const projectId = ref('')
const plotId = ref('')
const speciesName = ref('')
const treeCode = ref('')
const dateRange = ref<[string, string] | null>(null)
const sortBy = ref<'tree_code' | 'species_name' | 'record_number'>('tree_code')
const sortOrder = ref<'asc' | 'desc'>('asc')
const showLabels = ref(true)
const filterForm = reactive({ search: '' })
const axis = reactive({ xMin: 0, xMax: 50, yMin: 0, yMax: 50 })

const speciesOptions = computed(() => [...new Set(allTrees.value.map((tree) => tree.species_name).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN')))
const treeOptions = computed(() => allTrees.value.filter((tree) => !speciesName.value || tree.species_name === speciesName.value).sort((a, b) => a.tree_code.localeCompare(b.tree_code, 'zh-CN', { numeric: true })))
const selectedPlot = computed(() => plots.value.find((plot) => plot.id === plotId.value))
const palette = ['#2f76a8', '#bd7621', '#a74954', '#7658a8', '#3b8c8c', '#8d633d', '#596b79']
const shapes = ['square', 'diamond', 'triangle'] as const
const dominantSpecies = computed(() => {
  const configured = (selectedPlot.value?.dominant_species || '')
    .split(/[、,，;；/\\]+/)
    .map((name) => name.trim())
    .filter(Boolean)
  if (configured.length) return configured
  const counts = new Map<string, number>()
  allTrees.value.forEach((tree) => counts.set(tree.species_name, (counts.get(tree.species_name) || 0) + 1))
  const fallback = [...counts.entries()].sort((left, right) => right[1] - left[1])[0]?.[0]
  return fallback ? [fallback] : []
})
const speciesVisuals = computed(() => {
  const names = [...new Set([
    ...allTrees.value.map((tree) => tree.species_name),
    ...(mapData.value?.points || []).map((point) => point.species_name),
  ].filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN'))
  const ordered = [
    ...dominantSpecies.value.filter((name) => names.includes(name)),
    ...names.filter((name) => !dominantSpecies.value.includes(name)),
  ]
  let otherIndex = 0
  return ordered.map((name) => {
    const dominant = dominantSpecies.value.includes(name)
    const visual = dominant
      ? { color: '#26704f', shape: 'circle' as const }
      : { color: palette[otherIndex % palette.length], shape: shapes[otherIndex++ % shapes.length] }
    return { name, ...visual, dominant }
  })
})
const rangeWidth = computed(() => Math.max(0.01, Number(axis.xMax) - Number(axis.xMin)))
const rangeHeight = computed(() => Math.max(0.01, Number(axis.yMax) - Number(axis.yMin)))
const configuredArea = computed(() => rangeWidth.value * rangeHeight.value)
const svg = { left: 68, top: 36, width: 875, height: 570 }
const xTicks = computed(() => ticks(Number(axis.xMin), Number(axis.xMax)))
const yTicks = computed(() => ticks(Number(axis.yMin), Number(axis.yMax)))
const currentObservation = computed(() => selectedPoint.value?.observation || selectedPoint.value?.diameter_history.at(-1) || null)
function buildMetricChart(history: PlotMapObservation[], key: 'diameter_at_breast_height' | 'tree_height') {
  const values = history.map((item, index) => ({ item, index, value: Number(item[key]) })).filter(({ value }) => Number.isFinite(value))
  if (!values.length) return { points: '', labels: [] as string[], min: 0, max: 0, values: [] as Array<{ item: PlotMapObservation; index: number; value: number }> }
  const min = Math.min(...values.map(({ value }) => value))
  const max = Math.max(...values.map(({ value }) => value))
  const span = Math.max(0.01, max - min)
  const points = values.map(({ index, value }) => `${20 + (index / Math.max(1, history.length - 1)) * 250},${120 - ((value - min) / span) * 85}`).join(' ')
  return { points, labels: history.map((item) => item.survey_date ? item.survey_date.slice(0, 4) : '—'), min, max, values }
}
const diameterChart = computed(() => buildMetricChart(selectedPoint.value?.diameter_history || [], 'diameter_at_breast_height'))
const heightChart = computed(() => buildMetricChart(selectedPoint.value?.diameter_history || [], 'tree_height'))
function chartX(index: number, total: number) { return 20 + (index / Math.max(1, total - 1)) * 250 }
function chartY(value: number, chart: { min: number; max: number }) { return 120 - ((value - chart.min) / Math.max(0.01, chart.max - chart.min)) * 85 }

function ticks(min: number, max: number) {
  const count = 5
  return Array.from({ length: count + 1 }, (_, index) => min + (max - min) * index / count)
}
function formatNumber(value: unknown, digits = 2) {
  const number = Number(value)
  return Number.isFinite(number) ? number.toFixed(digits) : '—'
}
function formatDate(value?: string | null) { return value ? value.slice(0, 10) : '—' }
function formatObservationDate(observation?: PlotMapObservation | null) {
  if (!observation?.survey_date) return '—'
  if (observation.survey_date_precision === 'year') return observation.survey_date.slice(0, 4)
  if (observation.survey_date_precision === 'month') return observation.survey_date.slice(0, 7)
  return formatDate(observation.survey_date)
}
function visualFor(speciesNameValue: string) {
  return speciesVisuals.value.find((item) => item.name === speciesNameValue) || { color: '#596b79', shape: 'square' as const, dominant: false }
}
function colorFor(point: PlotMapPoint) { return visualFor(point.species_name).color }
function shapeFor(point: PlotMapPoint) { return visualFor(point.species_name).shape }
function pointX(value: number) { return svg.left + ((value - Number(axis.xMin)) / rangeWidth.value) * svg.width }
function pointY(value: number) { return svg.top + svg.height - ((value - Number(axis.yMin)) / rangeHeight.value) * svg.height }
function pointRadius(point: PlotMapPoint) { return Math.max(5, Math.min(17, 4 + Number(point.observation?.diameter_at_breast_height || 0) * 0.35)) }
function resetAxisFromPlot(plot?: Plot) {
  const area = Number(plot?.plot_area)
  const side = Number.isFinite(area) && area > 0 ? Math.sqrt(area) : 50
  axis.xMin = 0; axis.yMin = 0; axis.xMax = Number(side.toFixed(2)); axis.yMax = Number(side.toFixed(2))
}
function validAxis() {
  return Number(axis.xMax) > Number(axis.xMin) && Number(axis.yMax) > Number(axis.yMin)
}

async function loadProjects() {
  projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
  projectId.value = projects.value[0]?.id || ''
  await loadPlots()
}
async function loadPlots() {
  plots.value = projectId.value ? (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data : []
  plotId.value = plots.value[0]?.id || ''
  resetAxisFromPlot(plots.value[0])
  await loadTreeOptions()
  await loadMap()
}
async function loadTreeOptions() {
  allTrees.value = plotId.value ? (await api.get<ApiEnvelope<Tree[]>>(`/plots/${plotId.value}/trees`)).data.data : []
  if (speciesName.value && !allTrees.value.some((tree) => tree.species_name === speciesName.value)) speciesName.value = ''
  if (treeCode.value && !allTrees.value.some((tree) => tree.tree_code === treeCode.value)) treeCode.value = ''
}
async function loadMap() {
  if (!plotId.value || !validAxis()) return
  mapLoading.value = true
  try {
    const params = new URLSearchParams()
    if (filterForm.search.trim()) params.set('search', filterForm.search.trim())
    if (speciesName.value) params.set('species_name', speciesName.value)
    if (treeCode.value) params.set('tree_code', treeCode.value)
    params.set('sort_by', sortBy.value)
    params.set('sort_order', sortOrder.value)
    if (dateRange.value?.[0]) params.set('survey_date_from', dateRange.value[0])
    if (dateRange.value?.[1]) params.set('survey_date_to', dateRange.value[1])
    mapData.value = (await api.get<ApiEnvelope<PlotMapData>>(`/plots/${plotId.value}/map-data?${params.toString()}`)).data.data
    selectedPoint.value = mapData.value.points[0] || null
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { mapLoading.value = false }
}
function clearFilters() { filterForm.search = ''; speciesName.value = ''; treeCode.value = ''; dateRange.value = null; sortBy.value = 'tree_code'; sortOrder.value = 'asc'; void loadMap() }
function selectPoint(point: PlotMapPoint) { selectedPoint.value = point }
function symbolPoints(point: PlotMapPoint, index: number) {
  return { x: pointX(point.position_x), y: pointY(point.position_y), radius: pointRadius(point), color: colorFor(point), shape: shapeFor(point), index }
}
function dateLabel(value?: string | null) { return value ? value.slice(0, 4) : '—' }

watch(projectId, async () => { speciesName.value = ''; treeCode.value = ''; await loadPlots() })
watch(plotId, async () => { await loadTreeOptions(); await loadMap() })
onMounted(async () => {
  try { await loadProjects() } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { loading.value = false }
})
</script>

<template>
  <div class="page plot-map-page">
    <div class="page-heading"><div><p class="eyebrow">SAMPLE PLOT MAP</p><h1>样地二维分布图</h1><p class="subtle">按样地坐标绘制林木位置，点位大小体现胸径，颜色和图案区分树种，点击点位查看历年胸径变化。</p></div><el-tag type="success" effect="plain">坐标平面</el-tag></div>
    <el-skeleton v-if="loading" :rows="8" animated />
    <template v-else>
      <section class="map-toolbar surface section-pad">
        <div class="toolbar-row"><label>项目<el-select v-model="projectId" filterable><el-option v-for="project in projects" :key="project.id" :label="`${project.project_code} · ${project.project_name}`" :value="project.id" /></el-select></label><label>样地<el-select v-model="plotId" filterable><el-option v-for="plot in plots" :key="plot.id" :label="`${plot.plot_code} · ${plot.plot_area ?? '未填'}㎡`" :value="plot.id" /></el-select></label><label>单木号 / 编号 / 树种搜索<el-input v-model="filterForm.search" clearable placeholder="输入关键字后刷新" @keyup.enter="loadMap" /></label><label>树种筛选<el-select v-model="speciesName" clearable filterable placeholder="全部树种"><el-option v-for="species in speciesOptions" :key="species" :label="species" :value="species" /></el-select></label><label>单木号筛选<el-select v-model="treeCode" clearable filterable placeholder="全部单木"><el-option v-for="tree in treeOptions" :key="tree.id" :label="`${tree.tree_code} · ${tree.species_name}`" :value="tree.tree_code" /></el-select></label><label>排序字段<el-select v-model="sortBy"><el-option label="单木号" value="tree_code" /><el-option label="树种" value="species_name" /><el-option label="编号" value="record_number" /></el-select></label><label>排序方向<el-select v-model="sortOrder"><el-option label="升序" value="asc" /><el-option label="降序" value="desc" /></el-select></label><label>调查日期<el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始" end-placeholder="结束" /></label><el-button type="primary" :loading="mapLoading" @click="loadMap">搜索 / 刷新</el-button><el-button text @click="clearFilters">清空筛选</el-button></div>
        <div class="toolbar-row axis-row"><span class="axis-title">坐标范围（可按现场样地修改）</span><label>X最小<el-input-number v-model="axis.xMin" :controls="false" :precision="2" /></label><label>X最大<el-input-number v-model="axis.xMax" :controls="false" :precision="2" /></label><label>Y最小<el-input-number v-model="axis.yMin" :controls="false" :precision="2" /></label><label>Y最大<el-input-number v-model="axis.yMax" :controls="false" :precision="2" /></label><el-checkbox v-model="showLabels">显示单木号</el-checkbox><span class="axis-note">当前绘图区 {{ formatNumber(configuredArea, 2) }}㎡（{{ formatNumber(rangeWidth, 2) }} × {{ formatNumber(rangeHeight, 2) }}）</span></div>
      </section>

      <div class="map-layout">
        <section class="surface map-card"><div class="map-card-head"><div><h2>{{ plots.find((plot) => plot.id === plotId)?.plot_code || '未选择样地' }} 平面图</h2><small>横轴 X / 纵轴 Y · 点位共 {{ mapData?.points.length || 0 }} 棵<span v-if="mapData?.missing_coordinate_trees">，{{ mapData.missing_coordinate_trees }} 棵缺少坐标未绘制</span></small></div><div class="legend"><span v-for="item in speciesVisuals.filter((visual) => (mapData?.species || []).includes(visual.name))" :key="item.name"><svg class="legend-symbol" viewBox="0 0 20 20" aria-hidden="true"><circle v-if="item.shape === 'circle'" cx="10" cy="10" r="7" :fill="item.color" /><rect v-else-if="item.shape === 'square'" x="3" y="3" width="14" height="14" :fill="item.color" /><path v-else-if="item.shape === 'diamond'" d="M10 2 L18 10 L10 18 L2 10 Z" :fill="item.color" /><path v-else d="M10 2 L18 17 L2 17 Z" :fill="item.color" /></svg>{{ item.name }}<em v-if="item.dominant">优势种</em></span></div></div><div class="svg-wrap"><svg viewBox="0 0 1000 660" role="img" aria-label="样地二维林木分布图"><rect x="0" y="0" width="1000" height="660" fill="#fbfdfb" /><g class="grid-lines"><line v-for="tick in xTicks" :key="`x-${tick}`" :x1="pointX(tick)" :x2="pointX(tick)" :y1="svg.top" :y2="svg.top + svg.height" /><line v-for="tick in yTicks" :key="`y-${tick}`" :x1="svg.left" :x2="svg.left + svg.width" :y1="pointY(tick)" :y2="pointY(tick)" /></g><rect class="plot-border" :x="svg.left" :y="svg.top" :width="svg.width" :height="svg.height" /><g class="axis-labels"><text v-for="tick in xTicks" :key="`xl-${tick}`" :x="pointX(tick)" :y="svg.top + svg.height + 25" text-anchor="middle">{{ formatNumber(tick, 1) }}</text><text v-for="tick in yTicks" :key="`yl-${tick}`" :x="svg.left - 12" :y="pointY(tick) + 4" text-anchor="end">{{ formatNumber(tick, 1) }}</text><text :x="svg.left + svg.width / 2" y="650" text-anchor="middle">X 坐标（m）</text><text x="17" :y="svg.top + svg.height / 2" text-anchor="middle" transform="rotate(-90 17 321)">Y 坐标（m）</text></g><g v-for="(point, index) in (mapData?.points || [])" :key="point.tree_id" class="tree-point" :class="{ active: selectedPoint?.tree_id === point.tree_id }" @click="selectPoint(point)"><template v-if="symbolPoints(point, index).shape === 'circle'"><circle :cx="symbolPoints(point, index).x" :cy="symbolPoints(point, index).y" :r="symbolPoints(point, index).radius" :fill="symbolPoints(point, index).color" /></template><template v-else-if="symbolPoints(point, index).shape === 'square'"><rect :x="symbolPoints(point, index).x - symbolPoints(point, index).radius" :y="symbolPoints(point, index).y - symbolPoints(point, index).radius" :width="symbolPoints(point, index).radius * 2" :height="symbolPoints(point, index).radius * 2" :fill="symbolPoints(point, index).color" /></template><template v-else-if="symbolPoints(point, index).shape === 'triangle'"><path :d="`M ${symbolPoints(point, index).x} ${symbolPoints(point, index).y - symbolPoints(point, index).radius} L ${symbolPoints(point, index).x + symbolPoints(point, index).radius} ${symbolPoints(point, index).y + symbolPoints(point, index).radius} L ${symbolPoints(point, index).x - symbolPoints(point, index).radius} ${symbolPoints(point, index).y + symbolPoints(point, index).radius} Z`" :fill="symbolPoints(point, index).color" /></template><template v-else><path :d="`M ${symbolPoints(point, index).x} ${symbolPoints(point, index).y - symbolPoints(point, index).radius} L ${symbolPoints(point, index).x + symbolPoints(point, index).radius} ${symbolPoints(point, index).y} L ${symbolPoints(point, index).x} ${symbolPoints(point, index).y + symbolPoints(point, index).radius} L ${symbolPoints(point, index).x - symbolPoints(point, index).radius} ${symbolPoints(point, index).y} Z`" :fill="symbolPoints(point, index).color" /></template><text v-if="showLabels" class="point-label" :x="pointX(point.position_x) + pointRadius(point) + 3" :y="pointY(point.position_y) - pointRadius(point) - 2">{{ point.tree_code }}</text></g><text v-if="!(mapData?.points || []).length" class="map-empty" x="500" y="330" text-anchor="middle">当前筛选条件下没有可绘制坐标点</text></svg></div></section>
        <aside class="surface detail-card">
          <div class="detail-head"><h2>林木信息</h2><el-tag v-if="selectedPoint" size="small" effect="plain">{{ selectedPoint.species_name }}</el-tag></div>
          <template v-if="selectedPoint">
            <div class="tree-title"><strong>{{ selectedPoint.tree_code }}</strong><span>编号 {{ selectedPoint.record_number || '—' }}</span></div>
            <div class="detail-grid">
              <div><small>单木号</small><strong>{{ selectedPoint.tree_code || '—' }}</strong></div>
              <div><small>树种</small><strong>{{ selectedPoint.species_name || '—' }}</strong></div>
              <div><small>胸径</small><strong>{{ formatNumber(currentObservation?.diameter_at_breast_height, 1) }} cm</strong></div>
              <div><small>树高</small><strong>{{ formatNumber(currentObservation?.tree_height, 1) }} m</strong></div>
              <div><small>枝下高</small><strong>{{ formatNumber(currentObservation?.crown_base_height, 1) }} m</strong></div>
              <div><small>冠幅</small><strong>{{ formatNumber(currentObservation?.crown_width, 1) }} m</strong></div>
              <div><small>调查日期</small><strong>{{ formatObservationDate(currentObservation) }}</strong></div>
              <div><small>X / Y 坐标</small><strong>{{ formatNumber(selectedPoint.position_x, 2) }} / {{ formatNumber(selectedPoint.position_y, 2) }}</strong></div>
            </div>

            <div class="history-section">
              <div class="history-title"><h3>胸径变化</h3><span>{{ diameterChart.values.length }} 期 · cm</span></div>
              <svg class="history-chart" viewBox="0 0 290 150">
                <line x1="20" y1="120" x2="270" y2="120" />
                <polyline v-if="diameterChart.points" :points="diameterChart.points" fill="none" stroke="#226247" stroke-width="3" />
                <circle v-for="entry in diameterChart.values" :key="`dbh-${entry.item.id}`" :cx="chartX(entry.index, selectedPoint.diameter_history.length)" :cy="chartY(entry.value, diameterChart)" r="4" fill="#226247" />
                <text v-for="(label, index) in diameterChart.labels" :key="`dbh-label-${label}-${index}`" :x="chartX(index, diameterChart.labels.length)" y="143" text-anchor="middle">{{ label }}</text>
              </svg>
              <div class="history-list"><div v-for="entry in diameterChart.values" :key="`dbh-row-${entry.item.id}`"><span>{{ dateLabel(entry.item.survey_date) }}</span><strong>{{ formatNumber(entry.value, 1) }} cm</strong></div></div>
            </div>

            <div class="history-section">
              <div class="history-title"><h3>树高变化</h3><span>{{ heightChart.values.length }} 期 · m</span></div>
              <svg class="history-chart" viewBox="0 0 290 150">
                <line x1="20" y1="120" x2="270" y2="120" />
                <polyline v-if="heightChart.points" :points="heightChart.points" fill="none" stroke="#2f76a8" stroke-width="3" />
                <circle v-for="entry in heightChart.values" :key="`height-${entry.item.id}`" :cx="chartX(entry.index, selectedPoint.diameter_history.length)" :cy="chartY(entry.value, heightChart)" r="4" fill="#2f76a8" />
                <text v-for="(label, index) in heightChart.labels" :key="`height-label-${label}-${index}`" :x="chartX(index, heightChart.labels.length)" y="143" text-anchor="middle">{{ label }}</text>
              </svg>
              <div class="history-list"><div v-for="entry in heightChart.values" :key="`height-row-${entry.item.id}`"><span>{{ dateLabel(entry.item.survey_date) }}</span><strong>{{ formatNumber(entry.value, 1) }} m</strong></div></div>
            </div>
          </template>
          <div v-else class="empty-state">点击图中的点位查看单木信息、指标和历史变化。</div>
        </aside>
      </div>
    </template>
  </div>
</template>

<style scoped>
.map-toolbar{margin-bottom:20px}.toolbar-row{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.toolbar-row label{display:grid;gap:6px;min-width:130px;color:var(--muted);font-size:11px;font-weight:700}.toolbar-row label:nth-child(3){min-width:190px}.toolbar-row .el-select,.toolbar-row .el-date-editor{width:100%}.axis-row{align-items:center;margin-top:16px;padding-top:15px;border-top:1px solid var(--line)}.axis-row label{min-width:100px}.axis-title{color:var(--forest-800);font-size:12px;font-weight:700}.axis-note{color:var(--muted);font-size:12px}.map-layout{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:20px;align-items:start}.map-card{overflow:hidden}.map-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:20px;padding:20px;border-bottom:1px solid var(--line)}.map-card-head h2{margin:0 0 5px;font-size:18px}.map-card-head small{color:var(--muted);font-size:12px}.legend{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px 14px;max-width:450px;color:var(--muted);font-size:12px}.legend span{display:flex;align-items:center;gap:5px}.legend i{display:inline-block;width:10px;height:10px;border-radius:50%}.svg-wrap{width:100%;overflow:auto;padding:10px}.svg-wrap svg{display:block;min-width:620px;width:100%;height:auto}.grid-lines line{stroke:#e3ebe5;stroke-width:1}.plot-border{fill:#f7fbf8;stroke:#8eae99;stroke-width:2}.axis-labels text{fill:#6b756f;font-size:12px}.tree-point{cursor:pointer}.tree-point circle,.tree-point rect,.tree-point path{stroke:#fff;stroke-width:2;transition:stroke-width .15s,filter .15s}.tree-point:hover circle,.tree-point:hover rect,.tree-point:hover path,.tree-point.active circle,.tree-point.active rect,.tree-point.active path{stroke:#17231d;stroke-width:3;filter:drop-shadow(0 2px 3px rgba(0,0,0,.22))}.point-label{fill:#284034;font-size:11px;pointer-events:none}.map-empty{fill:#7e8a82;font-size:16px}.detail-card{padding:20px;position:sticky;top:84px}.detail-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px}.detail-head h2{margin:0;font-size:17px}.tree-title{display:flex;align-items:baseline;justify-content:space-between;padding-bottom:15px;border-bottom:1px solid var(--line)}.tree-title strong{color:var(--forest-800);font-size:25px}.tree-title span{color:var(--muted);font-size:12px}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:13px 10px;padding:16px 0}.detail-grid small,.detail-grid strong{display:block}.detail-grid small{color:var(--muted);font-size:11px}.detail-grid strong{margin-top:4px;color:var(--ink);font-size:14px}.history-title{display:flex;justify-content:space-between;align-items:center;margin-top:6px}.history-title h3{margin:0;font-size:14px}.history-title span{color:var(--muted);font-size:11px}.history-chart{width:100%;margin-top:8px;background:#f3f8f4;border-radius:8px}.history-chart line{stroke:#b8cdbd}.history-chart text{fill:#718078;font-size:10px}.history-list{max-height:185px;overflow:auto;border-top:1px solid var(--line)}.history-list div{display:flex;justify-content:space-between;padding:9px 0;border-bottom:1px solid var(--line);font-size:12px}.history-list span{color:var(--muted)}.history-list strong{color:var(--forest-800)}@media(max-width:1050px){.map-layout{grid-template-columns:1fr}.detail-card{position:static}.map-card-head{flex-direction:column}.legend{justify-content:flex-start;max-width:none}}@media(max-width:760px){.toolbar-row label,.toolbar-row label:nth-child(3){min-width:calc(50% - 8px)}.axis-row label{min-width:calc(50% - 8px)}.axis-title,.axis-note{width:100%}}
.legend-symbol{display:block;width:16px;height:16px}.legend em{color:var(--forest-800);font-size:10px;font-style:normal}.history-section + .history-section{margin-top:22px}
</style>
