<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import { debounce } from '@/composables/useDebounce'
import type { Finding, Observation, Plot, Project, Tree } from '@/types'
import InlineFinding from '@/components/InlineFinding.vue'
import SeverityBadge from '@/components/SeverityBadge.vue'

const route = useRoute()
const projects = ref<Project[]>([]), plots = ref<Plot[]>([]), trees = ref<Tree[]>([]), history = ref<Observation[]>([])
const projectId = ref(''), plotId = ref(''), treeId = ref('')
const findings = ref<Finding[]>([]), validating = ref(false), saving = ref(false), deleting = ref(false), savedObservationId = ref('')
const newTreeDialog = ref(false)
const carrySurveyDate = ref<string | null>(null)
const newTree = reactive({ tree_code: '', species_name: '', species_code: '', tag_code: '', current_status: '活立木' })
const form = reactive({ survey_date: new Date().toISOString().slice(0,10), diameter_at_breast_height: null as number|null, tree_height: null as number|null, crown_width_east_west: null as number|null, crown_width_north_south: null as number|null, crown_width: null as number|null, crown_base_height: null as number|null, health_status: '健康', tree_status: '活立木', measurement_method: '地面实测', anomaly_reason: '', notes: '' })
const autoCrownWidth = ref(true)
const editableForm = form as Record<string, any>
const activeTree = computed(() => trees.value.find((item) => item.id === treeId.value))
const errorCount = computed(() => findings.value.filter((item) => item.severity === 'ERROR').length)
const warningCount = computed(() => findings.value.filter((item) => item.severity !== 'ERROR').length)
const fieldFindings = (field: string) => findings.value.filter((item) => item.field_name === field)
const fieldState = (field: string) => fieldFindings(field).sort((a,b) => ['INFO','WARNING','HIGH_RISK','ERROR'].indexOf(b.severity)-['INFO','WARNING','HIGH_RISK','ERROR'].indexOf(a.severity))[0]?.severity.toLowerCase().replace('_','-') || ''
const hasHighRisk = computed(() => findings.value.some((item) => item.severity === 'HIGH_RISK'))
function deriveCrownWidth(eastWest: number|null, northSouth: number|null) {
  if (eastWest == null || northSouth == null || !Number.isFinite(Number(eastWest)) || !Number.isFinite(Number(northSouth))) return null
  return Number(((Number(eastWest) + Number(northSouth)) / 2).toFixed(3))
}
watch([() => form.crown_width_east_west, () => form.crown_width_north_south, autoCrownWidth], ([eastWest, northSouth, autoMode]) => {
  if (autoMode) form.crown_width = deriveCrownWidth(eastWest, northSouth)
}, { immediate: true })
function setAutoCrownWidth(enabled: boolean) {
  autoCrownWidth.value = enabled
  if (enabled) form.crown_width = deriveCrownWidth(form.crown_width_east_west, form.crown_width_north_south)
}

