<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Document, RefreshRight, UploadFilled } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { ImportBatch, Plot, Project, RecognitionStatus, RecognitionTask } from '@/types'

const router = useRouter()
const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const tasks = ref<RecognitionTask[]>([])
const projectId = ref('')
const plotId = ref('')
const selected = ref<RecognitionTask | null>(null)
const preview = ref<Array<Record<string, unknown>>>([])
const uploading = ref(false)
const retrying = ref(false)
const converting = ref(false)
const loading = ref(true)
const fileInput = ref<HTMLInputElement | null>(null)

const headers = computed(() => (preview.value[0] ? Object.keys(preview.value[0]) : []))
const confidence = computed(() => {
  if (!selected.value?.confidence) return '—'
  return `${Math.round(Number(selected.value.confidence) * 100)}%`
})

const statusMeta: Record<RecognitionStatus, { label: string; type: 'success' | 'warning' | 'danger' | 'info' | 'primary' }> = {
  queued: { label: '排队中', type: 'info' },
  processing: { label: '识别中', type: 'primary' },
  ready: { label: '可转换', type: 'success' },
  provider_required: { label: '需要识别服务', type: 'warning' },
  failed: { label: '识别失败', type: 'danger' },
  converted: { label: '已转入导入', type: 'info' },
}

function taskStatus(task: RecognitionTask) {
  return statusMeta[task.status] || { label: task.status, type: 'info' as const }
}

async function init() {
  loading.value = true
  try {
    const [projectResponse, taskResponse] = await Promise.all([
      api.get<ApiEnvelope<Project[]>>('/projects'),
      api.get<ApiEnvelope<RecognitionTask[]>>('/recognition-tasks'),
    ])
    projects.value = projectResponse.data.data
    tasks.value = taskResponse.data.data
    projectId.value = projects.value[0]?.id || ''
    await loadPlots()
    if (tasks.value[0]) await selectTask(tasks.value[0])
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    loading.value = false
  }
}

