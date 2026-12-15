/**
 * Inventory Service - Cache-First Architecture with Aggressive 2500ms Timeout
 * 
 * Specifically designed for ContaResto POS Android APK & Offline-First operations:
 * 1. Immediate local cache read (AsyncStorage / localStorage / IndexedDB / Seed fallback).
 * 2. Strict 2500ms network timeout on Supabase queries with AbortController.
 * 3. Crucial branch_inventory join: merges branch_inventory into inventory so stock is never wiped to 0.
 * 4. Structured branch-isolated persistence:
 *    - contaresto_branch_stock_${branchId}
 *    - contaresto_catalog_items
 *    - contaresto_inventory_${branchId}
 *    - contaresto_pending_sales
 * 5. Stale-While-Revalidate without blocking UI rendering.
 */

import { supabase } from '../lib/supabase';
import { offlineDb, LocalInventoryItem } from './offlineDb';
import defaultSeedInventory from '../data/seedInventory.json';

// Universal storage accessor (supports Capacitor / React Native AsyncStorage / browser localStorage)
const getStorageItem = async (key: string): Promise<string | null> => {
  try {
    if (typeof (window as any)?.AsyncStorage !== 'undefined') {
      return await (window as any).AsyncStorage.getItem(key);
    }
  } catch {}
  try {
    if (typeof localStorage !== 'undefined') {
      return localStorage.getItem(key);
    }
  } catch {}
  return null;
};

const setStorageItem = async (key: string, value: string): Promise<void> => {
  try {
    if (typeof (window as any)?.AsyncStorage !== 'undefined') {
      await (window as any).AsyncStorage.setItem(key, value);
    }
  } catch {}
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(key, value);
    }
  } catch {}
};

export interface InventoryItem {
  id: string;
  sku?: string;
  name: string;
  unit?: string;
  category?: string;
  cost_cup?: number;
  costCUP?: number;
  cost_per_unit?: number;
  selling_price_cup?: number;
  sellingPriceCUP?: number;
  selling_price?: number;
  sellingPrice?: number;
  price?: number;
  current_stock: number;
  currentStock?: number;
  stock?: number;
  min_stock?: number;
  minStock?: number;
  optimal_stock?: number;
  optimalStock?: number;
  branch_id?: string;
  active?: boolean;
  productType?: string;
  product_type?: string;
  is_produced_internally?: boolean;
  recipe_id?: string;
  branchStock?: Record<string, number>;
  branchPrices?: Record<string, number>;
  branchCosts?: Record<string, number>;
  branchFifoBatches?: Record<string, any[]>;
  [key: string]: any;
}

export interface InventoryLoadResult {
  data: InventoryItem[];
  fromCache: boolean;
  offline: boolean;
  error?: string;
}

/**
 * Pre-seed local storage immediately if empty or if stock was wiped to 0
 */
export function seedLocalInventoryIfEmpty(branchId: string = 'branch-1792458194300-3i4l'): InventoryItem[] {
  if (typeof localStorage === 'undefined') return defaultSeedInventory as InventoryItem[];

  try {
    const primaryKey = `contaresto_inventory_${branchId}`;
    const raw = localStorage.getItem(primaryKey);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return parsed;
      }
    }

    // Also check bistro_inventory mapped for this branch
    const rawBistro = localStorage.getItem('bistro_inventory');
    if (rawBistro) {
      const parsed = JSON.parse(rawBistro);
      if (Array.isArray(parsed) && parsed.length > 0) {
        const formatted = parsed.map((item: any) => {
          const st = Number(item.branchStock?.[branchId] ?? (item.branch_id === branchId ? (item.current_stock ?? 0) : 0));
          return {
            ...item,
            branch_id: branchId,
            current_stock: st,
            currentStock: st,
            stock: st,
          };
        });
        localStorage.setItem(primaryKey, JSON.stringify(formatted));
        return formatted;
      }
    }

    // Seed from defaultSeedInventory
    const seeded = (defaultSeedInventory as InventoryItem[]).map((item) => {
      const isOwner = (item.branch_id === branchId) || (!item.branch_id && branchId === 'branch-1792458194300-3i4l');
      const st = Number(item.branchStock?.[branchId] ?? (isOwner ? (item.current_stock ?? item.currentStock ?? 0) : 0));
      const calleAStock = Number(item.branchStock?.['branch-1792458194300-3i4l'] ?? (item.branch_id === 'branch-1792458194300-3i4l' ? item.current_stock : 0));
      const mainStock = Number(item.branchStock?.['branch-main'] ?? (item.branch_id === 'branch-main' ? item.current_stock : 0));
      return {
        ...item,
        branch_id: branchId,
        current_stock: st,
        currentStock: st,
        stock: st,
        branchStock: {
          'branch-main': mainStock,
          'branch-1792458194300-3i4l': calleAStock,
          [branchId]: st,
        },
      };
    });

    const serialized = JSON.stringify(seeded);
    localStorage.setItem(primaryKey, serialized);
    if (branchId === 'branch-1792458194300-3i4l') {
      localStorage.setItem(`contaresto_inventory_branch-1792458194300-3i4l`, serialized);
      localStorage.setItem('contaresto_catalog_items', serialized);
      localStorage.setItem('bistro_inventory', serialized);
      localStorage.setItem('cache_inventory', serialized);
    }
    localStorage.setItem(`bistro_local_catalog_${branchId}`, serialized);

    // Seed stock map
    const stockMap: Record<string, number> = {};
    seeded.forEach((it: any) => {
      const rawId = String(it.id || it.item_id);
      const cid = rawId.replace(/^(inv_|ing_)/, '');
      const stock = Number(it.current_stock);
      stockMap[rawId] = stock;
      stockMap[cid] = stock;
      stockMap[`${branchId}_${rawId}`] = stock;
      stockMap[`${branchId}_${cid}`] = stock;
    });
    localStorage.setItem(`contaresto_branch_stock_${branchId}`, JSON.stringify(stockMap));

    return seeded;
  } catch (e) {
    console.warn('[inventoryService] Error in seedLocalInventoryIfEmpty:', e);
    return defaultSeedInventory as InventoryItem[];
  }
}