const validateDebounced = debounce(async () => { await validateRecord() }, 300)
async function validateRecord(){ if(!treeId.value)return; validating.value=true; try{const response=await api.post<ApiEnvelope<{findings:Finding[]}>>('/validation/record',{tree_id:treeId.value,record:form});findings.value=response.data.data.findings;saveDraft()}catch(reason){ElMessage.error(errorMessage(reason))}finally{validating.value=false} }
function validateField(field:string){ if(!treeId.value)return; validating.value=true; api.post<ApiEnvelope<{findings:Finding[]}>>('/validation/field',{tree_id:treeId.value,field_name:field,value:(form as Record<string,unknown>)[field],record:form}).then(response=>{findings.value=[...findings.value.filter(item=>item.field_name!==field),...response.data.data.findings]}).catch(reason=>ElMessage.error(errorMessage(reason))).finally(()=>validating.value=false) }
function saveDraft(){if(treeId.value)localStorage.setItem(`forestry-draft:${treeId.value}`,JSON.stringify(form))}
function resetForm(){Object.assign(form,{survey_date:carrySurveyDate.value || new Date().toISOString().slice(0,10),diameter_at_breast_height:null,tree_height:null,crown_width_east_west:null,crown_width_north_south:null,crown_width:null,crown_base_height:null,health_status:'健康',tree_status:'活立木',measurement_method:'地面实测',anomaly_reason:'',notes:''})}
function restoreDraft(){resetForm();const raw=localStorage.getItem(`forestry-draft:${treeId.value}`);if(raw)Object.assign(form,JSON.parse(raw))}
function applySuggestion(field:string,value:string){(form as Record<string,unknown>)[field]=Number(value);validateDebounced();ElMessage.success('已采用建议值，请复核后保存')}
function handleEnter(event:KeyboardEvent,index:number){if(event.key!=='Enter'||event.shiftKey)return;event.preventDefault();const next=document.querySelector<HTMLElement>(`[data-entry-index="${index+1}"] input, [data-entry-index="${index+1}"] textarea`);next?.focus()}
async function loadProjects(){projects.value=(await api.get<ApiEnvelope<Project[]>>('/projects')).data.data;projectId.value=String(route.query.project||localStorage.getItem('forestry:last-project')||projects.value[0]?.id||'');await loadPlots()}
async function loadPlots(){if(!projectId.value)return;localStorage.setItem('forestry:last-project',projectId.value);plots.value=(await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data;plotId.value=String(route.query.plot||localStorage.getItem('forestry:last-plot')||plots.value[0]?.id||'');await loadTrees()}
async function loadTrees(){if(!plotId.value)return;localStorage.setItem('forestry:last-plot',plotId.value);trees.value=(await api.get<ApiEnvelope<Tree[]>>(`/plots/${plotId.value}/trees`)).data.data;treeId.value=trees.value[0]?.id||'';await changeTree()}
async function changeTree(){savedObservationId.value='';findings.value=[];history.value=treeId.value?(await api.get<ApiEnvelope<Observation[]>>(`/trees/${treeId.value}/history`)).data.data:[];restoreDraft();if(treeId.value)await validateRecord()}
function resetNewTreeForm(){Object.assign(newTree,{tree_code:'',species_name:'',species_code:'',tag_code:'',current_status:'活立木'})}
function openNewTreeDialog(){resetNewTreeForm();newTreeDialog.value=true}
async function createTree(){try{const response=await api.post<ApiEnvelope<Tree>>(`/plots/${plotId.value}/trees`,newTree);newTreeDialog.value=false;resetNewTreeForm();await loadTrees();treeId.value=response.data.data.id;await changeTree();ElMessage.success('单木档案已创建')}catch(reason){ElMessage.error(errorMessage(reason))}}
function nextTreeCode(code:string){const match=code.trim().match(/^(.*?)(\d+)$/);if(!match)return `${code.trim()}-2`;return `${match[1]}${String(Number(match[2])+1).padStart(match[2].length,'0')}`}
async function deleteCurrentTree(){if(!treeId.value||!activeTree.value)return;try{await ElMessageBox.confirm(`确定彻底删除单木 ${activeTree.value.tree_code} 及其全部观测吗？删除后将无法恢复。`,'快速删除录错单木',{type:'warning',confirmButtonText:'彻底删除',cancelButtonText:'保留'});deleting.value=true;const removedIndex=trees.value.findIndex(item=>item.id===treeId.value);await api.delete(`/trees/${treeId.value}`);localStorage.removeItem(`forestry-draft:${treeId.value}`);await loadTrees();if(trees.value.length){treeId.value=trees.value[Math.min(removedIndex,trees.value.length-1)].id;await changeTree()}else{treeId.value='';findings.value=[];history.value=[];resetForm()}ElMessage.success('单木及其全部观测已彻底删除')}catch(reason){if(reason!=='cancel')ElMessage.error(errorMessage(reason))}finally{deleting.value=false}}
async function saveDraftToServer(){if(!treeId.value)return;await validateRecord();if(errorCount.value){await ElMessageBox.confirm(`当前仍有 ${errorCount.value} 个红色错误，将保存为校验失败草稿。`,'保存草稿',{type:'warning',confirmButtonText:'继续保存'}).catch(()=>Promise.reject('cancel'))}saving.value=true;try{const response=await api.post<ApiEnvelope<{observation:Observation;findings:Finding[]}>>(`/trees/${treeId.value}/observations`,form);savedObservationId.value=response.data.data.observation.id;findings.value=response.data.data.findings;localStorage.removeItem(`forestry-draft:${treeId.value}`);ElMessage.success('草稿已保存到服务器');await changeTree()}catch(reason){if(reason!=='cancel')ElMessage.error(errorMessage(reason))}finally{saving.value=false}}
async function submitReview(){try{if(!savedObservationId.value)await saveDraftToServer();if(!savedObservationId.value)return;if(errorCount.value){ElMessage.error('存在红色阻断错误，不能提交审核');return}if(hasHighRisk.value&&!form.anomaly_reason){ElMessage.warning('请先选择高风险异常保留原因');return}await api.post(`/observations/${savedObservationId.value}/submit`);ElMessage.success('已提交审核');savedObservationId.value=''}catch(reason){ElMessage.error(errorMessage(reason))}}
async function quickSaveAndNext(){const current=activeTree.value;if(!current)return;const currentHistoryCount=history.value.length;try{await validateRecord();if(errorCount.value){await ElMessageBox.confirm(`当前仍有 ${errorCount.value} 个红色错误，将保存为校验失败草稿。`,'继续保存',{type:'warning',confirmButtonText:'继续保存'}).catch(()=>Promise.reject('cancel'))}saving.value=true;await api.post<ApiEnvelope<{observation:Observation;findings:Finding[]}>>(`/trees/${treeId.value}/observations`,form);localStorage.removeItem(`forestry-draft:${treeId.value}`);carrySurveyDate.value=form.survey_date;await changeTree();if(history.value.length<=currentHistoryCount)return;const candidate=nextTreeCode(current.tree_code);const existing=trees.value.find(item=>item.tree_code===candidate);if(existing){treeId.value=existing.id;await changeTree();ElMessage.success(`已切换到下一棵：${candidate}（日期沿用 ${carrySurveyDate.value}）`);return}Object.assign(newTree,{tree_code:candidate,species_name:current.species_name,species_code:current.species_code,tag_code:'',current_status:'活立木'});await createTree();ElMessage.success(`已创建并切换到下一棵：${candidate}（日期沿用 ${carrySurveyDate.value}）`)}catch(reason){if(reason!=='cancel')ElMessage.error(errorMessage(reason))}finally{carrySurveyDate.value=null;saving.value=false}}
watch(form,validateDebounced,{deep:true});function handleGlobalShortcut(event:KeyboardEvent){if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();void quickSaveAndNext()}}onMounted(()=>{window.addEventListener('keydown',handleGlobalShortcut);void loadProjects()});onBeforeUnmount(()=>{validateDebounced.cancel();window.removeEventListener('keydown',handleGlobalShortcut)})
</script>

