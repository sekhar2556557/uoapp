import api from './api';
import type {
  User,
  LoginCredentials,
  SignupData,
  Token,
  Measurement,
  MeasurementCreate,
  ImageAnalysisResult,
  FluidBalance,
  ClinicalAlert,
  AlertStats,
  UserSettings,
  CreatinineRequest,
  CreatinineResult,
  ContainerType,
  ColorCode,
  PaginatedResponse,
  ChartData,
} from '../types';

// Auth
export const authService = {
  login: async (credentials: LoginCredentials): Promise<Token> => {
    const response = await api.post<Token>('/auth/login', credentials);
    return response.data;
  },

  signup: async (data: SignupData): Promise<User> => {
    const response = await api.post<User>('/auth/signup', data);
    return response.data;
  },

  logout: async (): Promise<void> => {
    await api.post('/auth/logout');
  },

  refresh: async (refreshToken: string): Promise<Token> => {
    const response = await api.post<Token>('/auth/refresh', { refresh_token: refreshToken });
    return response.data;
  },
};

// Users
export const userService = {
  getMe: async (): Promise<User> => {
    const response = await api.get<User>('/users/me');
    return response.data;
  },

  updateMe: async (data: Partial<User>): Promise<User> => {
    const response = await api.put<User>('/users/me', data);
    return response.data;
  },

  changePassword: async (currentPassword: string, newPassword: string): Promise<void> => {
    await api.post('/users/me/change-password', null, {
      params: { current_password: currentPassword, new_password: newPassword },
    });
  },
};

