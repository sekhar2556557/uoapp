import { openDB, DBSchema, IDBPDatabase } from 'idb';
import type { Measurement, MeasurementCreate } from '../types';

interface MaternaKareDB extends DBSchema {
  pendingMeasurements: {
    key: string;
    value: MeasurementCreate & { localId: string; createdAt: string };
  };
  cachedMeasurements: {
    key: string;
    value: Measurement;
  };
}

let dbPromise: Promise<IDBPDatabase<MaternaKareDB>> | null = null;

const getDB = () => {
  if (!dbPromise) {
    dbPromise = openDB<MaternaKareDB>('maternakare-offline', 1, {
      upgrade(db) {
        if (!db.objectStoreNames.contains('pendingMeasurements')) {
          db.createObjectStore('pendingMeasurements', { keyPath: 'localId' });
        }
        if (!db.objectStoreNames.contains('cachedMeasurements')) {
          db.createObjectStore('cachedMeasurements', { keyPath: 'id' });
        }
      },
    });
  }
  return dbPromise;
};

export const offlineStorage = {
  // Pending measurements (created while offline)
  addPendingMeasurement: async (measurement: MeasurementCreate): Promise<string> => {
    const db = await getDB();
    const localId = `pending-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
    await db.put('pendingMeasurements', {
      ...measurement,
      localId,
      createdAt: new Date().toISOString(),
    });
    return localId;
  },

  getPendingMeasurements: async () => {
    const db = await getDB();
    return db.getAll('pendingMeasurements');
  },

  removePendingMeasurement: async (localId: string) => {
    const db = await getDB();
    await db.delete('pendingMeasurements', localId);
  },

  clearPendingMeasurements: async () => {
    const db = await getDB();
    await db.clear('pendingMeasurements');
  },

  // Cached measurements (for offline viewing)
  cacheMeasurements: async (measurements: Measurement[]) => {
    const db = await getDB();
    const tx = db.transaction('cachedMeasurements', 'readwrite');
    await Promise.all(measurements.map((m) => tx.store.put(m)));
    await tx.done;
  },

  getCachedMeasurements: async (): Promise<Measurement[]> => {
    const db = await getDB();
    return db.getAll('cachedMeasurements');
  },

  clearCache: async () => {
    const db = await getDB();
    await db.clear('cachedMeasurements');
  },
};

export const syncService = {
  syncPendingMeasurements: async (
    createMeasurement: (data: MeasurementCreate) => Promise<Measurement>
  ): Promise<{ synced: number; failed: number }> => {
    const pending = await offlineStorage.getPendingMeasurements();
    let synced = 0;
    let failed = 0;

    for (const measurement of pending) {
      try {
        const { localId, createdAt, ...data } = measurement;
        await createMeasurement(data);
        await offlineStorage.removePendingMeasurement(localId);
        synced++;
      } catch {
        failed++;
      }
    }

    return { synced, failed };
  },
};
