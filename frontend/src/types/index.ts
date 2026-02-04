export interface User {
  id: string;
  email: string;
  full_name: string | null;
  organization: string | null;
  role: 'nurse' | 'doctor' | 'admin';
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface SignupData {
  email: string;
  password: string;
  full_name?: string;
  organization?: string;
  role?: string;
}

export interface Token {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Measurement {
  id: string;
  user_id: string;
  patient_id: string;
  measurement_type: 'urine_output' | 'fluid_input';
  volume_ml: number;
  color_code: string | null;
  container_type: string | null;
  image_path: string | null;
  confidence_score: number | null;
  aruco_calibrated: boolean;
  notes: string | null;
  measured_at: string;
  created_at: string;
}

export interface MeasurementCreate {
  patient_id: string;
  measurement_type: 'urine_output' | 'fluid_input';
  volume_ml: number;
  color_code?: string;
  container_type?: string;
  image_path?: string;
  confidence_score?: number;
  aruco_calibrated?: boolean;
  notes?: string;
  measured_at?: string;
}

export interface ImageAnalysisResult {
  color_code: string;
  color_description: string;
  estimated_volume_ml: number | null;
  confidence_score: number;
  aruco_detected: boolean;
  hydration_status: string;
  recommendations: string[];
  image_path: string | null;
}

export interface FluidBalance {
  id: string;
  user_id: string;
  patient_id: string;
  date: string;
  total_input_ml: number;
  total_output_ml: number;
  balance_ml: number;
  created_at: string;
}

export interface ClinicalAlert {
  id: string;
  user_id: string;
  patient_id: string;
  alert_type: string;
  severity: 'green' | 'amber' | 'red';
  message: string;
  recommendation: string | null;
  acknowledged: boolean;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  created_at: string;
}

export interface AlertStats {
  total_alerts: number;
  unacknowledged: number;
  green_count: number;
  amber_count: number;
  red_count: number;
  by_type: Record<string, number>;
}

export interface UserSettings {
  id: string;
  user_id: string;
  default_container_type: string;
  alert_preferences: {
    email_notifications: boolean;
    push_notifications: boolean;
    alert_sound: boolean;
    amber_alerts: boolean;
    red_alerts: boolean;
  };
  display_preferences: {
    theme: string;
    language: string;
    units: string;
    date_format: string;
    dashboard_layout: string;
  };
  created_at: string;
  updated_at: string;
}

export interface CreatinineRequest {
  age: number;
  weight_kg: number;
  serum_creatinine: number;
  is_female: boolean;
  is_african_american: boolean;
}

export interface CreatinineResult {
  egfr: number;
  egfr_stage: string;
  interpretation: string;
  recommendations: string[];
}

export interface ContainerType {
  id: string;
  name: string;
  typical_volume_ml: number;
}

export interface ColorCode {
  id: string;
  name: string;
  hex: string;
  hydration: string;
  description: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface ChartData {
  labels: string[];
  datasets: {
    label: string;
    data: number[];
    borderColor?: string;
    backgroundColor?: string;
  }[];
}
