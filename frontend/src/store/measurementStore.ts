import { create } from 'zustand';
import type { Measurement, MeasurementCreate, ImageAnalysisResult } from '../types';
import { measurementService } from '../services';
import { offlineStorage, syncService } from '../services/offline';

interface MeasurementState {
  measurements: Measurement[];
  currentAnalysis: ImageAnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  total: number;
  page: number;
  pageSize: number;
  pendingCount: number;

  fetchMeasurements: (params?: {
    patient_id?: string;
    measurement_type?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    page_size?: number;
  }) => Promise<void>;

  analyzeImage: (file: File, containerType: string, markerSizeCm: number) => Promise<ImageAnalysisResult>;
  createMeasurement: (data: MeasurementCreate) => Promise<Measurement>;
  deleteMeasurement: (id: string) => Promise<void>;
  clearAnalysis: () => void;
  syncOffline: () => Promise<{ synced: number; failed: number }>;
  checkPendingCount: () => Promise<void>;
}

export const useMeasurementStore = create<MeasurementState>((set, get) => ({
  measurements: [],
  currentAnalysis: null,
  isLoading: false,
  error: null,
  total: 0,
  page: 1,
  pageSize: 20,
  pendingCount: 0,

  fetchMeasurements: async (params) => {
    set({ isLoading: true, error: null });
    try {
      const response = await measurementService.list(params || {});
      set({
        measurements: response.items,
        total: response.total,
        page: response.page,
        pageSize: response.page_size,
        isLoading: false,
      });
      
      // Cache for offline
      await offlineStorage.cacheMeasurements(response.items);
    } catch (error) {
      // Try to load from cache if offline
      const cached = await offlineStorage.getCachedMeasurements();
      if (cached.length > 0) {
        set({ measurements: cached, isLoading: false });
      } else {
        set({ error: 'Failed to fetch measurements', isLoading: false });
      }
    }
  },

  analyzeImage: async (file, containerType, markerSizeCm) => {
    set({ isLoading: true, error: null });
    try {
      const result = await measurementService.analyze(file, containerType, markerSizeCm);
      set({ currentAnalysis: result, isLoading: false });
      return result;
    } catch (error) {
      set({ error: 'Image analysis failed', isLoading: false });
      throw error;
    }
  },

  createMeasurement: async (data) => {
    set({ isLoading: true, error: null });
    try {
      const measurement = await measurementService.create(data);
      set((state) => ({
        measurements: [measurement, ...state.measurements],
        isLoading: false,
      }));
      return measurement;
    } catch {
      // Save for offline sync
      await offlineStorage.addPendingMeasurement(data);
      await get().checkPendingCount();
      set({ isLoading: false, error: 'Saved offline - will sync when connected' });
      throw new Error('Saved offline');
    }
  },

  deleteMeasurement: async (id) => {
    set({ isLoading: true, error: null });
    try {
      await measurementService.delete(id);
      set((state) => ({
        measurements: state.measurements.filter((m) => m.id !== id),
        isLoading: false,
      }));
    } catch {
      set({ error: 'Failed to delete measurement', isLoading: false });
    }
  },

  clearAnalysis: () => set({ currentAnalysis: null }),

  syncOffline: async () => {
    const result = await syncService.syncPendingMeasurements(measurementService.create);
    await get().checkPendingCount();
    await get().fetchMeasurements();
    return result;
  },

  checkPendingCount: async () => {
    const pending = await offlineStorage.getPendingMeasurements();
    set({ pendingCount: pending.length });
  },
}));
