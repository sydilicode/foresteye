<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Document, Edit, Plus, Position } from '@element-plus/icons-vue'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { DroneFlight, DroneFlightInput, GeoFile, Plot, Project } from '@/types'

const SENSOR_OPTIONS = ['可见光', '多光谱', '热成像', '烟感', '激光雷达', '高光谱']

const projects = ref<Project[]>([])
const plots = ref<Plot[]>([])
const geoFiles = ref<GeoFile[]>([])
const flights = ref<DroneFlight[]>([])
const projectId = ref('')
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref('')

const form = reactive<DroneFlightInput>({
  project_id: '',
  plot_id: null,
  flight_code: '',
  flight_date: null,
  drone_model: '',
  sensor_type: '可见光',
  pilot: '',
  weather: '',
  takeoff_time: '',
  landing_time: '',
  duration_minutes: null,
  altitude_m: null,
  speed_ms: null,
  gsd_cm: null,
  forward_overlap_pct: null,
  side_overlap_pct: null,
  area_ha: null,
  image_count: null,
  route_point_count: null,
  takeoff_longitude: null,
  takeoff_latitude: null,
  landing_longitude: null,
  landing_latitude: null,
  route_summary: '',
  remarks: '',
  geo_file_id: null,
})

const currentProject = computed(() => projects.value.find((p) => p.id === projectId.value))

function plotLabel(plotId: string | null): string {
  if (!plotId) return '—'
  const plot = plots.value.find((p) => p.id === plotId)
  return plot ? plot.plot_code : '—'
}

function geoLabel(geoFileId: string | null): string {
  if (!geoFileId) return '—'
  const file = geoFiles.value.find((f) => f.id === geoFileId)
  return file ? file.original_filename : '—'
}

async function loadProjects() {
  projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
  if (projects.value.length && !projectId.value) projectId.value = projects.value[0].id
}

async function loadFlights() {
  if (!projectId.value) {
    flights.value = []
    return
  }
  loading.value = true
  try {
    flights.value = (await api.get<ApiEnvelope<DroneFlight[]>>(`/drone-flights?project_id=${projectId.value}`)).data.data
  } finally {
    loading.value = false
  }
}

async function loadContext() {
  plots.value = projectId.value
    ? (await api.get<ApiEnvelope<Plot[]>>(`/projects/${projectId.value}/plots`)).data.data
    : []
  geoFiles.value = projectId.value
    ? (await api.get<ApiEnvelope<GeoFile[]>>(`/geo-files?project_id=${projectId.value}`)).data.data
    : []
}

function openCreate() {
  editingId.value = ''
  Object.assign(form, {
    project_id: projectId.value,
    plot_id: null,
    flight_code: `${currentProject.value?.project_code ?? ''}-${new Date().getFullYear()}-`,
    flight_date: new Date().toISOString().slice(0, 10),
    drone_model: '',
    sensor_type: '可见光',
    pilot: '',
    weather: '',
    takeoff_time: '',
    landing_time: '',
    duration_minutes: null,
    altitude_m: null,
    speed_ms: null,
    gsd_cm: null,
    forward_overlap_pct: null,
    side_overlap_pct: null,
    area_ha: null,
    image_count: null,
    route_point_count: null,
    takeoff_longitude: null,
    takeoff_latitude: null,
    landing_longitude: null,
    landing_latitude: null,
    route_summary: '',
    remarks: '',
    geo_file_id: null,
  })
  dialogVisible.value = true
}

function openEdit(flight: DroneFlight) {
  editingId.value = flight.id
  Object.assign(form, flight, { project_id: flight.project_id })
  dialogVisible.value = true
}

async function save() {
  if (!form.flight_code?.trim()) {
    ElMessage.warning('请填写航次编码')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await api.put(`/drone-flights/${editingId.value}`, form)
      ElMessage.success('航次已更新')
    } else {
      await api.post('/drone-flights', form)
      ElMessage.success('航次已登记')
    }
    dialogVisible.value = false
    await loadFlights()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    saving.value = false
  }
}