<template>
  <div class="page entry-page">
    <div class="page-heading"><div><p class="eyebrow">CONTINUOUS ENTRY</p><h1>单木连续录入</h1><p class="subtle">输入停顿 300ms 自动校验；Enter 进入下一字段，Tab 保持原生切换。</p></div><div class="entry-actions"><el-button :loading="saving" @click="saveDraftToServer">保存草稿</el-button><el-button type="primary" :disabled="errorCount>0" @click="submitReview">提交审核</el-button></div></div>
    <section v-if="treeId" class="quick-toolbar surface"><div><strong>快捷操作</strong><span>录完当前树后可直接进入下一棵，减少重复选择。</span></div><div><el-button :loading="saving" type="primary" @click="quickSaveAndNext">保存并下一棵</el-button><el-button type="danger" plain :loading="deleting" @click="deleteCurrentTree">删除此树</el-button></div></section>
    <section class="context-bar surface">
      <label>当前项目<el-select v-model="projectId" filterable @change="loadPlots"><el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id"/></el-select></label>
      <label>当前样地<el-select v-model="plotId" @change="loadTrees"><el-option v-for="item in plots" :key="item.id" :label="`${item.plot_code} · ${item.forest_farm}`" :value="item.id"/></el-select></label>
      <label>单木档案<div class="tree-select"><el-select v-model="treeId" filterable @change="changeTree"><el-option v-for="item in trees" :key="item.id" :label="`${item.tree_code} · ${item.species_name}`" :value="item.id"/></el-select><el-button plain @click="openNewTreeDialog">新增</el-button></div></label>
      <div class="counter error"><span>阻断错误</span><strong>{{ errorCount }}</strong></div><div class="counter warning"><span>异常与提醒</span><strong>{{ warningCount }}</strong></div>
    </section>
    <div v-if="!treeId" class="surface empty-state">请选择样地并新建单木档案后开始录入</div>
    <div v-else class="entry-layout">
      <section class="surface entry-form">
        <div class="record-title"><div><span>当前单木</span><strong>{{ activeTree?.tree_code }}</strong><small>{{ activeTree?.species_name }} · {{ activeTree?.current_status }}</small></div><label>调查日期<el-date-picker v-model="form.survey_date" type="date" value-format="YYYY-MM-DD" /></label></div>
        <div class="measure-grid">
          <div v-for="(field,index) in [
            {key:'diameter_at_breast_height',label:'胸径',unit:'cm'}, {key:'tree_height',label:'树高',unit:'m'}, {key:'crown_width_east_west',label:'东西冠径',unit:'m'}, {key:'crown_width_north_south',label:'南北冠径',unit:'m'}, {key:'crown_base_height',label:'枝下高',unit:'m'}]" :key="field.key" class="field-block" :class="fieldState(field.key)" :data-entry-index="index">
            <label>{{ field.label }}<span>{{ field.unit }}</span></label><el-input-number v-model="editableForm[field.key]" :controls="false" :precision="1" :step="0.1" @blur="validateField(field.key)" @keydown="handleEnter($event,index)" />
            <InlineFinding v-for="finding in fieldFindings(field.key)" :key="finding.rule_code" :finding="finding" @apply="applySuggestion(field.key,$event)" />
          </div>
          <div class="field-block crown-derived">
            <label>冠幅<span>m · {{ autoCrownWidth ? '自动计算' : '手工输入' }}</span></label>
            <el-input-number v-model="form.crown_width" :controls="false" :precision="3" :disabled="autoCrownWidth" />
            <div class="crown-mode"><el-switch v-model="autoCrownWidth" active-text="自动计算" inactive-text="手工输入" @change="setAutoCrownWidth" /></div>
            <small v-if="autoCrownWidth">（东西冠径 + 南北冠径）÷ 2</small>
            <small v-else>可直接输入现场冠幅；需要时切回自动计算</small>
          </div>
        </div>
        <div class="detail-grid">
          <label :data-entry-index="5">健康状态<el-select v-model="form.health_status" @keydown="handleEnter($event,5)"><el-option v-for="item in ['健康','轻度受损','重度受损','病害','虫害']" :key="item" :label="item" :value="item"/></el-select></label>
          <label :data-entry-index="6">林木状态<el-select v-model="form.tree_status" @keydown="handleEnter($event,6)"><el-option v-for="item in ['活立木','枯立木','倒木','风折','采伐']" :key="item" :label="item" :value="item"/></el-select></label>
          <label>测量方式<el-select v-model="form.measurement_method"><el-option label="地面实测" value="地面实测"/><el-option label="遥感估测" value="遥感估测"/></el-select></label>
        </div>
        <label v-if="hasHighRisk" class="reason-field">高风险异常保留原因<el-select v-model="form.anomaly_reason" placeholder="必须选择或填写原因" allow-create filterable><el-option v-for="item in ['现场复核无误','测量位置变化','树皮脱落','树梢折断','修枝','风折','仪器差异','历史记录错误','单木编号已核实']" :key="item" :label="item" :value="item"/></el-select></label>
        <label class="notes-field" data-entry-index="7">现场备注<el-input v-model="form.notes" type="textarea" :rows="3" @keydown="handleEnter($event,7)" /></label>
      </section>
      <aside class="side-column">
        <section class="surface findings-panel"><div class="section-title"><h2>实时质检</h2><span v-if="validating" class="validating">校验中</span></div><div v-if="!findings.length" class="all-clear"><i />当前记录未发现异常</div><InlineFinding v-for="finding in findings" :key="finding.rule_code+finding.field_name" :finding="finding" @apply="applySuggestion(finding.field_name,$event)" /></section>
        <section class="surface history-panel"><div class="section-title"><h2>历次观测</h2><span>{{ history.length }} 期</span></div><div v-if="!history.length" class="empty-state">暂无历史数据</div><div v-for="item in history" :key="item.id" class="history-row"><div><strong>{{ item.survey_date }}</strong><SeverityBadge :severity="item.validation_findings?.some((finding) => finding.severity === 'ERROR') ? 'ERROR' : item.validation_findings?.length ? 'WARNING' : item.review_status==='approved' ? 'INFO' : 'WARNING'" /></div><dl><dt>胸径</dt><dd>{{ item.diameter_at_breast_height }} cm</dd><dt>树高</dt><dd>{{ item.tree_height }} m</dd><dt>枝下高</dt><dd>{{ item.crown_base_height ?? '—' }} m</dd><dt>冠幅</dt><dd>{{ item.crown_width ?? '—' }} m</dd></dl><div v-if="item.validation_findings?.length" class="history-findings"><div v-for="finding in item.validation_findings" :key="finding.rule_code + finding.field_name" :class="`history-finding ${finding.severity.toLowerCase()}`"><SeverityBadge :severity="finding.severity" /><span>{{ finding.message }}</span></div></div></div></section>
      </aside>
    </div>
    <el-dialog v-model="newTreeDialog" title="新增单木档案" width="min(520px,92vw)"><el-form label-position="top"><el-form-item label="单木号"><el-input v-model="newTree.tree_code" /></el-form-item><el-form-item label="树种"><el-input v-model="newTree.species_name" /></el-form-item><el-form-item label="树种代码"><el-input v-model="newTree.species_code" /></el-form-item><el-form-item label="挂牌号"><el-input v-model="newTree.tag_code" /></el-form-item></el-form><template #footer><el-button @click="newTreeDialog=false">取消</el-button><el-button type="primary" @click="createTree">创建并录入</el-button></template></el-dialog>
  </div>