/**
 * Load branch inventory with Cache-First strategy, 2.5s network timeout, and guaranteed stock preservation
 */
export async function loadBranchInventory(
  branchId: string = 'branch-1792458194300-3i4l',
  companyId: string = 'biz-main'
): Promise<InventoryLoadResult> {
  const primaryCacheKey = `contaresto_inventory_${branchId}`;
  const stockCacheKey = `contaresto_branch_stock_${branchId}`;
  const catalogCacheKey = `contaresto_catalog_items`;
  const legacyBranchKey = `bistro_local_catalog_${branchId}`;

  // 1. Lectura inmediata de caché local (Cache-First)
  let cachedData: InventoryItem[] | null = null;
  try {
    // Check primary key
    const rawPrimary = await getStorageItem(primaryCacheKey);
    if (rawPrimary) {
      const parsed = JSON.parse(rawPrimary);
      if (Array.isArray(parsed) && parsed.length > 0) {
        cachedData = parsed;
      }
    }

    // Check catalog cache key
    if (!cachedData) {
      const rawCatalog = await getStorageItem(catalogCacheKey);
      if (rawCatalog) {
        const parsed = JSON.parse(rawCatalog);
        if (Array.isArray(parsed) && parsed.length > 0) {
          cachedData = parsed;
        }
      }
    }

    // Check legacy branch key
    if (!cachedData) {
      const rawLegacy = await getStorageItem(legacyBranchKey);
      if (rawLegacy) {
        const parsed = JSON.parse(rawLegacy);
        if (Array.isArray(parsed) && parsed.length > 0) {
          cachedData = parsed;
        }
      }
    }

    // Check general bistro_inventory
    if (!cachedData) {
      const rawInv = (await getStorageItem('bistro_inventory')) || (await getStorageItem('cache_inventory'));
      if (rawInv) {
        const parsed = JSON.parse(rawInv);
        if (Array.isArray(parsed) && parsed.length > 0) {
          cachedData = parsed.map((item: any) => {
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
    }

    // Check IndexedDB local_inventory
    if (!cachedData) {
      try {
        const idbItems = await offlineDb.getInventoryByBranch(branchId);
        if (idbItems && idbItems.length > 0) {
          cachedData = idbItems.map((it) => ({
            id: it.id || it.item_id || '',
            item_id: it.id || it.item_id || '',
            name: it.name,
            category: it.category || 'General',
            unit: it.unit || 'uds',
            current_stock: it.current_stock,
            currentStock: it.current_stock,
            stock: it.current_stock,
            min_stock: it.min_stock || 1,
            cost_cup: it.cost_per_unit || 0,
            selling_price_cup: 0,
          }));
        }
      } catch {}
    }
  } catch (e) {
    console.warn('[inventoryService] Error leyendo caché local:', e);
  }

  // Si no hay datos en caché o están en 0, usar el seed local garantizado
  if (!cachedData || cachedData.length === 0 || !cachedData.some((it) => Number(it.current_stock ?? it.stock ?? 0) > 0)) {
    cachedData = seedLocalInventoryIfEmpty(branchId);
  }

  // Si estamos offline y tenemos datos en caché, devolver de inmediato
  const isBrowserOffline = typeof navigator !== 'undefined' && !navigator.onLine;
  if (isBrowserOffline && cachedData && cachedData.length > 0) {
    return { data: cachedData, fromCache: true, offline: true };
  }

  // 2. Intento de red con Timeout estricto de 2500ms y fusión branch_inventory
  const fetchWithTimeout = async (): Promise<InventoryLoadResult> => {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => {
      try {
        controller.abort();
      } catch {}
    }, 2500);

    try {
      // Consultar concurrentemente inventario Y existencias de sucursal
      const [invRes, binvRes] = await Promise.allSettled([
        supabase.from('inventory').select('*').abortSignal(controller.signal),
        supabase
          .from('branch_inventory')
          .select('id, branch_id, item_id, current_stock, min_stock, updated_at')
          .abortSignal(controller.signal),
      ]);

      clearTimeout(timeoutId);

      const invData = invRes.status === 'fulfilled' && !invRes.value.error && Array.isArray(invRes.value.data) ? invRes.value.data : null;
      const binvData = binvRes.status === 'fulfilled' && !binvRes.value.error && Array.isArray(binvRes.value.data) ? binvRes.value.data : null;

      if (invData && invData.length > 0) {
        // Mapear stock real desde branch_inventory agrupado estrictamente por branch_id
        const branchStockByItem = new Map<string, Record<string, number>>();
        const minStockMap = new Map<string, number>();

        if (binvData && binvData.length > 0) {
          binvData.forEach((b: any) => {
            if (b.item_id && b.branch_id && b.branch_id !== 'all') {
              const rawId = String(b.item_id);
              const cid = rawId.replace(/^(inv_|ing_)/, '');
              const st = Math.max(0, Number(b.current_stock || 0));
              const bId = String(b.branch_id);
              [rawId, cid].forEach((k) => {
                const prev = branchStockByItem.get(k) || {};
                prev[bId] = st;
                branchStockByItem.set(k, prev);
              });
              if (bId === branchId) {
                minStockMap.set(rawId, Number(b.min_stock || 1));
              }
            }
          });
        }

        // Crear mapa de caché anterior para preservar stock por sucursal si branch_inventory no tiene fila
        const prevItemMap = new Map<string, InventoryItem>();
        if (cachedData) {
          cachedData.forEach((it) => {
            prevItemMap.set(it.id, it);
          });
        }

        const formatted: InventoryItem[] = invData.map((item: any) => {
          const rawId = String(item.id);
          const cid = rawId.replace(/^(inv_|ing_)/, '');
          const prevItem = prevItemMap.get(rawId) || prevItemMap.get(cid);
          const serverBranches = branchStockByItem.get(rawId) || branchStockByItem.get(cid) || {};
          const mergedBranchStock: Record<string, number> = {
            ...(prevItem?.branchStock || {}),
            ...(item.branchStock && typeof item.branchStock === 'object' ? item.branchStock : {}),
            ...serverBranches,
          };
          delete mergedBranchStock['all'];
          delete mergedBranchStock['undefined'];

          if (Object.keys(mergedBranchStock).length === 0) {
            const ownerBranch = item.branch_id || branchId;
            mergedBranchStock[ownerBranch] = Math.max(0, Number(item.current_stock || 0));
          }

          const realStock = Number(mergedBranchStock[branchId] ?? 0);
          const consolidatedStock = +Object.values(mergedBranchStock).reduce((acc, v) => acc + Math.max(0, Number(v) || 0), 0).toFixed(4);

          const minSt = minStockMap.get(rawId) ?? Number(item.min_stock || 1);
          const cost = Number(item.cost_cup || 0);
          const price = Number(item.selling_price_cup || 0);

          return {
            id: rawId,
            item_id: rawId,
            sku: item.sku || rawId,
            name: item.name,
            category: item.category || 'General',
            productType: item.product_type || 'sealed_canned',
            product_type: item.product_type || 'sealed_canned',
            unit: item.unit || 'uds',
            current_stock: realStock,
            currentStock: realStock,
            stock: realStock,
            consolidatedStock,
            min_stock: minSt,
            minStock: minSt,
            optimal_stock: Number(item.optimal_stock || 20),
            optimalStock: Number(item.optimal_stock || 20),
            cost_cup: cost,
            costCUP: cost,
            costPerUnit: cost,
            selling_price_cup: price,
            sellingPriceCUP: price,
            sellingPrice: price,
            price: price,
            branch_id: branchId,
            branch_inventory: Array.isArray(binvData) && binvData.length > 0
              ? binvData.filter((b: any) => String(b.item_id) === rawId || String(b.item_id) === cid)
              : [{ branch_id: branchId, current_stock: realStock, min_stock: minSt }],
            branchStock: mergedBranchStock,
            status: realStock > 0 ? 'optimal' : 'out_of_stock',
            active: item.active !== false,
            updated_at: item.updated_at || new Date().toISOString(),
          };
        });

        // Guardar inventario específico de sucursal sin sobrescribir el consolidado multi-sucursal
        const serializedBranch = JSON.stringify(formatted);
        await setStorageItem(primaryCacheKey, serializedBranch);
        await setStorageItem(legacyBranchKey, serializedBranch);

        const consolidatedItems = formatted.map((it) => {
          const tot = +(it.consolidatedStock ?? it.current_stock ?? 0);
          return { ...it, current_stock: tot, currentStock: tot, stock: tot };
        });
        const serializedConsolidated = JSON.stringify(consolidatedItems);
        await setStorageItem(catalogCacheKey, serializedConsolidated);
        await setStorageItem('bistro_inventory', serializedConsolidated);
        await setStorageItem('cache_inventory', serializedConsolidated);

        // Guardar mapa de stock rápido: contaresto_branch_stock_${branchId}
        const stockMap: Record<string, number> = {};
        formatted.forEach((item) => {
          const rawId = String(item.id || item.item_id);
          const cid = rawId.replace(/^(inv_|ing_)/, '');
          stockMap[rawId] = Number(item.current_stock || 0);
          stockMap[cid] = Number(item.current_stock || 0);
          stockMap[`${branchId}_${rawId}`] = Number(item.current_stock || 0);
          stockMap[`${branchId}_${cid}`] = Number(item.current_stock || 0);
        });
        await setStorageItem(stockCacheKey, JSON.stringify(stockMap));

        // Actualizar IndexedDB en segundo plano
        try {
          const idbItems: LocalInventoryItem[] = formatted.map((it) => ({
            id: it.id,
            item_id: it.id,
            name: it.name,
            category: it.category,
            branch_id: branchId,
            current_stock: it.current_stock,
            min_stock: it.min_stock,
            cost_per_unit: it.cost_cup || it.costCUP,
            unit: it.unit,
            updated_at: new Date().toISOString(),
          }));
          offlineDb.saveInventoryItems(idbItems).catch(() => {});
        } catch {}

        // Emitir evento para refrescar POS en caliente
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('bistro_branch_stock_updated', { detail: stockMap }));
          window.dispatchEvent(new CustomEvent('bistro_catalog_updated', { detail: { branchId, count: formatted.length } }));
        }

        return { data: formatted, fromCache: false, offline: false };
      }

      // Si Supabase falló o no devolvió items, retornar la caché sin romper la app
      if (cachedData && cachedData.length > 0) {
        return { data: cachedData, fromCache: true, offline: false };
      }

      const seedFallback = seedLocalInventoryIfEmpty(branchId);
      return { data: seedFallback, fromCache: true, offline: true };
    } catch (err: any) {
      clearTimeout(timeoutId);
      console.warn('[inventoryService] Timeout o error de red con Supabase (retornando caché garantizada):', err?.message || err);

      if (cachedData && cachedData.length > 0) {
        return { data: cachedData, fromCache: true, offline: true };
      }

      const fallback = seedLocalInventoryIfEmpty(branchId);
      return { data: fallback, fromCache: true, offline: true };
    }
  };

  return fetchWithTimeout();
}

/**
 * Obtener mapa rápido de stock de la sucursal de forma síncrona/inmediata desde caché
 */
export function getLocalBranchStockMapSync(branchId: string = 'branch-1792458194300-3i4l'): Record<string, number> {
  const stockMap: Record<string, number> = {};
  if (typeof localStorage === 'undefined') return stockMap;

  try {
    // 1. Clave estructurada específica: contaresto_branch_stock_${branchId}
    const rawStock = localStorage.getItem(`contaresto_branch_stock_${branchId}`);
    if (rawStock) {
      const parsed = JSON.parse(rawStock);
      if (parsed && typeof parsed === 'object') {
        Object.assign(stockMap, parsed);
      }
    }

    // 2. Clave estructurada: contaresto_inventory_${branchId}
    const rawInv = localStorage.getItem(`contaresto_inventory_${branchId}`) ||
                   (branchId === 'branch-1792458194300-3i4l' ? localStorage.getItem('bistro_inventory') : null);
    if (rawInv) {
      const items = JSON.parse(rawInv);
      if (Array.isArray(items)) {
        items.forEach((it: any) => {
          const rawId = String(it.id || it.item_id || '');
          const cid = rawId.replace(/^(inv_|ing_)/, '');
          const isOwner = (it.branch_id === branchId) || (!it.branch_id && branchId === 'branch-1792458194300-3i4l');
          const stock = Number(it.branchStock?.[branchId] ?? (isOwner ? (it.current_stock ?? it.stock ?? 0) : 0));
          if (stockMap[rawId] === undefined) {
            stockMap[rawId] = stock;
            stockMap[cid] = stock;
            stockMap[`${branchId}_${rawId}`] = stock;
            stockMap[`${branchId}_${cid}`] = stock;
          }
        });
      }
    }

    // 3. Fallback a defaultSeedInventory si no hay stock encontrado
    if (Object.keys(stockMap).length === 0) {
      defaultSeedInventory.forEach((it: any) => {
        const rawId = String(it.id || it.item_id || '');
        const cid = rawId.replace(/^(inv_|ing_)/, '');
        const isOwner = (it.branch_id === branchId) || (!it.branch_id && branchId === 'branch-1792458194300-3i4l');
        const stock = Number(it.branchStock?.[branchId] ?? (isOwner ? (it.current_stock ?? 0) : 0));
        stockMap[rawId] = stock;
        stockMap[cid] = stock;
        stockMap[`${branchId}_${rawId}`] = stock;
        stockMap[`${branchId}_${cid}`] = stock;
      });
    }
  } catch (e) {
    console.warn('[inventoryService] Error leyendo stock sync:', e);
  }

  return stockMap;
}

/**
 * Descontar stock inmediatamente en memoria y almacenamiento local (offline-first)
 */
export async function deductLocalStock(
  branchId: string,
  deductions: { id: string; quantity: number; newStock?: number; newBranchStock?: number }[]
): Promise<Record<string, number>> {
  if (!deductions || deductions.length === 0) return {};

  const currentMap = getLocalBranchStockMapSync(branchId);
  const updatedDelta: Record<string, number> = {};

  deductions.forEach((d) => {
    const rawId = String(d.id);
    const cid = rawId.replace(/^(inv_|ing_)/, '');
    const qty = Number(d.quantity);

    let newStock: number;
    if (d.newStock !== undefined && !isNaN(Number(d.newStock)) && isFinite(Number(d.newStock))) {
      newStock = Math.max(0, Number(d.newStock));
    } else if (d.newBranchStock !== undefined && !isNaN(Number(d.newBranchStock)) && isFinite(Number(d.newBranchStock))) {
      newStock = Math.max(0, Number(d.newBranchStock));
    } else {
      let current = Number(currentMap[rawId] ?? currentMap[cid] ?? currentMap[`${branchId}_${rawId}`] ?? 0);
      if (current <= 0) {
        // Buscar stock de partida en defaultSeedInventory para evitar que componentes no inicializados arranquen en 0
        const seed = (defaultSeedInventory as any[]).find(
          (s) => s.id === rawId || s.id === cid || s.item_id === rawId || s.item_id === cid
        );
        if (seed) {
          const seedStock = Number(seed.branchStock?.[branchId] ?? seed.current_stock ?? seed.stock ?? 0);
          if (seedStock > 0) {
            current = seedStock;
          }
        }
      }

      if (isNaN(current) || isNaN(qty) || qty <= 0 || !isFinite(current) || !isFinite(qty)) {
        console.warn(`[inventoryService] Deducción inválida para ${d.id} (current: ${current}, qty: ${d.quantity}). Omitiendo sobreescritura local; delegando a Supabase trigger.`);
        return;
      }

      if (current <= 0) {
        console.warn(`[inventoryService] Stock local insuficiente o en 0 para ${d.id}. No sobreescribiendo stock a 0; delegando a Supabase trigger.`);
        return;
      }

      newStock = Math.max(0, +(current - qty).toFixed(4));
    }

    if (isNaN(newStock) || !isFinite(newStock)) {
      console.warn(`[inventoryService] Nuevo stock produjo NaN para ${d.id}. Omitiendo sobreescritura local.`);
      return;
    }

    currentMap[rawId] = newStock;
    currentMap[cid] = newStock;
    currentMap[`${branchId}_${rawId}`] = newStock;
    currentMap[`${branchId}_${cid}`] = newStock;

    updatedDelta[rawId] = newStock;
    updatedDelta[cid] = newStock;
    updatedDelta[`${branchId}_${rawId}`] = newStock;
    updatedDelta[`${branchId}_${cid}`] = newStock;
  });

  // Guardar mapa de stock actualizado solo para la sucursal activa
  await setStorageItem(`contaresto_branch_stock_${branchId}`, JSON.stringify(currentMap));
  if (branchId === 'branch-1792458194300-3i4l') {
    await setStorageItem(`contaresto_branch_stock_branch-1792458194300-3i4l`, JSON.stringify(currentMap));
  }

  // Actualizar listas específicas de sucursal y consolidado multi-sucursal
  const branchInvKeys = [
    `contaresto_inventory_${branchId}`,
    `bistro_local_catalog_${branchId}`,
  ];
  for (const invKey of branchInvKeys) {
    try {
      const rawInv = await getStorageItem(invKey);
      if (rawInv) {
        const items = JSON.parse(rawInv);
        if (Array.isArray(items)) {
          items.forEach((item: any) => {
            const rawId = String(item.id || item.item_id);
            const cid = rawId.replace(/^(inv_|ing_)/, '');
            const newSt = currentMap[rawId] ?? currentMap[cid];
            if (newSt !== undefined) {
              item.branchStock = { ...(item.branchStock || {}), [branchId]: newSt };
              item.current_stock = newSt;
              item.currentStock = newSt;
              item.stock = newSt;
            }
          });
          await setStorageItem(invKey, JSON.stringify(items));
        }
      }
    } catch {}
  }

  for (const globalKey of ['bistro_inventory', 'cache_inventory', 'contaresto_catalog_items']) {
    try {
      const rawInv = await getStorageItem(globalKey);
      if (rawInv) {
        const items = JSON.parse(rawInv);
        if (Array.isArray(items)) {
          items.forEach((item: any) => {
            const rawId = String(item.id || item.item_id);
            const cid = rawId.replace(/^(inv_|ing_)/, '');
            const newSt = currentMap[rawId] ?? currentMap[cid];
            if (newSt !== undefined) {
              const bs = { ...(item.branchStock || {}), [branchId]: newSt };
              delete bs['all'];
              delete bs['undefined'];
              item.branchStock = bs;
              const tot = +Object.values(bs).reduce<number>((acc, v) => acc + Math.max(0, Number(v) || 0), 0).toFixed(4);
              item.current_stock = tot;
              item.currentStock = tot;
              item.stock = tot;
            }
          });
          await setStorageItem(globalKey, JSON.stringify(items));
        }
      }
    } catch {}
  }

  // Actualizar IndexedDB
  try {
    offlineDb
      .deductStockLocally(
        branchId,
        deductions.map((d) => ({
          itemId: d.id,
          quantity: d.quantity,
          newStock: (d as any).newStock ?? (d as any).newBranchStock,
        }))
      )
      .catch(() => {});
  } catch {}

  // Notificar al sistema
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('bistro_branch_stock_updated', { detail: updatedDelta }));
  }

  return currentMap;
}