// Measurements
export const measurementService = {
  analyze: async (file: File, containerType: string, markerSizeCm: number): Promise<ImageAnalysisResult> => {
    const formData = new FormData();
    formData.append('file', file);
    const response = await api.post<ImageAnalysisResult>(
      `/measurements/analyze?container_type=${containerType}&marker_size_cm=${markerSizeCm}`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return response.data;
  },

  create: async (data: MeasurementCreate): Promise<Measurement> => {
    const response = await api.post<Measurement>('/measurements', data);
    return response.data;
  },

  list: async (params: {
    patient_id?: string;
    measurement_type?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<Measurement>> => {
    const response = await api.get<PaginatedResponse<Measurement>>('/measurements', { params });
    return response.data;
  },

  get: async (id: string): Promise<Measurement> => {
    const response = await api.get<Measurement>(`/measurements/${id}`);
    return response.data;
  },

  update: async (id: string, data: Partial<Measurement>): Promise<Measurement> => {
    const response = await api.put<Measurement>(`/measurements/${id}`, data);
    return response.data;
  },

  delete: async (id: string): Promise<void> => {
    await api.delete(`/measurements/${id}`);
  },
};

// Alerts
export const alertService = {
  list: async (params: {
    patient_id?: string;
    severity?: string;
    alert_type?: string;
    acknowledged?: boolean;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<ClinicalAlert>> => {
    const response = await api.get<PaginatedResponse<ClinicalAlert>>('/alerts', { params });
    return response.data;
  },

  getActive: async (patientId?: string): Promise<ClinicalAlert[]> => {
    const response = await api.get<ClinicalAlert[]>('/alerts/active', {
      params: patientId ? { patient_id: patientId } : undefined,
    });
    return response.data;
  },

  getStats: async (patientId?: string): Promise<AlertStats> => {
    const response = await api.get<AlertStats>('/alerts/stats', {
      params: patientId ? { patient_id: patientId } : undefined,
    });
    return response.data;
  },

  get: async (id: string): Promise<ClinicalAlert> => {
    const response = await api.get<ClinicalAlert>(`/alerts/${id}`);
    return response.data;
  },

  acknowledge: async (id: string): Promise<ClinicalAlert> => {
    const response = await api.post<ClinicalAlert>(`/alerts/${id}/acknowledge`);
    return response.data;
  },

  delete: async (id: string): Promise<void> => {
    await api.delete(`/alerts/${id}`);
  },
};

// Reports
export const reportService = {
  getFluidBalance: async (patientId: string, startDate?: string, endDate?: string): Promise<FluidBalance[]> => {
    const response = await api.get<FluidBalance[]>('/reports/fluid-balance', {
      params: { patient_id: patientId, start_date: startDate, end_date: endDate },
    });
    return response.data;
  },

  getFluidTrendChart: async (patientId: string, days?: number): Promise<ChartData> => {
    const response = await api.get<ChartData>('/reports/charts/fluid-trend', {
      params: { patient_id: patientId, days },
    });
    return response.data;
  },

  getMeasurementDistribution: async (patientId: string, days?: number) => {
    const response = await api.get('/reports/charts/measurement-distribution', {
      params: { patient_id: patientId, days },
    });
    return response.data;
  },

  getColorDistribution: async (patientId: string, days?: number) => {
    const response = await api.get('/reports/charts/color-distribution', {
      params: { patient_id: patientId, days },
    });
    return response.data;
  },

  generatePdf: async (patientId: string, startDate?: string, endDate?: string): Promise<Blob> => {
    const response = await api.post('/reports/pdf', null, {
      params: { patient_id: patientId, start_date: startDate, end_date: endDate },
      responseType: 'blob',
    });
    return response.data;
  },
};

// Settings
export const settingsService = {
  get: async (): Promise<UserSettings> => {
    const response = await api.get<UserSettings>('/settings');
    return response.data;
  },

  update: async (data: Partial<UserSettings>): Promise<UserSettings> => {
    const response = await api.put<UserSettings>('/settings', data);
    return response.data;
  },
};

// Utils
export const utilsService = {
  calculateCreatinine: async (data: CreatinineRequest): Promise<CreatinineResult> => {
    const response = await api.post<CreatinineResult>('/utils/creatinine', data);
    return response.data;
  },

  getArucoPdf: async (markerSizeCm: number, dpi: number, markerIds: string): Promise<Blob> => {
    const response = await api.get('/utils/aruco-pdf', {
      params: { marker_size_cm: markerSizeCm, dpi, marker_ids: markerIds },
      responseType: 'blob',
    });
    return response.data;
  },

  getContainerTypes: async (): Promise<{ container_types: ContainerType[] }> => {
    const response = await api.get('/utils/container-types');
    return response.data;
  },

  getColorCodes: async (): Promise<{ color_codes: ColorCode[] }> => {
    const response = await api.get('/utils/color-codes');
    return response.data;
  },
};

// Analytics
export const analyticsService = {
  getDashboard: async (params: {
    organization_id?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const response = await api.get('/analytics/dashboard', { params });
    return response.data;
  },

  getKPIs: async (startDate?: string, endDate?: string) => {
    const response = await api.get('/analytics/kpis', {
      params: { start_date: startDate, end_date: endDate },
    });
    return response.data;
  },

  getTrends: async (startDate?: string, endDate?: string) => {
    const response = await api.get('/analytics/trends', {
      params: { start_date: startDate, end_date: endDate },
    });
    return response.data;
  },

  comparePeriods: async (data: {
    period1_start: string;
    period1_end: string;
    period2_start: string;
    period2_end: string;
  }) => {
    const response = await api.post('/analytics/compare/periods', data);
    return response.data;
  },

  getPredictions: async (params: {
    model_type?: string;
    risk_level?: string;
    limit?: number;
  }) => {
    const response = await api.get('/analytics/predictions', { params });
    return response.data;
  },

  getPatientPredictions: async (patientId: string, modelType?: string) => {
    const response = await api.get(`/analytics/predictions/${patientId}`, {
      params: { model_type: modelType },
    });
    return response.data;
  },

  getStaffPerformance: async (startDate?: string, endDate?: string) => {
    const response = await api.get('/analytics/staff-performance', {
      params: { start_date: startDate, end_date: endDate },
    });
    return response.data;
  },

  getPatientSummary: async (patientId: string, days?: number) => {
    const response = await api.get(`/analytics/patient/${patientId}/summary`, {
      params: { days },
    });
    return response.data;
  },

  getRealTimeActivity: async (hours?: number) => {
    const response = await api.get('/analytics/real-time/activity', {
      params: { hours },
    });
    return response.data;
  },
};

// Exports
export const exportService = {
  exportExcel: async (data: {
    export_type: string;
    patient_id?: string;
    start_date?: string;
    end_date?: string;
    filters?: Record<string, unknown>;
  }): Promise<Blob> => {
    const response = await api.post('/exports/excel', data, { responseType: 'blob' });
    return response.data;
  },

  exportCSV: async (data: {
    export_type: string;
    patient_id?: string;
    start_date?: string;
    end_date?: string;
    filters?: Record<string, unknown>;
  }): Promise<Blob> => {
    const response = await api.post('/exports/csv', data, { responseType: 'blob' });
    return response.data;
  },

  exportFHIR: async (data: {
    resource_types?: string[];
    patient_id?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<Blob> => {
    const response = await api.post('/exports/fhir', data, { responseType: 'blob' });
    return response.data;
  },

  createAsyncExport: async (data: {
    export_type: string;
    format: string;
    patient_id?: string;
    start_date?: string;
    end_date?: string;
    email_on_complete?: boolean;
  }) => {
    const response = await api.post('/exports/async', data);
    return response.data;
  },

  getExportJobs: async (statusFilter?: string) => {
    const response = await api.get('/exports/jobs', {
      params: { status_filter: statusFilter },
    });
    return response.data;
  },

  getExportJob: async (jobId: string) => {
    const response = await api.get(`/exports/jobs/${jobId}`);
    return response.data;
  },

  downloadExport: async (jobId: string): Promise<Blob> => {
    const response = await api.get(`/exports/jobs/${jobId}/download`, {
      responseType: 'blob',
    });
    return response.data;
  },

  quickExportMeasurements: async (days: number, format: string, patientId?: string): Promise<Blob> => {
    const response = await api.get('/exports/quick/measurements', {
      params: { days, format, patient_id: patientId },
      responseType: 'blob',
    });
    return response.data;
  },
};

// Report Builder
export const reportBuilderService = {
  // Templates
  createTemplate: async (data: {
    name: string;
    description?: string;
    template_type?: string;
    template_config: Record<string, unknown>;
    is_public?: boolean;
  }) => {
    const response = await api.post('/report-builder/templates', data);
    return response.data;
  },

  listTemplates: async (params?: {
    template_type?: string;
    include_public?: boolean;
    include_system?: boolean;
  }) => {
    const response = await api.get('/report-builder/templates', { params });
    return response.data;
  },

  getTemplate: async (templateId: string) => {
    const response = await api.get(`/report-builder/templates/${templateId}`);
    return response.data;
  },

  updateTemplate: async (templateId: string, data: {
    name?: string;
    description?: string;
    template_config?: Record<string, unknown>;
    is_public?: boolean;
  }) => {
    const response = await api.put(`/report-builder/templates/${templateId}`, data);
    return response.data;
  },

  deleteTemplate: async (templateId: string) => {
    const response = await api.delete(`/report-builder/templates/${templateId}`);
    return response.data;
  },

  runTemplate: async (templateId: string, data: {
    parameters?: Record<string, unknown>;
    export_format?: string;
  }) => {
    const response = await api.post(`/report-builder/templates/${templateId}/run`, data);
    return response.data;
  },

  // Report Runs
  listReportRuns: async (params?: {
    status_filter?: string;
    template_id?: string;
    limit?: number;
  }) => {
    const response = await api.get('/report-builder/runs', { params });
    return response.data;
  },

  getReportRun: async (runId: string) => {
    const response = await api.get(`/report-builder/runs/${runId}`);
    return response.data;
  },

  downloadReport: async (runId: string): Promise<Blob> => {
    const response = await api.get(`/report-builder/runs/${runId}/download`, {
      responseType: 'blob',
    });
    return response.data;
  },

  // Scheduled Reports
  createScheduledReport: async (data: {
    template_id: string;
    name: string;
    schedule_cron: string;
    timezone?: string;
    recipients?: string[];
    parameters?: Record<string, unknown>;
    export_format?: string;
  }) => {
    const response = await api.post('/report-builder/scheduled', data);
    return response.data;
  },

  listScheduledReports: async (isActive?: boolean) => {
    const response = await api.get('/report-builder/scheduled', {
      params: { is_active: isActive },
    });
    return response.data;
  },

  updateScheduledReport: async (scheduledId: string, data: {
    name?: string;
    schedule_cron?: string;
    recipients?: string[];
    is_active?: boolean;
  }) => {
    const response = await api.put(`/report-builder/scheduled/${scheduledId}`, data);
    return response.data;
  },

  deleteScheduledReport: async (scheduledId: string) => {
    const response = await api.delete(`/report-builder/scheduled/${scheduledId}`);
    return response.data;
  },

  runScheduledReportNow: async (scheduledId: string) => {
    const response = await api.post(`/report-builder/scheduled/${scheduledId}/run`);
    return response.data;
  },

  getPresets: async () => {
    const response = await api.get('/report-builder/presets');
    return response.data;
  },
};