</template>

<style scoped>
.entry-actions{display:flex;gap:10px}.context-bar{display:grid;grid-template-columns:1.1fr 1fr 1fr 100px 110px;gap:16px;align-items:end;padding:17px 20px;margin-bottom:20px}.context-bar label,.detail-grid label,.notes-field,.reason-field{display:grid;gap:7px;color:var(--muted);font-size:11px;font-weight:700}.tree-select{display:flex;gap:6px}.tree-select .el-select{flex:1}.counter{padding-left:14px;border-left:1px solid var(--line)}.counter span,.counter strong{display:block}.counter span{color:var(--muted);font-size:10px}.counter strong{margin-top:5px;font-size:24px}.counter.error strong{color:var(--error)}.counter.warning strong{color:var(--high-risk)}.entry-layout{display:grid;grid-template-columns:minmax(0,1fr) 390px;gap:20px}.entry-form{padding:24px}.record-title{display:flex;justify-content:space-between;align-items:end;margin-bottom:24px;padding-bottom:20px;border-bottom:1px solid var(--line)}.record-title>div span,.record-title>div strong,.record-title>div small{display:block}.record-title>div span{color:var(--muted);font-size:10px}.record-title>div strong{margin:3px 0;font-size:25px}.record-title>div small{color:var(--forest-700)}.record-title>label{display:grid;gap:6px;color:var(--muted);font-size:11px}.measure-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}.field-block{padding:13px;border:1px solid var(--line);border-radius:10px;transition:border-color .2s,background .2s}.field-block>label{display:flex;justify-content:space-between;margin-bottom:8px;font-size:13px;font-weight:700}.field-block>label span{color:var(--muted);font-size:10px;font-weight:400}.field-block :deep(.el-input-number){width:100%}.field-block.error{border-color:var(--error);background:#fffafa}.field-block.high-risk{border-color:var(--high-risk);background:#fffbf7}.field-block.warning{border-color:var(--warning);background:#fffef8}.field-block.info{border-color:var(--info)}.field-block :deep(.finding){margin:10px -4px -4px}.detail-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:18px}.reason-field{margin-top:18px;padding:14px;border:1px solid #f1c08d;background:#fff9f3;border-radius:10px}.notes-field{margin-top:18px}.side-column{display:grid;gap:20px;height:max-content}.findings-panel,.history-panel{padding:18px}.validating{color:var(--forest-700);font-size:11px}.all-clear{padding:28px;text-align:center;color:var(--muted);font-size:13px}.all-clear i{display:inline-block;width:8px;height:8px;margin-right:8px;border-radius:50%;background:#2f8b61}.findings-panel :deep(.finding)+:deep(.finding){margin-top:9px}.history-row{padding:14px 0;border-top:1px solid var(--line)}.history-row>div{display:flex;align-items:center;justify-content:space-between}.history-row dl{display:grid;grid-template-columns:50px 1fr 50px 1fr;margin:10px 0 0;font-size:12px}.history-row dt{color:var(--muted)}.history-row dd{margin:0;font-weight:700}@media(max-width:1200px){.context-bar{grid-template-columns:1fr 1fr 1fr}.counter{display:none}.entry-layout{grid-template-columns:1fr}.side-column{grid-template-columns:1fr 1fr}}@media(max-width:760px){.context-bar{grid-template-columns:1fr}.measure-grid,.detail-grid,.side-column{grid-template-columns:1fr}.record-title{align-items:flex-start;gap:16px;flex-direction:column}}
 .quick-toolbar{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:14px 18px;margin-bottom:14px;border-color:#cfe1d5;background:#f7fbf8}.quick-toolbar strong,.quick-toolbar span{display:block}.quick-toolbar strong{font-size:13px}.quick-toolbar span{margin-top:4px;color:var(--muted);font-size:11px}.quick-toolbar>div:last-child{display:flex;gap:8px}@media(max-width:760px){.quick-toolbar{align-items:flex-start;flex-direction:column}.quick-toolbar>div:last-child{width:100%}.quick-toolbar .el-button{flex:1}}
.crown-derived{border-style:dashed;background:#f7fbf8}.crown-derived small{display:block;margin-top:8px;color:var(--muted);font-size:10px}.crown-mode{margin-top:8px}
.history-row .history-findings{display:grid;gap:6px;margin-top:10px}.history-row .history-finding{display:flex;align-items:flex-start;justify-content:flex-start;gap:6px;padding:7px 8px;border-radius:6px;background:#fff9f3;color:#7b4b1e;font-size:10px;line-height:1.5}.history-row .history-finding.error{background:#fff2f0;color:#9b2c22}.history-row .history-finding.high_risk{background:#fff7ed;color:#9a5a12}
</style>
