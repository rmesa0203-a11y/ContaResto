import { useState, useEffect, useCallback, useRef } from 'react';
import { offlineDb, LocalSyncQueueItem } from './offlineDb';
import { supabase } from '../lib/supabase';

export interface OfflineSyncStatus {
  isOnline: boolean;
  isSyncing: boolean;
  pendingCount: number;
  lastSyncTime: string | null;
  statusText: string;
}

export function useOfflineSync() {
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [isSyncing, setIsSyncing] = useState<boolean>(false);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [lastSyncTime, setLastSyncTime] = useState<string | null>(() => {
    if (typeof localStorage !== 'undefined') {
      return localStorage.getItem('bistro_last_sync_time');
    }
    return null;
  });

  const syncLockRef = useRef<boolean>(false);

  // 1. Refresh pending count from local IndexedDB & LocalStorage stores
  const refreshPendingCount = useCallback(async () => {
    try {
      let count = 0;
      if (typeof window !== 'undefined' && (window as any).__CONTA_GET_PENDING_SALES__) {
        count = (window as any).__CONTA_GET_PENDING_SALES__().length;
      } else {
        const idbCount = await offlineDb.getPendingCount();
        const rawPending = typeof localStorage !== 'undefined'
          ? (localStorage.getItem('contaresto_pending_sales') || localStorage.getItem('bistro_sync_queue') || '[]')
          : '[]';
        let localCount = 0;
        try {
          const parsed = JSON.parse(rawPending);
          if (Array.isArray(parsed)) localCount = parsed.length;
        } catch {}
        count = Math.max(idbCount, localCount);
      }
      setPendingCount(count);
    } catch (e) {
      console.warn('[useOfflineSync] Error reading pending count:', e);
    }
  }, []);

  // 2. Process all pending items in sync_queue to Supabase in batches
  const syncPendingQueue = useCallback(async () => {
    if (syncLockRef.current) return;
    if (typeof navigator !== 'undefined' && !navigator.onLine) return;

    syncLockRef.current = true;
    setIsSyncing(true);

    try {
      // 1. Flush unified pending sales first
      if (typeof window !== 'undefined' && (window as any).__CONTA_SYNC_PENDING_SALES__) {
        try {
          await (window as any).__CONTA_SYNC_PENDING_SALES__();
        } catch (syncErr) {
          console.warn('[useOfflineSync] Error in __CONTA_SYNC_PENDING_SALES__:', syncErr);
        }
      }

      const queue = await offlineDb.getQueue();
      if (!queue || queue.length === 0) {
        setPendingCount(0);
        return;
      }

      // Detección de base de datos reiniciada:
      // Si el servidor responde que no hay registros remotos pero la cola local contiene ventas con timestamps pasados de días anteriores,
      // o si se activó el modo limpio, descartar transacciones huérfanas para evitar re-subir datos viejos a Supabase.
      try {
        const isCleanMode = typeof localStorage !== 'undefined' && localStorage.getItem('bistro_clean_mode') === 'true';
        const { count: remoteSalesCount, error: countErr } = await supabase
          .from('sales')
          .select('id', { count: 'exact', head: true });

        if (!countErr && (remoteSalesCount === 0 || isCleanMode)) {
          const todayStr = new Date().toISOString().split('T')[0];
          const orphanPastItems = queue.filter(item => {
            const itemDate = (item.created_at || '').split('T')[0];
            return itemDate && itemDate < todayStr;
          });

          if (orphanPastItems.length > 0 || isCleanMode) {
            console.warn(`[useOfflineSync] Base de datos remota reiniciada detectada (ventas en Supabase: ${remoteSalesCount}, modo limpio: ${isCleanMode}). Descartando ${orphanPastItems.length} transacciones huérfanas.`);
            for (const orphan of orphanPastItems) {
              await offlineDb.removeFromQueue(orphan.id);
            }
            if (isCleanMode && typeof localStorage !== 'undefined') {
              localStorage.removeItem('bistro_clean_mode');
            }
            const refreshedQueue = await offlineDb.getQueue();
            if (!refreshedQueue || refreshedQueue.length === 0) {
              setPendingCount(0);
              return;
            }
          }
        }
      } catch (checkErr) {
        console.warn('[useOfflineSync] Error comprobando estado remoto de la base de datos:', checkErr);
      }

      // Re-read queue after potential purge
      const activeQueue = await offlineDb.getQueue();
      if (!activeQueue || activeQueue.length === 0) {
        setPendingCount(0);
        return;
      }

      // Sort chronologically (FIFO)
      activeQueue.sort((a, b) => (a.created_at || '').localeCompare(b.created_at || ''));

      for (const item of activeQueue) {
        try {
          let error = null;

          if (item.action === 'delete') {
            const res = await supabase.from(item.table).delete().eq('id', item.recordId);
            error = res.error;
          } else {
            // insert or upsert
            const res = await supabase
              .from(item.table)
              .upsert(item.payload, { onConflict: 'id' });
            error = res.error;
          }

          if (error) {
            console.warn(`[useOfflineSync] Error syncing ${item.table} (${item.recordId}):`, error.message);
            // If it's a schema/column error, don't halt the whole queue
            if (error.message.includes('Could not find the') || error.code === 'PGRST204') {
              console.warn(`[useOfflineSync] Skipping corrupt item with invalid columns: ${item.id}`);
              await offlineDb.removeFromQueue(item.id);
            }
          } else {
            // Successfully uploaded: mark sale as synced if it was a sale
            if (item.table === 'sales' || item.table === 'detailed_sales') {
              await offlineDb.markSaleSynced(item.recordId);
            }
            await offlineDb.removeFromQueue(item.id);
          }
        } catch (itemErr) {
          const em = (itemErr as any)?.message || String(itemErr);
          console.warn(`[useOfflineSync] Conexión interrumpida al sincronizar ítem ${item.id}:`, em);
          break; // Stop on unexpected network cut
        }
      }

      const now = new Date().toLocaleTimeString();
      setLastSyncTime(now);
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem('bistro_last_sync_time', now);
      }

      await refreshPendingCount();
    } catch (err) {
      console.warn('[useOfflineSync] Aviso general en sincronización:', (err as any)?.message || err);
    } finally {
      setIsSyncing(false);
      syncLockRef.current = false;
    }
  }, [refreshPendingCount]);

  // 3. Network event listeners and periodic interval
  useEffect(() => {
    refreshPendingCount();

    const handleOnline = () => {
      setIsOnline(true);
      syncPendingQueue();
    };

    const handleOffline = () => {
      setIsOnline(false);
    };

    const handleQueueChange = () => {
      refreshPendingCount();
      if (typeof navigator !== 'undefined' && navigator.onLine) {
        syncPendingQueue();
      }
    };

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    window.addEventListener('bistro_sync_queue_updated', handleQueueChange);

    // Periodic sync attempt every 20 seconds if online
    const interval = setInterval(() => {
      if (typeof navigator !== 'undefined' && navigator.onLine) {
        syncPendingQueue();
      }
    }, 20000);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener('bistro_sync_queue_updated', handleQueueChange);
      clearInterval(interval);
    };
  }, [refreshPendingCount, syncPendingQueue]);

  // Status badge label and styles
  const statusText = !isOnline
    ? `Sin Conexión (Modo Local - ${pendingCount} ventas pendientes)`
    : isSyncing
    ? `Sincronizando (${pendingCount} pendientes)...`
    : pendingCount > 0
    ? `En Línea (${pendingCount} pendientes por sincronizar)`
    : 'En Línea (Sincronizado)';

  const clearOperationalData = useCallback(async () => {
    await offlineDb.clearOperationalData();
    await refreshPendingCount();
  }, [refreshPendingCount]);

  return {
    isOnline,
    isSyncing,
    pendingCount,
    lastSyncTime,
    statusText,
    syncPendingQueue,
    refreshPendingCount,
    clearOperationalData,
  };
}
