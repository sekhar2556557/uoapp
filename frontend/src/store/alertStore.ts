import { create } from 'zustand';
import type { ClinicalAlert, AlertStats } from '../types';
import { alertService } from '../services';

interface AlertState {
  alerts: ClinicalAlert[];
  activeAlerts: ClinicalAlert[];
  stats: AlertStats | null;
  isLoading: boolean;
  error: string | null;
  total: number;
  page: number;

  fetchAlerts: (params?: {
    patient_id?: string;
    severity?: string;
    alert_type?: string;
    acknowledged?: boolean;
    page?: number;
  }) => Promise<void>;

  fetchActiveAlerts: (patientId?: string) => Promise<void>;
  fetchStats: (patientId?: string) => Promise<void>;
  acknowledgeAlert: (id: string) => Promise<void>;
  deleteAlert: (id: string) => Promise<void>;
}

export const useAlertStore = create<AlertState>((set, get) => ({
  alerts: [],
  activeAlerts: [],
  stats: null,
  isLoading: false,
  error: null,
  total: 0,
  page: 1,

  fetchAlerts: async (params) => {
    set({ isLoading: true, error: null });
    try {
      const response = await alertService.list(params || {});
      set({
        alerts: response.items,
        total: response.total,
        page: response.page,
        isLoading: false,
      });
    } catch {
      set({ error: 'Failed to fetch alerts', isLoading: false });
    }
  },

  fetchActiveAlerts: async (patientId) => {
    set({ isLoading: true, error: null });
    try {
      const alerts = await alertService.getActive(patientId);
      set({ activeAlerts: alerts, isLoading: false });
    } catch {
      set({ error: 'Failed to fetch active alerts', isLoading: false });
    }
  },

  fetchStats: async (patientId) => {
    try {
      const stats = await alertService.getStats(patientId);
      set({ stats });
    } catch {
      // Silent fail for stats
    }
  },

  acknowledgeAlert: async (id) => {
    set({ isLoading: true, error: null });
    try {
      await alertService.acknowledge(id);
      set((state) => ({
        alerts: state.alerts.map((a) =>
          a.id === id ? { ...a, acknowledged: true } : a
        ),
        activeAlerts: state.activeAlerts.filter((a) => a.id !== id),
        isLoading: false,
      }));
      await get().fetchStats();
    } catch {
      set({ error: 'Failed to acknowledge alert', isLoading: false });
    }
  },

  deleteAlert: async (id) => {
    set({ isLoading: true, error: null });
    try {
      await alertService.delete(id);
      set((state) => ({
        alerts: state.alerts.filter((a) => a.id !== id),
        activeAlerts: state.activeAlerts.filter((a) => a.id !== id),
        isLoading: false,
      }));
    } catch {
      set({ error: 'Failed to delete alert', isLoading: false });
    }
  },
}));