async function removeFlight(flight: DroneFlight) {
  await ElMessageBox.confirm(`确定删除航次「${flight.flight_code}」？删除后不可恢复。`, '删除确认', { type: 'warning' })
  try {
    await api.delete(`/drone-flights/${flight.id}`)
    await loadFlights()
    ElMessage.success('已删除')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

function showOnMap(flight: DroneFlight) {
  const lon = flight.takeoff_longitude
  const lat = flight.takeoff_latitude
  if (lon == null || lat == null) {
    ElMessage.info('该航次没有起降坐标，请编辑补充经纬度后即可定位')
    return
  }
  window.open(`https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=15/${lat}/${lon}`, '_blank')
}

const importing = ref(false)

// 批量导入《无人机数据集统计》式 Excel：按年分表、列名自动映射
function pickImportFile() {
  if (!projectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.xlsx,.xls'
  input.onchange = async () => {
    const file = input.files?.[0]
    input.value = ''
    if (!file) return
    importing.value = true
    try {
      const form = new FormData()
      form.append('project_id', projectId.value)
      form.append('file', file)
      const result = (await api.post<ApiEnvelope<{ created: number; skipped: number; skipped_reasons: string[] }>>('/drone-flights/import', form, { timeout: 300000 })).data.data
      if (result.created > 0) {
        ElMessage.success(`已导入 ${result.created} 个航次${result.skipped ? `，跳过 ${result.skipped} 条（重复或无效）` : ''}`)
      } else {
        ElMessage.warning(`未新增航次，跳过 ${result.skipped} 条（重复或无效）`)
      }
      await loadFlights()
    } catch (error) {
      ElMessage.error(errorMessage(error))
    } finally {
      importing.value = false
    }
  }
  input.click()
}

async function onProjectChange() {
  await Promise.all([loadFlights(), loadContext()])
}

onMounted(async () => {
  try {
    await loadProjects()
    await Promise.all([loadFlights(), loadContext()])
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
})
</script>

<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <p class="eyebrow">UAV FIELD LOG</p>
        <h1>无人机外业记录</h1>
        <p class="subtle">登记每次出外业的航线、飞行参数与传感器信息，可关联已上传的遥感影像。</p>
      </div>
      <el-button :icon="Document" :loading="importing" @click="pickImportFile">导入 Excel 台账</el-button>
      <el-button type="primary" :icon="Plus" @click="openCreate">登记航次</el-button>
    </div>

    <div class="filter-row surface section-pad">
      <div class="filter-item">
        <label>项目</label>
        <el-select v-model="projectId" filterable style="width: 280px" @change="onProjectChange">
          <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="`${p.project_code} · ${p.project_name}`" />
        </el-select>
      </div>
      <span class="subtle">{{ flights.length }} 个航次</span>
    </div>

    <section class="surface table-wrap">
      <el-table v-loading="loading" :data="flights" stripe>
        <el-table-column prop="flight_code" label="航次编码" min-width="150" fixed="left" show-overflow-tooltip />
        <el-table-column prop="flight_date" label="日期" width="105" />
        <el-table-column label="样地" width="90">
          <template #default="{ row }">{{ plotLabel(row.plot_id) }}</template>
        </el-table-column>
        <el-table-column prop="drone_model" label="机型" min-width="120" show-overflow-tooltip />
        <el-table-column label="传感器" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.sensor_type === '烟感' ? 'danger' : 'info'" effect="plain">{{ row.sensor_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="pilot" label="飞手" width="90" />
        <el-table-column label="航高/速度" width="110">
          <template #default="{ row }">{{ row.altitude_m != null ? `${row.altitude_m} m` : '—' }} / {{ row.speed_ms != null ? `${row.speed_ms} m/s` : '—' }}</template>
        </el-table-column>
        <el-table-column label="重叠率" width="100">
          <template #default="{ row }">{{ row.forward_overlap_pct != null ? `${row.forward_overlap_pct}/${row.side_overlap_pct}` : '—' }}</template>
        </el-table-column>
        <el-table-column label="GSD" width="80">
          <template #default="{ row }">{{ row.gsd_cm != null ? `${row.gsd_cm} cm` : '—' }}</template>
        </el-table-column>
        <el-table-column label="影像数" width="80">
          <template #default="{ row }">{{ row.image_count ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="关联影像" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ geoLabel(row.geo_file_id) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text type="primary" :icon="Position" @click="showOnMap(row)" />
            <el-button size="small" text type="primary" :icon="Edit" @click="openEdit(row)" />
            <el-button size="small" text type="danger" :icon="Delete" @click="removeFlight(row)" />
          </template>
        </el-table-column>
        <template #empty>
          <div class="empty-state">还没有航次记录，点击右上角「登记航次」开始</div>
        </template>
      </el-table>
    </section>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑航次' : '登记航次'" width="720px" top="4vh">
      <el-form label-width="96px" label-position="right">
        <p class="group-title">基本信息</p>
        <div class="form-grid">
          <el-form-item label="航次编码" required><el-input v-model="form.flight_code" placeholder="例如 LM001-2026-0901-01" /></el-form-item>
          <el-form-item label="日期"><el-date-picker v-model="form.flight_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" /></el-form-item>
          <el-form-item label="样地">
            <el-select v-model="form.plot_id" clearable style="width: 100%">
              <el-option v-for="p in plots" :key="p.id" :value="p.id" :label="p.plot_code" />
            </el-select>
          </el-form-item>
          <el-form-item label="机型"><el-input v-model="form.drone_model" placeholder="例如 DJI M350 RTK" /></el-form-item>
          <el-form-item label="传感器">
            <el-select v-model="form.sensor_type" style="width: 100%">
              <el-option v-for="s in SENSOR_OPTIONS" :key="s" :value="s" :label="s" />
            </el-select>
          </el-form-item>
          <el-form-item label="飞手"><el-input v-model="form.pilot" /></el-form-item>
          <el-form-item label="天气"><el-input v-model="form.weather" placeholder="例如 晴，微风 2 级" /></el-form-item>
        </div>

        <p class="group-title">航线与参数</p>
        <div class="form-grid">
          <el-form-item label="起飞时间"><el-input v-model="form.takeoff_time" placeholder="09:30" /></el-form-item>
          <el-form-item label="降落时间"><el-input v-model="form.landing_time" placeholder="10:05" /></el-form-item>
          <el-form-item label="时长(分钟)"><el-input-number v-model="form.duration_minutes" :min="0" :max="600" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="相对航高(m)"><el-input-number v-model="form.altitude_m" :min="0" :max="5000" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="速度(m/s)"><el-input-number v-model="form.speed_ms" :min="0" :max="30" :step="0.5" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="GSD(cm)"><el-input-number v-model="form.gsd_cm" :min="0" :max="100" :step="0.1" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="航向重叠(%)"><el-input-number v-model="form.forward_overlap_pct" :min="0" :max="100" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="旁向重叠(%)"><el-input-number v-model="form.side_overlap_pct" :min="0" :max="100" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="覆盖(ha)"><el-input-number v-model="form.area_ha" :min="0" :max="100000" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="影像数量"><el-input-number v-model="form.image_count" :min="0" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="航点数"><el-input-number v-model="form.route_point_count" :min="0" controls-position="right" style="width: 100%" /></el-form-item>
        </div>

        <p class="group-title">起降坐标（WGS84 经纬度）</p>
        <div class="form-grid">
          <el-form-item label="起飞经度"><el-input-number v-model="form.takeoff_longitude" :precision="6" :min="-180" :max="180" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="起飞纬度"><el-input-number v-model="form.takeoff_latitude" :precision="6" :min="-90" :max="90" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="降落经度"><el-input-number v-model="form.landing_longitude" :precision="6" :min="-180" :max="180" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="降落纬度"><el-input-number v-model="form.landing_latitude" :precision="6" :min="-90" :max="90" controls-position="right" style="width: 100%" /></el-form-item>
        </div>

        <el-form-item label="航线说明"><el-input v-model="form.route_summary" type="textarea" :rows="2" placeholder="例如：弓字形航线，东西向 6 条架次线，含两个旁向转弯点" /></el-form-item>
        <el-form-item label="关联影像">
          <el-select v-model="form.geo_file_id" clearable filterable style="width: 100%" placeholder="选择本项目已上传的影像/矢量">
            <el-option v-for="f in geoFiles" :key="f.id" :value="f.id" :label="f.original_filename" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remarks" type="textarea" :rows="2" placeholder="烟感发现情况、复飞原因等" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.filter-row { display: flex; align-items: center; gap: 22px; margin-bottom: 18px; padding: 16px 22px; }
.filter-item label { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 700; color: var(--muted); }
.table-wrap { padding: 8px; }
.group-title { margin: 14px 0 4px; padding-left: 9px; border-left: 3px solid var(--forest-700); color: var(--forest-800); font-size: 13px; font-weight: 700; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; column-gap: 12px; }
.form-grid :deep(.el-form-item) { margin-bottom: 12px; }
.form-grid :deep(.el-form-item__label) { font-size: 12px; }
@media (max-width: 900px) {
  .form-grid { grid-template-columns: 1fr 1fr; }
  .filter-row { flex-wrap: wrap; }
}
</style>
