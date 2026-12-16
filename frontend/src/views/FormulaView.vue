<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CircleCheck, DataLine, EditPen, Plus, Promotion } from '@element-plus/icons-vue'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type {
  FormulaCalculation,
  FormulaDefinition,
  FormulaStatus,
  Observation,
  Plot,
  Project,
  Tree,
} from '@/types'

interface FormulaPreview {
  formula: FormulaDefinition
  observation: Observation
  tree: Tree
  inputs: Record<string, string>
  warnings: string[]
  result: string
  result_unit: string
}

const auth = useAuthStore()
const formulas = ref<FormulaDefinition[]>([])
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const trees = ref<Tree[]>([])
const observations = ref<Observation[]>([])
const calculations = ref<FormulaCalculation[]>([])
const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const calculating = ref(false)
const batchCalculating = ref(false)
const dialogVisible = ref(false)
const editingId = ref('')
const statusFilter = ref('')
const projectId = ref('')
const plotId = ref('')
const treeId = ref('')
const observationId = ref('')
const formulaId = ref('')
const preview = ref<FormulaPreview | null>(null)
const testInputs = ref('{"diameter_at_breast_height": 20, "tree_height": 12}')

const formulaForm = reactive({
  formula_code: '', formula_name: '', standard_number: '', standard_version: '',
  applicable_region: '', applicable_species: '', forest_origin: '', formula_type: 'two_variable',
  required_fields: ['diameter_at_breast_height', 'tree_height'] as string[],
  expression: 'a * diameter_at_breast_height ** 2 * tree_height', parameters: '{"a": "0.00005"}',
  dbh_min: 5 as number | undefined, dbh_max: 80 as number | undefined,
  height_min: 2 as number | undefined, height_max: 60 as number | undefined,
  effective_date: '', expiry_date: '', rounding_rule: 'decimal_4', result_unit: 'm3', source_document: '',
})

const canManage = computed(() => ['expert', 'admin'].includes(auth.user?.role || ''))
const filteredFormulas = computed(() => statusFilter.value
  ? formulas.value.filter((item) => item.review_status === statusFilter.value)
  : formulas.value)
const approvedFormulas = computed(() => formulas.value.filter((item) => item.review_status === 'approved'))
const metrics = computed(() => ({
  total: formulas.value.length,
  approved: formulas.value.filter((item) => item.review_status === 'approved').length,
  pending: formulas.value.filter((item) => item.review_status === 'pending_review').length,
  versions: new Set(formulas.value.map((item) => `${item.formula_code}:${item.standard_version}`)).size,
}))

const statusMeta: Record<FormulaStatus, { label: string; type: 'success' | 'warning' | 'danger' | 'info' | 'primary' }> = {
  draft: { label: '草稿', type: 'info' },
  pending_review: { label: '待审核', type: 'warning' },
  approved: { label: '已批准', type: 'success' },
  rejected: { label: '已退回', type: 'danger' },
  retired: { label: '已停用', type: 'info' },
}
const fieldOptions = [
  ['diameter_at_breast_height', '胸径（cm）'], ['tree_height', '树高（m）'],
  ['crown_width_east_west', '东西冠径（m）'], ['crown_width_north_south', '南北冠径（m）'],
  ['crown_base_height', '枝下高（m）'], ['tree_age', '树龄（年）'],
]

function statusOf(status: FormulaStatus) { return statusMeta[status] || { label: status, type: 'info' as const } }
function splitValues(value: string) { return value.split(/[,，\n]/).map((item) => item.trim()).filter(Boolean) }
function resetForm() {
  editingId.value = ''
  Object.assign(formulaForm, {
    formula_code: '', formula_name: '', standard_number: '', standard_version: '', applicable_region: '',
    applicable_species: '', forest_origin: '', formula_type: 'two_variable',
    required_fields: ['diameter_at_breast_height', 'tree_height'],
    expression: 'a * diameter_at_breast_height ** 2 * tree_height', parameters: '{"a": "0.00005"}',
    dbh_min: 5, dbh_max: 80, height_min: 2, height_max: 60,
    effective_date: '', expiry_date: '', rounding_rule: 'decimal_4', result_unit: 'm3', source_document: '',
  })
  testInputs.value = '{"diameter_at_breast_height": 20, "tree_height": 12}'
}

