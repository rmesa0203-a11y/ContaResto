import { useState, useEffect, useCallback, useRef } from 'react';
import {
  loadBranchInventory,
  getLocalBranchStockMapSync,
  deductLocalStock,
  seedLocalInventoryIfEmpty,
  InventoryItem,
} from './inventoryService';

export interface UseInventoryOptions {
  branchId?: string;
  companyId?: string;
  autoRefresh?: boolean;
}

export function useInventory(options: UseInventoryOptions = {}) {
  const branchId =
    options.branchId ||
    (typeof localStorage !== 'undefined'
      ? localStorage.getItem('selected_branch_id') || localStorage.getItem('active_branch_id')
      : null) ||
    'branch-1792458194300-3i4l';
  const companyId = options.companyId || 'biz-main';

  // 1. Iniciar inmediatamente con el mapa de stock síncrono desde la caché
  const [stockMap, setStockMap] = useState<Record<string, number>>(() => {
    return getLocalBranchStockMapSync(branchId);
  });

  const [items, setItems] = useState<InventoryItem[]>(() => {
    // Intentar leer de localStorage síncronamente en el primer render para 0ms latency
    if (typeof localStorage !== 'undefined') {
      try {
        const raw =
          localStorage.getItem(`contaresto_inventory_${branchId}`) ||
          localStorage.getItem(`bistro_local_catalog_${branchId}`);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0) {
            return parsed;
          }
        }
        const generalRaw =
          localStorage.getItem('bistro_inventory') ||
          localStorage.getItem('contaresto_catalog_items');
        if (generalRaw) {
          const parsed = JSON.parse(generalRaw);
          if (Array.isArray(parsed) && parsed.length > 0) {
            return parsed.map((item: any) => {
              const st = Number(item.branchStock?.[branchId] ?? (item.branch_id === branchId ? (item.current_stock ?? 0) : 0));
              return {
                ...item,
                branch_id: branchId,
                current_stock: st,
                currentStock: st,
                stock: st,
              };
            });
          }
        }
      } catch {}
    }
    return seedLocalInventoryIfEmpty(branchId);
  });

  const [loading, setLoading] = useState<boolean>(items.length === 0);
  const [isOffline, setIsOffline] = useState<boolean>(
    typeof navigator !== 'undefined' ? !navigator.onLine : false
  );
  const [fromCache, setFromCache] = useState<boolean>(true);
  const isFetchingRef = useRef<boolean>(false);

  // 2. Cargar inventario con estrategia Cache-First y Revalidación Silenciosa
  const fetchInventory = useCallback(
    async (forceLoading = false) => {
      if (isFetchingRef.current) return;
      isFetchingRef.current = true;

      if (forceLoading && items.length === 0) {
        setLoading(true);
      }

      try {
        const result = await loadBranchInventory(branchId, companyId);
        if (result.data && result.data.length > 0) {
          setItems(result.data);
          const newMap = getLocalBranchStockMapSync(branchId);
          setStockMap(newMap);
        }
        setFromCache(result.fromCache);
        setIsOffline(result.offline);
      } catch (err) {
        console.warn('[useInventory] Error en fetchInventory:', err);
      } finally {
        setLoading(false);
        isFetchingRef.current = false;
      }
    },
    [branchId, companyId, items.length]
  );

  // 3. Montar y escuchar eventos de stock
  useEffect(() => {
    // Revalidación en segundo plano inmediata al montar
    fetchInventory();

    const onOnline = () => {
      setIsOffline(false);
      fetchInventory();
    };

    const onOffline = () => {
      setIsOffline(true);
    };

    const onStockUpdate = (ev: CustomEvent) => {
      if (ev.detail && typeof ev.detail === 'object') {
        setStockMap(prev => ({ ...prev, ...ev.detail }));
        setItems(prevItems =>
          prevItems.map(item => {
            const rawId = String(item.id || (item as any).item_id);
            const cid = rawId.replace(/^(inv_|ing_)/, '');
            const newStock = ev.detail[`${branchId}_${rawId}`] ?? ev.detail[`${branchId}_${cid}`] ?? ev.detail[rawId] ?? ev.detail[cid];
            if (newStock !== undefined) {
              return {
                ...item,
                current_stock: newStock,
                currentStock: newStock,
                stock: newStock,
              };
            }
            return item;
          })
        );
      }
    };

    const onCatalogUpdate = (ev: CustomEvent) => {
      if (!ev.detail?.branchId || ev.detail.branchId === branchId) {
        fetchInventory();
      }
    };

    const onInventoryUpdated = (ev: CustomEvent) => {
      if (ev.detail && Array.isArray(ev.detail)) {
        setItems(ev.detail);
        const newMap = getLocalBranchStockMapSync(branchId);
        setStockMap(newMap);
      }
    };

    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    window.addEventListener('bistro_branch_stock_updated', onStockUpdate as EventListener);
    window.addEventListener('bistro_catalog_updated', onCatalogUpdate as EventListener);
    window.addEventListener('bistro_inventory_updated', onInventoryUpdated as EventListener);

    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
      window.removeEventListener('bistro_branch_stock_updated', onStockUpdate as EventListener);
      window.removeEventListener('bistro_catalog_updated', onCatalogUpdate as EventListener);
      window.removeEventListener('bistro_inventory_updated', onInventoryUpdated as EventListener);
    };
  }, [fetchInventory, branchId]);

  // 4. Método para descontar stock local de inmediato
  const deductStock = useCallback(
    async (deductions: { id: string; quantity: number }[]) => {
      const updatedMap = await deductLocalStock(branchId, deductions);
      setStockMap(prev => ({ ...prev, ...updatedMap }));
    },
    [branchId]
  );

  return {
    items,
    stockMap,
    loading,
    isOffline,
    fromCache,
    refresh: () => fetchInventory(true),
    deductStock,
  };
}
