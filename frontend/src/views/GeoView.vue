<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Download, FolderOpened, Position, Upload } from '@element-plus/icons-vue'
import L, { type Map as LeafletMap, type TileLayer } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import proj4 from 'proj4'
import parseGeoraster from 'georaster'
import GeoRasterLayer from 'georaster-layer-for-leaflet'
import shp from 'shpjs'
import { api, errorMessage, type ApiEnvelope } from '@/api/client'
import type { GeoFile, Project } from '@/types'

// 常用国产坐标系定义：CGCS2000 高斯-克吕格 3 度带 / 6 度带（含带号与中央经线两种写法）
for (let i = 0; i <= 10; i++) {
  const lon3 = 75 + i * 3
  const lon6 = 75 + i * 6
  proj4.defs(`EPSG:${4513 + i}`, `+proj=tmerc +lat_0=0 +lon_0=${lon3} +k=1 +x_0=500000 +y_0=0 +a=6378137 +b=6356752.31414 +units=m +no_defs`)
  proj4.defs(`EPSG:${4524 + i}`, `+proj=tmerc +lat_0=0 +lon_0=${lon3} +k=1 +x_0=500000 +y_0=0 +a=6378137 +b=6356752.31414 +units=m +no_defs`)
  proj4.defs(`EPSG:${4534 + i}`, `+proj=tmerc +lat_0=0 +lon_0=${lon6} +k=1 +x_0=500000 +y_0=0 +a=6378137 +b=6356752.31414 +units=m +no_defs`)
}
proj4.defs('EPSG:4490', '+proj=longlat +a=6378137 +b=6356752.31414 +no_defs')
proj4.defs('EPSG:4600', '+proj=longlat +a=6378137 +b=6356752.31414 +no_defs')
proj4.defs('EPSG:32647', '+proj=utm +zone=47 +datum=WGS84 +units=m +no_defs')
proj4.defs('EPSG:32648', '+proj=utm +zone=48 +datum=WGS84 +units=m +no_defs')
proj4.defs('EPSG:2349', '+proj=tmerc +lat_0=0 +lon_0=117 +k=1 +x_0=500000 +y_0=0 +a=6378140 +b=6356755.288 +units=m +no_defs')
proj4.defs('EPSG:21411', '+proj=tmerc +lat_0=0 +lon_0=33 +k=1 +x_0=500000 +y_0=0 +a=6378140 +b=6356755.288 +units=m +no_defs')

interface LayerEntry {
  id: string
  name: string
  kind: 'raster' | 'vector' | 'preview'
  // 各地理库的 Layer 类型声明互不兼容（含 protected 成员），用运行时最小接口 + 使用点断言
  leafletLayer: { addTo: (map: LeafletMap) => unknown; removeFrom?: (map: LeafletMap) => unknown; getBounds?: () => L.LatLngBounds; setOpacity?: (v: number) => void; getElement?: () => HTMLElement | undefined; getContainer?: () => HTMLElement | undefined }
  crsLabel: string
  opacity: number
  brightness: number
  contrast: number
}

// 仅保留公开可用、带署名的底图服务；不代理、不缓存任何第三方瓦片。
// Esri 与 OSM 的使用须遵守各自服务条款与署名要求，生产部署请按需替换为自建或已授权底图服务。
const BASE_LAYERS: Record<string, { label: string; url: string; attribution: string; maxZoom: number }> = {
  esri: {
    label: '卫星',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> — Source: Esri, Maxar, Earthstar Geographics',
    maxZoom: 19,
  },
  esri_street: {
    label: '街道',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> — Source: Esri',
    maxZoom: 19,
  },
  esri_topo: {
    label: '地形',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> — Source: Esri',
    maxZoom: 19,
  },
  osm: {
    label: 'OSM',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  },
}

const QUICK_VIEWS = {
  demo_plot: { label: '示例样地', center: [30.2086, 110.5123] as [number, number], zoom: 15 },
  demo_green: { label: '示例绿地', center: [30.231, 110.548] as [number, number], zoom: 14 },
}

const projects = ref<Project[]>([])
const projectId = ref('')
const plots = ref<{ id: string; plot_code: string }[]>([])
const geoFiles = ref<GeoFile[]>([])
const uploading = ref(false)
const loadingFiles = ref(false)
const layers = ref<LayerEntry[]>([])
const activeLayerId = ref('')
const baseKind = ref<keyof typeof BASE_LAYERS>('esri')
const crsTip = ref('')
const mapEl = ref<HTMLDivElement | null>(null)
const uploadForm = reactive({ note: '', plotId: '' })

