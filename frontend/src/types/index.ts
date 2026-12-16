export type Severity = 'INFO' | 'WARNING' | 'HIGH_RISK' | 'ERROR'

export interface User {
  id: string
  username: string
  real_name: string
  organization: string
  role: string
  role_name: string
}

export interface Project {
  id: string
  project_code: string
  project_name: string
  province: string
  city: string
  county: string
  survey_type?: string
  organization?: string
  start_date?: string | null
  end_date?: string | null
  status: string
  updated_at: string
}

export interface Plot {
  id: string
  project_id: string
  plot_code: string
  forest_farm: string
  compartment: string
  subcompartment: string
  dominant_species: string
  longitude?: string | number | null
  latitude?: string | number | null
  altitude?: string | number | null
  slope?: string | number | null
  aspect?: string
  slope_position?: string
  forest_origin?: string
  stand_age?: number | null
  canopy_density?: string | number | null
  plot_area?: string | number | null
  survey_date: string
}

export interface Observation {
  id: string
  survey_date?: string | null
  survey_date_precision?: 'year' | 'month' | 'day'
  diameter_at_breast_height?: string | number | null
  tree_height?: string | number | null
  crown_width?: string | number | null
  crown_width_east_west?: string | number | null
  crown_width_north_south?: string | number | null
  crown_base_height?: string | number | null
  stand_volume?: string | number | null
  tree_age?: number
  health_status?: string
  tree_status?: string
  harvest_status?: string
  disaster_type?: string
  disaster_degree?: string
  disaster_part?: string
  measurement_method?: string
  anomaly_reason?: string
  notes?: string
  extra_data?: Record<string, unknown>
  validation_findings?: Finding[]
  review_status: string
}

export interface Tree {
  id: string
  plot_id: string
  record_number?: string
  tree_code: string
  species_code: string
  species_name: string
  tag_code?: string
  position_x?: string | number | null
  position_y?: string | number | null
  first_survey_date?: string | null
  current_status: string
  extra_data?: Record<string, unknown>
  deleted_at?: string | null
  latest_observation?: Observation
}

export interface PlotMapObservation {
  id: string
  survey_date: string | null
  survey_date_precision?: 'year' | 'month' | 'day'
  diameter_at_breast_height?: string | number | null
  tree_height?: string | number | null
  crown_base_height?: string | number | null
  crown_width_east_west?: string | number | null
  crown_width_north_south?: string | number | null
  crown_width?: string | number | null
  tree_status?: string
}

export interface PlotMapPoint {
  tree_id: string
  record_number?: string
  tree_code: string
  species_code?: string
  species_name: string
  position_x: number
  position_y: number
  current_status: string
  observation?: PlotMapObservation | null
  diameter_history: PlotMapObservation[]
}

export interface PlotMapData {
  plot: Plot
  points: PlotMapPoint[]
  species: string[]
  missing_coordinate_trees: number
}

export interface Finding {
  passed: boolean
  severity: Severity
  rule_code: string
  field_name: string
  message: string
  current_value?: string
  historical_value?: string
  difference?: string
  suggested_value?: string
  suggestion?: string
  block_submission: boolean
  require_reason: boolean
}

export interface DashboardStats {
  project_count: number
  plot_count: number
  tree_count: number
  observation_count: number
  pending_error_count: number
  pending_high_risk_count: number
  pending_review_count: number
  month_entry_count: number
  pass_rate: number
  issue_ranking: Array<{ severity: Severity; count: number }>
  recent_imports: Array<{ id: string; status: string; total_rows: number; created_at: string }>
}

export interface ValidationIssue {
    id: string
    project_id: string
    plot_id?: string
    tree_id?: string
    field_name: string
  current_value?: string
  historical_value?: string
  severity: Severity
  issue_message: string
  suggestion: string
  suggested_value?: string
    status: string
    source_row_number?: number
    source_column_number?: number
    source_column_name?: string
    created_at: string
}

export interface ImportBatch {
  id: string
  project_id: string
  plot_id: string
  status: string
  total_rows: number
  success_rows: number
  warning_rows: number
  error_rows: number
  mapping: Record<string, string>
  created_at: string
}

