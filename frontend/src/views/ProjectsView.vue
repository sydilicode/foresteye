<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { Plot, Project } from '@/types'

const loading = ref(true)
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const activeProject = ref<Project | null>(null)
const projectDialog = ref(false)
const plotDialog = ref(false)
const editingProjectId = ref('')
const editingPlotId = ref('')
const projectForm = reactive({ project_code: '', project_name: '', survey_type: '固定样地复测', organization: '', province: '', city: '', county: '', start_date: '', end_date: '' })
const plotForm = reactive({ plot_code: '', forest_farm: '', compartment: '', subcompartment: '', longitude: null as number | null, latitude: null as number | null, altitude: null as number | null, slope: null as number | null, aspect: '', slope_position: '', forest_origin: '天然林', dominant_species: '', plot_area: 600 as number | null, stand_age: null as number | null, canopy_density: null as number | null, survey_date: '' })
const plotAreaMu = computed(() => formatAreaMu(plotForm.plot_area))

async function loadProjects() {
  loading.value = true
  try {
    projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
    activeProject.value = projects.value[0] || null
    if (activeProject.value) await selectProject(activeProject.value)
    else plots.value = []
  } catch (reason) { ElMessage.error(errorMessage(reason)) } finally { loading.value = false }
}
async function selectProject(project: Project) {
  activeProject.value = project
  plots.value = (await api.get<ApiEnvelope<Plot[]>>(`/projects/${project.id}/plots`)).data.data
}
function openProjectDialog(project?: Project) {
  editingProjectId.value = project?.id || ''
  Object.assign(projectForm, { project_code: project?.project_code || '', project_name: project?.project_name || '', survey_type: project?.survey_type || '固定样地复测', organization: project?.organization || '', province: project?.province || '', city: project?.city || '', county: project?.county || '', start_date: project?.start_date?.slice(0, 10) || '', end_date: project?.end_date?.slice(0, 10) || '' })
  projectDialog.value = true
}
async function saveProject() {
  try {
    const payload = { ...projectForm, start_date: projectForm.start_date || null, end_date: projectForm.end_date || null }
    if (editingProjectId.value) await api.put(`/projects/${editingProjectId.value}`, payload)
    else await api.post('/projects', payload)
    projectDialog.value = false; ElMessage.success(editingProjectId.value ? '项目资料已更新' : '项目已创建'); await loadProjects()
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
}
function openPlotDialog(plot?: Plot) {
  editingPlotId.value = plot?.id || ''
  Object.assign(plotForm, { plot_code: plot?.plot_code || '', forest_farm: plot?.forest_farm || '', compartment: plot?.compartment || '', subcompartment: plot?.subcompartment || '', longitude: plot?.longitude == null ? null : Number(plot.longitude), latitude: plot?.latitude == null ? null : Number(plot.latitude), altitude: plot?.altitude == null ? null : Number(plot.altitude), slope: plot?.slope == null ? null : Number(plot.slope), aspect: plot?.aspect || '', slope_position: plot?.slope_position || '', forest_origin: plot?.forest_origin || '天然林', dominant_species: plot?.dominant_species || '', plot_area: plot?.plot_area == null ? null : Number(plot.plot_area), stand_age: plot?.stand_age == null ? null : Number(plot.stand_age), canopy_density: plot?.canopy_density == null ? null : Number(plot.canopy_density), survey_date: plot?.survey_date?.slice(0, 10) || '' })
  plotDialog.value = true
}
async function savePlot() {
  if (!activeProject.value) return
  try {
    const payload = { ...plotForm, survey_date: plotForm.survey_date || null }
    if (editingPlotId.value) await api.put(`/plots/${editingPlotId.value}`, payload)
    else await api.post(`/projects/${activeProject.value.id}/plots`, payload)
    plotDialog.value = false; ElMessage.success(editingPlotId.value ? '样地资料已更新' : '样地已创建'); await selectProject(activeProject.value)
  } catch (reason) { ElMessage.error(errorMessage(reason)) }
}
async function deleteProject(project: Project) {
  try {
    await ElMessageBox.confirm(`确定删除项目“${project.project_name}”吗？项目下的样地和单木将不再显示。`, '删除项目', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    await api.delete(`/projects/${project.id}`)
    ElMessage.success('项目已删除')
    await loadProjects()
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
async function deletePlot(plot: Plot) {
  try {
    await ElMessageBox.confirm(`确定删除样地“${plot.plot_code}”吗？`, '删除样地', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    await api.delete(`/plots/${plot.id}`)
    ElMessage.success('样地已删除')
    if (activeProject.value) await selectProject(activeProject.value)
  } catch (reason) { if (reason !== 'cancel') ElMessage.error(errorMessage(reason)) }
}
function formatDate(value?: string) { return value ? value.slice(0, 10) : '—' }
function formatAreaMu(value?: string | number | null) {
  const squareMeters = Number(value)
  return Number.isFinite(squareMeters) ? (squareMeters / 666.6666667).toFixed(4) : '—'
}
onMounted(loadProjects)
</script>

<template>
  <div class="page">
    <div class="page-heading"><div><p class="eyebrow">PROJECT DIRECTORY</p><h1>项目与样地</h1><p class="subtle">管理调查范围、样地属性和固定单木档案入口。</p></div><el-button type="primary" @click="openProjectDialog()">新建调查项目</el-button></div>
    <el-skeleton v-if="loading" :rows="6" animated />
    <div v-else class="project-layout">
      <section class="project-list surface">
        <div v-for="project in projects" :key="project.id" class="project-item" :class="{ active: activeProject?.id === project.id }" @click="selectProject(project)">
          <button class="project-main"><span>{{ project.project_code }}</span><strong>{{ project.project_name }}</strong><small>{{ [project.province, project.city, project.county].filter(Boolean).join(' · ') || '未设置区域' }}</small></button>
          <el-button link type="primary" class="project-edit" @click.stop="openProjectDialog(project)">编辑</el-button><el-button link type="danger" class="project-delete" @click.stop="deleteProject(project)">删除</el-button>
        </div>
        <div v-if="!projects.length" class="empty-state">还没有项目，请先创建。</div>
      </section>
      <section class="surface section-pad">
        <div class="section-title"><div><h2>{{ activeProject?.project_name || '选择项目' }}</h2><p v-if="activeProject" class="subtle">{{ activeProject.project_code }} · {{ activeProject.status }}</p></div><el-button v-if="activeProject" plain @click="openPlotDialog()">新增样地</el-button></div>
        <el-table v-if="plots.length" :data="plots" stripe>
          <el-table-column prop="plot_code" label="样地号" width="120" /><el-table-column prop="forest_farm" label="林场/林区" /><el-table-column prop="compartment" label="林班" width="90" /><el-table-column prop="subcompartment" label="小班" width="90" /><el-table-column prop="dominant_species" label="优势树种" /><el-table-column label="样地面积（㎡ / 亩）" width="155"><template #default="scope">{{ scope.row.plot_area ?? '—' }}㎡ / {{ formatAreaMu(scope.row.plot_area) }}亩</template></el-table-column><el-table-column label="调查日期" width="120"><template #default="scope">{{ formatDate(scope.row.survey_date) }}</template></el-table-column>
          <el-table-column label="操作" width="270" fixed="right"><template #default="scope"><el-button link type="primary" @click="openPlotDialog(scope.row)">编辑</el-button><el-button link type="primary" @click="$router.push({ path: '/entry', query: { project: activeProject?.id, plot: scope.row.id } })">快速录入</el-button><el-button link type="success" @click="$router.push({ path: '/data', query: { project: activeProject?.id, plot: scope.row.id } })">台账</el-button><el-button link type="danger" @click="deletePlot(scope.row)">删除</el-button></template></el-table-column>
        </el-table>
        <div v-else class="empty-state">当前项目尚未建立样地</div>
      </section>
    </div>
    <el-dialog v-model="projectDialog" :title="editingProjectId ? '编辑调查项目' : '新建调查项目'" width="min(660px, 92vw)"><el-form label-position="top"><div class="form-grid"><el-form-item label="项目编码"><el-input v-model="projectForm.project_code" /></el-form-item><el-form-item label="项目名称"><el-input v-model="projectForm.project_name" /></el-form-item><el-form-item label="调查类型"><el-input v-model="projectForm.survey_type" /></el-form-item><el-form-item label="组织单位"><el-input v-model="projectForm.organization" /></el-form-item><el-form-item label="省"><el-input v-model="projectForm.province" /></el-form-item><el-form-item label="市"><el-input v-model="projectForm.city" /></el-form-item><el-form-item label="县"><el-input v-model="projectForm.county" /></el-form-item><el-form-item label="开始日期"><el-date-picker v-model="projectForm.start_date" type="date" value-format="YYYY-MM-DD" /></el-form-item><el-form-item label="结束日期"><el-date-picker v-model="projectForm.end_date" type="date" value-format="YYYY-MM-DD" /></el-form-item></div></el-form><template #footer><el-button @click="projectDialog=false">取消</el-button><el-button type="primary" @click="saveProject">{{ editingProjectId ? '保存修改' : '创建项目' }}</el-button></template></el-dialog>
    <el-dialog v-model="plotDialog" :title="editingPlotId ? '编辑固定样地' : '新增固定样地'" width="min(720px, 94vw)"><el-form label-position="top"><div class="form-grid"><el-form-item label="样地号"><el-input v-model="plotForm.plot_code" /></el-form-item><el-form-item label="林场/林区"><el-input v-model="plotForm.forest_farm" /></el-form-item><el-form-item label="林班"><el-input v-model="plotForm.compartment" /></el-form-item><el-form-item label="小班"><el-input v-model="plotForm.subcompartment" /></el-form-item><el-form-item label="林分起源"><el-select v-model="plotForm.forest_origin"><el-option label="天然林" value="天然林"/><el-option label="人工林" value="人工林"/></el-select></el-form-item><el-form-item label="优势树种"><el-input v-model="plotForm.dominant_species" /></el-form-item><el-form-item label="样地面积（平方米）"><el-input-number v-model="plotForm.plot_area" :min="0" :precision="2" /><small class="unit-hint">折合 {{ plotAreaMu }} 亩（1亩 = 666.667㎡）</small></el-form-item><el-form-item label="调查日期"><el-date-picker v-model="plotForm.survey_date" type="date" value-format="YYYY-MM-DD" /></el-form-item><el-form-item label="经度"><el-input-number v-model="plotForm.longitude" :controls="false" :precision="7" /></el-form-item><el-form-item label="纬度"><el-input-number v-model="plotForm.latitude" :controls="false" :precision="7" /></el-form-item><el-form-item label="海拔（m）"><el-input-number v-model="plotForm.altitude" :controls="false" :precision="2" /></el-form-item><el-form-item label="坡度（°）"><el-input-number v-model="plotForm.slope" :controls="false" :precision="2" /></el-form-item><el-form-item label="坡向"><el-input v-model="plotForm.aspect" /></el-form-item><el-form-item label="坡位"><el-input v-model="plotForm.slope_position" /></el-form-item><el-form-item label="林龄（年）"><el-input-number v-model="plotForm.stand_age" :controls="false" :min="0" /></el-form-item><el-form-item label="郁闭度"><el-input-number v-model="plotForm.canopy_density" :controls="false" :min="0" :max="1" :precision="3" /></el-form-item></div></el-form><template #footer><el-button @click="plotDialog=false">取消</el-button><el-button type="primary" @click="savePlot">{{ editingPlotId ? '保存修改' : '创建样地' }}</el-button></template></el-dialog>
  </div>
</template>

<style scoped>
.project-layout{display:grid;grid-template-columns:310px minmax(0,1fr);gap:20px}.project-list{padding:8px;height:max-content}.project-item{display:flex;align-items:center;border-bottom:1px solid var(--line);border-radius:9px}.project-item:hover,.project-item.active{background:#eef4f0}.project-item.active{box-shadow:inset 3px 0 var(--forest-700)}.project-main{flex:1;display:block;padding:16px;text-align:left;border:0;background:transparent;cursor:pointer}.project-main span,.project-main strong,.project-main small{display:block}.project-main span{color:var(--forest-700);font-size:10px;font-weight:700;letter-spacing:.08em}.project-main strong{margin:6px 0;font-size:14px}.project-main small{color:var(--muted)}.project-edit,.project-delete{margin-right:4px}.project-delete{margin-right:10px}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}.form-grid :deep(.el-input-number),.form-grid :deep(.el-select),.form-grid :deep(.el-date-editor){width:100%}.unit-hint{display:block;margin-top:6px;color:var(--muted);font-size:11px}@media(max-width:900px){.project-layout{grid-template-columns:1fr}.project-list{display:flex;overflow:auto}.project-item{min-width:250px}.form-grid{grid-template-columns:1fr}}
</style>