/**
 * Encolar venta en modo offline con deducción inmediata de stock
 */
export async function queueOfflineSale(
  sale: any,
  branchId: string,
  deductions: { id: string; quantity: number; newBranchStock?: number }[] = []
): Promise<void> {
  const saleId = sale.id || `sale-off-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
  const normalizedSale = {
    ...sale,
    id: saleId,
    branchId: branchId || sale.branchId || 'branch-1792458194300-3i4l',
    synced: false,
    offlineCreated: true,
  };

  // 1. Descontar stock inmediatamente
  if (deductions.length > 0) {
    await deductLocalStock(branchId, deductions);
  }

  // 2. Guardar en contaresto_pending_sales y bistro_pending_sales
  const queueKeys = ['contaresto_pending_sales', 'bistro_pending_sales'];
  for (const key of queueKeys) {
    try {
      const raw = await getStorageItem(key);
      const queue = raw ? JSON.parse(raw) : [];
      queue.push({
        id: saleId,
        sale: normalizedSale,
        branchId,
        tenantId: sale.tenantId || 'biz-main',
        stockDeductions: deductions,
        createdAt: new Date().toISOString(),
      });
      await setStorageItem(key, JSON.stringify(queue));
    } catch (e) {
      console.warn(`[inventoryService] Error guardando en ${key}:`, e);
    }
  }

  // 3. Guardar en IndexedDB
  try {
    await offlineDb.saveSale({
      id: saleId,
      saleNumber: normalizedSale.saleNumber || `TICK-${Date.now()}`,
      date: normalizedSale.date || new Date().toISOString().split('T')[0],
      time: normalizedSale.time || new Date().toLocaleTimeString(),
      branch_id: branchId,
      synced: false,
      total_amount: normalizedSale.totalAmount || 0,
      payment_method: normalizedSale.paymentMethod || 'Efectivo',
      payload: normalizedSale,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    await offlineDb.enqueueMutation('sales', 'upsert', saleId, {
      id: saleId,
      tenant_id: 'biz-main',
      branch_id: branchId,
      sale_number: normalizedSale.saleNumber || `TICK-${Date.now()}`,
      date: normalizedSale.date || new Date().toISOString().split('T')[0],
      time: normalizedSale.time || new Date().toLocaleTimeString(),
      subtotal: normalizedSale.subtotal || normalizedSale.totalAmount || 0,
      tax_amount: normalizedSale.taxAmount || 0,
      tip_amount: normalizedSale.tipAmount || 0,
      total_amount: normalizedSale.totalAmount || 0,
      payment_method: normalizedSale.paymentMethod || 'Efectivo',
      status: 'completed',
      data: normalizedSale,
      updated_at: new Date().toISOString(),
    });
  } catch (e) {
    console.warn('[inventoryService] Error guardando venta en IndexedDB:', e);
  }

  // 4. Notificar a useOfflineSync y UI
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('bistro_sync_queue_updated', { detail: { saleId } }));
  }
}

/**
 * Cargar datos de inventario y existencias específicamente para la Hoja de Trabajo IPV.
 * 1. Intenta consulta con relación branch_inventory!inner(branch_id, current_stock, min_stock)
 * 2. Si falla o estamos offline, recurre a loadBranchInventory(activeBranchId) con timeout estricto de 2.5s.
 * 3. Resuelve el stock inicial del renglón IPV extrayendo:
 *    item.branch_inventory?.find(b => b.branch_id === activeBranchId)?.current_stock ??
 *    item.branchStock?.[activeBranchId] ??
 *    stockMap[`${activeBranchId}_${cid}`] ?? 0;
 * Garantiza que el stock inicial del IPV NUNCA sea sobrescrito por valores globales de otras sucursales.
 */
export async function loadIPVSheetData(activeBranchId: string = 'branch-1792458194300-3i4l'): Promise<{
  items: InventoryItem[];
  stockMap: Record<string, number>;
}> {
  // Intentar consulta con join de branch_inventory si hay conexión
  if (typeof navigator === 'undefined' || navigator.onLine) {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      try {
        controller.abort();
      } catch {}
    }, 2500);

    try {
      const { data, error } = await supabase
        .from('inventory')
        .select(`
          *,
          branch_inventory!inner(branch_id, current_stock, min_stock)
        `)
        .eq('branch_inventory.branch_id', activeBranchId)
        .abortSignal(controller.signal);

      clearTimeout(timer);

      if (!error && Array.isArray(data) && data.length > 0) {
        const stockMap: Record<string, number> = {};
        const formatted: InventoryItem[] = data.map((item: any) => {
          const rawId = String(item.id || item.item_id);
          const cid = rawId.replace(/^(inv_|ing_)/, '');
          const initialStock =
            item.branch_inventory?.find((b: any) => b.branch_id === activeBranchId)?.current_stock ??
            item.branchStock?.[activeBranchId] ??
            Number(item.current_stock ?? 0);

          stockMap[rawId] = initialStock;
          stockMap[cid] = initialStock;
          stockMap[`${activeBranchId}_${rawId}`] = initialStock;
          stockMap[`${activeBranchId}_${cid}`] = initialStock;

          return {
            ...item,
            id: rawId,
            item_id: rawId,
            current_stock: initialStock,
            currentStock: initialStock,
            stock: initialStock,
            branch_id: activeBranchId,
            branchStock: {
              ...(item.branchStock || {}),
              [activeBranchId]: initialStock,
            },
          };
        });

        return { items: formatted, stockMap };
      }
    } catch {
      clearTimeout(timer);
    }
  }

  // Fallback con loadBranchInventory que usa Cache-First + timeouts agresivos + merge de branch_inventory
  const res = await loadBranchInventory(activeBranchId);
  const stockMap = getLocalBranchStockMapSync(activeBranchId);
  return { items: res.data || [], stockMap };
}

/**
 * Obtener precio de venta asignado a una sucursal específica (con fallback a precio general)
 */
export function getBranchSellingPrice(item: InventoryItem, branchId: string): number {
  if (!item) return 0;
  if (item.branchPrices && item.branchPrices[branchId] !== undefined) {
    const val = Number(item.branchPrices[branchId]);
    if (!isNaN(val) && val > 0) return val;
  }
  return Number(item.sellingPriceCUP ?? item.selling_price_cup ?? item.selling_price ?? item.price ?? 0);
}

/**
 * Obtener costo unitario asignado a una sucursal específica (con fallback a costo general)
 */
export function getBranchCost(item: InventoryItem, branchId: string): number {
  if (!item) return 0;
  if (item.branchCosts && item.branchCosts[branchId] !== undefined) {
    const val = Number(item.branchCosts[branchId]);
    if (!isNaN(val) && val >= 0) return val;
  }
  return Number(item.cost_cup ?? item.costCUP ?? item.cost_per_unit ?? item.costPerUnit ?? 0);
}

/**
 * Integrar traslado entre sucursales emigrando con costo origen y aplicando valoración destino
 */
export function executeBranchTransferLocally(
  transfer: {
    id: string;
    transferNumber: string;
    originBranchId: string;
    destinationBranchId: string;
    items: { itemId: string; quantity: number; costUnitCUP?: number }[];
    date?: string;
  },
  inventoryItems: InventoryItem[],
  valuationMethod: 'weighted_average' | 'fifo' | 'dual' = 'dual'
): InventoryItem[] {
  const { originBranchId: be, destinationBranchId: se, items: transferItems, date: transferDate = new Date().toISOString().split('T')[0] } = transfer;

  return inventoryItems.map((ht) => {
    const Qt = transferItems.find((tr) => tr.itemId === ht.id);
    if (!Qt) return ht;

    const originQty = Number(Qt.quantity || 0);
    const originUnitCost = Number(Qt.costUnitCUP ?? ht.branchCosts?.[be] ?? ht.cost_cup ?? ht.costCUP ?? ht.costPerUnit ?? 0);

    const prevOriginStock = Number(ht.branchStock?.[be] ?? 0);
    const newOriginStock = Math.max(0, +(prevOriginStock - originQty).toFixed(2));

    const prevDestStock = Math.max(0, Number(ht.branchStock?.[se] ?? 0));
    const newDestStock = +(prevDestStock + originQty).toFixed(2);
    const prevDestCost = Number(ht.branchCosts?.[se] ?? ht.costPerUnit ?? ht.costCUP ?? originUnitCost);

    // 1. Promedio ponderado móvil (PMP)
    const weightedDestCost = (prevDestStock + originQty) > 0
      ? +(((prevDestStock * prevDestCost) + (originQty * originUnitCost)) / (prevDestStock + originQty)).toFixed(4)
      : originUnitCost;

    // 2. FIFO batches
    const existingDestBatches = (Array.isArray(ht.branchFifoBatches?.[se])
      ? [...ht.branchFifoBatches[se]]
      : Array.isArray(ht.fifoBatches) ? [...ht.fifoBatches] : []
    ).filter((b: any) => b && typeof b === 'object');
    const newBatch = {
      id: `lote-tr-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      date: transferDate,
      entryTimestamp: Date.now(),
      originalQuantity: originQty,
      quantityRemaining: originQty,
      quantity: originQty,
      unitCostCUP: originUnitCost,
      costPerUnit: originUnitCost,
      transferRef: transfer.transferNumber,
      originBranchId: be,
      destinationBranchId: se,
    };
    existingDestBatches.push(newBatch);

    const existingOriginBatches = (Array.isArray(ht.branchFifoBatches?.[be]) ? [...ht.branchFifoBatches[be]] : [])
      .filter((b: any) => b && typeof b === 'object');
    let remDeduct = originQty;
    for (const b of existingOriginBatches) {
      if (!b || typeof b !== 'object') continue;
      if (remDeduct <= 0) break;
      const rem = Number(b.quantityRemaining ?? b.quantity ?? 0);
      if (rem > 0) {
        const deduct = Math.min(remDeduct, rem);
        b.quantityRemaining = +(rem - deduct).toFixed(4);
        b.quantity = b.quantityRemaining;
        remDeduct = +(remDeduct - deduct).toFixed(4);
      }
    }

    const activeDestFifo = existingDestBatches.find((b) => b && typeof b === 'object' && Number(b.quantityRemaining ?? b.quantity ?? 0) > 0);
    const fifoDestCost = activeDestFifo ? Number(activeDestFifo.unitCostCUP ?? activeDestFifo.costPerUnit ?? originUnitCost) : originUnitCost;

    const finalDestCost = valuationMethod === 'fifo' ? fifoDestCost : weightedDestCost;

    const updatedBranchStock = { ...(ht.branchStock || {}), [be]: newOriginStock, [se]: newDestStock };
    const updatedBranchCosts = { ...(ht.branchCosts || {}), [be]: Number(ht.branchCosts?.[be] ?? originUnitCost), [se]: finalDestCost };
    const updatedBranchPrices = { ...(ht.branchPrices || {}) };
    if (updatedBranchPrices[se] === undefined) {
      updatedBranchPrices[se] = Number(ht.branchPrices?.[be] ?? ht.selling_price ?? ht.sellingPriceCUP ?? ht.price ?? 0);
    }
    const updatedBranchFifoBatches = { ...(ht.branchFifoBatches || {}), [be]: existingOriginBatches, [se]: existingDestBatches };

    return {
      ...ht,
      branchStock: updatedBranchStock,
      branchCosts: updatedBranchCosts,
      branchPrices: updatedBranchPrices,
      branchFifoBatches: updatedBranchFifoBatches,
      currentStock: Object.values(updatedBranchStock).reduce((Cr, Wt) => Cr + (Number(Wt) || 0), 0),
    };
  });
}