const gpu = ref({ webgl2: false, webgpu: false, renderer: '' })
type ToolMode = 'none' | 'point' | 'line' | 'polygon'
const activeTool = ref<ToolMode>('none')
const grid = reactive({ rows: 4, cols: 4 })
const gridReady = ref(false)

let map: LeafletMap | null = null
let baseLayer: TileLayer | null = null
let baseErrorShownAt = 0
let annotationLayer: L.LayerGroup | null = null
let draftPoints: L.LatLng[] = []
let draftLayer: L.Layer | null = null
let pointCounter = 0
let blockClicks = false

function onBaseTileError() {
  // 同一次切换只提示一次，避免刷屏
  if (Date.now() - baseErrorShownAt < 5000) return
  baseErrorShownAt = Date.now()
  ElMessage.warning('当前底图部分瓦片加载失败（可能是网络限制），请切换其他底图')
}

function fmtSize(size: number): string {
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(size / 1024))} KB`
}

function kindLabel(kind: string): string {
  if (kind === 'raster') return '栅格影像'
  if (kind === 'preview') return '预览图层'
  return '矢量'
}

function switchBase() {
  if (!map) return
  const conf = BASE_LAYERS[baseKind.value]
  if (baseLayer) map.removeLayer(baseLayer)
  const options: L.TileLayerOptions = { attribution: conf.attribution, maxZoom: conf.maxZoom }
  baseLayer = L.tileLayer(conf.url, options)
  baseLayer.on('tileerror', onBaseTileError)
  baseLayer.addTo(map)
  baseLayer.setZIndex(1)
}

// ---- GPU 能力检测与图层增强（滤镜由浏览器 GPU 合成） ----
function detectGpu() {
  try {
    const canvas = document.createElement('canvas')
    const gl = canvas.getContext('webgl2') ?? canvas.getContext('webgl')
    if (gl) {
      gpu.value.webgl2 = true
      const ext = gl.getExtension('WEBGL_debug_renderer_info')
      if (ext) gpu.value.renderer = String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) ?? '')
    }
    if ('gpu' in navigator) gpu.value.webgpu = true
  } catch {
    gpu.value.webgl2 = false
  }
}

function applyFilter(entry: LayerEntry) {
  const element = entry.leafletLayer.getElement?.() ?? entry.leafletLayer.getContainer?.()
  if (element) {
    // CSS filter 由浏览器 GPU 合成加速，实时调节大图亮度/对比度不卡顿
    element.style.filter = `brightness(${entry.brightness}%) contrast(${entry.contrast}%)`
  }
}

async function loadProjects() {
  projects.value = (await api.get<ApiEnvelope<Project[]>>('/projects')).data.data
  if (projects.value.length && !projectId.value) projectId.value = projects.value[0].id
}

async function loadFiles() {
  if (!projectId.value) {
    geoFiles.value = []
    return
  }
  loadingFiles.value = true
  try {
    geoFiles.value = (await api.get<ApiEnvelope<GeoFile[]>>(`/geo-files?project_id=${projectId.value}`)).data.data
  } finally {
    loadingFiles.value = false
  }
}

async function loadPlots() {
  plots.value = projectId.value
    ? (await api.get<ApiEnvelope<{ id: string; plot_code: string }[]>>(`/projects/${projectId.value}/plots`)).data.data
    : []
}

async function uploadFile(file: File) {
  const lower = file.name.toLowerCase()
  if (!lower.endsWith('.tif') && !lower.endsWith('.tiff') && !lower.endsWith('.zip')) {
    ElMessage.error('仅支持 .tif/.tiff 影像和打包 shapefile 的 .zip 压缩包')
    return
  }
  uploading.value = true
  try {
    const form = new FormData()
    form.append('project_id', projectId.value)
    form.append('note', uploadForm.note)
    if (uploadForm.plotId) form.append('plot_id', uploadForm.plotId)
    form.append('file', file)
    const created = (await api.post<ApiEnvelope<GeoFile>>('/geo-files', form, { timeout: 3600000 })).data.data
    ElMessage.success(`已上传：${created.original_filename}`)
    uploadForm.note = ''
    await loadFiles()
    await addLayer(created)
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    uploading.value = false
  }
}

function pickFile() {
  if (!projectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.tif,.tiff,.zip'
  input.onchange = () => {
    const file = input.files?.[0]
    if (file) void uploadFile(file)
  }
  input.click()
}

// 本地解析的栅格：近黑像素（无数据背景）自动设为透明，消除黑边
function rasterColorFn(georaster: { numberOfBands: number }) {
  return (values: Array<number | null>): string | null => {
    if (!values || values.every((v) => v == null || v <= 14)) return null
    const v = values.map((x) => Math.max(0, Math.min(255, Math.round(x ?? 0))))
    return georaster.numberOfBands >= 3 ? `rgb(${v[0]},${v[1]},${v[2]})` : `rgb(${v[0]},${v[0]},${v[0]})`
  }
}

// 本地打开：小尺寸影像直接在浏览器解析，不经服务器
async function openLocalFile(file: File) {
  const lower = file.name.toLowerCase()
  if (!lower.endsWith('.tif') && !lower.endsWith('.tiff')) {
    ElMessage.error('本地打开仅支持 .tif/.tiff 影像')
    return
  }
  if (file.size > 60 * 1024 * 1024) {
    ElMessage.warning('该影像超过本地解析上限（60 MB）。请使用右上角“上传影像/矢量”，系统会自动生成服务端预览叠加')
    return
  }
  try {
    const buffer = await file.arrayBuffer()
    const georaster = (await parseGeoraster(buffer)) as { projection: number | string | null; numberOfBands: number }
    const crsLabel = georaster.projection ? `EPSG:${georaster.projection}` : '未声明坐标系'
    const layer = new GeoRasterLayer({ georaster, opacity: 0.85, resolution: 256, pixelValuesToColorFn: rasterColorFn(georaster) }) as unknown as L.Layer
    if (!map) return
    layer.addTo(map)
    const entry: LayerEntry = { id: `local-${Date.now()}`, name: `${file.name}（本地）`, kind: 'raster', leafletLayer: layer, crsLabel, opacity: 0.85, brightness: 100, contrast: 100 }
    layers.value.push(entry)
    zoomTo(entry)
    crsTip.value = `本地影像已解析：${crsLabel}（未上传服务器）`
  } catch (error) {
    ElMessage.error(`本地解析失败：${errorMessage(error)}`)
  }
}

function pickLocalFile() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.tif,.tiff'
  input.onchange = () => {
    const file = input.files?.[0]
    if (file) void openLocalFile(file)
  }
  input.click()
}

function removeLayer(id: string) {
  if (!map) return
  const entry = layers.value.find((item) => item.id === id)
  if (!entry) return
  map.removeLayer(entry.leafletLayer as unknown as L.Layer)
  layers.value = layers.value.filter((item) => item.id !== id)
  if (activeLayerId.value === id) activeLayerId.value = ''
}

function zoomTo(entry: LayerEntry) {
  activeLayerId.value = entry.id
  const anyLayer = entry.leafletLayer as unknown as { getBounds?: () => L.LatLngBounds }
  if (anyLayer.getBounds) map?.fitBounds(anyLayer.getBounds().pad(0.15))
}

function updateOpacity(entry: LayerEntry) {
  const anyLayer = entry.leafletLayer as unknown as { setOpacity?: (v: number) => void }
  anyLayer.setOpacity?.(entry.opacity)
}

function looksProjected(sample: unknown): boolean {
  return typeof sample === 'number' && Math.abs(sample) > 361
}

function firstCoordSample(geojson: unknown): unknown {
  const features = (geojson as { features?: unknown[] }).features
  const geometry = (features?.[0] as { geometry?: { coordinates?: unknown } } | undefined)?.geometry
  let coord = geometry?.coordinates
  while (Array.isArray(coord) && Array.isArray(coord[0])) coord = coord[0]
  return Array.isArray(coord) ? coord[0] : coord
}

// 把投影坐标范围换算为经纬度范围：取 4 角 + 4 边中点的包络，避免单点换算误差
function projectedBoundsToLatLng(bounds: { xmin: number; ymin: number; xmax: number; ymax: number } | null, epsg: number | null): L.LatLngBounds | null {
  if (!bounds || epsg == null || epsg === 4326) {
    return bounds ? L.latLngBounds([bounds.ymin, bounds.xmin], [bounds.ymax, bounds.xmax]) : null
  }
  const src = proj4.defs(`EPSG:${epsg}`)
  if (!src) return null
  const toWgs84 = proj4(src as unknown as string, 'EPSG:4326')
  const lats: number[] = []
  const lngs: number[] = []
  for (let i = 0; i <= 4; i++) {
    const fx = i / 4
    for (let j = 0; j <= 4; j++) {
      const fy = j / 4
      const x = bounds.xmin + (bounds.xmax - bounds.xmin) * fx
      const y = bounds.ymin + (bounds.ymax - bounds.ymin) * fy
      const [lon, lat] = toWgs84.forward([x, y])
      if (Number.isFinite(lon) && Number.isFinite(lat)) {
        lats.push(lat)
        lngs.push(lon)
      }
    }
  }
  if (!lats.length) return null
  return L.latLngBounds([Math.min(...lats), Math.min(...lngs)], [Math.max(...lats), Math.max(...lngs)])
}

// 大尺寸影像：使用服务端生成的预览 JPEG + 地理配准做影像叠加，不把原始 GB 级文件读入浏览器
async function addPreviewLayer(geo: GeoFile) {
  if (!map) return
  const response = await api.get<Blob>(`/geo-files/${geo.id}/preview`, { responseType: 'blob', timeout: 300000 })
  const objectUrl = URL.createObjectURL(response.data)
  const bounds = geo.preview_bounds
  const latLngBounds = projectedBoundsToLatLng(bounds, geo.preview_epsg)
  if (!latLngBounds) throw new Error('预览缺少地理配准信息，无法定位')
  const layer = L.imageOverlay(objectUrl, latLngBounds, { opacity: 0.85 })
  layer.addTo(map)
  const entry: LayerEntry = {
    id: geo.id,
    name: geo.original_filename,
    kind: 'preview',
    leafletLayer: layer,
    crsLabel: geo.preview_epsg ? `EPSG:${geo.preview_epsg} · 服务端预览` : '服务端预览',
    opacity: 0.85,
    brightness: 100,
    contrast: 100,
  }
  applyFilter(entry)
  layers.value.push(entry)
  zoomTo(entry)
  crsTip.value = `大尺寸影像（${geo.image_width}×${geo.image_height}）已按服务端预览叠加；坐标系 EPSG:${geo.preview_epsg ?? '?'} 自动换算`
}

async function addLayer(geo: GeoFile) {
  if (!map) return
  crsTip.value = ''
  try {
    if (geo.kind === 'raster' && geo.preview_ready) {
      await addPreviewLayer(geo)
      return
    }
    if (geo.kind === 'raster' && geo.file_size > 60 * 1024 * 1024) {
      ElMessage.error('该影像过大且无法生成服务端预览（可能为压缩或分块格式）。请先在 GIS 软件中输出为未压缩 GeoTIFF 或 COG 后重新上传')
      return
    }
    const response = await api.get<ArrayBuffer>(`/geo-files/${geo.id}/download`, { responseType: 'arraybuffer', timeout: 600000 })
    const buffer = response.data
    if (geo.kind === 'raster') {
      const georaster = (await parseGeoraster(buffer)) as {
        projection: number | string | null
        numberOfBands: number
      }
      const crsLabel = georaster.projection ? `EPSG:${georaster.projection}` : '未声明坐标系'
      const layer = new GeoRasterLayer({ georaster, opacity: 0.85, resolution: 256, pixelValuesToColorFn: rasterColorFn(georaster) }) as unknown as L.Layer
      layer.addTo(map)
      const entry: LayerEntry = { id: geo.id, name: geo.original_filename, kind: 'raster', leafletLayer: layer, crsLabel, opacity: 0.85, brightness: 100, contrast: 100 }
      applyFilter(entry)
      layers.value.push(entry)
      zoomTo(entry)
      crsTip.value = `影像坐标系：${crsLabel}（已自动换算到底图经纬度）`
    } else {
      const geojson = await shp(buffer)
      if (looksProjected(firstCoordSample(geojson))) {
        crsTip.value = '矢量数据缺少 .prj 或仍是投影坐标（米），请把 .prj 一并打包后重新上传，否则位置会明显偏移'
      }
      const layer = L.geoJSON(geojson, {
        style: () => ({ color: '#226247', weight: 2, fillOpacity: 0.18 }),
        pointToLayer: (_f, latlng) => L.circleMarker(latlng, { radius: 6, color: '#174b36', fillOpacity: 0.8 }),
        onEachFeature: (feature, layerRef) => {
          const props = Object.entries(feature.properties ?? {})
            .slice(0, 12)
            .map(([key, value]) => `<b>${key}</b>: ${String(value)}`)
            .join('<br/>')
          if (props) layerRef.bindPopup(props)
        },
      })
      layer.addTo(map)
      const entry: LayerEntry = { id: geo.id, name: geo.original_filename, kind: 'vector', leafletLayer: layer, crsLabel: '经纬度（按 .prj 自动换算）', opacity: 1, brightness: 100, contrast: 100 }
      layers.value.push(entry)
      zoomTo(entry)
      if (!crsTip.value) crsTip.value = '矢量已按 .prj 自动换算到 WGS84 叠加'
    }
  } catch (error) {
    const detail = errorMessage(error)
    if (detail.toLowerCase().includes('projection') || detail.includes('EPSG')) {
      ElMessage.error('该影像使用的坐标系暂不支持在线叠加，请先在 GIS 软件中重投影为 CGCS2000 经纬度（EPSG:4490）或 WGS84')
    } else {
      ElMessage.error(`加载失败：${detail}`)
    }
  }
}

function clearAllLayers() {
  for (const entry of [...layers.value]) removeLayer(entry.id)
  crsTip.value = ''
}

async function onProjectChange() {
  clearAllLayers()
  await Promise.all([loadFiles(), loadPlots()])
}

async function openFile(geo: GeoFile) {
  if (layers.value.some((item) => item.id === geo.id)) {
    zoomTo(layers.value.find((item) => item.id === geo.id)!)
    return
  }
  await addLayer(geo)
}

async function deleteFile(geo: GeoFile) {
  try {
    await api.delete(`/geo-files/${geo.id}`)
    removeLayer(geo.id)
    await loadFiles()
    ElMessage.success('已删除')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

// ---- Geo 工作站功能融合：标注 / 测量 / 样方网格 ----
function setTool(tool: ToolMode) {
  activeTool.value = tool
  blockClicks = tool !== 'none'
  if (map) {
    map.getContainer().style.cursor = tool === 'none' ? '' : 'crosshair'
    ;(map as unknown as { doubleClickZoom: { enable: () => void; disable: () => void } }).doubleClickZoom[tool === 'none' ? 'enable' : 'disable']()
  }
  draftPoints = []
  if (draftLayer && map) {
    map.removeLayer(draftLayer)
    draftLayer = null
  }
}

function haversine(a: L.LatLng, b: L.LatLng): number {
  const R = 6371008.8
  const dLat = ((b.lat - a.lat) * Math.PI) / 180
  const dLon = ((b.lng - a.lng) * Math.PI) / 180
  const s = Math.sin(dLat / 2) ** 2 + Math.cos((a.lat * Math.PI) / 180) * Math.cos((b.lat * Math.PI) / 180) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(s))
}

function geodesicArea(points: L.LatLng[]): number {
  // 球面过剩法（与 Leaflet.GeometryUtil 同源的简化实现），结果为平方米
  const R = 6371008.8
  const rad = Math.PI / 180
  let area = 0
  const len = points.length
  if (len < 3) return 0
  for (let i = 0; i < len; i++) {
    const p1 = points[i]
    const p2 = points[(i + 1) % len]
    area += rad * (p2.lng - p1.lng) * (2 + Math.sin(p1.lat * rad) + Math.sin(p2.lat * rad))
  }
  area = (area * R * R) / 2
  return Math.abs(area)
}

function fmtDistance(meters: number): string {
  return meters >= 1000 ? `${(meters / 1000).toFixed(2)} km` : `${meters.toFixed(1)} m`
}

function fmtArea(sqms: number): string {
  return sqms >= 10000 ? `${(sqms / 10000).toFixed(2)} ha` : `${sqms.toFixed(0)} m²`
}

function handleMapClick(latlng: L.LatLng) {
  if (!map || !annotationLayer) return
  if (activeTool.value === 'point') {
    pointCounter += 1
    const marker = L.circleMarker(latlng, { radius: 7, color: '#174b36', fillColor: '#4fd694', fillOpacity: 0.95 })
    marker.bindTooltip(`标注点 ${pointCounter}`, { permanent: true, direction: 'top' })
    marker.addTo(annotationLayer)
    return
  }
  if (activeTool.value === 'line' || activeTool.value === 'polygon') {
    draftPoints.push(latlng)
    if (draftLayer) map.removeLayer(draftLayer)
    const positions = [...draftPoints]
    if (activeTool.value === 'polygon' && positions.length >= 3) {
      draftLayer = L.polygon(positions, { color: '#d96c18', weight: 2, fillOpacity: 0.12 }).addTo(map)
    } else {
      draftLayer = L.polyline(positions, { color: '#d96c18', weight: 3 }).addTo(map)
    }
    const running = activeTool.value === 'line' ? draftPoints.slice(1).reduce((sum, p, i) => sum + haversine(draftPoints[i], p), 0) : geodesicArea(draftPoints)
    draftLayer.bindTooltip(`${activeTool.value === 'line' ? '长度' : '面积'}：${activeTool.value === 'line' ? fmtDistance(running as number) : fmtArea(running as number)}（双击结束）`, { permanent: true })
  }
}

function finishMeasure() {
  if (!map || !annotationLayer) return
  if (activeTool.value === 'line' && draftPoints.length >= 2) {
    if (draftLayer) map.removeLayer(draftLayer)
    const total = draftPoints.slice(1).reduce((sum, p, i) => sum + haversine(draftPoints[i], p), 0)
    const line = L.polyline(draftPoints, { color: '#d96c18', weight: 3 }).addTo(annotationLayer)
    line.bindTooltip(`长度：${fmtDistance(total)}`, { permanent: true, direction: 'center' })
  } else if (activeTool.value === 'polygon' && draftPoints.length >= 3) {
    if (draftLayer) map.removeLayer(draftLayer)
    const area = geodesicArea(draftPoints)
    const polygon = L.polygon(draftPoints, { color: '#d96c18', weight: 2, fillOpacity: 0.12 }).addTo(annotationLayer)
    polygon.bindTooltip(`面积：${fmtArea(area)}`, { permanent: true, direction: 'center' })
  }
  draftPoints = []
  draftLayer = null
}

function clearAnnotations() {
  annotationLayer?.clearLayers()
  gridReady.value = false
  draftPoints = []
  if (map && draftLayer) {
    map.removeLayer(draftLayer)
    draftLayer = null
  }
}

// 样方网格与采样：对当前影像范围或当前视图范围生成行列网格，可导出 GeoJSON
function generateGrid() {
  if (!map || !annotationLayer) return
  const active = layers.value.find((item) => item.id === activeLayerId.value)
  const anyLayer = active?.leafletLayer as { getBounds?: () => L.LatLngBounds } | undefined
  const bounds = anyLayer?.getBounds?.() ?? map.getBounds().pad(-0.08)
  const rows = Math.max(1, Math.min(20, grid.rows))
  const cols = Math.max(1, Math.min(20, grid.cols))
  const sw = bounds.getSouthWest()
  const ne = bounds.getNorthEast()
  const dLat = (ne.lat - sw.lat) / rows
  const dLng = (ne.lng - sw.lng) / cols
  const features: Array<{ type: string; properties: Record<string, unknown>; geometry: { type: string; coordinates: number[][][] } }> = []
  let index = 0
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      index += 1
      const south = sw.lat + r * dLat
      const west = sw.lng + c * dLng
      const rect = L.latLngBounds([south, west], [south + dLat, west + dLng])
      L.rectangle(rect, { color: '#226247', weight: 1.5, fillOpacity: 0.06, dashArray: '4 3' })
        .bindTooltip(`Q-${String(index).padStart(2, '0')}`, { permanent: true, direction: 'center' })
        .addTo(annotationLayer)
      features.push({
        type: 'Feature',
        properties: { id: `Q-${String(index).padStart(2, '0')}`, row: r + 1, col: c + 1 },
        geometry: { type: 'Polygon', coordinates: [[
          [west, south], [west + dLng, south], [west + dLng, south + dLat], [west, south + dLat], [west, south],
        ]] },
      })
    }
  }
  gridReady.value = true
  crsTip.value = `已生成 ${rows}×${cols} 样方网格（基于${active ? '当前影像范围' : '当前视图'}），可导出 GeoJSON`
  ;(grid as unknown as { _features?: unknown })._features = features
}

function exportGridGeoJSON() {
  const features = (grid as unknown as { _features?: unknown[] })._features
  if (!features?.length) {
    ElMessage.warning('请先生成样方网格')
    return
  }
  const geojson = { type: 'FeatureCollection', features }
  const blob = new Blob([JSON.stringify(geojson, null, 2)], { type: 'application/geo+json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '样方网格.geojson'
  a.click()
  URL.revokeObjectURL(url)
  ElMessage.success('GeoJSON 已导出')
}

function flyTo(view: { center: [number, number]; zoom: number }) {
  map?.flyTo(view.center, view.zoom, { duration: 0.8 })
}

watch(baseKind, switchBase)
watch(projectId, () => void onProjectChange())

let clickHandler: (event: L.LeafletMouseEvent) => void
let dblHandler: () => void

onMounted(async () => {
  detectGpu()
  if (mapEl.value) {
    map = L.map(mapEl.value, { center: [38.2044, 102.8183], zoom: 14, preferCanvas: true })
    switchBase()
    L.control.scale({ imperial: false }).addTo(map)
    annotationLayer = L.layerGroup().addTo(map)
    clickHandler = (event: L.LeafletMouseEvent) => {
      if (blockClicks) handleMapClick(event.latlng)
    }
    dblHandler = () => finishMeasure()
    map.on('click', clickHandler)
    map.on('dblclick', dblHandler)
  }
  try {
    await loadProjects()
    await Promise.all([loadFiles(), loadPlots()])
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
})

onBeforeUnmount(() => {
  map?.off('click', clickHandler)
  map?.off('dblclick', dblHandler)
  map?.remove()
  map = null
})
</script>

<template>
  <div class="page geo-page">
    <div class="page-heading">
      <div>
        <p class="eyebrow">REMOTE SENSING</p>
        <h1>遥感影像</h1>
        <p class="subtle">叠加无人机 GeoTIFF 影像与 shapefile 矢量；GB 级大影像自动生成服务端预览叠加，自动换算 CGCS2000 / UTM 投影坐标系。</p>
      </div>
      <div class="heading-actions">
        <el-button :icon="FolderOpened" @click="pickLocalFile">本地打开</el-button>
        <el-button type="primary" :icon="Upload" :loading="uploading" @click="pickFile">上传影像/矢量</el-button>
      </div>
    </div>

    <div class="geo-layout">
      <aside class="surface section-pad geo-side">
        <div class="field-block">
          <label>项目</label>
          <el-select v-model="projectId" filterable placeholder="选择项目" style="width: 100%">
            <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="`${p.project_code} · ${p.project_name}`" />
          </el-select>
        </div>

        <div class="field-block">
          <label>底图 <el-tag size="small" effect="plain" class="gpu-tag">{{ gpu.webgl2 || gpu.webgpu ? `GPU 加速${gpu.renderer ? ' · ' + gpu.renderer.slice(0, 26) : ''}` : '软件渲染' }}</el-tag></label>
          <el-radio-group v-model="baseKind" size="small">
            <el-radio-button v-for="(conf, key) in BASE_LAYERS" :key="key" :value="key">{{ conf.label }}</el-radio-button>
          </el-radio-group>
          <p class="hint">卫星/街道/地形（Esri）与 OSM 底图，均由浏览器直接向官方服务请求；某底图加载失败时请切换其他底图</p>
        </div>

        <div class="field-block">
          <label>快速定位</label>
          <div class="quick-views">
            <el-button v-for="(view, key) in QUICK_VIEWS" :key="key" size="small" @click="flyTo(view)">{{ view.label }}</el-button>
          </div>
        </div>

        <div class="field-block">
          <label>测量与标注</label>
          <el-radio-group v-model="activeTool" size="small" @change="setTool(activeTool)">
            <el-radio-button value="none">浏览</el-radio-button>
            <el-radio-button value="point">标点</el-radio-button>
            <el-radio-button value="line">测距</el-radio-button>
            <el-radio-button value="polygon">测面积</el-radio-button>
          </el-radio-group>
          <p class="hint">{{ activeTool === 'point' ? '在地图上点击即放置标注点' : activeTool === 'line' ? '连续点击画线，双击结束并显示长度' : activeTool === 'polygon' ? '连续点击画多边形，双击结束并显示面积' : '选择工具后在地图上点击操作' }}</p>
          <el-button size="small" text type="danger" @click="clearAnnotations">清除全部标注与网格</el-button>
        </div>

        <div class="field-block">
          <label>样方网格与采样</label>
          <div class="grid-inputs">
            <span>行</span><el-input-number v-model="grid.rows" :min="1" :max="20" size="small" controls-position="right" />
            <span>列</span><el-input-number v-model="grid.cols" :min="1" :max="20" size="small" controls-position="right" />
          </div>
          <div class="grid-actions">
            <el-button size="small" type="primary" plain @click="generateGrid">生成网格</el-button>
            <el-button size="small" :icon="Download" :disabled="!gridReady" @click="exportGridGeoJSON">导出 GeoJSON</el-button>
          </div>
          <p class="hint">以当前影像范围（未加载影像时为当前视图）划分样方，编号后可导出供外业采样使用</p>
        </div>

        <div class="field-block">
          <label>上传备注（可选）</label>
          <el-input v-model="uploadForm.note" placeholder="例如：2026-09 示例样地 YL-01 正射" />
        </div>
        <div class="field-block">
          <label>关联样地（可选）</label>
          <el-select v-model="uploadForm.plotId" clearable placeholder="不关联" style="width: 100%">
            <el-option v-for="p in plots" :key="p.id" :value="p.id" :label="p.plot_code" />
          </el-select>
        </div>

        <div class="field-block">
          <label>文件列表</label>
          <div v-loading="loadingFiles" class="file-list">
            <div v-if="!geoFiles.length" class="empty-state small">本项目还没有影像或矢量文件</div>
            <div v-for="item in geoFiles" :key="item.id" class="file-row" :class="{ loaded: layers.some((l) => l.id === item.id) }">
              <div class="file-main" @click="openFile(item)">
                <strong :title="item.original_filename">{{ item.original_filename }}</strong>
                <small>{{ kindLabel(item.kind) }} · {{ fmtSize(item.file_size) }}<span v-if="item.note"> · {{ item.note }}</span></small>
              </div>
              <div class="file-actions">
                <el-button size="small" text type="primary" :icon="Position" @click="openFile(item)" />
                <el-button size="small" text type="danger" :icon="Delete" @click="deleteFile(item)" />
              </div>
            </div>
          </div>
        </div>
      </aside>

      <section class="geo-map-wrap">
        <div ref="mapEl" class="geo-map" />
        <div v-if="layers.length" class="layer-panel surface">
          <div class="layer-head">
            <strong>已加载图层（{{ layers.length }}）</strong>
            <el-button size="small" text @click="clearAllLayers">全部移除</el-button>
          </div>
          <div v-for="entry in layers" :key="entry.id" class="layer-row" :class="{ active: activeLayerId === entry.id }">
            <div class="layer-info" @click="zoomTo(entry)">
              <strong>{{ entry.name }}</strong>
              <small>{{ kindLabel(entry.kind) }} · {{ entry.crsLabel }}</small>
            </div>
            <template v-if="entry.kind !== 'vector'">
              <el-slider v-model="entry.opacity" :min="0.1" :max="1" :step="0.05" size="small" class="opacity-slider" tooltip="隐藏" @input="updateOpacity(entry)" />
              <el-dropdown trigger="click" popper-class="nav-dropdown">
                <el-button size="small" text>增强</el-button>
                <template #dropdown>
                  <div class="enhance-panel" @click.stop>
                    <span>亮度 {{ entry.brightness }}%</span>
                    <el-slider v-model="entry.brightness" :min="40" :max="200" :step="5" @input="applyFilter(entry)" />
                    <span>对比度 {{ entry.contrast }}%</span>
                    <el-slider v-model="entry.contrast" :min="40" :max="200" :step="5" @input="applyFilter(entry)" />
                    <el-button size="small" text @click="((entry.brightness = 100), (entry.contrast = 100), applyFilter(entry))">重置</el-button>
                  </div>
                </template>
              </el-dropdown>
            </template>
            <el-button size="small" text type="danger" :icon="Delete" @click="removeLayer(entry.id)" />
          </div>
        </div>
        <div v-if="crsTip" class="crs-tip">{{ crsTip }}</div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.geo-page { max-width: none; }
.heading-actions { display: flex; gap: 10px; }
.geo-layout { display: grid; grid-template-columns: 330px minmax(0, 1fr); gap: 18px; align-items: start; }
.geo-side { display: flex; flex-direction: column; gap: 16px; }
.field-block label { display: block; margin-bottom: 8px; font-size: 13px; font-weight: 700; }
.gpu-tag { margin-left: 8px; max-width: 220px; overflow: hidden; text-overflow: ellipsis; vertical-align: middle; }
.hint { margin: 8px 0 0; color: var(--muted); font-size: 11px; }
.quick-views { display: flex; gap: 8px; flex-wrap: wrap; }
.grid-inputs { display: grid; grid-template-columns: auto 1fr auto 1fr; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); }
.grid-actions { display: flex; gap: 8px; margin-top: 10px; }
.file-list { min-height: 120px; max-height: 260px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }
.file-row { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border: 1px solid var(--line); border-radius: 12px; background: rgba(255, 255, 255, .55); }
.file-row.loaded { border-color: rgba(34, 98, 71, .45); background: rgba(34, 98, 71, .08); }
.file-main { min-width: 0; flex: 1; cursor: pointer; }
.file-main strong { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.file-main small { display: block; margin-top: 3px; color: var(--muted); font-size: 11px; }
.file-actions { flex: 0 0 auto; display: flex; }

.geo-map-wrap { position: relative; }
.geo-map { height: min(72vh, 720px); border-radius: 22px; border: 1px solid var(--glass-border); box-shadow: var(--glass-shadow); overflow: hidden; background: #dfe9e1; }
.layer-panel { position: absolute; right: 14px; bottom: 26px; z-index: 500; width: min(380px, 90%); padding: 14px 16px; max-height: 300px; overflow-y: auto; }
.layer-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.layer-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--line); }
.layer-row:last-child { border-bottom: 0; }
.layer-row.active .layer-info strong { color: var(--forest-700); }
.layer-info { min-width: 0; flex: 1; cursor: pointer; }
.layer-info strong { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.layer-info small { display: block; margin-top: 2px; color: var(--muted); font-size: 11px; }
.opacity-slider { width: 80px; flex: 0 0 auto; }
.enhance-panel { padding: 12px 18px 16px; width: 220px; }
.enhance-panel span { display: block; margin: 6px 0 2px; font-size: 12px; color: var(--muted); }
.crs-tip { position: absolute; left: 50%; bottom: 26px; transform: translateX(-50%); z-index: 500; max-width: 70%; padding: 8px 16px; border-radius: 999px; background: rgba(255, 255, 255, .88); backdrop-filter: blur(14px); border: 1px solid var(--glass-border); box-shadow: var(--glass-shadow); font-size: 12px; color: var(--forest-800); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.empty-state.small { padding: 18px 10px; font-size: 12px; }

@media (max-width: 1000px) {
  .geo-layout { grid-template-columns: 1fr; }
  .geo-map { height: 60vh; }
}
</style>
