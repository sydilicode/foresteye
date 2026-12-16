<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { BasicCalculationFormula, BasicCalculationResult, Plot, Project, Tree } from '@/types'

const loading = ref(true)
const calculating = ref(false)
const search = ref('')
const category = ref('')
const formulas = ref<BasicCalculationFormula[]>([])
const selectedCode = ref('')
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const plotTrees = ref<Tree[]>([])
const projectId = ref('')
const plotId = ref('')
const speciesName = ref('')
const treeCode = ref('')
const surveyDateRange = ref<[string, string] | null>(null)
const observationMode = ref<'latest' | 'all'>('latest')
const includeDead = ref(false)
const inputValues = reactive<Record<string, string | number>>({})
const result = ref<BasicCalculationResult | null>(null)
const error = ref('')

const categories = computed(() => Array.from(new Set(formulas.value.map((item) => item.category))))
const filteredFormulas = computed(() => {
  const query = search.value.trim().toLowerCase()
  return formulas.value.filter((item) => (!category.value || item.category === category.value)
    && (!query || [item.name, item.code, item.formula, item.explanation, item.source].some((value) => value.toLowerCase().includes(query))))
})
const selectedFormula = computed(() => formulas.value.find((item) => item.code === selectedCode.value) || null)
const speciesOptions = computed(() => [...new Set(plotTrees.value.map((item) => item.species_name).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN')))
const treeCodeOptions = computed(() => plotTrees.value.filter((item) => !speciesName.value || item.species_name === speciesName.value).sort((a, b) => a.tree_code.localeCompare(b.tree_code, 'zh-CN', { numeric: true })))
const resultEntries = computed(() => {
  const value = result.value?.result
  if (!value || typeof value !== 'object') return []
  const labels: Record<string, string> = { a: '截距 a', b: '系数 b', r_squared: 'R²', predicted_height_m: '预测树高（m）', equation: '拟合方程' }
  return Object.entries(value).map(([key, item]) => ({ key, label: labels[key] || key, value: item }))
})

function resetInputs(formula: BasicCalculationFormula | null = selectedFormula.value) {
  Object.keys(inputValues).forEach((key) => delete inputValues[key])
  formula?.input_schema.forEach((field) => {
    if (field.default !== undefined) inputValues[field.key] = field.default
  })
  result.value = null
}

async function loadPlots() {
  plots.value = projectId.value
    ? (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data
    : []
  if (!plots.value.some((item) => item.id === plotId.value)) plotId.value = plots.value[0]?.id || ''
  await loadTreeOptions()
}

async function loadTreeOptions() {
  plotTrees.value = plotId.value ? (await api.get<ApiEnvelope<Tree[]>>(`/plots/${plotId.value}/trees`)).data.data : []
  if (speciesName.value && !speciesOptions.value.includes(speciesName.value)) speciesName.value = ''
  if (treeCode.value && !treeCodeOptions.value.some((item) => item.tree_code === treeCode.value)) treeCode.value = ''
}

async function init() {
  loading.value = true
  try {
    const [catalogResponse, projectResponse] = await Promise.all([
      api.get<ApiEnvelope<BasicCalculationFormula[]>>('/basic-calculations/catalog'),
      api.get<ApiEnvelope<Project[]>>('/projects'),
    ])
    formulas.value = catalogResponse.data.data
    projects.value = projectResponse.data.data
    selectedCode.value = formulas.value[0]?.code || ''
    projectId.value = projects.value[0]?.id || ''
    await loadPlots()
    resetInputs()
  } catch (reason) { error.value = errorMessage(reason) }
  finally { loading.value = false }
}

async function calculate() {
  if (!selectedFormula.value) return
  if (selectedFormula.value.data_mode === 'plot' && !plotId.value) {
    ElMessage.warning('请先选择样地，系统才能读取已导入的林木观测')
    return
  }
  calculating.value = true
  try {
    const values = Object.fromEntries(Object.entries(inputValues).filter(([, value]) => value !== '' && value !== null && value !== undefined))
    result.value = (await api.post<ApiEnvelope<BasicCalculationResult>>('/basic-calculations/calculate', {
      formula_code: selectedFormula.value.code,
      plot_id: selectedFormula.value.data_mode === 'plot' ? plotId.value : null,
      inputs: values,
      observation_mode: observationMode.value,
      include_dead: includeDead.value,
      species_name: selectedFormula.value.data_mode === 'plot' ? speciesName.value || null : null,
      tree_code: selectedFormula.value.data_mode === 'plot' ? treeCode.value || null : null,
      survey_date_from: selectedFormula.value.data_mode === 'plot' ? surveyDateRange.value?.[0] || null : null,
      survey_date_to: selectedFormula.value.data_mode === 'plot' ? surveyDateRange.value?.[1] || null : null,
    })).data.data
    ElMessage.success('计算完成，结果已按当前公式和数据口径生成')
  } catch (reason) {
    result.value = null
    ElMessage.error(errorMessage(reason))
  } finally { calculating.value = false }
}

function formatNumber(value: unknown) {
  if (typeof value !== 'number') return String(value ?? '—')
  return new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6 }).format(value)
}

function clearDataFilters() {
  speciesName.value = ''
  treeCode.value = ''
  surveyDateRange.value = null
}

watch(projectId, async () => { clearDataFilters(); await loadPlots() })
watch(plotId, async () => { clearDataFilters(); await loadTreeOptions() })
watch(selectedCode, () => resetInputs())
onMounted(init)
</script>

<template>
  <div class="page calculation-page">
    <div class="page-heading"><div><p class="eyebrow">FORESTRY CALCULATION LAB</p><h1>林业基础数据计算</h1><p class="subtle">从已导入的单木观测或手工统计参数计算常用林业指标，并保留公式解释、单位、适用条件和标准来源。</p></div><el-tag type="success" effect="plain">公式目录 {{ formulas.length }} 条</el-tag></div>
    <el-skeleton v-if="loading" :rows="10" animated />
    <el-alert v-else-if="error" :title="error" type="error" show-icon :closable="false" />
    <template v-else>
      <section class="calc-toolbar surface section-pad"><div class="toolbar-item grow"><span class="toolbar-label">搜索公式</span><el-input v-model="search" clearable placeholder="搜索材积、森林覆盖率、成活率或标准号" /></div><div class="toolbar-item"><span class="toolbar-label">分类</span><el-select v-model="category" clearable placeholder="全部分类" style="width: 170px"><el-option v-for="item in categories" :key="item" :label="item" :value="item" /></el-select></div><div class="toolbar-tip"><strong>使用提示</strong><span>选择公式后，右侧会自动显示所需参数；样地公式直接读取台账观测。</span></div></section>
      <div class="calculation-layout">
        <section class="formula-list surface"><div class="list-heading"><div><h2>公式检索</h2><small>{{ filteredFormulas.length }} 条匹配结果</small></div></div><button v-for="item in filteredFormulas" :key="item.code" class="formula-item" :class="{ selected: selectedCode === item.code }" @click="selectedCode = item.code"><span class="formula-item-top"><el-tag size="small" effect="plain">{{ item.category }}</el-tag><small>{{ item.data_mode === 'plot' ? '读取样地' : '手工参数' }}</small></span><strong>{{ item.name }}</strong><span class="formula-expression">{{ item.formula }}</span><small class="formula-source">{{ item.source_number }}</small></button><div v-if="!filteredFormulas.length" class="empty-state">没有匹配的公式，请换一个关键词。</div></section>
        <section v-if="selectedFormula" class="calculator-column">
          <div class="surface section-pad formula-intro"><div class="formula-title"><div><el-tag type="success" effect="plain">{{ selectedFormula.category }}</el-tag><h2>{{ selectedFormula.name }}</h2></div><div class="formula-code">{{ selectedFormula.code }}</div></div><div class="equation">{{ selectedFormula.formula }}</div><p>{{ selectedFormula.explanation }}</p><div class="formula-meta"><span>结果单位：<strong>{{ selectedFormula.unit }}</strong></span><span>计算方式：<strong>{{ selectedFormula.data_mode === 'plot' ? '样地观测' : '手工参数' }}</strong></span></div></div>
          <div class="surface section-pad calc-form"><div class="section-title"><div><h2>计算参数</h2><p class="subtle">{{ selectedFormula.data_mode === 'plot' ? '可按树种、单木号和日期范围缩小计算范围；不选择则计算当前样地全部有效观测。' : '请统一面积或株数的统计口径后再计算。' }}</p></div><div><el-button v-if="selectedFormula.data_mode === 'plot'" text @click="clearDataFilters">清空数据筛选</el-button><el-button :loading="calculating" type="primary" @click="calculate">开始计算</el-button></div></div><div v-if="selectedFormula.data_mode === 'plot'" class="form-grid"><el-form-item label="项目"><el-select v-model="projectId" filterable style="width: 100%"><el-option v-for="project in projects" :key="project.id" :label="`${project.project_code} · ${project.project_name}`" :value="project.id" /></el-select></el-form-item><el-form-item label="样地"><el-select v-model="plotId" filterable style="width: 100%"><el-option v-for="plot in plots" :key="plot.id" :label="`${plot.plot_code} · ${plot.plot_area ?? '未填'}㎡`" :value="plot.id" /></el-select></el-form-item><el-form-item label="树种分类"><el-select v-model="speciesName" clearable filterable placeholder="全部树种" style="width: 100%"><el-option v-for="species in speciesOptions" :key="species" :label="species" :value="species" /></el-select></el-form-item><el-form-item label="单木号"><el-select v-model="treeCode" clearable filterable placeholder="全部单木" style="width: 100%"><el-option v-for="tree in treeCodeOptions" :key="tree.id" :label="`${tree.tree_code} · ${tree.species_name}`" :value="tree.tree_code" /></el-select></el-form-item><el-form-item label="林木调查日期"><el-date-picker v-model="surveyDateRange" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期" style="width: 100%" /></el-form-item><el-form-item label="观测范围"><el-radio-group v-model="observationMode"><el-radio-button label="latest">每株最新一期</el-radio-button><el-radio-button label="all">全部历史</el-radio-button></el-radio-group></el-form-item><el-form-item label="死亡木处理"><el-checkbox v-model="includeDead">包含标记死亡/枯死的记录</el-checkbox></el-form-item></div><div v-if="selectedFormula.input_schema.length" class="form-grid input-grid"><el-form-item v-for="field in selectedFormula.input_schema" :key="field.key" :label="`${field.label}${field.unit ? `（${field.unit}）` : ''}`"><el-input-number v-if="field.type === 'number'" v-model="inputValues[field.key]" :controls="false" :min="0" :precision="6" style="width: 100%" /><el-input v-else v-model="inputValues[field.key]" /><small v-if="field.help" class="field-help">{{ field.help }}</small></el-form-item></div><el-alert v-if="selectedFormula.data_mode === 'plot' && !plots.length" title="当前项目还没有样地，请先到“项目与样地”建立样地或导入数据。" type="warning" show-icon :closable="false" /></div>
          <div v-if="result" class="surface section-pad result-card"><div class="section-title"><div><p class="eyebrow">CALCULATION RESULT</p><h2>{{ result.result_label }}</h2></div><el-tag type="success">计算完成</el-tag></div><div v-if="typeof result.result !== 'object'" class="result-main"><strong>{{ formatNumber(result.result) }}</strong><span>{{ result.result_unit }}</span></div><div v-else class="result-grid"><div v-for="entry in resultEntries" :key="entry.key" class="result-entry"><small>{{ entry.label }}</small><strong>{{ formatNumber(entry.value) }}</strong></div></div><div v-if="result.plot" class="result-stats"><span>有效记录 <strong>{{ result.rows_used }}</strong></span><span>跳过记录 <strong>{{ result.rows_skipped }}</strong></span><span>样地 <strong>{{ result.plot.plot_code }}</strong></span></div><div v-if="result.filters && (result.filters.species_name || result.filters.tree_code || result.filters.survey_date_from || result.filters.survey_date_to)" class="filter-summary">计算范围：{{ result.filters.species_name || '全部树种' }} · {{ result.filters.tree_code || '全部单木' }} · {{ result.filters.survey_date_from || '不限起始日期' }} 至 {{ result.filters.survey_date_to || '不限结束日期' }}</div><el-alert v-for="warning in result.warnings" :key="warning" :title="warning" type="warning" show-icon :closable="false" /><div v-if="Object.keys(result.skipped_reasons).length" class="skip-note">跳过原因：{{ Object.entries(result.skipped_reasons).map(([key, value]) => `${key} ${value} 条`).join('；') }}</div></div>
          <div class="surface section-pad explanation-card"><div class="section-title"><h2>公式完整说明</h2><el-link :href="selectedFormula.source_url" target="_blank" type="primary">打开标准/来源页面 ↗</el-link></div><p>{{ selectedFormula.explanation }}</p><p class="caveat"><strong>适用条件与注意：</strong>{{ selectedFormula.caveat }}</p><div class="source-line"><span>来源：{{ selectedFormula.source_number }}</span><span>{{ selectedFormula.source }}</span></div><div v-if="selectedFormula.required_fields.length" class="field-line">自动读取字段：{{ selectedFormula.required_fields.map((field) => field === 'diameter_at_breast_height' ? '胸径' : field === 'tree_height' ? '树高' : field).join('、') }}</div></div>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.calc-toolbar{display:flex;align-items:end;gap:18px;margin-bottom:20px}.toolbar-item{display:grid;gap:7px}.toolbar-item.grow{min-width:300px;flex:1}.toolbar-label{color:var(--muted);font-size:12px;font-weight:700}.toolbar-tip{max-width:360px;padding:9px 12px;color:var(--muted);font-size:11px;line-height:1.6;background:#f5f8f5;border-radius:9px}.toolbar-tip strong{display:block;color:var(--forest-800)}.calculation-layout{display:grid;grid-template-columns:300px minmax(0,1fr);align-items:start;gap:20px}.formula-list{overflow:hidden}.list-heading{padding:20px 20px 12px;border-bottom:1px solid var(--line)}.list-heading h2{margin:0 0 5px;font-size:17px}.list-heading small{color:var(--muted)}.formula-item{display:block;width:100%;padding:15px 20px;text-align:left;border:0;border-bottom:1px solid var(--line);background:#fff;cursor:pointer;transition:background .16s,box-shadow .16s}.formula-item:hover{background:#f4f8f5}.formula-item.selected{background:#edf5ef;box-shadow:inset 3px 0 var(--forest-700)}.formula-item-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:9px}.formula-item-top small,.formula-source{color:var(--muted);font-size:11px}.formula-item strong{display:block;color:var(--ink);font-size:14px}.formula-expression{display:block;margin:7px 0;color:var(--forest-700);font-family:Georgia,serif;font-size:13px;line-height:1.45}.formula-source{display:block}.calculator-column{display:grid;gap:20px;min-width:0}.formula-title{display:flex;align-items:flex-start;justify-content:space-between;gap:20px}.formula-title h2{margin:11px 0 0;font-size:24px}.formula-code{padding:7px 10px;color:var(--muted);font-family:monospace;font-size:11px;background:#f1f4f2;border-radius:7px}.equation{margin:18px 0 12px;padding:14px 16px;color:var(--forest-900);font-family:Georgia,serif;font-size:20px;background:#f2f7f3;border-left:4px solid var(--forest-700);border-radius:5px}.formula-intro p{margin:0;color:var(--muted);line-height:1.75;font-size:13px}.formula-meta{display:flex;gap:28px;margin-top:15px;color:var(--muted);font-size:12px}.formula-meta strong{color:var(--ink)}.calc-form .section-title{align-items:flex-start}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 20px}.form-grid :deep(.el-form-item){margin-bottom:17px}.field-help{display:block;margin-top:5px;color:var(--muted);font-size:11px;line-height:1.5}.result-card{border-color:#b9ddc5;background:linear-gradient(135deg,#fbfffc,#f3faf5)}.result-card h2{margin:0}.result-main{display:flex;align-items:baseline;gap:11px;margin:6px 0 20px}.result-main strong{color:var(--forest-800);font-size:42px;letter-spacing:-.04em}.result-main span{color:var(--muted);font-size:14px}.result-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:8px 0 20px}.result-entry{padding:13px;background:#fff;border:1px solid #d7eadc;border-radius:9px}.result-entry small,.result-entry strong{display:block}.result-entry small{color:var(--muted);font-size:11px}.result-entry strong{margin-top:7px;color:var(--forest-800);font-size:17px}.result-stats{display:flex;flex-wrap:wrap;gap:18px;padding:14px 0;border-top:1px solid #d7eadc;color:var(--muted);font-size:12px}.result-stats strong{color:var(--ink)}.filter-summary{margin-top:12px;padding:9px 12px;color:var(--forest-800);font-size:12px;background:#eaf5ed;border-radius:8px}.result-card .el-alert{margin-top:10px}.skip-note{margin-top:12px;color:#8a6412;font-size:12px}.explanation-card p{color:var(--muted);font-size:13px;line-height:1.8}.explanation-card .caveat{padding:12px 14px;color:#755d25;background:#fff8e9;border-radius:8px}.source-line{display:grid;gap:6px;padding-top:14px;color:var(--muted);font-size:12px;border-top:1px solid var(--line)}.field-line{margin-top:13px;color:var(--forest-700);font-size:12px;font-weight:700}@media(max-width:1000px){.calculation-layout{grid-template-columns:250px 1fr}.result-grid{grid-template-columns:repeat(2,1fr)}}@media(max-width:760px){.calc-toolbar{align-items:stretch;flex-direction:column}.toolbar-item.grow{min-width:0}.calculation-layout{grid-template-columns:1fr}.formula-list{max-height:360px;overflow:auto}.formula-meta{flex-direction:column;gap:5px}.form-grid{grid-template-columns:1fr}.result-grid{grid-template-columns:1fr 1fr}}
</style>