async function loadPlots() {
  plots.value = projectId.value
    ? (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data
    : []
  plotId.value = plots.value[0]?.id || ''
}

function openFilePicker() {
  if (!plotId.value || uploading.value) return
  fileInput.value?.click()
}

async function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !projectId.value || !plotId.value) return
  uploading.value = true
  try {
    const data = new FormData()
    data.append('project_id', projectId.value)
    data.append('plot_id', plotId.value)
    data.append('file', file)
    const task = (await api.post<ApiEnvelope<RecognitionTask>>('/recognition-tasks', data, { timeout: 75000 })).data.data
    tasks.value = [task, ...tasks.value.filter((item) => item.id !== task.id)]
    await selectTask(task)
    if (task.status === 'ready') ElMessage.success(`已识别 ${task.extracted_rows.length} 行候选数据`)
    else if (task.status === 'provider_required') ElMessage.warning('文件已安全保存，请配置 OCR 服务后重试')
    else ElMessage.error(task.error_message || '识别未完成')
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function selectTask(task: RecognitionTask) {
  selected.value = task
  preview.value = task.status === 'ready' || task.status === 'converted'
    ? (await api.get<ApiEnvelope<Array<Record<string, unknown>>>>(`/recognition-tasks/${task.id}/preview`)).data.data
    : []
}

async function retry() {
  if (!selected.value) return
  retrying.value = true
  try {
    const task = (await api.post<ApiEnvelope<RecognitionTask>>(`/recognition-tasks/${selected.value.id}/retry`)).data.data
    tasks.value = tasks.value.map((item) => (item.id === task.id ? task : item))
    await selectTask(task)
    if (task.status === 'ready') ElMessage.success('重新识别完成')
    else ElMessage.warning(task.error_message || '仍需要识别服务')
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    retrying.value = false
  }
}

async function toImport() {
  if (!selected.value) return
  converting.value = true
  try {
    const batch = (await api.post<ApiEnvelope<ImportBatch>>(`/recognition-tasks/${selected.value.id}/to-import`)).data.data
    ElMessage.success('识别结果已生成导入批次')
    await router.push({ name: 'imports', query: { batch: batch.id } })
  } catch (reason) {
    ElMessage.error(errorMessage(reason))
  } finally {
    converting.value = false
  }
}

onMounted(init)
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="page-heading">
      <div><p class="eyebrow">DOCUMENT RECOGNITION</p><h1>调查表智能识别</h1><p class="subtle">提取 PDF 与现场拍照表格，先预览候选数据，再进入字段映射和规则质检。</p></div>
    </div>

    <div class="recognition-layout">
      <aside class="surface task-panel">
        <div class="panel-title"><div><h2>最近任务</h2><small>最多显示 100 条</small></div><span>{{ tasks.length }}</span></div>
        <div v-if="!tasks.length" class="empty-state">上传第一份调查表后，任务会显示在这里</div>
        <button v-for="task in tasks" :key="task.id" class="task-item" :class="{ active: selected?.id === task.id }" @click="selectTask(task)">
          <el-icon><Document /></el-icon>
          <span><strong>{{ task.id.slice(0, 8).toUpperCase() }}</strong><small>{{ new Date(task.created_at).toLocaleString('zh-CN') }}</small></span>
          <el-tag :type="taskStatus(task).type" effect="plain" size="small">{{ taskStatus(task).label }}</el-tag>
        </button>
      </aside>

      <main class="workspace">
        <section class="surface upload-card">
          <div class="upload-context">
            <label>目标项目<el-select v-model="projectId" @change="loadPlots"><el-option v-for="item in projects" :key="item.id" :label="item.project_name" :value="item.id" /></el-select></label>
            <label>目标样地<el-select v-model="plotId"><el-option v-for="item in plots" :key="item.id" :label="`${item.plot_code} · ${item.forest_farm}`" :value="item.id" /></el-select></label>
          </div>
          <div class="compact-dropzone" :class="{ disabled: !plotId || uploading }" role="button" tabindex="0" @click="openFilePicker" @keydown.enter.prevent="openFilePicker" @keydown.space.prevent="openFilePicker">
            <el-icon><UploadFilled /></el-icon>
            <span><strong>{{ uploading ? '正在分析文件' : '选择 PDF 或调查表照片' }}</strong><small>支持 PDF / PNG / JPG / WebP，最大 20 MB</small></span>
            <el-button type="primary" :loading="uploading" :disabled="!plotId || uploading" @click.stop="openFilePicker">选择文件</el-button>
            <input ref="fileInput" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" :disabled="!plotId || uploading" @change="chooseFile" @click.stop />
          </div>
        </section>

        <section v-if="selected" class="surface result-card">
          <div class="result-head">
            <div><p class="eyebrow">TASK {{ selected.id.slice(0, 8).toUpperCase() }}</p><h2>识别结果</h2></div>
            <div class="result-actions">
              <el-button v-if="['provider_required','failed'].includes(selected.status)" :loading="retrying" @click="retry"><el-icon><RefreshRight /></el-icon>重新识别</el-button>
              <el-button v-if="selected.status === 'converted' && selected.import_batch_id" @click="router.push({name:'imports',query:{batch:selected.import_batch_id}})">查看导入批次</el-button>
              <el-button v-if="selected.status === 'ready'" type="primary" :loading="converting" @click="toImport">转入字段映射</el-button>
            </div>
          </div>

          <el-alert v-if="selected.status === 'provider_required'" type="warning" :closable="false" show-icon title="该文件需要 OCR 识别服务" description="原文件和任务已保存。管理员配置 FORESTRY_OCR_SERVICE_URL 后，点击“重新识别”即可继续。" />
          <el-alert v-else-if="selected.status === 'failed'" type="error" :closable="false" show-icon title="识别未完成" :description="selected.error_message" />

          <div class="metrics">
            <div><span>任务状态</span><strong><el-tag :type="taskStatus(selected).type" effect="plain">{{ taskStatus(selected).label }}</el-tag></strong></div>
            <div><span>识别方式</span><strong>{{ selected.parser_type === 'pdf_text' ? 'PDF 文本解析' : selected.provider === 'http_ocr' ? '外部 OCR' : '等待 OCR' }}</strong></div>
            <div><span>平均置信度</span><strong>{{ confidence }}</strong></div>
            <div><span>候选数据</span><strong>{{ selected.extracted_rows.length }} 行</strong></div>
          </div>

          <div class="preview-head"><div><h3>原始识别预览</h3><p>此处仅展示候选值，转入后仍需确认字段映射并执行规则质检。</p></div><span>前 100 行</span></div>
          <el-table v-if="preview.length" :data="preview" height="390" stripe border>
            <el-table-column type="index" label="行" width="56" fixed />
            <el-table-column v-for="header in headers" :key="header" :prop="header" :label="header" min-width="120" show-overflow-tooltip />
          </el-table>
          <div v-else class="preview-empty"><Document /><strong>暂无可预览的结构化数据</strong><span>文本型 PDF 可由本机解析；扫描件与照片需要配置 OCR 服务。</span></div>
        </section>

        <section v-else class="surface result-placeholder"><Document /><h2>选择或创建识别任务</h2><p>结果、置信度和结构化表格将在这里展示。</p></section>
      </main>
    </div>
  </div>
</template>

<style scoped>
.recognition-layout{display:grid;grid-template-columns:290px minmax(0,1fr);gap:20px;align-items:start}.task-panel{position:sticky;top:84px;max-height:calc(100dvh - 104px);overflow:auto;padding:12px}.panel-title{display:flex;align-items:center;justify-content:space-between;padding:10px 8px 16px}.panel-title h2{margin:0;font-size:15px}.panel-title small{color:var(--muted)}.panel-title>span{display:grid;place-items:center;width:30px;height:30px;color:var(--forest-800);background:var(--forest-100);border-radius:50%;font-weight:800}.task-item{display:grid;grid-template-columns:32px minmax(0,1fr) auto;align-items:center;gap:9px;width:100%;padding:12px 9px;text-align:left;border:0;border-top:1px solid var(--line);background:transparent;cursor:pointer}.task-item:hover,.task-item.active{background:#f1f6f2}.task-item.active{box-shadow:inset 3px 0 var(--forest-700)}.task-item>.el-icon{color:var(--forest-700);font-size:19px}.task-item span strong,.task-item span small{display:block}.task-item span strong{font-size:12px}.task-item span small{margin-top:3px;color:var(--muted);font-size:9px}.workspace{display:grid;gap:20px}.upload-card,.result-card{padding:22px}.upload-context{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}.upload-context label{display:grid;gap:6px;color:var(--muted);font-size:11px}.compact-dropzone{position:relative;display:grid;grid-template-columns:46px minmax(0,1fr) auto;align-items:center;gap:14px;padding:18px;border:1px dashed #91a99a;border-radius:12px;background:#f8faf8;cursor:pointer}.compact-dropzone:hover{border-color:var(--forest-700);background:#f1f6f2}.compact-dropzone.disabled{opacity:.55;cursor:not-allowed}.compact-dropzone>.el-icon{font-size:30px;color:var(--forest-700)}.compact-dropzone span strong,.compact-dropzone span small{display:block}.compact-dropzone span small{margin-top:5px;color:var(--muted)}.compact-dropzone input{position:absolute;width:1px;height:1px;opacity:0}.result-head,.preview-head{display:flex;align-items:center;justify-content:space-between;gap:16px}.result-head{margin-bottom:18px}.result-head h2,.preview-head h3{margin:0}.result-actions{display:flex;gap:8px}.metrics{display:grid;grid-template-columns:repeat(4,1fr);margin:20px 0;border:1px solid var(--line);border-radius:10px}.metrics>div{padding:15px;border-right:1px solid var(--line)}.metrics>div:last-child{border-right:0}.metrics span,.metrics strong{display:block}.metrics span{margin-bottom:7px;color:var(--muted);font-size:10px}.metrics strong{font-size:14px}.preview-head{margin:22px 0 12px}.preview-head p{margin:5px 0 0;color:var(--muted);font-size:11px}.preview-head>span{color:var(--muted);font-size:10px}.preview-empty,.result-placeholder{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}.preview-empty{height:300px;color:var(--muted);background:#fafbfa;border:1px dashed var(--line);border-radius:10px}.preview-empty svg,.result-placeholder>svg{width:42px;margin-bottom:14px;color:#8da397}.preview-empty strong{color:var(--ink)}.preview-empty span{margin-top:7px;font-size:11px}.result-placeholder{min-height:470px;padding:30px;color:var(--muted)}.result-placeholder h2{margin:8px 0}.result-placeholder p{margin:0}.result-placeholder>svg{width:54px}@media(max-width:1050px){.recognition-layout{grid-template-columns:1fr}.task-panel{position:static;max-height:280px}.metrics{grid-template-columns:1fr 1fr}.metrics>div:nth-child(2){border-right:0}.metrics>div:nth-child(-n+2){border-bottom:1px solid var(--line)}}@media(max-width:650px){.upload-context,.metrics{grid-template-columns:1fr}.compact-dropzone{grid-template-columns:38px minmax(0,1fr)}.compact-dropzone .el-button{grid-column:1/-1}.metrics>div{border-right:0;border-bottom:1px solid var(--line)}.metrics>div:last-child{border-bottom:0}.result-head,.preview-head{align-items:flex-start;flex-direction:column}.result-actions{width:100%;flex-wrap:wrap}}
</style>