async function init() {
  loading.value = true
  try {
    const [formulaResponse, projectResponse] = await Promise.all([
      api.get<ApiEnvelope<FormulaDefinition[]>>('/formulas'),
      api.get<ApiEnvelope<Project[]>>('/projects'),
    ])
    formulas.value = formulaResponse.data.data
    projects.value = projectResponse.data.data
    projectId.value = projects.value[0]?.id || ''
    await loadPlots()
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { loading.value = false }
}

async function reloadFormulas() { formulas.value = (await api.get<ApiEnvelope<FormulaDefinition[]>>('/formulas')).data.data }
async function loadPlots() {
  plots.value = projectId.value ? (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data : []
  plotId.value = plots.value[0]?.id || ''; await loadTrees()
}
async function loadTrees() {
  trees.value = plotId.value ? (await api.get<ApiEnvelope<Tree[]>>(`/plots/${plotId.value}/trees`)).data.data : []
  treeId.value = trees.value[0]?.id || ''; await loadObservations()
}
async function loadObservations() {
  observations.value = treeId.value ? (await api.get<ApiEnvelope<Observation[]>>(`/trees/${treeId.value}/history`)).data.data : []
  observationId.value = observations.value[0]?.id || ''; preview.value = null; calculations.value = []
}

function openCreate() { resetForm(); dialogVisible.value = true }
function openEdit(item: FormulaDefinition) {
  editingId.value = item.id
  Object.assign(formulaForm, {
    ...item,
    applicable_region: item.applicable_region.join('，'),
    applicable_species: item.applicable_species.join('，'),
    parameters: JSON.stringify(item.parameters, null, 2),
    dbh_min: item.dbh_min == null ? undefined : Number(item.dbh_min),
    dbh_max: item.dbh_max == null ? undefined : Number(item.dbh_max),
    height_min: item.height_min == null ? undefined : Number(item.height_min),
    height_max: item.height_max == null ? undefined : Number(item.height_max),
  })
  dialogVisible.value = true
}

function payload() {
  return {
    ...formulaForm,
    applicable_region: splitValues(formulaForm.applicable_region),
    applicable_species: splitValues(formulaForm.applicable_species),
    parameters: JSON.parse(formulaForm.parameters),
    effective_date: formulaForm.effective_date || null,
    expiry_date: formulaForm.expiry_date || null,
  }
}

async function saveFormula() {
  saving.value = true
  try {
    const data = payload()
    if (editingId.value) await api.put(`/formulas/${editingId.value}`, data)
    else await api.post('/formulas', data)
    await reloadFormulas(); dialogVisible.value = false; ElMessage.success('公式草稿已保存')
  } catch (reason) { ElMessage.error(reason instanceof SyntaxError ? '参数 JSON 格式不正确' : errorMessage(reason)) }
  finally { saving.value = false }
}

async function testFormula() {
  testing.value = true
  try {
    const data = payload()
    const result = (await api.post<ApiEnvelope<{ result: string }>>('/formulas/test', {
      expression: data.expression, required_fields: data.required_fields, parameters: data.parameters,
      inputs: JSON.parse(testInputs.value), rounding_rule: data.rounding_rule,
    })).data.data
    ElMessage.success(`安全试算结果：${result.result} m³`)
  } catch (reason) { ElMessage.error(reason instanceof SyntaxError ? '试算输入 JSON 格式不正确' : errorMessage(reason)) }
  finally { testing.value = false }
}

async function submitFormula(item: FormulaDefinition) {
  try { await api.post(`/formulas/${item.id}/submit`); await reloadFormulas(); ElMessage.success('已提交专家审核') }
  catch (reason) { ElMessage.error(errorMessage(reason)) }
}
async function reviewFormula(item: FormulaDefinition, action: 'approve' | 'reject') {
  try {
    const { value } = await ElMessageBox.prompt(action === 'approve' ? '请填写公式来源与适用范围核对说明' : '请填写退回原因', action === 'approve' ? '批准公式' : '退回公式', { inputValidator: (v) => v.trim().length >= 2 || '至少填写 2 个字符', type: action === 'approve' ? 'success' : 'warning' })
    await api.post(`/formulas/${item.id}/review`, { action, reason: value }); await reloadFormulas(); ElMessage.success(action === 'approve' ? '公式已批准并可用于计算' : '公式已退回')
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
async function retireFormula(item: FormulaDefinition) {
  try {
    const { value } = await ElMessageBox.prompt('停用后不会影响历史计算，但不能再用于新计算。', '停用公式版本', { inputValidator: (v) => v.trim().length >= 2 || '至少填写 2 个字符', type: 'warning' })
    await api.post(`/formulas/${item.id}/retire`, { reason: value }); await reloadFormulas(); ElMessage.success('公式版本已停用')
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}

async function previewCalculation() {
  if (!observationId.value) return
  calculating.value = true
  try {
    preview.value = (await api.post<ApiEnvelope<FormulaPreview>>(`/observations/${observationId.value}/formula-preview`, { formula_id: formulaId.value || null })).data.data
    calculations.value = (await api.get<ApiEnvelope<FormulaCalculation[]>>(`/observations/${observationId.value}/calculations`)).data.data
  } catch (reason) { preview.value = null; ElMessage.error(errorMessage(reason)) }
  finally { calculating.value = false }
}
async function calculateVolume() {
  if (!observationId.value || !preview.value) return
  let confirm = false
  try {
    if (preview.value.warnings.length) {
      await ElMessageBox.confirm(`${preview.value.warnings.join('；')}。确认仍使用该公式计算并保留范围警告吗？`, '超出公式适用范围', { type: 'warning', confirmButtonText: '确认计算' })
      confirm = true
    }
    await api.post(`/observations/${observationId.value}/calculate-volume`, { formula_id: preview.value.formula.id, confirm_out_of_range: confirm })
    calculations.value = (await api.get<ApiEnvelope<FormulaCalculation[]>>(`/observations/${observationId.value}/calculations`)).data.data
    ElMessage.success('计算结果和公式版本快照已保存')
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
async function calculatePlot() {
  if (!plotId.value) return
  batchCalculating.value = true
  try {
    const result = (await api.post<ApiEnvelope<{ total: number; calculated: number; failed: number }>>(`/plots/${plotId.value}/calculate-volumes`, { formula_id: formulaId.value || null, confirm_out_of_range: false })).data.data
    ElMessage.success(`批量计算完成：成功 ${result.calculated}，未计算 ${result.failed}，共 ${result.total} 条最新观测`)
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
  finally { batchCalculating.value = false }
}

onMounted(init)
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="page-heading"><div><p class="eyebrow">FORMULA GOVERNANCE</p><h1>材积公式中心</h1><p class="subtle">安全解析、专家审核、适用范围确认与历史计算版本留痕。</p></div><el-button v-if="canManage" type="primary" @click="openCreate"><el-icon><Plus /></el-icon>新建公式版本</el-button></div>
    <section class="formula-metrics surface">
      <div><span>公式版本</span><strong>{{ metrics.total }}</strong></div><div><span>已批准可用</span><strong>{{ metrics.approved }}</strong></div><div><span>等待审核</span><strong>{{ metrics.pending }}</strong></div><div><span>唯一版本标识</span><strong>{{ metrics.versions }}</strong></div>
    </section>
    <div class="formula-layout">
      <section class="surface library">
        <div class="section-title"><div><h2>版本化公式库</h2><p class="subtle">已批准版本不可覆盖修改</p></div><el-select v-model="statusFilter" clearable placeholder="全部状态" size="small"><el-option v-for="(meta,key) in statusMeta" :key="key" :label="meta.label" :value="key" /></el-select></div>
        <div v-if="!filteredFormulas.length" class="empty-state formula-empty"><DataLine /><strong>暂无公式版本</strong><span>请由林业专家根据已核实标准创建并提交审核。</span></div>
        <el-table v-else :data="filteredFormulas" stripe height="590">
          <el-table-column label="公式与标准" min-width="220"><template #default="scope"><div class="formula-name"><strong>{{ scope.row.formula_name }}</strong><span>{{ scope.row.formula_code }} · {{ scope.row.standard_version }}</span><small>{{ scope.row.standard_number }}</small></div></template></el-table-column>
          <el-table-column label="适用范围" min-width="200"><template #default="scope"><div class="scope-text"><span>{{ scope.row.applicable_region.join('、') || '全部地区' }}</span><span>{{ scope.row.applicable_species.join('、') || '全部树种' }}</span><small>胸径 {{ scope.row.dbh_min ?? '—' }}–{{ scope.row.dbh_max ?? '—' }} cm · 树高 {{ scope.row.height_min ?? '—' }}–{{ scope.row.height_max ?? '—' }} m</small></div></template></el-table-column>
          <el-table-column label="表达式" min-width="220"><template #default="scope"><code>{{ scope.row.expression }}</code><small class="formula-source">来源：{{ scope.row.source_document }}</small></template></el-table-column>
          <el-table-column label="状态" width="100"><template #default="scope"><el-tag :type="statusOf(scope.row.review_status).type" effect="plain">{{ statusOf(scope.row.review_status).label }}</el-tag></template></el-table-column>
          <el-table-column v-if="canManage" label="操作" width="190" fixed="right"><template #default="scope"><div class="row-actions"><el-button v-if="['draft','rejected'].includes(scope.row.review_status)" link @click="openEdit(scope.row)"><el-icon><EditPen /></el-icon>编辑</el-button><el-button v-if="['draft','rejected'].includes(scope.row.review_status)" link type="primary" @click="submitFormula(scope.row)">提交</el-button><template v-if="scope.row.review_status==='pending_review'"><el-button link type="success" @click="reviewFormula(scope.row,'approve')">批准</el-button><el-button link type="danger" @click="reviewFormula(scope.row,'reject')">退回</el-button></template><el-button v-if="scope.row.review_status==='approved'" link type="warning" @click="retireFormula(scope.row)">停用</el-button></div></template></el-table-column>
        </el-table>
      </section>

      <aside class="surface calculator">
        <div class="section-title"><div><h2>材积计算</h2><p class="subtle">默认匹配最具体的批准公式</p></div><el-icon><DataLine /></el-icon></div>
        <div class="selector-stack"><label>项目<el-select v-model="projectId" @change="loadPlots"><el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id" /></el-select></label><label>样地<el-select v-model="plotId" @change="loadTrees"><el-option v-for="item in plots" :key="item.id" :label="item.plot_code" :value="item.id" /></el-select></label><label>单木<el-select v-model="treeId" @change="loadObservations"><el-option v-for="item in trees" :key="item.id" :label="`${item.tree_code} · ${item.species_name}`" :value="item.id" /></el-select></label><label>观测记录<el-select v-model="observationId"><el-option v-for="item in observations" :key="item.id" :label="`${item.survey_date} · DBH ${item.diameter_at_breast_height} cm`" :value="item.id" /></el-select></label><label>公式版本<el-select v-model="formulaId" clearable placeholder="自动匹配"><el-option v-for="item in approvedFormulas" :key="item.id" :label="`${item.formula_name} · ${item.standard_version}`" :value="item.id" /></el-select></label></div>
        <div class="calculator-actions"><el-button :disabled="!observationId" :loading="calculating" @click="previewCalculation">匹配并试算</el-button><el-button type="primary" :disabled="!preview" @click="calculateVolume">保存计算结果</el-button></div>
        <div v-if="preview" class="preview-result"><div><span>试算材积</span><strong>{{ preview.result }} <small>m³</small></strong></div><p>{{ preview.formula.formula_name }} · {{ preview.formula.standard_version }}</p><el-alert v-if="preview.warnings.length" :title="preview.warnings.join('；')" type="warning" :closable="false" show-icon /><ul><li v-for="(value,key) in preview.inputs" :key="key"><span>{{ key }}</span><strong>{{ value }}</strong></li></ul></div>
        <el-button class="batch-button" :loading="batchCalculating" :disabled="!plotId" @click="calculatePlot"><el-icon><Promotion /></el-icon>计算样地全部最新观测</el-button>
        <div class="history-title"><span>本次观测计算历史</span><strong>{{ calculations.length }}</strong></div><div v-if="!calculations.length" class="mini-empty">尚未保存计算结果</div><div v-for="item in calculations" :key="item.id" class="calculation-item"><el-icon><CircleCheck /></el-icon><span><strong>{{ item.result }} {{ item.result_unit }}</strong><small>{{ item.formula_version }} · {{ new Date(item.calculated_at).toLocaleString('zh-CN') }}</small></span><el-tag v-if="item.applicability_warnings.length" type="warning" size="small" effect="plain">超范围确认</el-tag></div>
      </aside>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑公式草稿' : '新建公式版本'" width="min(920px,96vw)" destroy-on-close>
      <el-alert title="仅录入已经核实来源的公式。保存草稿不会启用计算，必须提交并由专家批准。" type="warning" :closable="false" show-icon />
      <el-form label-position="top" class="formula-form">
        <el-form-item label="公式编码"><el-input v-model="formulaForm.formula_code" placeholder="例如 LY-VOLUME-PINUS-2V" /></el-form-item><el-form-item label="公式名称"><el-input v-model="formulaForm.formula_name" /></el-form-item><el-form-item label="标准编号"><el-input v-model="formulaForm.standard_number" /></el-form-item><el-form-item label="标准版本"><el-input v-model="formulaForm.standard_version" /></el-form-item>
        <el-form-item label="适用地区"><el-input v-model="formulaForm.applicable_region" placeholder="多个地区用逗号分隔；留空表示不限制" /></el-form-item><el-form-item label="适用树种/代码"><el-input v-model="formulaForm.applicable_species" placeholder="多个树种用逗号分隔" /></el-form-item><el-form-item label="林分起源"><el-select v-model="formulaForm.forest_origin" clearable><el-option label="天然林" value="天然林" /><el-option label="人工林" value="人工林" /></el-select></el-form-item><el-form-item label="公式类型"><el-select v-model="formulaForm.formula_type"><el-option label="一元材积式" value="one_variable" /><el-option label="二元材积式" value="two_variable" /><el-option label="多元公式" value="multi_variable" /></el-select></el-form-item>
        <el-form-item class="span-2" label="所需观测字段"><el-select v-model="formulaForm.required_fields" multiple><el-option v-for="field in fieldOptions" :key="field[0]" :label="field[1]" :value="field[0]" /></el-select></el-form-item><el-form-item class="span-2" label="安全公式表达式"><el-input v-model="formulaForm.expression" /><small>只允许数值、已声明变量、+ − × ÷ 和幂运算；禁止函数、属性、下标与任意代码。</small></el-form-item><el-form-item class="span-2" label="公式参数（JSON）"><el-input v-model="formulaForm.parameters" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="胸径下限（cm）"><el-input-number v-model="formulaForm.dbh_min" :min="0" /></el-form-item><el-form-item label="胸径上限（cm）"><el-input-number v-model="formulaForm.dbh_max" :min="0" /></el-form-item><el-form-item label="树高下限（m）"><el-input-number v-model="formulaForm.height_min" :min="0" /></el-form-item><el-form-item label="树高上限（m）"><el-input-number v-model="formulaForm.height_max" :min="0" /></el-form-item><el-form-item label="生效日期"><el-date-picker v-model="formulaForm.effective_date" type="date" value-format="YYYY-MM-DD" /></el-form-item><el-form-item label="失效日期"><el-date-picker v-model="formulaForm.expiry_date" type="date" value-format="YYYY-MM-DD" /></el-form-item><el-form-item label="舍入规则"><el-select v-model="formulaForm.rounding_rule"><el-option label="不舍入" value="none" /><el-option label="四舍五入 3 位" value="decimal_3" /><el-option label="四舍五入 4 位" value="decimal_4" /><el-option label="银行家舍入 6 位" value="decimal_6" /></el-select></el-form-item><el-form-item label="结果单位"><el-input model-value="立方米（m³）" disabled /></el-form-item><el-form-item class="span-2" label="来源文件/标准说明"><el-input v-model="formulaForm.source_document" placeholder="标准名称、文号、页码或受控文件编号" /></el-form-item>
        <el-form-item class="span-2 test-area" label="安全试算输入（JSON）"><el-input v-model="testInputs" type="textarea" :rows="2" /><el-button :loading="testing" @click="testFormula">运行安全试算</el-button></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialogVisible=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveFormula">保存草稿</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped>
.formula-metrics{display:grid;grid-template-columns:repeat(4,1fr);margin-bottom:20px;padding:0 20px}.formula-metrics>div{padding:18px;border-right:1px solid var(--line)}.formula-metrics>div:last-child{border-right:0}.formula-metrics span,.formula-metrics strong{display:block}.formula-metrics span{color:var(--muted);font-size:10px}.formula-metrics strong{margin-top:5px;font-size:24px}.formula-layout{display:grid;grid-template-columns:minmax(0,1fr) 390px;gap:20px;align-items:start}.library,.calculator{padding:20px}.calculator{position:sticky;top:84px;max-height:calc(100dvh - 104px);overflow:auto}.section-title{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px}.section-title h2{margin:0;font-size:16px}.section-title p{margin:4px 0 0}.section-title>.el-icon{font-size:24px;color:var(--forest-700)}.formula-empty{display:flex;min-height:470px;flex-direction:column;align-items:center;justify-content:center}.formula-empty svg{width:42px;margin-bottom:12px;color:#8da397}.formula-empty span{margin-top:6px}.formula-name strong,.formula-name span,.formula-name small,.scope-text span,.scope-text small,.formula-source{display:block}.formula-name span{margin:4px 0;color:var(--forest-700);font-size:11px}.formula-name small,.scope-text small,.formula-source{color:var(--muted);font-size:10px}.scope-text span{font-size:12px;line-height:1.6}.scope-text small{margin-top:5px}.library code{display:block;padding:7px;color:#315542;background:#f0f5f1;border-radius:5px;font-size:10px;white-space:normal;word-break:break-all}.formula-source{margin-top:6px}.row-actions{display:flex;flex-wrap:wrap}.selector-stack{display:grid;grid-template-columns:1fr 1fr;gap:12px}.selector-stack label{display:grid;gap:5px;color:var(--muted);font-size:10px}.selector-stack label:nth-child(n+4){grid-column:1/-1}.calculator-actions{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:16px 0}.preview-result{padding:16px;background:#f4f8f5;border:1px solid #dce8df;border-radius:10px}.preview-result>div{display:flex;align-items:end;justify-content:space-between}.preview-result>div span{color:var(--muted);font-size:10px}.preview-result>div strong{font-size:26px;color:var(--forest-800)}.preview-result>div small{font-size:11px}.preview-result>p{margin:7px 0 12px;color:var(--muted);font-size:10px}.preview-result ul{margin:12px 0 0;padding:0;list-style:none}.preview-result li{display:flex;justify-content:space-between;padding:5px 0;border-top:1px solid #dce8df;font-size:10px}.batch-button{width:100%;margin-top:12px}.history-title{display:flex;justify-content:space-between;margin-top:22px;padding-bottom:8px;border-bottom:1px solid var(--line);font-size:11px}.mini-empty{padding:24px 0;text-align:center;color:var(--muted);font-size:11px}.calculation-item{display:grid;grid-template-columns:24px minmax(0,1fr) auto;align-items:center;gap:7px;padding:10px 0;border-bottom:1px solid var(--line)}.calculation-item>.el-icon{color:#2f8b61}.calculation-item span strong,.calculation-item span small{display:block}.calculation-item span strong{font-size:12px}.calculation-item span small{color:var(--muted);font-size:9px}.formula-form{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;margin-top:18px}.formula-form .span-2{grid-column:1/-1}.formula-form :deep(.el-select),.formula-form :deep(.el-date-editor),.formula-form :deep(.el-input-number){width:100%}.formula-form small{display:block;margin-top:5px;color:var(--muted)}.test-area :deep(.el-form-item__content){display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px}@media(max-width:1200px){.formula-layout{grid-template-columns:1fr}.calculator{position:static;max-height:none}}@media(max-width:700px){.formula-metrics{grid-template-columns:1fr 1fr}.formula-metrics>div:nth-child(2){border-right:0}.formula-metrics>div:nth-child(-n+2){border-bottom:1px solid var(--line)}.formula-form,.selector-stack{grid-template-columns:1fr}.selector-stack label{grid-column:1/-1}.formula-layout{min-width:0}.formula-form .span-2{grid-column:1}.test-area :deep(.el-form-item__content){grid-template-columns:1fr}}
</style>