export type RecognitionStatus =
  | 'queued'
  | 'processing'
  | 'ready'
  | 'provider_required'
  | 'failed'
  | 'converted'

export interface RecognitionTask {
  id: string
  project_id: string
  plot_id: string
  source_file_id: string
  import_batch_id?: string
  parser_type: string
  provider: string
  status: RecognitionStatus
  progress: number
  confidence?: string
  extracted_rows: Array<Record<string, unknown>>
  raw_result: Record<string, unknown>
  error_message: string
  created_at: string
  completed_at?: string
}

export type FormulaStatus = 'draft' | 'pending_review' | 'approved' | 'rejected' | 'retired'

export interface FormulaDefinition {
  id: string
  formula_code: string
  formula_name: string
  standard_number: string
  standard_version: string
  applicable_region: string[]
  applicable_species: string[]
  forest_origin: string
  formula_type: 'one_variable' | 'two_variable' | 'multi_variable'
  required_fields: string[]
  expression: string
  parameters: Record<string, string>
  dbh_min?: string
  dbh_max?: string
  height_min?: string
  height_max?: string
  effective_date?: string
  expiry_date?: string
  rounding_rule: 'none' | 'decimal_3' | 'decimal_4' | 'decimal_6'
  result_unit: 'm3'
  source_document: string
  review_status: FormulaStatus
  review_reason: string
  created_at: string
  updated_at: string
}

export interface FormulaCalculation {
  id: string
  observation_id: string
  formula_id: string
  formula_version: string
  input_values: Record<string, string>
  result: string
  result_unit: string
  applicability_warnings: string[]
  calculation_status: string
  calculated_at: string
}

export interface BasicCalculationField {
  key: string
  label: string
  unit: string
  type: 'number' | 'text'
  required: boolean
  default?: number | string
  help?: string
}

export interface BasicCalculationFormula {
  code: string
  name: string
  category: string
  formula: string
  explanation: string
  unit: string
  result_label: string
  required_fields: string[]
  data_mode: 'plot' | 'input'
  input_schema: BasicCalculationField[]
  source: string
  source_number: string
  source_url: string
  caveat: string
}

export interface BasicCalculationResult {
  formula: BasicCalculationFormula
  result: number | Record<string, number | string | null>
  result_unit: string
  result_label: string
  input_values: Record<string, unknown>
  filters?: { species_name?: string | null; tree_code?: string | null; survey_date_from?: string | null; survey_date_to?: string | null } | null
  observation_mode?: 'latest' | 'all' | null
  plot?: { id: string; plot_code: string; plot_area_sqm?: number | null } | null
  rows_used?: number | null
  rows_skipped: number
  skipped_reasons: Record<string, number>
  details: Record<string, unknown>
  warnings: string[]
}

export interface GeoFile {
  id: string
  project_id: string
  plot_id: string | null
  original_filename: string
  kind: 'raster' | 'vector'
  file_size: number
  note: string
  preview_ready: boolean
  preview_bounds: { xmin: number; ymin: number; xmax: number; ymax: number } | null
  preview_epsg: number | null
  image_width: number | null
  image_height: number | null
  created_at: string
  updated_at: string
}

export interface DroneFlight {
  id: string
  project_id: string
  plot_id: string | null
  flight_code: string
  flight_date: string | null
  drone_model: string
  sensor_type: string
  pilot: string
  weather: string
  takeoff_time: string
  landing_time: string
  duration_minutes: number | null
  altitude_m: number | null
  speed_ms: number | null
  gsd_cm: number | null
  forward_overlap_pct: number | null
  side_overlap_pct: number | null
  area_ha: number | null
  image_count: number | null
  route_point_count: number | null
  takeoff_longitude: number | null
  takeoff_latitude: number | null
  landing_longitude: number | null
  landing_latitude: number | null
  route_summary: string
  remarks: string
  geo_file_id: string | null
  created_at: string
  updated_at: string
}

export type DroneFlightInput = Partial<Omit<DroneFlight, 'id' | 'created_at' | 'updated_at'>> & { project_id: string }
